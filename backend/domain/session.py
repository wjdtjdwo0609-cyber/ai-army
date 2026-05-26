"""Pure session-domain helpers for restoring conversation state."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.models import Message, Task


@dataclass
class SessionSnapshot:
    """Runtime state restored from or prepared for persistence."""

    session_id: str
    mode: str = "web"
    paused: bool = False
    messages: list[Message] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    pending_queue: list[dict] = field(default_factory=list)
    summary: str = ""
    messages_since_summary: int = 0


def build_history_summary(messages: list[Message], tasks: list[Task], summarize_every: int) -> tuple[str, int]:
    """Create a cheap local summary from loaded history without an API call."""
    if not messages:
        return "", 0

    summary_parts = []
    for message in messages[-40:]:
        if message.from_agent == "system" or not message.content.strip():
            continue
        preview = message.content[:300].replace("\n", " ")
        summary_parts.append(f"[{message.from_agent}]: {preview}")

    task_summary = ""
    if tasks:
        doing = [task for task in tasks if task.status.value == "doing"]
        todo = [task for task in tasks if task.status.value == "todo"]
        done = [task for task in tasks if task.status.value == "done"]
        task_summary = f"\n진행중: {len(doing)}건, 할일: {len(todo)}건, 완료: {len(done)}건"

    summary = f"이전 세션 ({len(messages)}개 메시지){task_summary}\n최근 대화:\n"
    summary += "\n".join(summary_parts[-20:])
    return summary, summarize_every

