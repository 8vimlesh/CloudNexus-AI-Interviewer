from pydantic import Field
from .interview_plan import Strict, Difficulty


class Question(Strict):
    question: str = Field(min_length=1)
    competency: str
    difficulty: Difficulty
    question_type: str
    expected_evaluation_criteria: list[str] = Field(min_length=1)
    follow_up_enabled: bool
