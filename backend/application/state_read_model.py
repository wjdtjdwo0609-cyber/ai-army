"""Build presentation-facing state without coupling the UI to orchestration internals."""

from __future__ import annotations

from backend.application.collaboration import build_collaboration_state


def build_orchestrator_state(
    *,
    session_id: str | None,
    mode: str,
    paused: bool,
    agents: dict,
    messages: list,
    tasks: list,
    modes: dict,
    max_messages: int = 50,
    max_tasks: int = 30,
) -> dict:
    return {
        "session_id": session_id,
        "mode": mode,
        "paused": paused,
        "agents": [agent.info.model_dump(mode="json") for agent in agents.values()],
        "messages": [message.model_dump(mode="json") for message in messages[-max_messages:]],
        "tasks": [task.model_dump(mode="json") for task in tasks[-max_tasks:]],
        "total_messages": len(messages),
        "total_tasks": len(tasks),
        "modes": modes,
        "collaboration": build_collaboration_state(),
    }

