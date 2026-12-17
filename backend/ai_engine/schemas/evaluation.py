from pydantic import Field, model_validator
from .interview_plan import Strict


class Evaluation(Strict):
    score: float | None = Field(ge=0, le=100)
    reasoning: str = Field(min_length=1)
    evidence: list[str]
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def supported(self):
        if self.confidence < 0.5 or not any(self.evidence):
            self.score = None
        return self
