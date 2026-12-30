"""
app/api/v1/endpoints/voice.py
─────────────────────────────
Voice API endpoints for local Whisper STT and Kokoro-82M TTS.
"""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.schemas.api import APIResponse
from app.services.voice import get_voice_service

router = APIRouter(prefix="/voice", tags=["Voice (STT / TTS)"])


class SynthesizeRequestDTO(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice: str | None = Field(default=None, description="Kokoro voice ID (e.g. af_heart, af_bella, am_michael)")
    speed: float | None = Field(default=1.0, ge=0.5, le=2.0)


@router.get(
    "/status",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Check local STT/TTS voice engine status",
)
async def voice_status() -> APIResponse[dict]:
    svc = get_voice_service()
    return APIResponse(success=True, data=svc.get_status())


@router.post(
    "/transcribe",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Transcribe speech audio to text using local Whisper",
)
async def transcribe_audio(
    file: UploadFile = File(..., description="Audio recording (webm, wav, ogg, mp3)"),
) -> APIResponse[dict]:
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 25 MB limit.")

    svc = get_voice_service()
    try:
        result = await run_in_threadpool(
            svc.transcribe_audio, audio_bytes, file.filename or "recording.webm"
        )
        return APIResponse(success=True, data=result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}") from exc


@router.post(
    "/synthesize",
    status_code=status.HTTP_200_OK,
    summary="Synthesize natural speech WAV audio using local Kokoro-82M",
)
async def synthesize_speech(payload: SynthesizeRequestDTO) -> Response:
    svc = get_voice_service()
    try:
        wav_bytes = await run_in_threadpool(
            svc.synthesize_speech, payload.text, payload.voice, payload.speed
        )
        return Response(
            content=wav_bytes,
            media_type="audio/wav",
            headers={"Cache-Control": "no-store"},
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Speech synthesis failed: {exc}") from exc
