import base64
from datetime import UTC,datetime,timedelta
from unittest.mock import Mock
from uuid import uuid4
import pytest
from starlette.websockets import WebSocketDisconnect
from ai_engine.graphs import interview_graph
from app.integrations import email_provider,voice_provider
from app.api.v1 import resumes as resumes_api
from app.services import interview_service
from app.workers import celery_app
from app.workers.email import send_interview_email_task
from tests.test_interviews import Fake
from tests.test_resumes import pdf_bytes,profile,PDF

def test_hiring_to_decision(staff,storage,monkeypatch):
    # staff authenticates via POST /auth/login against real PostgreSQL.
    c,_,_,_=staff
    assert storage.bucket
    monkeypatch.setattr(interview_graph,"LLMService",Fake)
    monkeypatch.setattr(celery_app,"analyze_resume",lambda _:profile())
    monkeypatch.setattr(celery_app.parse_resume_task,"delay",celery_app.parse_resume_task.run)
    monkeypatch.setattr(resumes_api,"resume_worker_available",lambda:True)
    monkeypatch.setattr(voice_provider,"transcribe",lambda _:"good")
    monkeypatch.setattr(voice_provider,"synthesize",lambda _:b"mp3")
    monkeypatch.setattr(voice_provider.settings,"tts_provider","openai")
    monkeypatch.setattr(voice_provider.settings,"store_interview_audio",True)
    mail=Mock(return_value="local-test")
    monkeypatch.setattr(email_provider,"send",mail)
    monkeypatch.setattr(send_interview_email_task,"apply_async",lambda **kw:send_interview_email_task.apply(**kw,throw=True))

    def post(path,**fields):
        return c.post(path,json=fields).raise_for_status().json()

    job=post("jobs",title="Engineer",description="Develop software")
    person=post("candidates",full_name="Example Person",email=f"{uuid4()}@example.org")
    resume=c.post("resumes/upload",data={"candidate_id":person["id"]},
        files={"file":("sample.pdf",pdf_bytes(),PDF)}).raise_for_status().json()
    assert c.get("resumes/"+resume["id"]).json()["parsing_status"]=="completed"
    application=post("applications",candidate_id=person["id"],job_role_id=job["id"],resume_id=resume["id"])
    aid=application["id"]
    c.patch(f"applications/{aid}/status",json={"status":"shortlisted"}).raise_for_status()
    class Earlier(datetime):
        @classmethod
        def now(cls,tz=None):
            return datetime.now(tz)-timedelta(minutes=2)
    monkeypatch.setattr(interview_service,"datetime",Earlier)
    interview=post("interviews/schedule",application_id=aid,scheduled_at=(datetime.now(UTC)-timedelta(minutes=1)).isoformat())
    token=mail.call_args.args[2].split("/")[-1]
    auth=c.headers.pop("Authorization")
    url="ws://testserver/ws/interviews/"+token
    public="public/interviews/"+token+"/"
    with pytest.raises(WebSocketDisconnect),c.websocket_connect(url+"invalid"):
        pass
    with pytest.raises(WebSocketDisconnect),c.websocket_connect(url,headers={"origin":"https://invalid.example"}):
        pass
    assert c.post(public+"start").status_code==403
    post(public+"consent",ai_consent=True,recording_consent=True)
    opening=post(public+"start")
    def receive(ws,kind):
        event=ws.receive_json()
        assert event["type"]==kind,event
        assert "expected_evaluation_criteria" not in str(event)
        return event
    def connect(ws):
        receive(ws,"interview.connected")
        receive(ws,"interview.resumed")
        receive(ws,"interview.progress")
        return receive(ws,"interviewer.question")["question_id"]
    with c.websocket_connect(url) as ws:
        first=connect(ws)
        assert first==opening["question_id"]
        audio=b"\x1aE\xdf\xa3clip"
        ws.send_json(dict(type="candidate.audio",question_id=first,audio=base64.b64encode(audio).decode()))
        assert receive(ws,"candidate.transcript.partial")["text"]=="good"
        ws.send_json(dict(type="interviewer.speak",question_id=first))
        assert base64.b64decode(receive(ws,"interviewer.audio")["audio"])==b"mp3"
        ws.send_json(dict(type="candidate.response.completed",question_id=first,answer="good"))
        receive(ws,"candidate.response.completed")
        receive(ws,"interview.progress")
        second=receive(ws,"interviewer.question")["question_id"]
        ws.send_json(dict(type="interview.disconnected"))
        receive(ws,"interview.disconnected")
    with c.websocket_connect(url) as ws:
        qid=connect(ws)
        assert qid==second
        for n in (2,3):
            ws.send_json(dict(type="candidate.response.completed",question_id=qid,answer="good"))
            receive(ws,"candidate.response.completed")
            assert receive(ws,"interview.progress")["state"]["answered"]==n
            if n==2:
                qid=receive(ws,"interviewer.question")["question_id"]
        receive(ws,"interview.completed")
        receive(ws,"interview.disconnected")
    c.headers["Authorization"]=auth
    recordings=c.get("interviews/"+interview["id"]+"/recordings").raise_for_status().json()
    assert len(recordings)==1 and "X-Amz-Signature=" in recordings[0]["download_url"]
    import requests
    assert requests.get(recordings[0]["download_url"],timeout=3).content==audio
    path="interviews/"+interview["id"]+"/feedback"
    assert len(c.get(path).json()["transcript"])==3
    c.put(path+"/review",json=dict(hr_comments="Synthetic review",final_status="selected")).raise_for_status()
    assert c.get("applications/"+aid).json()["status"]=="selected"
    assert c.get(path+"/export").content.startswith(b"%PDF")

