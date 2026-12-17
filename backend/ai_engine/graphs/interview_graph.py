from statistics import mean
from time import time
from typing import TypedDict
from uuid import UUID

from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ai_engine.schemas.interview_plan import InterviewPlan
from ai_engine.schemas.question import Question
from ai_engine.schemas.evaluation import Evaluation
from ai_engine.schemas.feedback import Feedback
from ai_engine.services.llm_service import LLMService
from app.models import FeedbackReport, Interview
from app.repositories.resumes import worker_engine


class State(TypedDict, total=False):
    interview_id: str
    job: dict
    resume: dict
    duration_minutes: int
    deadline: float
    plan: dict
    slots: list
    history: list
    current: dict | None
    answer: str
    report: dict


def load_interview(interview_id):
    with Session(worker_engine) as db:
        item = db.get(Interview, UUID(str(interview_id)))
        app = item.application
        job = app.job_role
        return dict(
            interview_id=str(item.id),
            duration_minutes=item.duration_minutes,
            deadline=item.token_expiry.timestamp(),
            job=dict(
                title=job.title,
                description=job.description,
                required_skills=job.required_skills,
                preferred_skills=job.preferred_skills,
                assessment_weights=job.assessment_weights,
            ),
            resume=app.resume.extracted_data if app.resume else {},
        )


def save_report(key, plan, report):
    with Session(worker_engine) as db, db.begin():
        uid = UUID(key)
        db.get(Interview, uid).interview_plan = plan
        db.execute(
            insert(FeedbackReport)
            .values(interview_id=uid, **report)
            .on_conflict_do_nothing(index_elements=["interview_id"])
        )


def build_graph(llm=None, checkpointer=None, persist=save_report, clock=time, turn=None):
    model = llm or LLMService()

    def plan_interview(s):
        resume = {k: v for k, v in (s["resume"] or {}).items() if k != "personal_info"}
        plan = model.ask(
            "interview_planning",
            InterviewPlan,
            dict(job=s["job"], resume=resume, duration_minutes=s["duration_minutes"]),
        )
        groups = plan.competencies
        names = {g.competency for g in groups}
        if (
            len(names) != len(groups)
            or not names.issubset(s["job"]["assessment_weights"])
            or sum(g.minutes for g in groups) > s["duration_minutes"]
        ):
            raise ValueError("Invalid competency allocation")
        slots = [
            (g.competency, t, 60 * g.minutes / len(g.topics)) for g in groups for t in g.topics
        ]
        return dict(
            plan=plan.model_dump(),
            slots=slots,
            history=[],
            deadline=min(s.get("deadline", float("inf")), clock() + 60 * s["duration_minutes"]),
        )

    def generate_next_question(s):
        history = s["history"]
        if len(history) >= len(s["slots"]) or s["deadline"] - clock() < 15:
            return {"current": None}
        levels = ["beginner", "intermediate", "advanced"]
        difficulty = s["plan"]["starting_difficulty"]
        if history:
            last = history[-1]
            score = last["evaluation"]["score"]
            delta = 0 if score is None else int(score >= 80) - int(score < 50)
            difficulty = levels[
                max(0, min(2, levels.index(last["question"]["difficulty"]) + delta))
            ]
        competency, topic, seconds = s["slots"][len(history)]
        previous = [row["question"]["question"] for row in history]
        question = model.ask(
            "question_generation",
            Question,
            dict(
                job=s["job"],
                topic=topic,
                competency=competency,
                difficulty=difficulty,
                previous_questions=previous,
                remaining_seconds=min(seconds, s["deadline"] - clock()),
            ),
        )
        if (
            question.competency != competency
            or question.difficulty != difficulty
            or question.question.casefold() in {q.casefold() for q in previous}
        ):
            raise ValueError("Off-plan or repeated question")
        if clock() >= s["deadline"]:
            return {"current": None}
        return {"current": question.model_dump()}

    def collect_answer(s):
        response = interrupt({"question": s["current"]["question"], "deadline": s["deadline"]})
        return {
            "answer": response if isinstance(response, str) and clock() <= s["deadline"] else ""
        }

    def evaluate_answer(s):
        answer = s["answer"].strip()
        result = (
            model.ask("evaluation", Evaluation, dict(question=s["current"], answer=answer))
            if answer
            else Evaluation(score=None, evidence=[], confidence=0.0, reasoning="No timely answer")
        )
        if not result.evidence or any(not q.strip() or q not in answer for q in result.evidence):
            result = Evaluation(
                score=None, evidence=[], confidence=0.0, reasoning="Insufficient verified evidence"
            )
        return {
            "history": [
                *s["history"],
                dict(question=s["current"], answer=answer, evaluation=result.model_dump()),
            ]
        }

    def generate_final_report(s):
        weights = s["job"]["assessment_weights"]
        scores = {}
        for name in weights:
            values = [
                r["evaluation"]["score"]
                for r in s["history"]
                if r["question"]["competency"] == name and r["evaluation"]["score"] is not None
            ]
            scores[name] = mean(values) if values else None
        denominator = sum(weights[k] for k, v in scores.items() if v is not None)
        overall = (
            round(sum(weights[k] * v for k, v in scores.items() if v is not None) / denominator, 2)
            if denominator
            else None
        )
        feedback = model.ask(
            "feedback",
            Feedback,
            dict(
                scores=scores,
                evaluations=[
                    dict(competency=r["question"]["competency"], **r["evaluation"])
                    for r in s["history"]
                ],
            ),
        )
        areas = list(
            dict.fromkeys(
                feedback.areas_for_further_assessment + [k for k, v in scores.items() if v is None]
            )
        )
        report = dict(
            overall_score=overall,
            skill_assessment=dict(
                scores=scores,
                coverage=denominator,
                competency_breakdown=feedback.model_dump()["competency_breakdown"],
                areas_for_further_assessment=areas,
            ),
            strengths=feedback.strengths,
            weaknesses=feedback.weaknesses,
            summary=feedback.summary,
            recommendation=feedback.recommendation,
            report_status="pending_review",
        )
        persist(s["interview_id"], s["plan"], report)
        return {"report": report}

    graph = StateGraph(State)
    for node in (
        plan_interview,
        generate_next_question,
        collect_answer,
        evaluate_answer,
        generate_final_report,
    ):
        graph.add_node(node)
    if turn:
        graph.add_edge(
            START,
            {
                "start": "plan_interview",
                "answer": "evaluate_answer",
                "finish": "generate_final_report",
            }[turn],
        )
        graph.add_edge("plan_interview", "generate_next_question")
        graph.add_edge("evaluate_answer", "generate_next_question")
        graph.add_conditional_edges(
            "generate_next_question", lambda s: END if s["current"] else "generate_final_report"
        )
        graph.add_edge("generate_final_report", END)
        return graph.compile()
    graph.add_edge(START, "plan_interview")
    graph.add_edge("plan_interview", "generate_next_question")
    graph.add_conditional_edges(
        "generate_next_question",
        lambda s: "collect_answer" if s["current"] else "generate_final_report",
    )
    graph.add_edge("collect_answer", "evaluate_answer")
    graph.add_edge("evaluate_answer", "generate_next_question")
    graph.add_edge("generate_final_report", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver()).with_config(
        recursion_limit=1500
    )
