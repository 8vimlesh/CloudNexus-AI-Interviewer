import re
from pydantic import Field, field_validator
from .interview_plan import Strict


class Evaluation(Strict):
    score: float = Field(ge=0, le=100, description="Numeric score on a 0–100 scale")
    reasoning: str = Field(min_length=1)
    evidence: list[str]
    confidence: float = Field(ge=0, le=1)

    @field_validator("score", mode="before")
    @classmethod
    def normalize_score(cls, value):
        if isinstance(value, bool):
            raise ValueError("Score must be numeric")
        if isinstance(value, str):
            match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:/\s*(10|100))?\s*%?\s*", value)
            if not match:
                raise ValueError("Score must be numeric, such as 70 or 7/10")
            number = float(match.group(1))
            denominator = int(match.group(2)) if match.group(2) else (10 if number <= 10 else 100)
            return number * 100 / denominator
        if isinstance(value, (int, float)) and 0 < value <= 10:
            return float(value) * 10
        return value
