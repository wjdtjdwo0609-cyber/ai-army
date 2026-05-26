"""Persistence adapter for sessions, messages, tasks, and pending handoffs."""

from __future__ import annotations

from backend import storage
from backend.models import Message, Task


class SessionRepository:
    async def create_session(self, session_id: str, name: str = "", mode: str = "web") -> str:
        return await storage.create_session(session_id, name=name, mode=mode)

    async def get_session(self, session_id: str) -> dict | None:
        return await storage.get_session(session_id)

    async def update_session_state(self, session_id: str, state: str):
        await storage.update_session_state(session_id, state)

    async def update_session_mode(self, session_id: str, mode: str):
        await storage.update_session_mode(session_id, mode)

    async def save_message(self, session_id: str, message: Message):
        await storage.save_message(session_id, message)

    async def save_task(self, session_id: str, task: Task):
        await storage.save_task(session_id, task)

    async def load_messages(self, session_id: str) -> list[Message]:
        return await storage.load_messages(session_id)

    async def load_tasks(self, session_id: str) -> list[Task]:
        return await storage.load_tasks(session_id)

    async def save_pending_queue(self, session_id: str, queue: list[dict]):
        await storage.save_pending_queue(session_id, queue)

    async def load_pending_queue(self, session_id: str) -> list[dict]:
        return await storage.load_pending_queue(session_id)

