from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Optional


@dataclass
class ProviderMessage:
    role: str  # system | user | assistant
    content: str


@dataclass
class ProviderRequest:
    messages: list[ProviderMessage]
    temperature: float = 0.7
    max_tokens: int = 1024
    stream: bool = False
    required_capabilities: list[str] = field(default_factory=list)
    preferred_provider: Optional[str] = None
    timeout_s: float = 60.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ProviderResponse:
    content: str
    provider_name: str
    model: str
    usage: TokenUsage
    latency_ms: float
    finish_reason: str = "stop"
    retry_count: int = 0


class ProviderError(Exception):
    pass


class AuthenticationError(ProviderError):
    pass


class RateLimitError(ProviderError):
    pass


class ProviderTimeoutError(ProviderError):
    pass


class InvalidRequestError(ProviderError):
    pass


class IProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def capabilities(self) -> list[str]: ...

    @abstractmethod
    async def complete(self, request: ProviderRequest) -> ProviderResponse: ...

    @abstractmethod
    async def stream(self, request: ProviderRequest) -> AsyncGenerator[str, None]: ...

    @abstractmethod
    async def health(self) -> bool: ...
