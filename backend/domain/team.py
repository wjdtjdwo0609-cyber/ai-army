"""Domain model for configurable AI teams and mode presets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentPreset:
    agent_id: str
    name: str
    role: str
    model: str


@dataclass(frozen=True)
class TeamMode:
    mode_id: str
    label: str
    description: str
    cost_per_turn: str
    agents: dict[str, AgentPreset]


def build_team_modes(raw_presets: dict) -> dict[str, TeamMode]:
    modes = {}
    for mode_id, preset in raw_presets.items():
        agents = {
            agent_id: AgentPreset(
                agent_id=agent_id,
                name=config["name"],
                role=config["role"],
                model=config["model"],
            )
            for agent_id, config in preset["agents"].items()
        }
        modes[mode_id] = TeamMode(
            mode_id=mode_id,
            label=preset["label"],
            description=preset["description"],
            cost_per_turn=preset["cost_per_turn"],
            agents=agents,
        )
    return modes


def normalize_mode(mode: str, modes: dict[str, TeamMode], fallback: str = "web") -> str:
    return mode if mode in modes else fallback


def public_mode_summaries(modes: dict[str, TeamMode]) -> dict:
    return {
        mode_id: {
            "label": mode.label,
            "description": mode.description,
            "cost_per_turn": mode.cost_per_turn,
        }
        for mode_id, mode in modes.items()
    }


def mode_payload(mode: TeamMode) -> dict:
    return {
        "label": mode.label,
        "description": mode.description,
        "cost_per_turn": mode.cost_per_turn,
        "agents": {
            agent_id: {"model": agent.model, "name": agent.name, "role": agent.role}
            for agent_id, agent in mode.agents.items()
        },
    }

