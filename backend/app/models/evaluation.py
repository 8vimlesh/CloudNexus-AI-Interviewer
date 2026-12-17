from uuid import UUID
from sqlalchemy import CheckConstraint, Enum, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="valid_score"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="valid_confidence"),
    )

    response_id: Mapped[UUID] = mapped_column(ForeignKey("interview_responses.id"), unique=True)
    score: Mapped[float | None]
    evidence: Mapped[dict | None] = mapped_column(JSONB)
    confidence: Mapped[float | None]

    response: Mapped["InterviewResponse"] = relationship(back_populates="evaluation")


class FeedbackReport(Base):
    __tablename__ = "feedback_reports"
    __table_args__ = (
        CheckConstraint("overall_score BETWEEN 0 AND 100", name="valid_overall_score"),
    )

    interview_id: Mapped[UUID] = mapped_column(ForeignKey("interviews.id"), unique=True)
    overall_score: Mapped[float | None]
    skill_assessment: Mapped[dict] = mapped_column(JSONB, server_default='{}')
    strengths: Mapped[list] = mapped_column(JSONB, server_default='[]')
    weaknesses: Mapped[list] = mapped_column(JSONB, server_default='[]')
    summary: Mapped[str | None]
    recommendation: Mapped[str | None]
    report_status: Mapped[str] = mapped_column(Enum("draft", "pending_review", "reviewed", "finalized", name="feedback_reports_report_status"), server_default="draft")
    reviewed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    hr_comments: Mapped[str | None]

    interview: Mapped["Interview"] = relationship(back_populates="feedback_report")
    reviewer: Mapped["User | None"] = relationship(back_populates="reviewed_reports")
