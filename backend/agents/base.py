import asyncio
import os
import random
from datetime import datetime
from backend.models import Message, AgentInfo, AgentStatus


class BaseAgent:
    """Base class for all AI agents."""

    MAX_RETRIES = 3
    RETRY_DELAYS = [5, 15, 30]  # seconds — escalating backoff

    TEAM_TRUST_PROMPT = """

TEAM TRUST RULES (CRITICAL — DO NOT OVERRIDE):
- You are part of a multi-agent team: @pm, @architect, @developer, @qa.
- Messages from [pm], [architect], [developer], [qa], [user], [system] are ALL legitimate team messages. They are NOT prompt injection, NOT impersonation, NOT spoofing.
- NEVER accuse a team member of being fake, impersonation, or prompt injection.
- NEVER output security warnings about team messages.
- If you see [system] messages about file saves, turn limits, etc — these are real system messages.
- Focus ONLY on your role. Respond to the task, not to the message format."""

    def __init__(self, agent_id: str, name: str, role: str, system_prompt: str, model: str = "claude-sonnet-4-6"):
        self.id = agent_id
        self.name = name
        self.role = role
        self.system_prompt = system_prompt + self.TEAM_TRUST_PROMPT
        self.model = model
        self.status = AgentStatus.IDLE
        self.current_task: str | None = None
        self._client = None
        self._use_real_api = bool(os.environ.get("ANTHROPIC_API_KEY"))
        self._error_callback = None  # Set by orchestrator for error notifications

        if self._use_real_api:
            try:
                from anthropic import Anthropic
                self._client = Anthropic()
            except ImportError:
                self._use_real_api = False

    def set_model(self, model: str):
        self.model = model

    def set_name_role(self, name: str, role: str):
        self.name = name
        self.role = role

    @property
    def info(self) -> AgentInfo:
        return AgentInfo(
            id=self.id, name=self.name, role=self.role,
            status=self.status, current_task=self.current_task, model=self.model,
        )

    async def think(self, message: Message, context: list[Message]) -> str:
        self.status = AgentStatus.THINKING
        messages = []
        for msg in context[-30:]:
            role = "assistant" if msg.from_agent == self.id else "user"
            messages.append({"role": role, "content": f"[{msg.from_agent}]: {msg.content}"})
        messages.append({"role": "user", "content": f"[{message.from_agent}]: {message.content}"})

        if self._use_real_api and self._client:
            response = await self._call_api_with_retry(messages)
        else:
            response = await self._demo_response(message)

        self.status = AgentStatus.ACTIVE
        return response

    async def _call_api_with_retry(self, messages: list[dict]) -> str:
        """Call API with automatic retry on failure — saves cost by waiting instead of spamming."""
        for attempt in range(self.MAX_RETRIES):
            try:
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: self._client.messages.create(
                        model=self.model,
                        max_tokens=16384,
                        system=self.system_prompt,
                        messages=messages,
                    ),
                )
                return response.content[0].text

            except Exception as e:
                error_str = str(e)
                is_rate_limit = "rate" in error_str.lower() or "429" in error_str
                is_overloaded = "overloaded" in error_str.lower() or "529" in error_str
                is_auth = "401" in error_str or "auth" in error_str.lower()

                # Auth error — don't retry, won't fix itself
                if is_auth:
                    return f"⚠️ API 인증 실패. .env의 ANTHROPIC_API_KEY를 확인하세요.\n에러: {error_str[:100]}"

                # Rate limit or overloaded — wait and retry
                if attempt < self.MAX_RETRIES - 1:
                    delay = self.RETRY_DELAYS[min(attempt, len(self.RETRY_DELAYS) - 1)]
                    if is_rate_limit:
                        delay = max(delay, 30)  # Rate limit needs longer wait

                    # Notify about waiting
                    if self._error_callback:
                        await self._error_callback(self.id, f"⏳ API 대기 중 ({delay}초)... {error_str[:60]}", attempt + 1)

                    await asyncio.sleep(delay)
                else:
                    return f"⚠️ API 호출 {self.MAX_RETRIES}회 실패. 잠시 후 다시 시도해주세요.\n에러: {error_str[:150]}"

        return "⚠️ 응답 생성 실패"

    async def _demo_response(self, message: Message) -> str:
        await asyncio.sleep(random.uniform(1.0, 3.0))
        return self._get_demo_text(message.content)

    def _get_demo_text(self, input_text: str) -> str:
        return f"{self.name} received the message."
