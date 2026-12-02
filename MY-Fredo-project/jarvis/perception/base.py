from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid


class PerceptionSource(str, Enum):
    VOICE = "voice"
    FILE = "file"
    IMAGE = "image"
    SCREEN = "screen"
    CLIPBOARD = "clipboard"


class ContentType(str, Enum):
    TEXT = "text"
    AUDIO = "audio"
    IMAGE = "image"
    DOCUMENT = "document"
    SCREENSHOT = "screenshot"


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"
    REJECTED = "rejected"


@dataclass
class PerceptionInput:
    source: PerceptionSource
    content_type: ContentType
    content: bytes | str          # raw bytes for audio/image, str for text/document
    session_id: str
    turn_id: str
    user_authorized: bool = False
    sensitivity: str = "normal"   # normal | sensitive | critical
    metadata: dict[str, Any] = field(default_factory=dict)
    processing_status: ProcessingStatus = ProcessingStatus.PENDING
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_text(self) -> Optional[str]:
        """Return content as str if already text, else None."""
        return self.content if isinstance(self.content, str) else None
