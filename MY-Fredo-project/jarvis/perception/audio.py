from __future__ import annotations

import httpx

from jarvis.kernel.logging import get_logger

logger = get_logger("perception.audio")

_GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
_WHISPER_MODEL = "whisper-large-v3-turbo"
_MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25MB — Whisper hard limit


async def transcribe(audio_bytes: bytes, api_key: str, language: str = "en") -> str:
    """
    Send audio bytes to Groq Whisper and return the transcribed text.
    Raises ValueError on oversized input, RuntimeError on API failure.
    """
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise ValueError(
            f"Audio too large: {len(audio_bytes)} bytes (max {_MAX_AUDIO_BYTES})"
        )
    if len(audio_bytes) == 0:
        raise ValueError("Audio is empty")

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                _GROQ_STT_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": ("audio.webm", audio_bytes, "audio/webm")},
                data={"model": _WHISPER_MODEL, "language": language, "response_format": "json"},
            )
            resp.raise_for_status()
            data = resp.json()
            text = data.get("text", "").strip()
            logger.info("stt_complete", chars=len(text), bytes=len(audio_bytes))
            return text
    except httpx.HTTPStatusError as e:
        logger.error("stt_http_error", status=e.response.status_code, body=e.response.text)
        raise RuntimeError(f"Whisper API error {e.response.status_code}: {e.response.text}") from e
    except Exception as e:
        logger.error("stt_error", error=str(e))
        raise RuntimeError(f"STT failed: {e}") from e
