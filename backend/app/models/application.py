from uuid import UUID
from sqlalchemy import Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("candidate_id", "job_role_id", name="uq_candidate_job"),)

    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), index=True)
    job_role_id: Mapped[UUID] = mapped_column(ForeignKey("job_roles.id"), index=True)
    resume_id: Mapped[UUID | None] = mapped_column(ForeignKey("resumes.id"), index=True)
    status: Mapped[str] = mapped_column(
        Enum(
            "applied",
            "under_review",
            "shortlisted",
            "interview_scheduled",
            "interview_completed",
            "selected",
            "rejected",
            "on_hold",
            "additional_interview_required",
            "withdrawn",
            name="applications_status",
        ),
        server_default="applied",
    )

    candidate: Mapped["Candidate"] = relationship(back_populates="applications")
    job_role: Mapped["JobRole"] = relationship(back_populates="applications")
    resume: Mapped["Resume | None"] = relationship(back_populates="applications")
    interviews: Mapped[list["Interview"]] = relationship(back_populates="application")
