import asyncio
from pathlib import Path

from backend.agents.architect import ArchitectAgent
from backend.agents.developer import DeveloperAgent
from backend.agents.pm import PMAgent
from backend.agents.qa import QAAgent
from backend.application.agent_workflow import AgentWorkflowService, AgentWorkflowState
from backend.application.conversation_summary import ConversationSummaryService
from backend.application.event_stream import ApplicationEventStream
from backend.application.session_lifecycle import SessionLifecycleService
from backend.application.state_read_model import build_orchestrator_state
from backend.application.task_board import TaskBoardService
from backend.application.team_modes import TeamModeService
from backend.domain.events import AgentErrorReported, AgentStatusChanged, ModeChanged, SessionStateChanged
from backend.domain.routing import RoutingPolicy
from backend.domain.session import SessionSnapshot
from backend.infrastructure.session_repository import SessionRepository
from backend.infrastructure.workspace_repository import WorkspaceRepository
from backend.models import AgentStatus, Message

PROJECT_DIR = Path(__file__).parent.parent


class Orchestrator:
    """Thin application facade that wires AI Army domains together."""

    MAX_TURNS_PER_REQUEST = 8
    MAX_CONCURRENT_API_CALLS = 2
    MAX_AUTO_FIX = 3
    SUMMARIZE_EVERY = 8

    def __init__(self):
        self.agents = {
            "pm": PMAgent(),
            "architect": ArchitectAgent(),
            "developer": DeveloperAgent(),
            "qa": QAAgent(),
        }
        self._state = AgentWorkflowState()
        self._events = ApplicationEventStream()
        self._routing = RoutingPolicy(set(self.agents))
        self._session_repository = SessionRepository()
        self._session_lifecycle = SessionLifecycleService(self._session_repository, self.SUMMARIZE_EVERY)
        self._team_modes = TeamModeService()
        self._summary_service = ConversationSummaryService(self.SUMMARIZE_EVERY)
        self._workspace_repository = WorkspaceRepository(PROJECT_DIR)
        self._task_board = TaskBoardService(self._session_repository, self._events)
        self._semaphore = asyncio.Semaphore(self.MAX_CONCURRENT_API_CALLS)
        self._workflow = AgentWorkflowService(
            agents=self.agents,
            routing=self._routing,
            repository=self._session_repository,
            workspace_repository=self._workspace_repository,
            summary_service=self._summary_service,
            task_board=self._task_board,
            events=self._events,
            semaphore=self._semaphore,
            max_turns_per_request=self.MAX_TURNS_PER_REQUEST,
            max_auto_fix=self.MAX_AUTO_FIX,
        )

        for agent in self.agents.values():
            agent._error_callback = self._on_agent_error

    @property
    def session_id(self) -> str | None:
        return self._state.session_id

    @property
    def mode(self) -> str:
        return self._state.mode

    @property
    def paused(self) -> bool:
        return self._state.paused

    @property
    def messages(self) -> list[Message]:
        return self._state.messages

    @property
    def tasks(self):
        return self._state.tasks

    async def _on_agent_error(self, agent_id: str, error_msg: str, attempt: int):
        await self._events.publish(AgentErrorReported(agent_id=agent_id, error=error_msg, attempt=attempt))

    def set_event_callback(self, callback):
        self._events.set_callback(callback)

    def _apply_session_snapshot(self, snapshot: SessionSnapshot):
        self._state = AgentWorkflowState(
            session_id=snapshot.session_id,
            mode=snapshot.mode,
            paused=snapshot.paused,
            messages=list(snapshot.messages),
            tasks=list(snapshot.tasks),
            pending_queue=list(snapshot.pending_queue),
            summary=snapshot.summary,
            messages_since_summary=snapshot.messages_since_summary,
        )

    def _reset_agent_statuses(self):
        for agent in self.agents.values():
            agent.status = AgentStatus.IDLE

    async def new_session(self, mode: str = "web", name: str = "") -> str:
        mode = self._team_modes.normalize(mode)
        snapshot = await self._session_lifecycle.create(mode=mode, name=name)
        self._apply_session_snapshot(snapshot)
        self.apply_mode(mode)
        self._reset_agent_statuses()
        return self.session_id

    async def load_session(self, session_id: str):
        snapshot = await self._session_lifecycle.load(session_id)
        if not snapshot:
            return
        self._apply_session_snapshot(snapshot)
        self.apply_mode(self.mode)
        self._reset_agent_statuses()

    async def save_state(self):
        await self._session_lifecycle.save_runtime_state(
            self.session_id,
            self.paused,
            self._state.pending_queue,
        )

    async def pause(self):
        self._state.paused = True
        await self.save_state()
        await self._events.publish(SessionStateChanged(state="paused"))

    async def resume(self):
        self._state.paused = False
        await self._session_lifecycle.mark_running_and_clear_queue(self.session_id)
        await self._events.publish(SessionStateChanged(state="running"))

        pending = list(self._state.pending_queue)
        self._state.pending_queue = []
        for item in pending:
            trigger_msg = next((message for message in self.messages if message.id == item["trigger_msg_id"]), None)
            if trigger_msg:
                await self._workflow.process_agent_response(self._state, item["agent_id"], trigger_msg, self.save_state)

    def apply_mode(self, mode: str):
        self._state.mode = self._team_modes.apply_to_agents(mode, self.agents)

    async def change_mode(self, mode: str):
        self.apply_mode(mode)
        if self.session_id:
            await self._session_repository.update_session_mode(self.session_id, self.mode)
        for agent in self.agents.values():
            await self._events.publish(AgentStatusChanged(agent=agent.info))
        await self._events.publish(ModeChanged(mode=self.mode, preset=self._team_modes.preset_payload(self.mode)))

    def get_context_for_agent(self) -> list[Message]:
        return self._workflow.build_context(self._state)

    def _get_workspace(self) -> Path:
        return self._workflow.workspace_for(self.session_id)

    def _extract_and_save_code(self, text: str) -> list[str]:
        return self._workspace_repository.save_code_blocks(self.session_id, text)

    def _get_project_files_summary(self) -> str:
        return self._workspace_repository.build_files_summary(self.session_id)

    def _read_project_file(self, filename: str) -> str:
        return self._workflow.read_project_file(self.session_id, filename)

    async def handle_user_input(self, text: str, files: list[dict] | None = None):
        async def ensure_session():
            await self.new_session(mode=self.mode)
            return self._state

        await self._workflow.handle_user_input(self._state, text, files, ensure_session, self.save_state)

    async def _process_agent_response(self, agent_id: str, trigger_msg: Message):
        await self._workflow.process_agent_response(self._state, agent_id, trigger_msg, self.save_state)

    def get_state(self, max_messages: int = 50, max_tasks: int = 30) -> dict:
        return build_orchestrator_state(
            session_id=self.session_id,
            mode=self.mode,
            paused=self.paused,
            agents=self.agents,
            messages=self.messages,
            tasks=self.tasks,
            modes=self._team_modes.public_modes(),
            max_messages=max_messages,
            max_tasks=max_tasks,
        )
