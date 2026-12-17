from uuid import UUID
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class InterviewResponse(Base):
    __tablename__ = "interview_responses"

    question_id: Mapped[UUID] = mapped_column(ForeignKey("interview_questions.id"), unique=True)
    answer_text: Mapped[str | None]
    recording_key: Mapped[str | None]

    question: Mapped["InterviewQuestion"] = relationship(back_populates="response")
    evaluation: Mapped["Evaluation | None"] = relationship(back_populates="response")
