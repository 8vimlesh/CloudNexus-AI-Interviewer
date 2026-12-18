from datetime import UTC, datetime, timedelta
from uuid import uuid4
from unittest.mock import Mock
from sqlalchemy.orm import Session
from sqlalchemy import select
from langgraph.types import Command
from app.models import Interview, EmailLog, FeedbackReport
from app.workers.email import send_interview_email_task as task
from app.integrations import email_provider
from app.core.security import verify_interview_token
from ai_engine.graphs.interview_graph import build_graph, load_interview


class Fake:
    def ask(self, name, schema, data):
        if name == "interview_planning":
            return schema(
                starting_difficulty="intermediate",
                competencies=[
                    {"competency": "technical", "minutes": 5, "topics": ["python", "sql"]},
                    {"competency": "communication", "minutes": 3, "topics": ["presentation"]},
                ],
            )
        if name == "question_generation":
            return schema(
                competency=data["competency"],
                difficulty=data["difficulty"],
                question=data["topic"] + "?",
                question_type="open",
                expected_evaluation_criteria=["accuracy"],
                follow_up_enabled=False,
            )
        if name == "evaluation":
            return schema(
                score=90 if data["answer"] == "good" else 30,
                confidence=0.9,
                reasoning="example",
                evidence=[data["answer"] if data["answer"] != "bad" else "made up"],
            )
        return schema(
            competency_breakdown=[],
            strengths=[],
            weaknesses=[],
            areas_for_further_assessment=[],
            summary="review",
            recommendation="human review",
        )


def test_interviews(staff, monkeypatch):
    c, db, _, _ = staff
    monkeypatch.setattr(email_provider.cfg, "email_provider", "console")
    messages = []
    monkeypatch.setattr(task, "apply_async", lambda **kw: messages.append(kw))
    send = Mock(return_value="provider-id")
    monkeypatch.setattr(email_provider, "send", send)
    cid = c.post("candidates", json=dict(full_name="Test", email=f"{uuid4()}@example.org")).json()[
        "id"
    ]
    jid = c.post("jobs", json=dict(title="Developer", description="test")).json()["id"]
    aid = c.post("applications", json=dict(candidate_id=cid, job_role_id=jid)).json()["id"]
    start = datetime.now(UTC) + timedelta(days=1)
    payload = dict(application_id=aid, scheduled_at=start.isoformat())
    item = c.post("interviews/schedule", json=payload).raise_for_status().json()
    assert "token_hash" not in item
    path = "interviews/" + item["id"]
    invitation = c.get(path + "/invitation").raise_for_status().json()
    linked_token = invitation["candidate_url"].rsplit("/", 1)[-1]
    with Session(db) as session:
        assert verify_interview_token(linked_token, session.get(Interview, item["id"]).token_hash)
    assert c.post(
        "interviews/schedule",
        json=dict(payload, scheduled_at=(start + timedelta(days=2)).isoformat()),
    ).status_code == 409
    assert c.get("interviews", params={"application_id": aid}).json() == [item]
    assert c.get(path).json() == item
    assert c.get("applications/" + aid).json()["status"] == "interview_scheduled"
    task.apply(**messages[0], throw=True)
    assert "Need to reschedule? Please reply to this email or contact HR." in send.call_args.args[2]
    assert "/reschedule" not in send.call_args.args[2]
    assert "can only be used once" in send.call_args.args[2]
    token = send.call_args.args[2].split("Start Interview: ")[1].splitlines()[0].rsplit("/", 1)[-1]
    with Session(db) as session:
        assert verify_interview_token(token, session.get(Interview, item["id"]).token_hash)
    assert c.patch(
        path + "/reschedule", json={"scheduled_at": (start + timedelta(days=1)).isoformat()}
    ).is_success
    assert c.put(path + "/reschedule", json={"scheduled_at": (start + timedelta(days=2)).isoformat()}).status_code == 405
    rescheduled_invitation = c.get(path + "/invitation").raise_for_status().json()
    assert rescheduled_invitation["candidate_url"] != invitation["candidate_url"]
    assert rescheduled_invitation["candidate_url"].rsplit("/", 1)[-1] != linked_token
    task.apply(**messages[0], throw=True)
    assert send.call_count == 1
    send.side_effect = [OSError(), "new-id"]
    task.apply(**messages[1], throw=False).get()
    assert send.call_count == 3
    with Session(db) as session:
        assert not verify_interview_token(token, session.get(Interview, item["id"]).token_hash)
    graph = build_graph(Fake())
    config = {"configurable": {"thread_id": item["id"]}}
    result = graph.invoke(load_interview(item["id"]), config)
    for answer in ["good", "bad", "poor"]:
        assert set(result["__interrupt__"][0].value) == {"question", "deadline"}
        result = graph.invoke(Command(resume=answer), config)
    assert result["history"][1]["question"]["difficulty"] == "advanced"
    assert result["history"][1]["evaluation"]["score"] is None
    assert result["report"]["overall_score"] == 75
    assert c.post(path + "/cancel").json()["interview_status"] == "cancelled"
    assert c.get(path + "/invitation").json()["candidate_url"] is None
    send.side_effect = None
    task.apply(**messages[2], throw=True)
    assert "Start Interview:" not in send.call_args.args[2]
    with Session(db) as session:
        assert (
            session.scalar(
                select(FeedbackReport).where(FeedbackReport.interview_id == item["id"])
            ).overall_score
            == 75
        )
        logs = session.scalars(
            select(EmailLog)
            .where(EmailLog.interview_id == item["id"])
            .order_by(EmailLog.created_at)
        ).all()
        assert [l.status for l in logs] == ["sent", "failed", "sent", "sent"]
        assert logs[2].provider_message_id == "new-id" and logs[2].attempt == 2
        assert token in logs[0].body_text
        assert token in logs[0].body_html and '<a href="' in logs[0].body_html


