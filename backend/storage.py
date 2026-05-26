import aiosqlite
import json
from pathlib import Path
from datetime import datetime
from backend.models import Message, Task, TaskStatus, AgentStatus

DB_PATH = Path(__file__).parent.parent / "data" / "ai_army.db"


async def init_db():
    """Create tables if they don't exist."""
    DB_PATH.parent.mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                name TEXT DEFAULT '',
                mode TEXT DEFAULT 'web',
                state TEXT DEFAULT 'running',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                session_id TEXT,
                from_agent TEXT,
                to_agent TEXT,
                content TEXT,
                task_id TEXT,
                files TEXT DEFAULT '[]',
                timestamp TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                session_id TEXT,
                title TEXT,
                assignee TEXT,
                status TEXT,
                created_by TEXT,
                description TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS pending_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                agent_id TEXT,
                trigger_msg_id TEXT
            );
        """)
        await db.commit()


async def create_session(session_id: str, name: str = "", mode: str = "web") -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO sessions (id, name, mode, state) VALUES (?, ?, ?, 'running')",
            (session_id, name, mode),
        )
        await db.commit()
    return session_id


async def get_session(session_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def list_sessions() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM sessions ORDER BY updated_at DESC LIMIT 20") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def update_session_state(session_id: str, state: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE sessions SET state = ?, updated_at = ? WHERE id = ?",
            (state, datetime.now().isoformat(), session_id),
        )
        await db.commit()


async def rename_session(session_id: str, name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE sessions SET name = ? WHERE id = ?", (name, session_id))
        await db.commit()


async def update_session_mode(session_id: str, mode: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE sessions SET mode = ?, updated_at = ? WHERE id = ?",
            (mode, datetime.now().isoformat(), session_id),
        )
        await db.commit()


async def save_message(session_id: str, msg: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO messages (id, session_id, from_agent, to_agent, content, task_id, files, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (msg.id, session_id, msg.from_agent, msg.to_agent, msg.content, msg.task_id, json.dumps(msg.files), msg.timestamp.isoformat()),
        )
        await db.commit()


async def save_task(session_id: str, task: Task):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO tasks (id, session_id, title, assignee, status, created_by, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task.id, session_id, task.title, task.assignee, task.status, task.created_by, task.description),
        )
        await db.commit()


async def load_messages(session_id: str) -> list[Message]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY timestamp", (session_id,)) as cursor:
            rows = await cursor.fetchall()
            messages = []
            for r in rows:
                messages.append(Message(
                    id=r["id"],
                    from_agent=r["from_agent"],
                    to_agent=r["to_agent"],
                    content=r["content"],
                    task_id=r["task_id"],
                    files=json.loads(r["files"]) if r["files"] else [],
                    timestamp=datetime.fromisoformat(r["timestamp"]),
                ))
            return messages


async def load_tasks(session_id: str) -> list[Task]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM tasks WHERE session_id = ?", (session_id,)) as cursor:
            rows = await cursor.fetchall()
            return [Task(
                id=r["id"], title=r["title"], assignee=r["assignee"],
                status=r["status"], created_by=r["created_by"], description=r["description"],
            ) for r in rows]


async def save_pending_queue(session_id: str, queue: list[dict]):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM pending_queue WHERE session_id = ?", (session_id,))
        for item in queue:
            await db.execute(
                "INSERT INTO pending_queue (session_id, agent_id, trigger_msg_id) VALUES (?, ?, ?)",
                (session_id, item["agent_id"], item["trigger_msg_id"]),
            )
        await db.commit()


async def load_pending_queue(session_id: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM pending_queue WHERE session_id = ?", (session_id,)) as cursor:
            return [{"agent_id": r["agent_id"], "trigger_msg_id": r["trigger_msg_id"]} for r in await cursor.fetchall()]


async def delete_session(session_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM tasks WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM pending_queue WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await db.commit()


async def get_last_active_session() -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM sessions WHERE state IN ('running', 'paused') ORDER BY updated_at DESC LIMIT 1") as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None
