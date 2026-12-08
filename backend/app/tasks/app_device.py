"""APK 安装与清理 Celery 任务。"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta
from pathlib import Path

from celery.utils.log import get_task_logger
from sqlalchemy import and_, func, or_, select

from app.core.config import settings
from app.crud.app_device.apk_install import (
    TERMINAL_STATUSES,
    crud_app_apk_install,
)
from app.db.session import async_session_maker, engine
from app.models.app_device.apk_install import AppApkInstall
from app.services.app_device.gateway_rpc import AgentRpcError, GatewayRpcError, call_agent_rpc
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)

APK_INSTALL_RPC_TIMEOUT_MS = 20 * 60 * 1000


@celery_app.task(
    name="app.tasks.app_device.install_apk",
    bind=True,
    queue="app_tasks",
    time_limit=1800,
    soft_time_limit=1740,
)
def install_apk_task(self, install_id: int, download_url: str) -> dict:
    return asyncio.run(_run_install(install_id, download_url))


@celery_app.task(name="app.tasks.app_device.cleanup_apk_installs", queue="ai_tasks")
def cleanup_apk_installs_task() -> dict:
    """定时清理超时任务、残留临时文件和孤儿 APK。"""
    return asyncio.run(_run_cleanup())


async def _run_install(install_id: int, download_url: str) -> dict:
    try:
        return await _install(install_id, download_url)
    finally:
        try:
            await engine.dispose()
        except Exception:
            logger.warning("APK 安装任务收尾 engine.dispose 失败", exc_info=True)


async def _install(install_id: int, download_url: str) -> dict:
    async with async_session_maker() as db:
        job = await crud_app_apk_install.get(db, install_id)
        if job is None:
            logger.warning("APK 安装任务不存在 install_id=%s", install_id)
            return {"status": "missing"}
        if not await crud_app_apk_install.mark_running(db, install_id):
            logger.info("APK 安装任务非 queued，跳过重复执行 install_id=%s", install_id)
            return {"status": "duplicate"}

        params = {
            "serial": job.serial,
            "url": download_url,
            "file_name": job.file_name,
            "file_size": job.file_size,
            "install_id": job.id,
        }
        agent_id = job.agent_id
        storage_path = job.storage_path

    try:
        result = await call_agent_rpc(
            agent_id,
            "install_apk",
            params,
            timeout_ms=APK_INSTALL_RPC_TIMEOUT_MS,
        )
        message = str(result.get("message") or "APK 安装成功")
        status = "success"
    except (GatewayRpcError, AgentRpcError) as exc:
        status = "failed"
        message = str(exc)
        logger.warning("APK 安装失败 install_id=%s: %s", install_id, message)
    except Exception as exc:  # noqa: BLE001
        status = "failed"
        message = f"APK 安装异常：{exc}"
        logger.exception("APK 安装异常 install_id=%s", install_id)

    async with async_session_maker() as db:
        await crud_app_apk_install.mark_finished(
            db, install_id, status=status, message=message
        )

    if storage_path:
        _unlink(storage_path)

    return {"status": status, "message": message}


async def _run_cleanup() -> dict:
    try:
        return await _cleanup()
    finally:
        try:
            await engine.dispose()
        except Exception:
            logger.warning("APK 清理任务收尾 engine.dispose 失败", exc_info=True)


async def _cleanup() -> dict:
    now = datetime.utcnow()
    queued_cutoff = now - timedelta(seconds=settings.APK_INSTALL_QUEUED_TIMEOUT_S)
    running_cutoff = now - timedelta(seconds=settings.APK_INSTALL_RUNNING_TIMEOUT_S)
    file_cutoff_ts = time.time() - settings.APK_INSTALL_FILE_TTL_S
    delete_paths: list[str] = []
    stale_jobs = 0
    terminal_files = 0

    async with async_session_maker() as db:
        stale_stmt = select(AppApkInstall).where(
            or_(
                and_(
                    AppApkInstall.status == "queued",
                    AppApkInstall.created_at < queued_cutoff,
                ),
                and_(
                    AppApkInstall.status == "running",
                    func.coalesce(AppApkInstall.started_at, AppApkInstall.created_at) < running_cutoff,
                ),
            )
        )
        stale_rows = list((await db.execute(stale_stmt)).scalars().all())
        for job in stale_rows:
            timeout_s = (
                settings.APK_INSTALL_QUEUED_TIMEOUT_S
                if job.status == "queued"
                else settings.APK_INSTALL_RUNNING_TIMEOUT_S
            )
            job.status = "failed"
            job.message = f"安装任务超时（超过 {timeout_s // 60} 分钟），临时 APK 已清理"
            job.finished_at = now
            job.download_expires_at = now
            if job.storage_path:
                delete_paths.append(job.storage_path)
            job.storage_path = None
            stale_jobs += 1

        terminal_stmt = select(AppApkInstall).where(
            AppApkInstall.status.in_(TERMINAL_STATUSES),
            AppApkInstall.storage_path.is_not(None),
        )
        terminal_rows = list((await db.execute(terminal_stmt)).scalars().all())
        for job in terminal_rows:
            if job.storage_path:
                delete_paths.append(job.storage_path)
            job.storage_path = None
            job.download_expires_at = now
            terminal_files += 1

        await db.commit()

        refs_result = await db.execute(
            select(AppApkInstall.storage_path).where(
                AppApkInstall.storage_path.is_not(None)
            )
        )
        referenced = {str(Path(path).resolve()) for path in refs_result.scalars().all() if path}

    removed_files = 0
    for raw_path in delete_paths:
        if _unlink(raw_path):
            removed_files += 1

    orphan_files = 0
    apk_dir = Path(settings.APP_APK_DIR)
    if apk_dir.exists():
        for file in apk_dir.glob("*.apk"):
            try:
                if str(file.resolve()) in referenced:
                    continue
                if file.stat().st_mtime >= file_cutoff_ts:
                    continue
                file.unlink(missing_ok=True)
                orphan_files += 1
            except OSError:
                logger.warning("清理孤儿 APK 失败 path=%s", file, exc_info=True)

    result = {
        "stale_jobs": stale_jobs,
        "terminal_files": terminal_files,
        "removed_files": removed_files,
        "orphan_files": orphan_files,
    }
    logger.info("APK 清理完成 %s", result)
    return result


def _unlink(raw_path: str) -> bool:
    try:
        path = Path(raw_path)
        if path.is_file():
            path.unlink()
            return True
    except OSError:
        logger.warning("删除临时 APK 失败 path=%s", raw_path, exc_info=True)
    return False
