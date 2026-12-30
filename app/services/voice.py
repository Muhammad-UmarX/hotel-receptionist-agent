"""
app/services/voice.py
─────────────────────
Local Speech-to-Text (faster-whisper) and Text-to-Speech (Kokoro-82M ONNX)
service for the Hotel Receptionist AI Agent.
"""

from __future__ import annotations

import io
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("services.voice")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else PROJECT_ROOT / p


def clean_text_for_speech(text: str) -> str:
    """Strip markdown formatting and code fences so TTS sounds natural."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"^\s*#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class VoiceService:
    """Lazy-loading, thread-safe local Whisper STT + Kokoro-82M TTS service."""

    def __init__(self) -> None:
        self._stt_lock = threading.Lock()
        self._tts_lock = threading.Lock()
        self._whisper_model: Any = None
        self._kokoro_model: Any = None

    def _get_whisper(self) -> Any:
        if self._whisper_model is not None:
            return self._whisper_model
        with self._stt_lock:
            if self._whisper_model is not None:
                return self._whisper_model
            from faster_whisper import WhisperModel

            settings = get_settings()
            model_dir = _resolve_path(settings.whisper_model_dir)
            model_dir.mkdir(parents=True, exist_ok=True)
            logger.info(
                "Loading local Whisper STT model '%s' (device=%s, compute=%s)...",
                settings.whisper_model_size,
                settings.whisper_device,
                settings.whisper_compute_type,
            )
            self._whisper_model = WhisperModel(
                settings.whisper_model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
                download_root=str(model_dir),
            )
            logger.info("Local Whisper STT model loaded.")
            return self._whisper_model

    def _get_kokoro(self) -> Any:
        if self._kokoro_model is not None:
            return self._kokoro_model
        with self._tts_lock:
            if self._kokoro_model is not None:
                return self._kokoro_model
            from kokoro_onnx import Kokoro

            settings = get_settings()
            model_path = _resolve_path(settings.kokoro_model_path)
            voices_path = _resolve_path(settings.kokoro_voices_path)

            if not model_path.exists() or not voices_path.exists():
                raise FileNotFoundError(
                    "Kokoro-82M model files not found. Run: python scripts/download_voice_models.py"
                )

            logger.info("Loading local Kokoro-82M TTS model from %s...", model_path)
            self._kokoro_model = Kokoro(str(model_path), str(voices_path))
            logger.info("Local Kokoro-82M TTS model loaded.")
            return self._kokoro_model

    def get_status(self) -> dict[str, Any]:
        settings = get_settings()
        whisper_dir = _resolve_path(settings.whisper_model_dir)
        kokoro_model = _resolve_path(settings.kokoro_model_path)
        kokoro_voices = _resolve_path(settings.kokoro_voices_path)
        whisper_cached = whisper_dir.exists() and any(whisper_dir.iterdir())
        kokoro_ready = kokoro_model.exists() and kokoro_voices.exists()

        voices = [
            "af_heart",
            "af_bella",
            "af_sarah",
            "am_michael",
            "am_fenrir",
            "bf_emma",
            "bm_george",
        ]
        if self._kokoro_model is not None:
            try:
                voices = sorted(list(self._kokoro_model.get_voices()))
            except Exception:
                pass

        return {
            "enabled": settings.voice_enabled,
            "stt": {
                "engine": "faster-whisper",
                "model": settings.whisper_model_size,
                "ready": whisper_cached or self._whisper_model is not None,
            },
            "tts": {
                "engine": "kokoro-82m-onnx",
                "default_voice": settings.kokoro_default_voice,
                "ready": kokoro_ready,
                "voices": voices,
            },
        }

    def _decode_to_16k_mono(self, audio_bytes: bytes) -> Any:
        """Decode webm/wav/ogg/mp3 bytes to a 16kHz mono float32 numpy array using PyAV."""
        import av
        import numpy as np

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        chunks: list[Any] = []
        with av.open(io.BytesIO(audio_bytes), mode="r") as container:
            audio_streams = container.streams.audio
            if not audio_streams:
                raise ValueError("No audio stream found in uploaded file.")
            stream = audio_streams[0]
            for frame in container.decode(stream):
                for resampled in resampler.resample(frame):
                    arr = resampled.to_ndarray()
                    chunks.append(arr.reshape(-1))
            for resampled in resampler.resample(None):
                arr = resampled.to_ndarray()
                chunks.append(arr.reshape(-1))

        if not chunks:
            raise ValueError("Uploaded audio contained no decodable samples.")
        return np.concatenate(chunks).astype(np.float32, copy=False)

    def transcribe_audio(self, audio_bytes: bytes, filename: str = "recording.webm") -> dict[str, Any]:
        if not audio_bytes:
            raise ValueError("Empty audio payload.")

        audio_array = self._decode_to_16k_mono(audio_bytes)
        model = self._get_whisper()
        segments, info = model.transcribe(
            audio_array,
            beam_size=5,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350},
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        return {
            "text": text,
            "language": getattr(info, "language", "en"),
            "duration_seconds": round(float(getattr(info, "duration", len(audio_array) / 16000.0)), 2),
        }

    def synthesize_speech(
        self,
        text: str,
        voice: str | None = None,
        speed: float | None = None,
    ) -> bytes:
        clean = clean_text_for_speech(text)
        if not clean:
            raise ValueError("No speakable text provided.")

        import soundfile as sf

        settings = get_settings()
        chosen_voice = voice or settings.kokoro_default_voice
        chosen_speed = speed if speed is not None else settings.kokoro_speed
        lang = "en-gb" if chosen_voice.startswith(("bf_", "bm_")) else "en-us"

        kokoro = self._get_kokoro()
        samples, sample_rate = kokoro.create(
            clean,
            voice=chosen_voice,
            speed=chosen_speed,
            lang=lang,
        )

        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()


_voice_service_instance: VoiceService | None = None


def get_voice_service() -> VoiceService:
    global _voice_service_instance
    if _voice_service_instance is None:
        _voice_service_instance = VoiceService()
    return _voice_service_instance