def test_email_adapters(monkeypatch):
    cfg = email_provider.cfg
    monkeypatch.setattr(cfg, "email_provider", "smtp")
    smtp = Mock()
    from unittest.mock import MagicMock

    connection = MagicMock()
    connection.__enter__.return_value = smtp
    monkeypatch.setattr(email_provider.smtplib, "SMTP", lambda *args, **kwargs: connection)
    message_id = email_provider.send("example@example.org", "Invitation", "Test")
    assert smtp.send_message.call_args.args[0]["Message-ID"] == message_id
    monkeypatch.setattr(cfg, "email_provider", "ses")
    ses = Mock()
    ses.send_email.return_value = {"MessageId": "ses-123"}
    monkeypatch.setattr(email_provider.boto3, "client", lambda *args, **kwargs: ses)
    assert email_provider.send("example@example.org", "Invitation", "Test") == "ses-123"


def test_expired_and_unanswered():
    now = [100.0]
    graph = build_graph(Fake(), persist=Mock(), clock=lambda: now[0])
    config = {"configurable": {"thread_id": "timeout"}}
    data = dict(
        interview_id="test",
        duration_minutes=10,
        job={"assessment_weights": {"technical": 0.8, "communication": 0.2}},
        resume={},
    )
    graph.invoke(data, config)
    now[0] += 700
    result = graph.invoke(Command(resume="good"), config)
    assert result["report"]["overall_score"] == 82
    assert result["report"]["skill_assessment"]["score_status"]["communication"] == "not_assessed"
    assert len(result["history"]) == 1


