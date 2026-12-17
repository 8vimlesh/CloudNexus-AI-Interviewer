from datetime import datetime
from uuid import UUID
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import AwareDatetime, Field, field_validator
from app.schemas.hiring import Input, Record


class Reschedule(Input):
    scheduled_at: AwareDatetime
    timezone: str | None = None
    duration_minutes: int | None = Field(None, ge=1, le=480)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            if value is not None:
                ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Invalid IANA time zone") from exc
        return value


class Schedule(Reschedule):
    application_id: UUID
    candidate_id: UUID | None = None
    duration_minutes: int = Field(45, ge=1, le=480)
    interview_type: Literal["technical", "behavioral", "mixed"] = "technical"
    difficulty_level: Literal["easy", "medium", "hard"] = "medium"


class InterviewRead(Record):
    application_id: UUID
    scheduled_at: datetime
    timezone: str
    duration_minutes: int
    interview_type: str
    difficulty_level: str
    interview_status: str
    token_expiry: datetime
