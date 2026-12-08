"""APK 安装任务 CRUD。"""

from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_device.apk_install import AppApkInstall


ACTIVE_STATUSES = ("queued", "running")
TERMINAL_STATUSES = ("success", "failed")


class CRUDAppApkInstall:
    async def create(self, db: AsyncSession, **values) -> AppApkInstall:
        obj = AppApkInstall(**values)
        db.add(obj)
        await db.commit()
        await db.refresh(obj)
        return obj

    async def get(self, db: AsyncSession, install_id: int) -> Optional[AppApkInstall]:
        return await db.get(AppApkInstall, install_id)

    async def get_by_token(self, db: AsyncSession, token: str) -> Optional[AppApkInstall]:
        stmt = select(AppApkInstall).where(AppApkInstall.download_token == token)
        return (await db.execute(stmt)).scalars().first()

    async def active_for_device(self, db: AsyncSession, udid: str) -> Optional[AppApkInstall]:
        stmt = (
            select(AppApkInstall)
            .where(
                AppApkInstall.udid == udid,
                AppApkInstall.status.in_(ACTIVE_STATUSES),
            )
            .order_by(AppApkInstall.id.desc())
            .limit(1)
        )
        return (await db.execute(stmt)).scalars().first()

    async def list_recent(
        self,
        db: AsyncSession,
        *,
        created_by: int,
        udid: Optional[str] = None,
        limit: int = 20,
    ) -> list[AppApkInstall]:
        cond = [AppApkInstall.created_by == created_by]
        if udid:
            cond.append(AppApkInstall.udid == udid)
        stmt = (
            select(AppApkInstall)
            .where(*cond)
            .order_by(AppApkInstall.id.desc())
            .limit(limit)
        )
        return list((await db.execute(stmt)).scalars().all())

    async def mark_running(self, db: AsyncSession, install_id: int) -> bool:
        """只允许 queued → running，防 Broker 重投重复安装。"""
        result = await db.execute(
            update(AppApkInstall)
            .where(
                AppApkInstall.id == install_id,
                AppApkInstall.status == "queued",
            )
            .values(
                status="running",
                message="执行机正在下载并安装 APK",
                started_at=datetime.utcnow(),
            )
        )
        await db.commit()
        return bool(result.rowcount)

    async def mark_finished(
        self,
        db: AsyncSession,
        install_id: int,
        *,
        status: str,
        message: str,
    ) -> None:
        await db.execute(
            update(AppApkInstall)
            .where(
                AppApkInstall.id == install_id,
                AppApkInstall.status.in_(ACTIVE_STATUSES),
            )
            .values(
                status=status,
                message=message,
                finished_at=datetime.utcnow(),
            )
        )
        await db.commit()


crud_app_apk_install = CRUDAppApkInstall()
