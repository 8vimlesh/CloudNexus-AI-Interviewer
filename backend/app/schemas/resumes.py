from typing import Literal
from uuid import UUID

from pydantic import Field

from ai_engine.schemas.candidate_profile import CandidateProfile, Fact
from app.schemas.hiring import Input, Record


class ResumeRead(Record):
    candidate_id: UUID
    parsing_status: Literal["pending", "processing", "completed", "failed"]
    extracted_text: str | None
    extracted_data: CandidateProfile | None


class ResumeDetail(ResumeRead):
    download_url: str
    preview_url: str


class PersonalPatch(Input):
    full_name: Fact | None = None
    email: Fact | None = None
    phone: Fact | None = None
    location: Fact | None = None
    links: list[Fact] = Field(default_factory=list)


class ProfilePatch(Input):
    personal_info: PersonalPatch = Field(default_factory=PersonalPatch)
    education: list[Fact] = Field(default_factory=list)
    employment_history: list[Fact] = Field(default_factory=list)
    languages: list[Fact] = Field(default_factory=list)
    frameworks: list[Fact] = Field(default_factory=list)
    databases: list[Fact] = Field(default_factory=list)
    cloud_tools: list[Fact] = Field(default_factory=list)
    projects: list[Fact] = Field(default_factory=list)
    certifications: list[Fact] = Field(default_factory=list)

    def merge(self, previous: dict | None) -> dict:
        base = previous or ProfilePatch().model_dump()
        changes = self.model_dump(exclude_unset=True)
        if "personal_info" in changes:
            changes["personal_info"] = {**base["personal_info"], **changes["personal_info"]}
        return CandidateProfile.model_validate({**base, **changes}).model_dump(mode="json")
