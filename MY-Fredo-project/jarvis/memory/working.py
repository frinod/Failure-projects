from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConversationTurn:
    role: str   # user | assistant
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class WorkingMemory:
    def __init__(self, max_turns: int = 50) -> None:
        self._store: dict[str, Any] = {}
        self._turns: deque[ConversationTurn] = deque(maxlen=max_turns)

    def set(self, key: str, value: Any) -> None:
        self._store[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()
        self._turns.clear()

    def push_turn(self, turn: ConversationTurn) -> None:
        self._turns.append(turn)

    def get_turns(self, limit: int = 20) -> list[ConversationTurn]:
        turns = list(self._turns)
        return turns[-limit:] if limit else turns
