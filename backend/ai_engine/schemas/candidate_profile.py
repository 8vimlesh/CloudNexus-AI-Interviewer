from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Fact(StrictModel):
    value: str = Field(min_length=1, max_length=4000)
    source: Literal["explicit", "inferred"]


class PersonalInfo(StrictModel):
    full_name: Fact | None
    email: Fact | None
    phone: Fact | None
    location: Fact | None
    links: list[Fact]


class CandidateProfile(StrictModel):
    personal_info: PersonalInfo
    education: list[Fact]
    employment_history: list[Fact]
    languages: list[Fact]
    frameworks: list[Fact]
    databases: list[Fact]
    cloud_tools: list[Fact]
    projects: list[Fact]
    certifications: list[Fact]
