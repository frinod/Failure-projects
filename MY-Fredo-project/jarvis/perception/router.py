from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from jarvis.kernel.logging import get_logger
from jarvis.perception.base import (
    ContentType,
    PerceptionInput,
    PerceptionSource,
    ProcessingStatus,
)

if TYPE_CHECKING:
    from jarvis.providers.gateway import ProviderGateway

logger = get_logger("perception.router")


class PerceptionRouter:
    """
    Routes any PerceptionInput → normalized text string for Brain.
    Brain never needs to know the original source.
    """

    def __init__(self, gateway: "ProviderGateway", groq_api_key: Optional[str] = None) -> None:
        self._gateway = gateway
        self._groq_api_key = groq_api_key

    async def route(self, inp: PerceptionInput) -> str:
        """
        Process a PerceptionInput and return normalized text.
        Raises RuntimeError if processing fails.
        Raises PermissionError if user_authorized is False.
        """
        if not inp.user_authorized:
            raise PermissionError(
                f"Perception input from {inp.source} is not user-authorized"
            )

        inp.processing_status = ProcessingStatus.PROCESSING

        try:
            result = await self._dispatch(inp)
            inp.processing_status = ProcessingStatus.COMPLETE
            logger.info(
                "perception_routed",
                source=inp.source,
                content_type=inp.content_type,
                chars=len(result),
            )
            return result
        except Exception as e:
            inp.processing_status = ProcessingStatus.FAILED
            logger.error("perception_failed", source=inp.source, error=str(e))
            raise RuntimeError(f"Perception failed [{inp.source}]: {e}") from e

    async def _dispatch(self, inp: PerceptionInput) -> str:
        if inp.source == PerceptionSource.VOICE:
            return await self._handle_voice(inp)
        if inp.source in (PerceptionSource.IMAGE, PerceptionSource.SCREEN):
            return await self._handle_image(inp)
        if inp.source == PerceptionSource.FILE:
            return await self._handle_file(inp)
        if inp.source == PerceptionSource.CLIPBOARD:
            return await self._handle_clipboard(inp)
        raise ValueError(f"Unknown perception source: {inp.source}")

    async def _handle_voice(self, inp: PerceptionInput) -> str:
        if not self._groq_api_key:
            raise RuntimeError("No STT provider configured (JARVIS_GROQ_API_KEY required)")
        from jarvis.perception.audio import transcribe
        audio = inp.content if isinstance(inp.content, bytes) else inp.content.encode()
        return await transcribe(audio, self._groq_api_key)

    async def _handle_image(self, inp: PerceptionInput) -> str:
        from jarvis.perception.vision import describe_image
        image = inp.content if isinstance(inp.content, bytes) else inp.content.encode()
        prompt = inp.metadata.get("prompt", "Describe what you see in this image in detail.")
        mime = inp.metadata.get("mime_type", "image/jpeg")
        if inp.source == PerceptionSource.SCREEN:
            prompt = inp.metadata.get("prompt", "Describe what is on the screen.")
        return await describe_image(image, prompt, self._gateway, mime_type=mime)

    async def _handle_file(self, inp: PerceptionInput) -> str:
        if inp.content_type == ContentType.IMAGE:
            return await self._handle_image(inp)
        from jarvis.perception.document import extract_text
        filename = inp.metadata.get("filename", "upload.bin")
        data = inp.content if isinstance(inp.content, bytes) else inp.content.encode()
        text = extract_text(filename, data)
        # If document extractor signals image routing needed
        if text == "[IMAGE — route to vision pipeline]":
            return await self._handle_image(inp)
        return text

    async def _handle_clipboard(self, inp: PerceptionInput) -> str:
        from jarvis.perception.clipboard import normalize
        text = inp.content if isinstance(inp.content, str) else inp.content.decode()
        normalized, sensitivity = normalize(text)
        inp.sensitivity = sensitivity
        if sensitivity == "sensitive":
            logger.warning("clipboard_sensitive_content", turn_id=inp.turn_id)
        return normalized
