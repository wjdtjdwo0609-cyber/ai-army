# AI Army

AI Army is a local multi-agent collaboration backend that coordinates role-based AI workers such as PM, architect, developer, and QA agents.

The project is structured around domain workflows rather than technical folders. The core application language is agent work orchestration: sessions, task boards, team modes, conversation summaries, event streams, and collaboration state.

## Highlights

- Role-based agents for planning, architecture, implementation, and review
- Session lifecycle and state read model for long-running work
- Task board and event stream for tracking multi-agent progress
- Domain/application/infrastructure split for testable orchestration logic
- Tool extensions under `tools/` for workflow automation experiments

## Architecture

- `backend/domain`: domain entities, value objects, events, routing, session, team, and workspace policy
- `backend/application`: use cases for agent workflow, collaboration, task board, session lifecycle, read models, and event streams
- `backend/infrastructure`: persistence and workspace adapters
- `backend/agents`: role-specific agent implementations
- `tests`: boundary and behavior tests

See `DDD_MODULEIZATION.md` for the current bounded-context summary.

## Local Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

Environment files, local databases, uploads, workspaces, and assistant settings are intentionally ignored.
