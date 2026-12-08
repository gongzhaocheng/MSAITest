"""APK 安装任务模型。

安装文件只暂存到后端本地目录，Agent 通过临时下载 token 拉取后调用
``adb install``。任务状态落库，前端切换页面或重新进入设备管理时可恢复。
"""

from datetime import datetime

from sqlalchemy import DateTime, Text
from sqlalchemy.dialects.mysql import BIGINT, VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IDMixin, TimestampMixin


class AppApkInstall(Base, IDMixin, TimestampMixin):
    """设备 APK 安装任务。"""

    __tablename__ = "app_apk_install"

    udid: Mapped[str] = mapped_column(
        VARCHAR(160), nullable=False, index=True, comment="目标设备 udid"
    )
    agent_id: Mapped[int] = mapped_column(
        BIGINT, nullable=False, index=True, comment="设备所属执行机 ID"
    )
    serial: Mapped[str] = mapped_column(
        VARCHAR(128), nullable=False, comment="设备序列号快照"
    )
    device_model: Mapped[str | None] = mapped_column(
        VARCHAR(128), nullable=True, comment="设备型号快照"
    )
    file_name: Mapped[str] = mapped_column(
        VARCHAR(255), nullable=False, comment="APK 原始文件名"
    )
    file_size: Mapped[int] = mapped_column(
        BIGINT, nullable=False, default=0, comment="APK 字节数"
    )
    status: Mapped[str] = mapped_column(
        VARCHAR(16),
        nullable=False,
        default="queued",
        index=True,
        comment="queued/running/success/failed",
    )
    message: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="进度或错误信息"
    )
    created_by: Mapped[int] = mapped_column(
        BIGINT, nullable=False, index=True, comment="发起人用户 ID"
    )
    storage_path: Mapped[str | None] = mapped_column(
        VARCHAR(512), nullable=True, comment="后端临时 APK 文件路径"
    )
    download_token: Mapped[str] = mapped_column(
        VARCHAR(128), nullable=False, unique=True, index=True, comment="Agent 下载 token"
    )
    download_expires_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, comment="下载 token 过期时间"
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="开始安装时间"
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="结束时间"
    )

    def __repr__(self) -> str:
        return f"<AppApkInstall(id={self.id}, udid='{self.udid}', status='{self.status}')>"
