from functools import lru_cache
from io import BytesIO
from threading import Lock
from app.core.config import settings

MAX_AUDIO=2*1024*1024
_local_lock=Lock()

def audio_format(data:bytes)->tuple[str,str]:
    if not 0<len(data)<=MAX_AUDIO:
        raise ValueError("Invalid clip size")
    if data.startswith(b"\x1aE\xdf\xa3"):
        return "webm","audio/webm"
    if data[4:8]==b"ftyp":
        return "mp4","audio/mp4"
    if data.startswith(b"RIFF") and data[8:12]==b"WAVE":
        return "wav","audio/wav"
    raise ValueError("Unsupported audio")

@lru_cache
def _local(model):
    from faster_whisper import WhisperModel
    return WhisperModel(model,device="cpu",compute_type="int8",cpu_threads=2)

def _client():
    from openai import OpenAI
    if not settings.openai_api_key or not settings.openai_api_key.get_secret_value():
        raise RuntimeError("Missing voice API key")
    return OpenAI(api_key=settings.openai_api_key.get_secret_value(),timeout=30,max_retries=1)

def transcribe(data:bytes)->str:
    ext,mime=audio_format(data)
    if settings.stt_provider=="local":
        with _local_lock:
            segments,_=_local(settings.local_whisper_model).transcribe(BytesIO(data),vad_filter=True)
            return " ".join(s.text.strip() for s in segments)
    if settings.stt_provider!="openai":
        raise ValueError("Unknown STT provider")
    with _client() as client:
        return client.audio.transcriptions.create(model=settings.whisper_model,file=("answer."+ext,data,mime)).text.strip()

def synthesize(question:str)->bytes:
    if settings.tts_provider!="openai":
        raise ValueError("Server speech disabled")
    with _client() as client:
        return client.audio.speech.create(model=settings.tts_model,voice=settings.tts_voice,
            input=question[:4096],response_format="mp3").content
