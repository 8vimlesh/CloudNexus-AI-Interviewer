from uuid import UUID
from sqlalchemy import Enum, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Resume(Base):
    __tablename__ = "resumes"

    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), index=True)
    file_key: Mapped[str] = mapped_column(unique=True)
    extracted_text: Mapped[str | None]
    extracted_data: Mapped[dict | None] = mapped_column(JSONB)
    parsing_status: Mapped[str] = mapped_column(Enum("pending", "processing", "completed", "failed", name="resumes_parsing_status"), server_default="pending")

    candidate: Mapped["Candidate"] = relationship(back_populates="resumes")
    applications: Mapped[list["Application"]] = relationship(back_populates="resume")
