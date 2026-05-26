# AI Army DDD Moduleization

이 앱은 여러 AI 작업자를 조율하는 백엔드 앱이다. DDD 경계는 API/서비스/저장소 기술 폴더가 아니라 작업 조율, 세션/상태 관리, 외부 실행 인프라라는 업무 능력 기준으로 나뉜다.

## Layered Structure

## Bounded Context

### Agent Work Orchestration

작업자/작업/세션의 협업 언어를 중심으로 한 핵심 context다. 현재 코드 구조에서는 `domain`, `application`, `infrastructure` 3계층으로 분리되어 있으며, 기술 폴더보다 "AI 작업을 어떻게 배정하고 완료시키는가"라는 업무 규칙이 중심이다.

### domain

핵심 업무 규칙과 값 객체를 소유한다.

- 작업자/작업/상태 전이 규칙
- 도메인 이벤트와 불변 조건
- 외부 프레임워크에 독립적인 정책

### application

도메인 객체를 조합해 use case를 실행한다.

- 작업 생성/배정/완료 흐름
- 세션/오케스트레이션 서비스
- 포트 인터페이스를 통한 외부 의존성 호출

### infrastructure

실제 저장소, 파일, 외부 프로세스, 네트워크 연동을 담당한다.

## Adapter Boundary

API/CLI 진입점은 application layer를 호출하고, application은 domain 규칙과 infrastructure port를 조합한다. Domain은 FastAPI, DB, subprocess 같은 기술 의존을 갖지 않는다.

## Verification

- `.venv/bin/python -m pytest tests/test_domain_boundaries.py -q`
