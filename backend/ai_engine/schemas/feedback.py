from .interview_plan import Strict


class Breakdown(Strict):
    competency: str
    assessment: str


class Feedback(Strict):
    competency_breakdown: list[Breakdown]
    strengths: list[str]
    weaknesses: list[str]
    areas_for_further_assessment: list[str]
    summary: str
    recommendation: str
