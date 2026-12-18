import logging
import re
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
from app.core.config import settings
from app.models import FeedbackReport, Interview
from app.repositories.resumes import worker_engine

logger = logging.getLogger(__name__)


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


def _canonical_key(name: str, weights: dict) -> str | None:
    target = name.strip().casefold().replace(" ", "_").replace("-", "_")
    for key in weights:
        if key.strip().casefold().replace(" ", "_").replace("-", "_") == target:
            return key
    return None


def _fallback_score(answer: str) -> float:
    """Conservative, explicitly provisional score when grading is unavailable."""
    if not answer.strip():
        return 10.0
    if answer.strip().casefold() in {"i don't know", "not sure", "no idea", "skip"}:
        return 15.0
    return 25.0


def _clean_items(items: list[str], *, assessment: bool = False) -> list[str]:
    cleaned = []
    bare_keys = {"project", "practical", "technical", "communication", "problem_solving"}
    for item in items:
        for segment in re.split(r"\.\s*,\s*", str(item)):
            text = segment.strip(" \t\r\n,.;")
            if not text:
                continue
            parts = [part.strip().casefold().replace(" ", "_") for part in text.split(",")]
            if len(parts) > 1 and all(part in bare_keys for part in parts):
                if assessment:
                    for part in parts:
                        sentence = f"Further assessment of {part.replace('_', ' ').title()} is recommended"
                        if sentence not in cleaned:
                            cleaned.append(sentence)
                continue
            key = text.casefold().replace(" ", "_")
            if key in bare_keys and assessment:
                text = f"Further assessment of {text.replace('_', ' ').title()} is recommended"
            elif key in bare_keys:
                continue
            if text not in cleaned:
                cleaned.append(text)
    return cleaned


def calculate_scores(weights: dict, history: list[dict]) -> tuple[dict, float, float, dict]:
    """Score each role competency and retain evidence coverage separately."""
    normalized_weights = {key: max(0.0, float(weight)) for key, weight in weights.items()}
    if not normalized_weights:
        normalized_weights = {"technical": 1.0}
    scores, status = {}, {}
    for key in normalized_weights:
        entries = [row for row in history if _canonical_key(row["question"]["competency"], normalized_weights) == key]
        values = []
        verified = False
        for row in entries:
            evaluation = row.get("evaluation") or {}
            raw = evaluation.get("score")
            try:
                value = float(Evaluation.normalize_score(raw)) if raw is not None else _fallback_score(row.get("answer", ""))
            except (TypeError, ValueError):
                value = _fallback_score(row.get("answer", ""))
            values.append(max(0.0, min(100.0, value)))
            verified |= raw is not None and bool(evaluation.get("evidence")) and float(evaluation.get("confidence") or 0) >= 0.5
        scores[key] = round(mean(values), 2) if values else 10.0
        status[key] = "verified" if verified else "provisional" if entries else "not_assessed"
    total_weight = sum(normalized_weights.values())
    if total_weight:
        overall = round(sum(normalized_weights[key] * scores[key] for key in scores) / total_weight, 2)
        coverage = round(sum(normalized_weights[key] for key in scores if status[key] == "verified") / total_weight, 4)
    else:
        overall, coverage = round(mean(scores.values()), 2), 0.0
    return scores, overall, coverage, status


def _clamp_groups(groups: list[dict], duration: int) -> list[dict]:
    limit = max(1, int(duration))
    groups = groups[:limit]
    while sum(len(g["topics"]) for g in groups) > limit:
        most = max(groups, key=lambda g: len(g["topics"]))
        if len(most["topics"]) <= 1:
            break
        most["topics"].pop()
    for g in groups:
        g["minutes"] = max(int(g["minutes"]), len(g["topics"]))
    total = sum(g["minutes"] for g in groups)
    while total > limit:
        best = max(groups, key=lambda g: g["minutes"] - len(g["topics"]))
        if best["minutes"] <= len(best["topics"]):
            break
        best["minutes"] -= 1
        total -= 1
    return groups


