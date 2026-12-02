from __future__ import annotations

import base64
from typing import TYPE_CHECKING

from jarvis.kernel.logging import get_logger
from jarvis.providers.base import ProviderMessage, ProviderRequest

if TYPE_CHECKING:
    from jarvis.providers.gateway import ProviderGateway

logger = get_logger("perception.vision")

_MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20MB


async def describe_image(
    image_bytes: bytes,
    prompt: str,
    gateway: "ProviderGateway",
    mime_type: str = "image/jpeg",
) -> str:
    """
    Send image bytes to a vision-capable provider and return the description.
    Uses capability routing — never hard-codes a specific provider.
    """
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise ValueError(f"Image too large: {len(image_bytes)} bytes (max {_MAX_IMAGE_BYTES})")
    if len(image_bytes) == 0:
        raise ValueError("Image is empty")

    b64 = base64.b64encode(image_bytes).decode()
    # OpenAI-compatible vision format (supported by Gemini via OpenRouter, OpenAI, Anthropic)
    content = [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
    ]

    # ProviderMessage content can be a list for vision (multimodal)
    messages = [
        ProviderMessage(role="user", content=str(content)),  # serialized for now
    ]

    request = ProviderRequest(
        messages=messages,
        required_capabilities=["vision"],
        stream=False,
    )

    response = await gateway.complete(request)
    logger.info("vision_complete", provider=response.provider_name, chars=len(response.content))
    return response.content
