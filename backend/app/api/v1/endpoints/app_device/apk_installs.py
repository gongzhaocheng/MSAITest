"""设备 APK 安装 API。

上传接口只负责落临时文件和创建持久任务；真正的下载与 adb 安装由
``app_tasks`` Worker 调 Agent 完成。任务状态落库，前端切换页面后可查询恢复。
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import deps
from app.core.config import settings
from app.core.response import ResponseModel, page_response
from app.crud.app_device.agent import crud_app_agent
from app.crud.app_device.apk_install import crud_app_apk_install
from app.crud.app_device.device import crud_app_device
from app.models.app_device.apk_install import AppApkInstall
from app.models.auth.user import User
from app.services.app_device import service as app_device_service
from app.tasks.app_device import install_apk_task

router = APIRouter()

DOWNLOAD_TTL = timedelta(hours=2)


def _view(job: AppApkInstall) -> dict:
    return {
        "id": job.id,
        "udid": job.udid,
        "serial": job.serial,
        "device_model": job.device_model,
        "file_name": job.file_name,
        "file_size": job.file_size,
        "status": job.status,
        "message": job.message,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def _safe_name(filename: str | None) -> str:
    name = Path(filename or "app.apk").name.strip()
    if not name.lower().endswith(".apk"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅支持 .apk 文件")
    return name[:255]


def _download_url(token: str) -> str:
    base = settings.APP_APK_PUBLIC_BASE.rstrip("/")
    return f"{base}{settings.API_V1_STR}/app/apk-installs/{token}/download"


@router.get("/apk-installs", summary="当前用户最近的 APK 安装任务")
async def list_apk_installs(
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_device:view"))],
    udid: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
):
    jobs = await crud_app_apk_install.list_recent(
        db, created_by=current_user.id, udid=udid, limit=limit
    )
    return page_response(
        items=[_view(job) for job in jobs],
        total=len(jobs),
        page=1,
        page_size=limit,
    )


@router.post(
    "/devices/{udid}/apk-installs",
    summary="上传 APK 并创建安装任务",
    response_model=ResponseModel[dict],
)
async def create_apk_install(
    udid: str,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_device:control"))],
    file: Annotated[UploadFile, File(description="Android APK")],
):
    device = await crud_app_device.get_by_udid(db, udid)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="设备不存在")
    if (device.platform or "android") != "android":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅 Android 设备支持 APK 安装")
    if device.state != "device":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="设备当前不可用，请确认 adb 状态为 device")

    agent = await crud_app_agent.get(db, device.agent_id)
    if agent is None or app_device_service.agent_status(agent.last_heartbeat_at) != "online":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="执行机当前不在线")

    active = await crud_app_apk_install.active_for_device(db, udid)
    if active is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"该设备已有 APK 安装任务（#{active.id}），请等待其完成",
        )

    filename = _safe_name(file.filename)
    max_bytes = settings.MAX_APK_SIZE_MB * 1024 * 1024
    apk_dir = Path(settings.APP_APK_DIR)
    apk_dir.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    tmp_path = apk_dir / f"{token}.apk"

    size = 0
    try:
        with tmp_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"APK 超过 {settings.MAX_APK_SIZE_MB} MB 限制",
                    )
                out.write(chunk)
        if size == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="APK 文件为空")
        with tmp_path.open("rb") as inp:
            if inp.read(2) != b"PK":
                raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="文件不是有效的 APK/ZIP")
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    job = await crud_app_apk_install.create(
        db,
        udid=udid,
        agent_id=device.agent_id,
        serial=device.serial,
        device_model=device.model,
        file_name=filename,
        file_size=size,
        status="queued",
        message="已上传，等待 app_tasks Worker 执行",
        created_by=current_user.id,
        storage_path=str(tmp_path),
        download_token=token,
        download_expires_at=datetime.utcnow() + DOWNLOAD_TTL,
    )

    try:
        install_apk_task.apply_async(
            args=[job.id, _download_url(token)], queue="app_tasks"
        )
    except Exception as exc:  # noqa: BLE001
        await crud_app_apk_install.mark_finished(
            db, job.id, status="failed", message=f"投递安装任务失败：{exc}"
        )
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="无法投递 App 安装任务"
        ) from exc

    return ResponseModel(data=_view(job), message="APK 上传成功，安装任务已提交")


@router.get("/apk-installs/{token}/download", summary="Agent 下载临时 APK（临时 token）")
async def download_apk(token: str, db: Annotated[AsyncSession, Depends(deps.get_db)]):
    job = await crud_app_apk_install.get_by_token(db, token)
    if job is None or not job.storage_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="APK 下载地址不存在")
    if datetime.utcnow() > job.download_expires_at:
        raise HTTPException(status.HTTP_410_GONE, detail="APK 下载地址已过期")
    path = Path(job.storage_path)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="APK 文件已清理")
    return FileResponse(
        path,
        media_type="application/vnd.android.package-archive",
        filename=job.file_name,
    )
