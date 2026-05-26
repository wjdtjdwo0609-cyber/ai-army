"""Application service for executing agent conversation workflows."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Awaitable

from backend.domain.conversation import (
    auto_fix_message,
    completion_wait_message,
    format_user_content,
    has_api_error,
    saved_files_message,
    turn_limit_message,
)
from backend.domain.events import AgentStatusChanged, MessageCompleted, WorkCompleted
from backend.models import AgentStatus, Message, Task


@dataclass
class AgentWorkflowState:
    session_id: str | None = None
    mode: str = "web"
    paused: bool = False
    messages: list[Message] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    pending_queue: list[dict] = field(default_factory=list)
    summary: str = ""
    messages_since_summary: int = 0
    turn_count: int = 0
    auto_fix_attempts: int = 0


class AgentWorkflowService:
    def __init__(
        self,
        *,
        agents: dict,
        routing,
        repository,
        workspace_repository,
        summary_service,
        task_board,
        events,
        semaphore: asyncio.Semaphore,
        max_turns_per_request: int,
        max_auto_fix: int,
    ):
        self._agents = agents
        self._routing = routing
        self._repository = repository
        self._workspace_repository = workspace_repository
        self._summary_service = summary_service
        self._task_board = task_board
        self._events = events
        self._semaphore = semaphore
        self._max_turns = max_turns_per_request
        self._max_auto_fix = max_auto_fix

    async def handle_user_input(
        self,
        state: AgentWorkflowState,
        text: str,
        files: list[dict] | None,
        ensure_session: Callable[[], Awaitable[AgentWorkflowState | None]],
        save_state: Callable[[], Awaitable[None]],
    ):
        if state.paused:
            return
        if not state.session_id:
            next_state = await ensure_session()
            if next_state is not None:
                state = next_state

        content = format_user_content(text, files)
        user_msg = Message(from_agent="user", to_agent="pm", content=content, files=files or [])
        state.messages.append(user_msg)
        await self._repository.save_message(state.session_id, user_msg)
        await self._events.publish(MessageCompleted(message=user_msg))

        state.turn_count = 0
        await self.process_agent_response(state, "pm", user_msg, save_state)

    async def process_agent_response(
        self,
        state: AgentWorkflowState,
        agent_id: str,
        trigger_msg: Message,
        save_state: Callable[[], Awaitable[None]],
    ):
        agent = self._agents.get(agent_id)
        if not agent:
            return

        state.turn_count += 1
        if state.turn_count > self._max_turns:
            await self._record_system_message(state, turn_limit_message(self._max_turns))
            await self._set_all_idle()
            return

        if state.paused:
            state.pending_queue.append({"agent_id": agent_id, "trigger_msg_id": trigger_msg.id})
            await save_state()
            return

        agent.status = AgentStatus.THINKING
        await self._events.publish(AgentStatusChanged(agent=agent.info))

        async with self._semaphore:
            context = self._build_context(state)
            response_text = await agent.think(trigger_msg, context)

        response_msg = Message(from_agent=agent_id, content=response_text)
        state.messages.append(response_msg)
        agent.status = AgentStatus.ACTIVE
        await self._repository.save_message(state.session_id, response_msg)

        if has_api_error(response_text):
            await self._events.publish(MessageCompleted(message=response_msg))
            await self._set_all_idle()
            await self._events.publish(WorkCompleted(message="API 오류로 중단됨. 다시 시도해주세요.", turns=state.turn_count))
            return

        if self._routing.is_waiting_response(response_text):
            await self._events.publish(MessageCompleted(message=response_msg))
            await self._events.publish(AgentStatusChanged(agent=agent.info))
            return

        saved_files = self._workspace_repository.save_code_blocks(state.session_id, response_text)
        if saved_files:
            await self._record_system_message(state, saved_files_message(saved_files))

        state.summary, state.messages_since_summary = await self._summary_service.maybe_summarize(
            state.messages,
            state.summary,
            state.messages_since_summary,
        )
        await self._events.publish(MessageCompleted(message=response_msg))
        await self._events.publish(AgentStatusChanged(agent=agent.info))

        mentions = self._routing.parse_mentions(response_text)
        tasks_created = self._routing.extract_tasks(response_text, agent_id, mentions)
        await self._task_board.record_tasks(state.session_id, tasks_created, state.tasks)

        if self._routing.should_stop_after_qa(agent_id, response_text):
            await self._record_system_message(state, completion_wait_message())
            state.auto_fix_attempts = 0
            await self._set_all_idle()
            await self._events.publish(WorkCompleted(message="작업 완료!", turns=state.turn_count))
            return

        if self._routing.should_route_developer_to_qa(agent_id, response_text, mentions):
            mentions.append("qa")

        if agent_id == "qa" and state.auto_fix_attempts < self._max_auto_fix:
            if self._routing.should_auto_fix(agent_id, response_text):
                state.auto_fix_attempts += 1
                await self._record_system_message(
                    state,
                    auto_fix_message(state.auto_fix_attempts, self._max_auto_fix),
                )
                await asyncio.sleep(0.5)
                await self.process_agent_response(state, "developer", response_msg, save_state)
                return

        filtered_mentions = [mention for mention in mentions if mention != agent_id and mention in self._agents]
        for mentioned_agent_id in filtered_mentions:
            await asyncio.sleep(0.5)
            await self.process_agent_response(state, mentioned_agent_id, response_msg, save_state)

        all_idle = all(agent.status != AgentStatus.THINKING for agent in self._agents.values())
        no_pending_mentions = not mentions or all(mention == agent_id for mention in mentions)
        if all_idle and no_pending_mentions and state.turn_count > 1:
            state.auto_fix_attempts = 0
            await self._events.publish(WorkCompleted(message="작업 완료!", turns=state.turn_count))

    def workspace_for(self, session_id: str | None) -> Path:
        return self._workspace_repository.workspace_for(session_id)

    def read_project_file(self, session_id: str | None, filename: str) -> str:
        return self._workspace_repository.read_file(session_id, filename)

    def build_context(self, state: AgentWorkflowState) -> list[Message]:
        return self._build_context(state)

    async def _record_system_message(self, state: AgentWorkflowState, message: Message):
        state.messages.append(message)
        await self._repository.save_message(state.session_id, message)
        await self._events.publish(MessageCompleted(message=message))

    async def _set_all_idle(self):
        for agent in self._agents.values():
            agent.status = AgentStatus.IDLE
            await self._events.publish(AgentStatusChanged(agent=agent.info))

    def _build_context(self, state: AgentWorkflowState) -> list[Message]:
        files_summary = self._workspace_repository.build_files_summary(state.session_id)
        return self._summary_service.build_context(state.messages, files_summary, state.summary)
