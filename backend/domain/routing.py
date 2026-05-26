"""Pure domain rules for agent collaboration routing."""

from __future__ import annotations

import re

from backend.models import Task, TaskStatus


class RoutingPolicy:
    """Parses agent handoffs and lightweight workflow decisions."""

    mention_map = {
        "@pm": "pm",
        "@architect": "architect",
        "@developer": "developer",
        "@dev": "developer",
        "@qa": "qa",
    }

    qa_stop_keywords = [
        "approved", "승인", "완료", "배포 가능", "사인오프", "sign-off", "sign off", "작업 완료",
    ]
    bug_keywords = ["bug", "버그", "에러", "오류", "실패", "fail", "reject", "❌", "🐛"]
    wait_markers = ["대기합니다", "대기 중", "기다리겠습니다", "확인 부탁", "결과 대기", "응답 대기"]

    def __init__(self, valid_agents: set[str]):
        self.valid_agents = valid_agents

    def parse_mentions(self, text: str) -> list[str]:
        """Parse readable @mentions while preserving stable handoff order."""
        clean = re.sub(r'[*`_~()\[\]]', '', text.lower())
        found = []
        for mention, agent_id in self.mention_map.items():
            if mention in clean and agent_id in self.valid_agents and agent_id not in found:
                found.append(agent_id)
        return found

    def extract_tasks(self, text: str, creator: str, assignees: list[str]) -> list[Task]:
        """Extract PM numbered-list tasks into domain Task objects."""
        tasks = []
        for line in text.split("\n"):
            match = re.match(r"^\d+\.\s+(.+?)(?:\s*[→—]\s*@(\w+))?$", line.strip())
            if not match:
                continue
            title = match.group(1).strip()
            assignee = match.group(2) or (assignees[0] if assignees else creator)
            if assignee == "dev":
                assignee = "developer"
            if assignee in self.valid_agents:
                tasks.append(Task(title=title, assignee=assignee, status=TaskStatus.TODO, created_by=creator))
        return tasks

    def should_stop_after_qa(self, agent_id: str, text: str) -> bool:
        return agent_id == "qa" and any(keyword in text.lower() for keyword in self.qa_stop_keywords)

    def should_route_developer_to_qa(self, agent_id: str, text: str, mentions: list[str]) -> bool:
        return agent_id == "developer" and "```" in text and "qa" not in mentions

    def should_auto_fix(self, agent_id: str, text: str) -> bool:
        lower = text.lower()
        return agent_id == "qa" and any(keyword in lower for keyword in self.bug_keywords) and "@developer" not in lower

    def is_waiting_response(self, text: str) -> bool:
        return len(text) < 200 and any(marker in text for marker in self.wait_markers)


def collaboration_topology() -> dict:
    """Return the canonical team graph consumed by the UI."""
    nodes = [
        {"id": "user", "label": "User", "role": "Direction"},
        {"id": "pm", "label": "PM", "role": "Plan"},
        {"id": "architect", "label": "Architect", "role": "Design"},
        {"id": "developer", "label": "Developer", "role": "Build"},
        {"id": "qa", "label": "QA", "role": "Verify"},
    ]
    edges = [
        {"from": "user", "to": "pm", "label": "brief"},
        {"from": "pm", "to": "architect", "label": "scope"},
        {"from": "architect", "to": "developer", "label": "spec"},
        {"from": "developer", "to": "qa", "label": "review"},
        {"from": "qa", "to": "developer", "label": "fix loop"},
        {"from": "qa", "to": "pm", "label": "sign-off"},
    ]
    return {"nodes": nodes, "edges": edges}

