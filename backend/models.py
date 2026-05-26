from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum
import uuid


class AgentStatus(str, Enum):
    ACTIVE = "active"
    THINKING = "thinking"
    IDLE = "idle"
    TIMED_OUT = "timed_out"


class TaskStatus(str, Enum):
    TODO = "todo"
    DOING = "doing"
    DONE = "done"
    BLOCKED = "blocked"


class FileAttachment(BaseModel):
    id: str = ""
    name: str = ""
    size: int = 0
    type: str = ""
    path: str = ""
    preview: str | None = None  # base64 data URL for images


class Message(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    from_agent: str
    to_agent: str | None = None  # None = Orchestrator routes
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    task_id: str | None = None
    files: list[dict] = Field(default_factory=list)


class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    title: str
    assignee: str
    status: TaskStatus = TaskStatus.TODO
    created_by: str = "pm"
    description: str = ""


class AgentInfo(BaseModel):
    id: str
    name: str
    role: str
    status: AgentStatus = AgentStatus.IDLE
    current_task: str | None = None
    model: str = ""


class WebSocketEvent(BaseModel):
    type: str  # message_chunk, message_complete, task_update, agent_status, user_command
    payload: dict
