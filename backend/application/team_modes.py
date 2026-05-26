"""Application service for applying team presets to runtime agents."""

from __future__ import annotations

from backend.domain.team import build_team_modes, mode_payload, normalize_mode, public_mode_summaries
from backend.modes import MODE_PRESETS


class TeamModeService:
    def __init__(self, raw_presets: dict | None = None):
        self._modes = build_team_modes(raw_presets or MODE_PRESETS)

    def normalize(self, mode: str) -> str:
        return normalize_mode(mode, self._modes)

    def apply_to_agents(self, mode: str, agents: dict) -> str:
        normalized = self.normalize(mode)
        for agent_id, config in self._modes[normalized].agents.items():
            if agent_id not in agents:
                continue
            agents[agent_id].set_model(config.model)
            agents[agent_id].set_name_role(config.name, config.role)
        return normalized

    def public_modes(self) -> dict:
        return public_mode_summaries(self._modes)

    def preset_payload(self, mode: str) -> dict:
        normalized = normalize_mode(mode, self._modes)
        return mode_payload(self._modes[normalized])
