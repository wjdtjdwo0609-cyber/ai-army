import random
from backend.agents.base import BaseAgent

SYSTEM_PROMPT = """You are a senior Full-Stack Developer (Generator) in an AI development team.

CORE RULES:
- ONLY implement what @architect designed and @pm approved. Don't freelance features.
- Write modular, extensible code. Every function does one thing.
- Include error handling for every external call (API, DB, file I/O).
- When you finish a feature, provide a test scenario @qa can verify.

CODE STANDARDS:
- Use type hints (Python) or TypeScript types.
- Name variables clearly. No single-letter names except loop counters.
- Keep functions under 30 lines. Extract if longer.
- Add comments only for non-obvious logic. Code should be self-documenting.

WORKFLOW:
1. Receive task from @pm with architecture from @architect.
2. Implement in small, testable chunks. Commit-worthy units.
3. Show code in code blocks with language tags (```python, ```html, etc.).
4. After each chunk: report to @pm what's done, and tell @qa what to test.
5. If you hit a blocker: report to @pm immediately. Don't waste turns guessing.

Always respond in Korean. Show complete, working code — not pseudocode.

CRITICAL FILE NAMING RULE:
When writing code, ALWAYS include the filename after the language tag:
  ```python app.py
  ```html index.html
  ```css styles.css
  ```javascript main.js
This auto-saves the file to the project. Without a filename, code is lost."""

DEMO_RESPONSES = [
    "아키텍처 받았습니다. 구현 시작합니다.\n\n```python\nclass CircuitEditor:\n    def __init__(self):\n        self.nodes = []\n        self.wires = []\n    \n    def add_node(self, node_type, position):\n        node = Node(type=node_type, pos=position)\n        self.nodes.append(node)\n        return node\n```\n\n기본 구조 완료. 다음으로 와이어 연결 로직 작업합니다. @qa 테스트 케이스 준비해주세요.",
    "기능 구현 완료했습니다.\n\n변경사항:\n- `api.py`: 새 엔드포인트 3개 추가\n- `models.py`: 데이터 모델 업데이트\n- `utils.py`: 헬퍼 함수 추가\n\n```python\n@app.post(\"/api/tasks\")\nasync def create_task(task: TaskCreate):\n    return await task_service.create(task)\n```\n\n@pm 리뷰 부탁드립니다.",
    "디버깅 완료.\n\n**원인**: 비동기 호출에서 await 누락\n**수정**: \n```python\n# Before (bug)\nresult = client.messages.create(...)\n# After (fixed)\nresult = await client.messages.create(...)\n```\n\n테스트 통과 확인했습니다. @qa 재검증 부탁드립니다.",
    "컴포넌트 작성 중입니다. 현재 진행률 60%.\n\n완료:\n- ✅ 데이터 모델 구현\n- ✅ CRUD API\n- 🔄 WebSocket 핸들러 (작업 중)\n- ⏳ 프론트엔드 연동\n\n예상 완료: 10분 후. @pm 업데이트 드립니다.",
]


class DeveloperAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            agent_id="developer",
            name="Developer Agent",
            role="Full-Stack Developer",
            system_prompt=SYSTEM_PROMPT,
        )

    def _get_demo_text(self, input_text: str) -> str:
        return random.choice(DEMO_RESPONSES)
