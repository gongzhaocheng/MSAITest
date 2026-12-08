"""APK 安装 Celery 任务（app_tasks 队列）。"""

from __future__ import annotations

import asyncio
from pathlib import Path

from celery.utils.log import get_task_logger

from app.crud.app_device.apk_install import crud_app_apk_install
from app.db.session import async_session_maker, engine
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
        try:
            Path(storage_path).unlink(missing_ok=True)
        except OSError:
            logger.warning("删除临时 APK 失败 path=%s", storage_path, exc_info=True)

    return {"status": status, "message": message}
