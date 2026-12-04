from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    configuration: Mapped["AdminConfiguration"] = relationship(
        "AdminConfiguration",
        back_populates="admin",
        uselist=False,
        cascade="all, delete-orphan",
    )


class AdminConfiguration(Base):
    __tablename__ = "admin_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    admin_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admins.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    spreadsheet_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    spreadsheet_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    worksheet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    template_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    template_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    template_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    template_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    template_height: Mapped[int | None] = mapped_column(Integer, nullable=True)

    name_position_x: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    name_position_y: Mapped[float] = mapped_column(Float, default=200.0, nullable=False)
    name_box_width: Mapped[float] = mapped_column(Float, default=600.0, nullable=False)
    font_size: Mapped[int] = mapped_column(Integer, default=48, nullable=False)
    font_family: Mapped[str] = mapped_column(String(100), default="Playfair Display", nullable=False)
    font_weight: Mapped[str] = mapped_column(String(20), default="bold", nullable=False)
    font_color: Mapped[str] = mapped_column(String(20), default="#1e293b", nullable=False)
    text_alignment: Mapped[str] = mapped_column(String(20), default="center", nullable=False)

    configuration_status: Mapped[str] = mapped_column(
        String(30), default="draft", nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    admin: Mapped[Admin] = relationship("Admin", back_populates="configuration")
