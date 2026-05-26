"""Application service for creating and publishing task updates."""

from __future__ import annotations

from backend.domain.events import TaskUpdated


class TaskBoardService:
    def __init__(self, repository, events):
        self._repository = repository
        self._events = events

    async def record_tasks(self, session_id: str | None, tasks: list, board: list):
        if not session_id:
            return
        for task in tasks:
            board.append(task)
            await self._repository.save_task(session_id, task)
            await self._events.publish(TaskUpdated(task=task))

