from uuid import UUID
from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class JobRole(Base):
    __tablename__ = "job_roles"

    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(index=True)
    description: Mapped[str]
    required_skills: Mapped[list] = mapped_column(JSONB, server_default="[]")
    preferred_skills: Mapped[list] = mapped_column(JSONB, server_default="[]")
    assessment_weights: Mapped[dict] = mapped_column(
        JSONB,
        server_default='{"technical":0.30,"problem_solving":0.25,"practical":0.20,"project":0.15,"communication":0.10}',
    )

    creator: Mapped["User | None"] = relationship(back_populates="job_roles")
    applications: Mapped[list["Application"]] = relationship(back_populates="job_role")
