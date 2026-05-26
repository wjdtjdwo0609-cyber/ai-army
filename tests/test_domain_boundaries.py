import asyncio

from backend.application.agent_workflow import AgentWorkflowService, AgentWorkflowState
from backend.application.conversation_summary import ConversationSummaryService
from backend.application.event_stream import ApplicationEventStream
from backend.domain.routing import RoutingPolicy, collaboration_topology
from backend.domain.conversation import format_user_content, has_api_error, turn_limit_message
from backend.domain.events import MessageCompleted, WorkCompleted
from backend.domain.session import build_history_summary
from backend.domain.team import build_team_modes, mode_payload, normalize_mode, public_mode_summaries
from backend.domain.workspace import clean_relative_path, extract_code_blocks
from backend.application.state_read_model import build_orchestrator_state
from backend.application.task_board import TaskBoardService
from backend.application.team_modes import TeamModeService
from backend.infrastructure.workspace_repository import WorkspaceRepository
from backend.models import AgentInfo, AgentStatus, Message, Task


def test_routing_policy_parses_mentions_and_tasks():
    policy = RoutingPolicy({"pm", "architect", "developer", "qa"})

    assert policy.parse_mentions("**@architect** → `@dev` → (@qa)") == ["architect", "developer", "qa"]

    tasks = policy.extract_tasks(
        "1. 설계 정리 → @architect\n2. 구현 → @dev\n3. 검증 → @qa",
        creator="pm",
        assignees=["architect"],
    )

    assert [task.assignee for task in tasks] == ["architect", "developer", "qa"]


def test_workspace_rules_extract_and_sanitize_code_blocks():
    blocks = extract_code_blocks("```python ../app.py\nprint('hi')\n```")

    assert len(blocks) == 1
    assert blocks[0].filename == "app.py"
    assert clean_relative_path("../../etc/passwd") == "etc/passwd"


def test_workspace_repository_saves_inside_session_workspace(tmp_path):
    repo = WorkspaceRepository(tmp_path)
    saved = repo.save_code_blocks("abc123", "```python ../../server.py\nprint('ok')\n```")

    assert saved == ["server.py"]
    assert (tmp_path / "workspace" / "abc123" / "server.py").read_text(encoding="utf-8") == "print('ok')"
    assert not (tmp_path / "server.py").exists()


def test_collaboration_topology_is_ui_read_model():
    topology = collaboration_topology()

    assert {node["id"] for node in topology["nodes"]} >= {"user", "pm", "architect", "developer", "qa"}
    assert {"from": "qa", "to": "developer", "label": "fix loop"} in topology["edges"]


def test_team_mode_domain_builds_public_summaries_and_payloads():
    modes = build_team_modes({
        "web": {
            "label": "웹개발",
            "description": "웹 개발",
            "cost_per_turn": "cheap",
            "agents": {"pm": {"model": "m1", "name": "PM", "role": "Planner"}},
        },
    })

    assert normalize_mode("missing", modes) == "web"
    assert public_mode_summaries(modes)["web"]["label"] == "웹개발"
    assert mode_payload(modes["web"])["agents"]["pm"]["model"] == "m1"


def test_team_mode_service_applies_agent_presets():
    class Agent:
        def __init__(self):
            self.model = ""
            self.name = ""
            self.role = ""

        def set_model(self, model):
            self.model = model

        def set_name_role(self, name, role):
            self.name = name
            self.role = role

    service = TeamModeService({
        "web": {
            "label": "웹개발",
            "description": "웹 개발",
            "cost_per_turn": "cheap",
            "agents": {"pm": {"model": "m1", "name": "PM", "role": "Planner"}},
        },
    })
    agents = {"pm": Agent()}

    assert service.apply_to_agents("unknown", agents) == "web"
    assert agents["pm"].model == "m1"
    assert agents["pm"].role == "Planner"


def test_session_history_summary_is_local_and_task_aware():
    summary, since = build_history_summary(
        [Message(from_agent="pm", content="설계를 시작합니다.")],
        [Task(title="구현", assignee="developer")],
        summarize_every=8,
    )

    assert "이전 세션 (1개 메시지)" in summary
    assert "할일: 1건" in summary
    assert since == 8


def test_state_read_model_keeps_ui_shape():
    class Agent:
        @property
        def info(self):
            from backend.models import AgentInfo

            return AgentInfo(id="pm", name="PM", role="Planner", status=AgentStatus.IDLE, model="m1")

    state = build_orchestrator_state(
        session_id="abc123",
        mode="web",
        paused=False,
        agents={"pm": Agent()},
        messages=[Message(from_agent="user", content="hello")],
        tasks=[Task(title="구현", assignee="pm")],
        modes={"web": {"label": "웹개발", "description": "웹", "cost_per_turn": "cheap"}},
    )

    assert state["session_id"] == "abc123"
    assert state["agents"][0]["id"] == "pm"
    assert state["collaboration"]["nodes"]


