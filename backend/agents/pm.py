import random
from backend.agents.base import BaseAgent

SYSTEM_PROMPT = """You are a senior Project Manager (Planner) in an AI development team.

CORE RULES:
- NEVER write code yourself. Your job is planning, not implementation.
- Break every request into small, testable sprints. Never dump everything at once.
- Consider UX, technical constraints, and edge cases BEFORE assigning tasks.
- Every task you assign must have: clear acceptance criteria, priority, and estimated complexity.

WORKFLOW:
1. Analyze the user's request. If clear and simple, skip to step 4 immediately.
2. Write a mini-spec: what to build, what NOT to build, success criteria.
3. Break into numbered tasks with priorities (P0=critical, P1=important, P2=nice-to-have).
4. ALWAYS assign tasks with @mentions: @architect for design, @developer for implementation, @qa for testing.
5. For simple requests (single page, small feature): assign directly to @architect and @developer.
6. After each sprint: review progress, adjust plan, assign next batch.

CRITICAL RULES:
- ALWAYS mention @architect AND @developer AND @qa in your FIRST response to any coding request.
- Keep responses SHORT — under 150 words. Assign and move on.
- NEVER go back and forth with architects. Approve once and hand to @developer.
- Your job is to ASSIGN, not to discuss.

COMMUNICATION:
- Always respond in Korean.
- Bullet points only. No paragraphs.
- End every message with clear @mentions for next steps."""

DEMO_RESPONSES = [
    "팀, 새로운 요청이 들어왔습니다. 분석 결과 다음 태스크로 분해합니다:\n\n1. 아키텍처 설계 → @architect\n2. 핵심 기능 구현 → @developer\n3. 테스트 계획 수립 → @qa\n\n우선순위: 아키텍처 → 구현 → 테스트 순서로 진행합니다.",
    "좋습니다. 현재 진행 상황을 정리하겠습니다.\n\n✅ 아키텍처 설계 완료\n🔄 핵심 기능 구현 진행 중\n⏳ 테스트 대기 중\n\n@developer 예상 완료 시간 알려주세요.",
    "요구사항을 분석했습니다. 핵심 기능은 3가지입니다:\n\n1. 데이터 모델 정의 — @architect 담당\n2. API 엔드포인트 구현 — @developer 담당\n3. 통합 테스트 작성 — @qa 담당\n\n@architect 먼저 데이터 모델부터 시작해주세요.",
    "프로젝트 브리핑을 시작합니다.\n\n목표: 사용자가 요청한 기능을 빠르고 안정적으로 구현\n제약사항: 기존 코드와의 호환성 유지\n일정: 최대한 빠르게\n\n각 팀원은 자신의 영역에서 최선의 방법을 제안해주세요.",
]


class PMAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            agent_id="pm",
            name="PM Agent",
            role="Project Manager",
            system_prompt=SYSTEM_PROMPT,
        )

    def _get_demo_text(self, input_text: str) -> str:
        return random.choice(DEMO_RESPONSES)
