"""Application event stream that adapts domain events to WebSocket events."""

from __future__ import annotations

from backend.domain.events import (
    AgentErrorReported,
    AgentStatusChanged,
    MessageCompleted,
    ModeChanged,
    SessionStateChanged,
    TaskUpdated,
    WorkCompleted,
)
from backend.models import WebSocketEvent


class ApplicationEventStream:
    def __init__(self):
        self._callback = None

    def set_callback(self, callback):
        self._callback = callback

    async def publish(self, event):
        websocket_event = self._to_websocket_event(event)
        if websocket_event and self._callback:
            await self._callback(websocket_event)

    async def publish_many(self, events: list):
        for event in events:
            await self.publish(event)

    def _to_websocket_event(self, event) -> WebSocketEvent | None:
        if isinstance(event, MessageCompleted):
            return WebSocketEvent(type="message_complete", payload=event.message.model_dump(mode="json"))
        if isinstance(event, AgentStatusChanged):
            return WebSocketEvent(type="agent_status", payload=event.agent.model_dump(mode="json"))
        if isinstance(event, TaskUpdated):
            return WebSocketEvent(type="task_update", payload=event.task.model_dump(mode="json"))
        if isinstance(event, WorkCompleted):
            return WebSocketEvent(
                type="work_complete",
                payload={"message": event.message, "turns": event.turns, "files_saved": event.files_saved},
            )
        if isinstance(event, SessionStateChanged):
            return WebSocketEvent(type="session_state", payload={"state": event.state})
        if isinstance(event, ModeChanged):
            return WebSocketEvent(type="mode_changed", payload={"mode": event.mode, "preset": event.preset})
        if isinstance(event, AgentErrorReported):
            return WebSocketEvent(
                type="agent_error",
                payload={"agent_id": event.agent_id, "error": event.error, "attempt": event.attempt},
            )
        return None