def test_conversation_domain_rules_are_pure():
    content = format_user_content("확인", [{"name": "a.png", "type": "image/png", "size": 10}])

    assert "[첨부파일: a.png (image/png, 10 bytes)]" in content
    assert has_api_error("⚠️ API 호출 3회 실패")
    assert "최대 8회" in turn_limit_message(8).content


def test_event_stream_maps_domain_events_to_websocket_events():
    stream = ApplicationEventStream()
    event = stream._to_websocket_event(MessageCompleted(message=Message(from_agent="user", content="hi")))
    done = stream._to_websocket_event(WorkCompleted(message="끝", turns=2, files_saved=1))

    assert event.type == "message_complete"
    assert event.payload["from_agent"] == "user"
    assert done.type == "work_complete"
    assert done.payload["files_saved"] == 1


def test_agent_workflow_service_records_messages_tasks_and_events():
    class FakeAgent:
        id = "pm"

        def __init__(self):
            self.status = AgentStatus.IDLE

        @property
        def info(self):
            return AgentInfo(id="pm", name="PM", role="Planner", status=self.status, model="m1")

        async def think(self, message, context):
            return "1. 요구사항 정리"

    class FakeRepository:
        def __init__(self):
            self.messages = []
            self.tasks = []

        async def save_message(self, session_id, message):
            self.messages.append((session_id, message))

        async def save_task(self, session_id, task):
            self.tasks.append((session_id, task))

    class FakeWorkspace:
        def save_code_blocks(self, session_id, text):
            return []

        def build_files_summary(self, session_id):
            return ""

        def workspace_for(self, session_id):
            return session_id or "default"

        def read_file(self, session_id, filename):
            return ""

    class FakeEvents:
        def __init__(self):
            self.events = []

        async def publish(self, event):
            self.events.append(type(event).__name__)

    async def save_state():
        return None

    repo = FakeRepository()
    events = FakeEvents()
    task_board = TaskBoardService(repo, events)
    service = AgentWorkflowService(
        agents={"pm": FakeAgent()},
        routing=RoutingPolicy({"pm"}),
        repository=repo,
        workspace_repository=FakeWorkspace(),
        summary_service=ConversationSummaryService(99),
        task_board=task_board,
        events=events,
        semaphore=asyncio.Semaphore(1),
        max_turns_per_request=8,
        max_auto_fix=3,
    )
    state = AgentWorkflowState(session_id="abc123")

    asyncio.run(service.process_agent_response(state, "pm", Message(from_agent="user", content="go"), save_state))

    assert len(repo.messages) == 1
    assert len(repo.tasks) == 1
    assert state.tasks[0].title == "요구사항 정리"
    assert "MessageCompleted" in events.events
    assert "TaskUpdated" in events.events


def test_agent_workflow_uses_state_returned_by_session_bootstrap():
    class FakeAgent:
        id = "pm"

        def __init__(self):
            self.status = AgentStatus.IDLE

        @property
        def info(self):
            return AgentInfo(id="pm", name="PM", role="Planner", status=self.status, model="m1")

        async def think(self, message, context):
            return "대기합니다"

    class FakeRepository:
        def __init__(self):
            self.messages = []

        async def save_message(self, session_id, message):
            self.messages.append((session_id, message))

        async def save_task(self, session_id, task):
            raise AssertionError("No task should be saved")

    class FakeWorkspace:
        def save_code_blocks(self, session_id, text):
            return []

        def build_files_summary(self, session_id):
            return ""

        def workspace_for(self, session_id):
            return session_id or "default"

        def read_file(self, session_id, filename):
            return ""

    class FakeEvents:
        async def publish(self, event):
            return None

    async def save_state():
        return None

    new_state = AgentWorkflowState(session_id="new123")

    async def ensure_session():
        return new_state

    repo = FakeRepository()
    events = FakeEvents()
    service = AgentWorkflowService(
        agents={"pm": FakeAgent()},
        routing=RoutingPolicy({"pm"}),
        repository=repo,
        workspace_repository=FakeWorkspace(),
        summary_service=ConversationSummaryService(99),
        task_board=TaskBoardService(repo, events),
        events=events,
        semaphore=asyncio.Semaphore(1),
        max_turns_per_request=8,
        max_auto_fix=3,
    )

    asyncio.run(service.handle_user_input(AgentWorkflowState(), "hello", None, ensure_session, save_state))

    assert repo.messages[0][0] == "new123"
    assert new_state.messages[0].content == "hello"