def _normalize_plan(plan: InterviewPlan, weights: dict, duration: int) -> dict | None:
    merged: dict[str, dict] = {}
    seen_topics: set[str] = set()
    for item in plan.competencies:
        key = _canonical_key(item.competency, weights)
        if not key:
            continue
        unique_topics = []
        for topic in item.topics:
            cleaned = topic.strip()
            folded = cleaned.casefold()
            if cleaned and folded not in seen_topics:
                seen_topics.add(folded)
                unique_topics.append(cleaned)
        if not unique_topics:
            continue
        if key in merged:
            merged[key]["topics"].extend(unique_topics)
            merged[key]["minutes"] += item.minutes
        else:
            merged[key] = {"competency": key, "minutes": item.minutes, "topics": unique_topics}
    if not merged:
        return None
    groups = _clamp_groups(list(merged.values()), duration)
    return {"competencies": groups, "starting_difficulty": plan.starting_difficulty}


def _fallback_plan(job: dict, resume: dict, duration: int) -> dict:
    weights = job.get("assessment_weights") or {"technical": 1.0}
    ordered_keys = [
        k for k, v in sorted(weights.items(), key=lambda kv: kv[1], reverse=True) if v > 0
    ] or list(weights) or ["technical"]
    raw_skills = [
        *(job.get("required_skills") or []),
        *(job.get("preferred_skills") or []),
        *(resume.get("skills") or []),
    ]
    topics: list[str] = []
    seen: set[str] = set()
    for item in raw_skills:
        text = (item.get("name") if isinstance(item, dict) else str(item)).strip()
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            topics.append(text)
    role_title = (job.get("title") or "this role").strip()
    for default_topic in (
        f"{role_title} fundamentals",
        "Problem solving and debugging",
        "Architecture and implementation trade-offs",
        "Testing and reliability",
        "Team communication",
    ):
        if len(topics) >= 5:
            break
        if default_topic.casefold() not in seen:
            seen.add(default_topic.casefold())
            topics.append(default_topic)
    limit = max(1, int(duration))
    topic_count = min(len(topics), 5, limit)
    topics = topics[:topic_count]
    buckets: dict[str, list[str]] = {}
    for idx, topic in enumerate(topics):
        key = ordered_keys[idx % len(ordered_keys)]
        buckets.setdefault(key, []).append(topic)
    base_minutes = max(1, limit // max(1, len(buckets)))
    groups = [
        {"competency": key, "minutes": max(len(tlist), base_minutes), "topics": tlist}
        for key, tlist in buckets.items()
    ]
    return {"competencies": _clamp_groups(groups, limit), "starting_difficulty": "intermediate"}


def _fallback_question(
    job: dict, competency: str, topic: str, difficulty: str, previous: list[str]
) -> dict:
    role_title = (job.get("title") or "this role").strip()
    candidates = [
        f"In the context of {role_title}, walk me through your practical experience with {topic} and a key challenge you solved.",
        f"How do you approach designing, debugging, or improving solutions involving {topic} in {role_title} work?",
        f"Can you explain a real scenario where {topic} mattered most for a project and what trade-offs you made?",
    ]
    previous_folded = {q.casefold() for q in previous}
    chosen = next((q for q in candidates if q.casefold() not in previous_folded), None)
    if chosen is None:
        chosen = f"Question {len(previous) + 1} on {topic}: explain your approach, edge cases, and validation strategy."
    return {
        "question": chosen,
        "competency": competency,
        "difficulty": difficulty,
        "question_type": "open",
        "expected_evaluation_criteria": [
            f"Clear understanding of {topic}",
            "Relevant examples and practical trade-offs",
            "Structured and concise explanation",
        ],
        "follow_up_enabled": True,
    }


def build_graph(llm=None, checkpointer=None, persist=save_report, clock=time, turn=None):
    model = llm or LLMService()
    if llm is None and turn and hasattr(model, "with_interactive_limits"):
        model.with_interactive_limits(
            timeout=min(
                settings.ollama_timeout_seconds,
                settings.ollama_interactive_timeout_seconds,
            ),
            retries=0,
        )
    llm_unavailable = False

    def plan_interview(s):
        nonlocal llm_unavailable
        resume = {k: v for k, v in (s["resume"] or {}).items() if k != "personal_info"}
        weights = s["job"].get("assessment_weights") or {"technical": 1.0}
        plan_dict = None
        try:
            plan = model.ask(
                "interview_planning",
                InterviewPlan,
                dict(job=s["job"], resume=resume, duration_minutes=s["duration_minutes"]),
            )
            plan_dict = _normalize_plan(plan, weights, s["duration_minutes"])
            if plan_dict is None:
                logger.warning("Interview plan had no matching competencies; using fallback plan")
        except Exception as exc:
            llm_unavailable = True
            logger.warning(
                "Interview planning LLM failed (%s: %s); using fallback plan",
                type(exc).__name__,
                exc,
            )
        if plan_dict is None:
            plan_dict = _fallback_plan(s["job"], resume, s["duration_minutes"])
        slots = [
            (g["competency"], t, 60 * g["minutes"] / len(g["topics"]))
            for g in plan_dict["competencies"]
            for t in g["topics"]
        ]
        return dict(
            plan=plan_dict,
            slots=slots,
            history=[],
            deadline=min(s.get("deadline", float("inf")), clock() + 60 * s["duration_minutes"]),
        )

    def generate_next_question(s):
        nonlocal llm_unavailable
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
        question_dict = None
        if not llm_unavailable:
            try:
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
                    question.question.strip()
                    and question.question.casefold() not in {q.casefold() for q in previous}
                ):
                    question_dict = question.model_dump()
                    question_dict["competency"] = competency
                    question_dict["difficulty"] = difficulty
                else:
                    logger.warning("Generated question was empty or repeated; using fallback")
            except Exception as exc:
                llm_unavailable = True
                logger.warning(
                    "Question generation LLM failed (%s: %s); using fallback question",
                    type(exc).__name__,
                    exc,
                )
        if question_dict is None:
            question_dict = _fallback_question(s["job"], competency, topic, difficulty, previous)
        if clock() >= s["deadline"]:
            return {"current": None}
        return {"current": question_dict}

    def collect_answer(s):
        response = interrupt({"question": s["current"]["question"], "deadline": s["deadline"]})
        return {
            "answer": response if isinstance(response, str) and clock() <= s["deadline"] else ""
        }

    def evaluate_answer(s):
        nonlocal llm_unavailable
        answer = s["answer"].strip()
        if not answer:
            result = Evaluation(
                score=10, evidence=[], confidence=0.0, reasoning="No timely answer; provisional minimum score"
            )
        elif answer.casefold() in {"i don't know", "not sure", "no idea", "skip"}:
            result = Evaluation(
                score=15, evidence=[], confidence=0.1, reasoning="Answer did not address the question; provisional low score"
            )
        else:
            try:
                result = model.ask("evaluation", Evaluation, dict(question=s["current"], answer=answer))
            except Exception as exc:
                llm_unavailable = True
                logger.warning(
                    "Answer evaluation LLM failed (%s: %s); assigning provisional score for HR review",
                    type(exc).__name__,
                    exc,
                )
                result = Evaluation(
                    score=_fallback_score(answer),
                    evidence=[],
                    confidence=0.1,
                    reasoning="Automated evaluation unavailable; provisional score pending HR review",
                )
        if answer and (not result.evidence or any(not q.strip() or q not in answer for q in result.evidence)):
            result = Evaluation(
                score=min(result.score, 30), evidence=[], confidence=min(result.confidence, 0.25),
                reasoning="Insufficient verified evidence; provisional low score",
            )
        return {
            "history": [
                *s["history"],
                dict(question=s["current"], answer=answer, evaluation=result.model_dump()),
            ]
        }

    def generate_final_report(s):
        weights = s["job"]["assessment_weights"]
        scores, overall, coverage, score_status = calculate_scores(weights, s["history"])
        try:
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
        except Exception as exc:
            logger.warning(
                "Final feedback LLM failed (%s: %s); generating fallback report",
                type(exc).__name__,
                exc,
            )
            feedback = Feedback(
                competency_breakdown=[],
                strengths=[],
                weaknesses=[],
                areas_for_further_assessment=[],
                summary="Interview completed; automated summary unavailable and queued for HR review.",
                recommendation="human review",
            )
        areas = _clean_items(feedback.areas_for_further_assessment, assessment=True)
        for key, state in score_status.items():
            if state != "verified":
                reason = "no question evidence was collected" if state == "not_assessed" else "the score is provisional"
                areas.append(f"{key.replace('_', ' ').title()}: {reason}; HR should review this competency")
        report = dict(
            overall_score=overall,
            skill_assessment=dict(
                scores=scores,
                score_status=score_status,
                coverage=coverage,
                competency_breakdown=feedback.model_dump()["competency_breakdown"],
                areas_for_further_assessment=areas,
            ),
            strengths=_clean_items(feedback.strengths),
            weaknesses=_clean_items(feedback.weaknesses),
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
