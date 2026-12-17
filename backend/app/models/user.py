from datetime import datetime
from uuid import UUID
from sqlalchemy import DateTime, Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class User(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(unique=True)
    full_name: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(
        Enum("hr_admin", "sys_admin", name="users_role"), server_default="hr_admin"
    )
    is_active: Mapped[bool] = mapped_column(server_default="true")

    job_roles: Mapped[list["JobRole"]] = relationship(back_populates="creator")
    reviewed_reports: Mapped[list["FeedbackReport"]] = relationship(back_populates="reviewer")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="user")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
