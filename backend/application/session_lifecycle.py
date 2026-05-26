"""Application service for creating, restoring, and persisting sessions."""

from __future__ import annotations

import uuid

from backend.domain.session import SessionSnapshot, build_history_summary


class SessionLifecycleService:
    def __init__(self, repository, summarize_every: int):
        self._repository = repository
        self._summarize_every = summarize_every

    async def create(self, mode: str = "web", name: str = "") -> SessionSnapshot:
        session_id = str(uuid.uuid4())[:8]
        await self._repository.create_session(session_id, name=name, mode=mode)
        return SessionSnapshot(session_id=session_id, mode=mode)

    async def load(self, session_id: str) -> SessionSnapshot | None:
        session = await self._repository.get_session(session_id)
        if not session:
            return None

        messages = await self._repository.load_messages(session_id)
        tasks = await self._repository.load_tasks(session_id)
        pending_queue = await self._repository.load_pending_queue(session_id)
        summary, messages_since_summary = build_history_summary(messages, tasks, self._summarize_every)

        return SessionSnapshot(
            session_id=session_id,
            mode=session.get("mode", "web"),
            paused=session.get("state") == "paused",
            messages=messages,
            tasks=tasks,
            pending_queue=pending_queue,
            summary=summary,
            messages_since_summary=messages_since_summary,
        )

    async def save_runtime_state(self, session_id: str | None, paused: bool, pending_queue: list[dict]):
        if not session_id:
            return
        state = "paused" if paused else "running"
        await self._repository.update_session_state(session_id, state)
        await self._repository.save_pending_queue(session_id, pending_queue)

    async def mark_running_and_clear_queue(self, session_id: str | None):
        if not session_id:
            return
        await self._repository.update_session_state(session_id, "running")
        await self._repository.save_pending_queue(session_id, [])

