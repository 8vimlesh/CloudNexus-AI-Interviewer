from datetime import datetime
from uuid import UUID
from sqlalchemy import DateTime, Enum, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class EmailLog(Base):
    __tablename__ = "email_logs"

    interview_id: Mapped[UUID | None] = mapped_column(ForeignKey("interviews.id"), index=True)
    provider_message_id: Mapped[str | None]
    email_type: Mapped[str | None]
    attempt: Mapped[int | None]
    recipient: Mapped[str] = mapped_column(index=True)
    subject: Mapped[str]
    body_text: Mapped[str | None] = mapped_column(Text)
    body_html: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Enum("pending", "sent", "failed", name="email_logs_status"), server_default="pending")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None]

    interview: Mapped["Interview | None"] = relationship(back_populates="email_logs")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(index=True)
    entity_type: Mapped[str]
    entity_id: Mapped[UUID] = mapped_column(index=True)
    details: Mapped[dict] = mapped_column(JSONB, server_default='{}')

    user: Mapped["User | None"] = relationship(back_populates="audit_logs")


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), index=True)
    interview_id: Mapped[UUID | None] = mapped_column(ForeignKey("interviews.id"), index=True)
    consent_type: Mapped[str]
    policy_version: Mapped[str]
    granted: Mapped[bool]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    candidate: Mapped["Candidate"] = relationship(back_populates="consent_records")
    interview: Mapped["Interview | None"] = relationship(back_populates="consent_records")
