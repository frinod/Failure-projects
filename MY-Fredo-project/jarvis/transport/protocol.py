from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel


class MessageType(str, Enum):
    # Client → Server (existing)
    CHAT = "chat"
    PING = "ping"
    CANCEL = "cancel"

    # Client → Server (Phase 4 — perception)
    AUDIO_CHUNK = "audio_chunk"           # streaming mic chunk (base64)
    AUDIO_END = "audio_end"               # mic stream complete
    VISION_QUERY = "vision_query"         # screenshot/image (base64)
    CLIPBOARD_SUBMIT = "clipboard_submit" # user approved clipboard content

    # Server → Client (existing)
    CHUNK = "chunk"
    RESPONSE = "response"
    PHASE = "phase"
    ERROR = "error"
    PONG = "pong"

    # Server → Client (Phase 4 — perception)
    TRANSCRIPTION_PARTIAL = "transcription_partial"  # UI display only — never triggers Brain
    TRANSCRIPTION_FINAL = "transcription_final"      # triggers Brain
    PERCEPTION_RESULT = "perception_result"          # perception processing status


class InboundMessage(BaseModel):
    type: MessageType
    text: Optional[str] = None
    turn_id: Optional[str] = None
    data: Optional[str] = None          # base64 payload for audio/image
    metadata: dict[str, Any] = {}


class OutboundMessage(BaseModel):
    type: MessageType
    text: Optional[str] = None
    turn_id: Optional[str] = None
    provider: Optional[str] = None
    phase: Optional[str] = None
    error: Optional[str] = None
    metadata: dict[str, Any] = {}
