# Troubleshooting

AI Army는 FastAPI 백엔드와 로컬 AI/에이전트 실행 환경에 의존합니다. 문제가 나면 먼저 아래 순서로 범위를 좁히세요.

## 빠른 점검

```bash
python --version
pip install -r requirements.txt
python -m pytest
```

`.env`를 쓰는 경우 실제 키는 저장소에 커밋하지 말고 로컬 파일 또는 배포 환경 변수로만 관리합니다.

## 자주 나는 문제

| 증상 | 확인할 것 | 해결 |
| --- | --- | --- |
| 백엔드가 실행되지 않음 | Python 버전, 가상환경 활성화, `requirements.txt` 설치 여부 | 새 가상환경을 만들고 `pip install -r requirements.txt`를 다시 실행 |
| import 오류 | 현재 작업 디렉터리와 패키지 경로 | 저장소 루트에서 실행하고, 오래된 캐시가 있으면 `__pycache__`를 지운 뒤 재시도 |
| 에이전트 응답이 비어 있음 | 모델 provider 키, 로컬 모델 서버 상태, timeout | `.env`와 provider 로그를 확인하고 작은 입력으로 재현 |
| 세션 상태가 꼬임 | session repository 저장 위치, 이전 실행 데이터 | 테스트 데이터/임시 세션을 지운 뒤 새 세션으로 재실행 |
| 테스트가 간헐적으로 실패 | 비동기 이벤트 순서, 외부 provider 호출 포함 여부 | 외부 호출은 mock으로 분리하고 domain/application 테스트부터 실행 |

## DDD 변경 후 확인

- domain 레이어가 infrastructure를 직접 import하지 않는지 확인합니다.
- 새 agent mode를 추가했다면 routing, team mode, session lifecycle 테스트를 함께 갱신합니다.
- secrets나 provider 설정은 domain 객체에 넣지 말고 infrastructure adapter에서만 다룹니다.

## 이슈를 남길 때

- 실행 명령
- Python 버전
- 사용한 provider 또는 로컬 모델 이름
- 실패한 입력 예시
- 전체 stack trace의 첫 번째 원인 부분
