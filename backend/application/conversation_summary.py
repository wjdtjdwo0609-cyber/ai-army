"""Application service for cheap context construction and optional API summarization."""

from __future__ import annotations

import asyncio
import os

from backend.models import Message


class ConversationSummaryService:
    def __init__(self, summarize_every: int, model: str = "claude-haiku-4-5-20251001"):
        self._summarize_every = summarize_every
        self._model = model

    def build_context(self, messages: list[Message], files_summary: str, summary: str) -> list[Message]:
        recent = messages[-30:]
        context_parts = []

        if files_summary:
            context_parts.append(files_summary)
        if summary:
            context_parts.append(f"[이전 대화 요약]\n{summary}")

        if not context_parts:
            return recent

        system_msg = Message(from_agent="system", content="\n\n".join(context_parts))
        return [system_msg] + recent

    async def maybe_summarize(
        self,
        messages: list[Message],
        current_summary: str,
        messages_since_summary: int,
    ) -> tuple[str, int]:
        messages_since_summary += 1
        if messages_since_summary < self._summarize_every:
            return current_summary, messages_since_summary
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return current_summary, messages_since_summary
        if len(messages) <= 10:
            return current_summary, messages_since_summary

        msgs_to_summarize = messages[:-10]
        conversation = "\n".join(
            f"[{message.from_agent}]: {message.content[:200]}" for message in msgs_to_summarize[-30:]
        )

        try:
            from anthropic import Anthropic

            client = Anthropic()
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: client.messages.create(
                    model=self._model,
                    max_tokens=500,
                    system=(
                        "You are a conversation summarizer. Summarize the key decisions, code written, "
                        "tasks assigned, and current project state in Korean. Be concise — bullet points. "
                        "Max 300 words."
                    ),
                    messages=[{
                        "role": "user",
                        "content": (
                            f"이전 요약:\n{current_summary}\n\n"
                            f"새 대화:\n{conversation}\n\n"
                            "위 내용을 통합 요약해주세요."
                        ),
                    }],
                ),
            )
            return response.content[0].text, 0
        except Exception:
            return current_summary, messages_since_summary

