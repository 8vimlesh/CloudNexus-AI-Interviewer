from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Difficulty = Literal["beginner", "intermediate", "advanced"]


class Strict(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Allocation(Strict):
    competency: str = Field(min_length=1)
    minutes: int = Field(gt=0)
    topics: list[str] = Field(min_length=1)


class InterviewPlan(Strict):
    competencies: list[Allocation] = Field(min_length=1)
    starting_difficulty: Difficulty

    @model_validator(mode="after")
    def unique(self):
        topics = [t.strip().casefold() for c in self.competencies for t in c.topics]
        if (
            "" in topics
            or len(set(topics)) != len(topics)
            or any(len(c.topics) > c.minutes for c in self.competencies)
        ):
            raise ValueError("Each topic needs a unique name and at least one minute")
        return self
