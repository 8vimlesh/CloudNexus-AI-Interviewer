from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Interview(Base):
    __tablename__ = "interviews"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="positive_duration"),
    )

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id"), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timezone: Mapped[str] = mapped_column(server_default="UTC")
    duration_minutes: Mapped[int]
    interview_type: Mapped[str] = mapped_column(Enum("technical", "behavioral", "mixed", name="interviews_interview_type"), server_default="technical")
    difficulty_level: Mapped[str] = mapped_column(Enum("easy", "medium", "hard", name="interviews_difficulty_level"), server_default="easy")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invitation_token_encrypted: Mapped[str | None] = mapped_column(Text)
    token_expiry: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_status: Mapped[str] = mapped_column(Enum("scheduled", "in_progress", "completed", "cancelled", "expired", name="interviews_interview_status"), server_default="scheduled")
    interview_plan: Mapped[dict] = mapped_column(JSONB, server_default='{}')

    application: Mapped["Application"] = relationship(back_populates="interviews")
    questions: Mapped[list["InterviewQuestion"]] = relationship(back_populates="interview")
    feedback_report: Mapped["FeedbackReport | None"] = relationship(back_populates="interview")
    email_logs: Mapped[list["EmailLog"]] = relationship(back_populates="interview")
    consent_records: Mapped[list["ConsentRecord"]] = relationship(back_populates="interview")


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        UniqueConstraint("interview_id", "position", name="uq_interview_position"),
    )

    interview_id: Mapped[UUID] = mapped_column(ForeignKey("interviews.id"), index=True)
    position: Mapped[int]
    question_text: Mapped[str]
    category: Mapped[str]
    expected_answer: Mapped[str | None]

    interview: Mapped["Interview"] = relationship(back_populates="questions")
    response: Mapped["InterviewResponse | None"] = relationship(back_populates="question")
