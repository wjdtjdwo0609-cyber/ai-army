"""Domain events shared by application services and presentation adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
import uuid

from backend.models import AgentInfo, Message, Task


@dataclass(frozen=True)
class DomainEvent:
    aggregate_id: str = ""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    occurred_on: datetime = field(default_factory=datetime.now)


@dataclass(frozen=True)
class MessageCompleted(DomainEvent):
    message: Message = field(default_factory=lambda: Message(from_agent="system", content=""))


@dataclass(frozen=True)
class AgentStatusChanged(DomainEvent):
    agent: AgentInfo | None = None


@dataclass(frozen=True)
class TaskUpdated(DomainEvent):
    task: Task | None = None


@dataclass(frozen=True)
class WorkCompleted(DomainEvent):
    message: str = "작업 완료!"
    turns: int = 0
    files_saved: int = 0


@dataclass(frozen=True)
class SessionStateChanged(DomainEvent):
    state: str = "running"


@dataclass(frozen=True)
class ModeChanged(DomainEvent):
    mode: str = "web"
    preset: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentErrorReported(DomainEvent):
    agent_id: str = ""
    error: str = ""
    attempt: int = 0