def test_score_normalization_and_report_fallbacks():
    from ai_engine.schemas.evaluation import Evaluation
    from ai_engine.graphs.interview_graph import calculate_scores, _clean_items

    assert Evaluation(score="7/10", confidence=0.2, evidence=[], reasoning="Limited answer").score == 70
    assert Evaluation(score="7", confidence=0.2, evidence=[], reasoning="Limited answer").score == 70
    history = [
        {"question": {"competency": "problem solving"}, "answer": "", "evaluation": {"score": None, "confidence": 0, "evidence": []}},
        {"question": {"competency": "technical"}, "answer": "I used Python", "evaluation": {"score": "7/10", "confidence": 0.9, "evidence": ["Python"]}},
    ]
    scores, overall, coverage, status = calculate_scores(
        {"problem_solving": 0.4, "technical": 0.6}, history
    )
    assert scores == {"problem_solving": 10, "technical": 70}
    assert overall == 46
    assert coverage == 0.6
    assert status == {"problem_solving": "provisional", "technical": "verified"}
    assert _clean_items([".,", "project, practical, technical"], assessment=True) == [
        "Further assessment of Project is recommended",
        "Further assessment of Practical is recommended",
        "Further assessment of Technical is recommended",
    ]


def test_old_feedback_report_is_repaired_from_stored_history():
    from types import SimpleNamespace
    from app.api.v1.feedback import repair_legacy_report

    report = SimpleNamespace(
        overall_score=None,
        skill_assessment={"scores": {"technical": None}, "areas_for_further_assessment": [".,", "technical, project"]},
        strengths=[], weaknesses=[".,", "Needs stronger examples., Explain trade-offs"],
    )
    item = SimpleNamespace(
        feedback_report=report,
        application=SimpleNamespace(job_role=SimpleNamespace(assessment_weights={"technical": 0.6, "project": 0.4})),
        interview_plan={"history": [{"question": {"competency": "technical"}, "answer": "", "evaluation": {"score": None, "confidence": 0, "evidence": []}}]},
        questions=[],
    )
    assert repair_legacy_report(item)
    assert report.overall_score == 10
    assert report.skill_assessment["scores"] == {"technical": 10, "project": 10}
    assert report.weaknesses == ["Needs stronger examples", "Explain trade-offs"]
    assert all("_" not in note for note in report.skill_assessment["areas_for_further_assessment"])


def test_graph_normalizes_and_falls_back_on_llm_errors():
    class DriftingLLM:
        def ask(self, name, schema, data):
            if name == "interview_planning":
                return schema(
                    starting_difficulty="intermediate",
                    competencies=[
                        {"competency": "Technical", "minutes": 25, "topics": ["APIs"]},
                        {"competency": "Problem Solving", "minutes": 20, "topics": ["Graphs"]},
                    ],
                )
            return schema(
                competency="Wrong Competency",
                difficulty="advanced",
                question="Design an API rate limiter.",
                question_type="open",
                expected_evaluation_criteria=["clarity"],
                follow_up_enabled=True,
            )

    base = dict(
        interview_id="norm",
        duration_minutes=30,
        deadline=10_000_000_000.0,
        job={
            "title": "Software Developer",
            "required_skills": ["Python", "SQL"],
            "assessment_weights": {"technical": 0.6, "problem_solving": 0.4},
        },
        resume={},
    )
    normalized = build_graph(DriftingLLM(), persist=Mock(), turn="start").invoke(base)
    assert sum(g["minutes"] for g in normalized["plan"]["competencies"]) <= 30
    assert [g["competency"] for g in normalized["plan"]["competencies"]] == [
        "technical",
        "problem_solving",
    ]
    assert normalized["current"]["competency"] == "technical"
    assert normalized["current"]["difficulty"] == "intermediate"

    class FailingLLM:
        def __init__(self):
            self.calls = 0

        def ask(self, name, schema, data):
            self.calls += 1
            raise TimeoutError("Ollama timed out")

    failing = FailingLLM()
    started = build_graph(failing, persist=Mock(), turn="start").invoke(base)
    assert failing.calls == 1
    assert started["plan"]["competencies"]
    assert started["current"]["question"]
    started["answer"] = "I built FastAPI services with PostgreSQL."
    answered = build_graph(failing, persist=Mock(), turn="answer").invoke(started)
    assert len(answered["history"]) == 1
    finished = build_graph(failing, persist=Mock(), turn="finish").invoke(answered)
    assert finished["report"]["recommendation"] == "human review"
