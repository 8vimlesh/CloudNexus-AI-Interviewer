from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        CheckConstraint("total_experience >= 0", name="nonnegative_experience"),
    )

    full_name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    phone: Mapped[str | None]
    education: Mapped[list] = mapped_column(JSONB, server_default='[]')
    total_experience: Mapped[float] = mapped_column(server_default="0")

    resumes: Mapped[list["Resume"]] = relationship(back_populates="candidate")
    applications: Mapped[list["Application"]] = relationship(back_populates="candidate")
    consent_records: Mapped[list["ConsentRecord"]] = relationship(back_populates="candidate")
