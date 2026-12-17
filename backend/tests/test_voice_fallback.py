from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api import realtime as module


def test_tts_failure_falls_back_to_browser(monkeypatch):
    state = dict(status="in_progress", answered=0, completed=False,
                 question_id="q1", question="Explain Python")
    monkeypatch.setattr(module.portal, "details", lambda token: state)
    monkeypatch.setattr(module.settings, "tts_provider", "openai")
    def unavailable(question):
        raise RuntimeError("Provider unavailable")
    monkeypatch.setattr(module.voice, "synthesize", unavailable)
    app = FastAPI()
    app.include_router(module.realtime)
    with TestClient(app).websocket_connect("/ws/interviews/test") as ws:
        assert ws.receive_json()["type"] == "interview.connected"
        ws.receive_json()
        ws.receive_json()
        ws.receive_json()
        ws.send_json(dict(type="interviewer.speak", question_id="q1"))
        reply = ws.receive_json()
        assert reply == dict(type="interviewer.audio", text="Explain Python", question_id="q1")
        ws.send_json(dict(type="interview.disconnected"))
