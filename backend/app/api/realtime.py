import asyncio
import base64
import json
import logging
from uuid import uuid4
from fastapi import APIRouter,HTTPException,WebSocket,WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from app.api.v1 import public_interviews as portal
from app.core.config import settings
from app.integrations import voice_provider as voice
from app.integrations.storage import get_storage

realtime=APIRouter()
logger=logging.getLogger(__name__)

@realtime.websocket("/ws/interviews/{token}")
async def interview_socket(ws:WebSocket,token:str):
    origin=ws.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        await ws.close(1008)
        return

    async def state():
        return await run_in_threadpool(portal.details,token)

    async def emit(event,**payload):
        await ws.send_json(jsonable_encoder(dict(type=event,**payload)))

    async def publish(current,previous=None):
        if previous and current["answered"]>previous["answered"]:
            await emit("candidate.response.completed",question_id=previous["question_id"])
        await emit("interview.progress",state=current)
        if current["completed"]:
            await emit("interview.completed",state=current)
        elif current["question"]:
            await emit("interviewer.question",question_id=current["question_id"],question=current["question"])

    try:
        current=await state()
        await ws.accept()
        await emit("interview.connected",state=current,stt=(settings.stt_provider if settings.stt_provider == "local" or (settings.openai_api_key and settings.openai_api_key.get_secret_value()) else "browser"),tts=settings.tts_provider)
        if current["status"]!="scheduled":
            await emit("interview.resumed",state=current)
        await publish(current)
        while not current["completed"]:
            try:
                frame=await asyncio.wait_for(ws.receive(),timeout=2)
            except TimeoutError:
                frame=None
            if frame and frame["type"]=="websocket.disconnect":
                return
            latest=await state()
            if latest!=current:
                await publish(latest,current)
                current=latest
            if not frame or current["completed"]:
                continue
            try:
                raw=frame.get("text") or ""
                if len(raw)>3_000_000:
                    await ws.close(1009)
                    return
                msg=json.loads(raw)
                if not isinstance(msg,dict):
                    raise ValueError()
                kind=msg.get("type")
                if kind=="interview.disconnected":
                    break
                if kind=="interview.resumed":
                    await emit(kind,state=current)
                    await publish(current)
                    continue
                if current["status"]!="in_progress" or msg.get("question_id")!=current["question_id"]:
                    await emit("interview.resumed",state=current)
                    continue
                qid=current["question_id"]
                if kind=="candidate.response.completed":
                    answer=portal.Answer(question_id=qid,answer=msg["answer"])
                    updated=await run_in_threadpool(portal.respond,token,answer)
                    await publish(updated,current)
                    current=updated
                elif kind=="candidate.transcript.partial":
                    text=msg["text"]
                    if not isinstance(text,str) or len(text)>16000:
                        raise ValueError()
                    await emit(kind,text=text,question_id=qid)
                elif kind in ("candidate.audio","interviewer.speak"):
                    if kind=="candidate.audio":
                        clip=base64.b64decode(msg["audio"],validate=True)
                        if settings.store_interview_audio:
                            await run_in_threadpool(
                                portal.require_audio_storage_consent,token
                            )
                            extension,content_type=voice.audio_format(clip)
                            key=f"interview-audio/{uuid4()}.{extension}"
                            await run_in_threadpool(
                                get_storage().upload_file,key,clip,content_type
                            )
                            await run_in_threadpool(
                                portal.record_audio_storage,token,key
                            )
                        text=await run_in_threadpool(voice.transcribe,clip)
                        payload=dict(type="candidate.transcript.partial",text=text,question_id=qid)
                    elif settings.tts_provider=="browser":
                        payload=dict(type="interviewer.audio",text=current["question"],question_id=qid)
                    else:
                        try:
                            audio=await run_in_threadpool(voice.synthesize,current["question"])
                            payload=dict(type="interviewer.audio",audio=base64.b64encode(audio).decode(),question_id=qid)
                        except Exception:
                            payload=dict(type="interviewer.audio",text=current["question"],question_id=qid)
                    if (await state())["question_id"]==qid:
                        await ws.send_json(payload)
                else:
                    raise ValueError()
            except HTTPException as exc:
                if exc.status_code in (403,404,410):
                    raise
                await emit("interview.error",message=exc.detail)
            except WebSocketDisconnect:
                return
            except Exception:
                logger.exception("Failed to process real-time interview event")
                await emit("interview.error",message="Could not transcribe audio. Please click Re-record and speak clearly.", fallback="browser")
        await emit("interview.disconnected")
        await ws.close(1000)
    except HTTPException:
        await ws.close(1008)
    except WebSocketDisconnect:
        return
