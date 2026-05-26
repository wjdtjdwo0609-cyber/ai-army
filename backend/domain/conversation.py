"""Conversation-domain rules that are independent of storage or WebSockets."""

from __future__ import annotations

from backend.models import Message


API_ERROR_MARKERS = ["⚠️ API 호출", "⚠️ API 인증 실패", "⚠️ 응답 생성 실패"]


def format_user_content(text: str, files: list[dict] | None = None) -> str:
    if not files:
        return text
    descriptions = [f"[첨부파일: {f['name']} ({f['type']}, {f['size']} bytes)]" for f in files]
    return (text + "\n\n" + "\n".join(descriptions)) if text else "\n".join(descriptions)


def has_api_error(text: str) -> bool:
    return any(marker in text for marker in API_ERROR_MARKERS)


def turn_limit_message(max_turns: int) -> Message:
    return Message(
        from_agent="system",
        content=f"⚠️ 안전 제한: 1회 요청당 최대 {max_turns}회 응답에 도달했습니다. 추가 작업이 필요하면 다시 지시해주세요.",
    )


def completion_wait_message() -> Message:
    return Message(from_agent="system", content="✅ 작업 완료 — 다음 지시를 기다립니다.")


def saved_files_message(saved_files: list[str]) -> Message:
    return Message(from_agent="system", content=f"💾 파일 저장됨: {', '.join(saved_files)}")


def auto_fix_message(attempt: int, max_attempts: int) -> Message:
    return Message(
        from_agent="system",
        content=f"🔧 자동 수정 시도 {attempt}/{max_attempts}: QA가 문제를 발견했습니다. Developer에게 수정을 요청합니다.",
    )

