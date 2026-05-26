import asyncio
import json
import os
import uuid
import base64
import subprocess
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

load_dotenv(Path(__file__).parent.parent / ".env")

from backend.orchestrator import Orchestrator
from backend.models import WebSocketEvent
from backend import storage

UPLOAD_DIR = Path(__file__).parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
PROJECT_DIR = Path(__file__).parent.parent

app = FastAPI(title="AI Army")

# Multi-session: each session gets its own Orchestrator
orchestrators: dict[str, Orchestrator] = {}  # session_id -> Orchestrator
active_orchestrator: Orchestrator = Orchestrator()  # current active one

# Track which clients are watching which session
client_sessions: dict[WebSocket, str] = {}  # ws -> session_id
connected_clients: list[WebSocket] = []


def make_session_broadcaster(session_id: str):
    """Create a broadcast callback scoped to a session — only sends to clients watching that session."""
    async def broadcaster(event: WebSocketEvent):
        data = event.model_dump(mode="json")
        disconnected = []
        for client in list(connected_clients):
            if client_sessions.get(client) == session_id:
                try:
                    await client.send_json(data)
                except Exception:
                    disconnected.append(client)
        for c in disconnected:
            if c in connected_clients:
                connected_clients.remove(c)
            client_sessions.pop(c, None)
    return broadcaster


async def broadcast_event(event: WebSocketEvent):
    """Broadcast to ALL connected clients (used for global events)."""
    data = event.model_dump(mode="json")
    disconnected = []
    for client in list(connected_clients):
        try:
            await client.send_json(data)
        except Exception:
            disconnected.append(client)
    for c in disconnected:
        if c in connected_clients:
            connected_clients.remove(c)
        client_sessions.pop(c, None)


def get_or_create_orchestrator(session_id: str) -> Orchestrator:
    if session_id not in orchestrators:
        orchestrators[session_id] = Orchestrator()
        orchestrators[session_id].set_event_callback(make_session_broadcaster(session_id))
    return orchestrators[session_id]


def set_active(orch: Orchestrator):
    global active_orchestrator
    active_orchestrator = orch


active_orchestrator.set_event_callback(broadcast_event)


@app.on_event("startup")
async def startup():
    await storage.init_db()
    last = await storage.get_last_active_session()
    if last:
        orch = get_or_create_orchestrator(last["id"])
        await orch.load_session(last["id"])
        set_active(orch)


@app.on_event("shutdown")
async def shutdown():
    for orch in orchestrators.values():
        if orch.session_id:
            orch.paused = True
            await orch.save_state()
    if active_orchestrator.session_id and active_orchestrator.session_id not in orchestrators:
        active_orchestrator.paused = True
        await active_orchestrator.save_state()


# ─── State ───

@app.get("/api/state")
async def get_state():
    return active_orchestrator.get_state()


@app.get("/api/messages")
async def get_messages(offset: int = 0, limit: int = 50):
    """Paginated messages — load older messages on scroll up."""
    orch = active_orchestrator
    total = len(orch.messages)
    # offset=0 means latest, offset=50 means 50 from the end
    start = max(0, total - offset - limit)
    end = max(0, total - offset)
    msgs = orch.messages[start:end]
    return {
        "messages": [m.model_dump(mode="json") for m in msgs],
        "total": total,
        "has_more": start > 0,
    }


@app.get("/api/files")
async def list_project_files():
    """List all files in current session's workspace."""
    ws = active_orchestrator._get_workspace()
    files = []
    if ws.exists():
        for f in sorted(ws.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                rel = str(f.relative_to(ws)).replace("\\", "/")
                files.append({"name": rel, "size": f.stat().st_size})
    return {"files": files, "workspace": str(ws)}


@app.get("/api/files/{filepath:path}")
async def read_project_file(filepath: str):
    """Read a file from workspace."""
    ws = active_orchestrator._get_workspace()
    fp = ws / filepath
    if fp.exists() and fp.is_file():
        return {"name": filepath, "content": fp.read_text(encoding="utf-8")}
    return {"error": "File not found"}


@app.get("/api/preview")
async def get_preview():
    """Combine workspace HTML/CSS/JS files into a single preview page."""
    ws = active_orchestrator._get_workspace()
    if not ws.exists():
        return {"html": "", "files": []}

    html_files = []
    css_files = []
    js_files = []
    for f in sorted(ws.rglob("*")):
        if f.is_file() and ".git" not in f.parts:
            rel = str(f.relative_to(ws)).replace("\\", "/")
            try:
                content = f.read_text(encoding="utf-8")
            except Exception:
                continue
            ext = f.suffix.lower()
            if ext in (".html", ".htm"):
                html_files.append({"name": rel, "content": content})
            elif ext == ".css":
                css_files.append({"name": rel, "content": content})
            elif ext == ".js":
                js_files.append({"name": rel, "content": content})

    if not html_files:
        return {"html": "", "files": [f["name"] for f in css_files + js_files]}

    # Priority: static/ or templates/ HTML first (agent-generated), then root index.html
    main_html = (
        next((h for h in html_files if "static/" in h["name"] and "index" in h["name"].lower()), None)
        or next((h for h in html_files if "templates/" in h["name"]), None)
        or next((h for h in html_files if "static/" in h["name"]), None)
        or next((h for h in html_files if h["name"] == "index.html"), None)
        or html_files[0]
    )
    combined = main_html["content"]

    # Only inject CSS/JS from the same directory or static/ folder
    relevant_css = [c for c in css_files if "static/" in c["name"] or "node_modules" not in c["name"]]
    relevant_js = [j for j in js_files if "static/" in j["name"]]

    # Inject CSS before </head> or at top
    if relevant_css:
        css_block = "\n".join(f'<style>/* {c["name"]} */\n{c["content"]}</style>' for c in relevant_css)
        if "</head>" in combined:
            combined = combined.replace("</head>", f"{css_block}\n</head>")
        else:
            combined = f"{css_block}\n{combined}"

    # Inject JS before </body> or at end
    if relevant_js:
        js_block = "\n".join(f'<script>/* {j["name"]} */\n{j["content"]}</script>' for j in relevant_js)
        if "</body>" in combined:
            combined = combined.replace("</body>", f"{js_block}\n</body>")
        else:
            combined = f"{combined}\n{js_block}"

    all_files = [f["name"] for f in html_files + css_files + js_files]
    return {"html": combined, "files": all_files}


# ─── Sessions ───

@app.get("/api/sessions")
async def list_sessions():
    return await storage.list_sessions()


class NewSessionReq(BaseModel):
    mode: str = "web"
    name: str = ""

@app.post("/api/sessions/new")
async def new_session(req: NewSessionReq):
    orch = Orchestrator()
    orch.set_event_callback(broadcast_event)
    sid = await orch.new_session(mode=req.mode, name=req.name)
    orchestrators[sid] = orch
    set_active(orch)
    await broadcast_event(WebSocketEvent(type="session_changed", payload=active_orchestrator.get_state()))
    return {"session_id": sid}


class SessionIdReq(BaseModel):
    session_id: str

@app.post("/api/sessions/load")
async def load_session(req: SessionIdReq):
    orch = get_or_create_orchestrator(req.session_id)
    if not orch.session_id:
        await orch.load_session(req.session_id)
    set_active(orch)
    await broadcast_event(WebSocketEvent(type="session_changed", payload=active_orchestrator.get_state()))
    return {"ok": True}

class RenameReq(BaseModel):
    session_id: str
    name: str

@app.post("/api/sessions/rename")
async def rename_session(req: RenameReq):
    await storage.rename_session(req.session_id, req.name)
    return {"ok": True}

@app.post("/api/sessions/delete")
async def delete_session(req: SessionIdReq):
    if req.session_id in orchestrators:
        del orchestrators[req.session_id]
    if req.session_id == active_orchestrator.session_id:
        orch = Orchestrator()
        orch.set_event_callback(broadcast_event)
        await orch.new_session(mode=active_orchestrator.mode)
        orchestrators[orch.session_id] = orch
        set_active(orch)
    await storage.delete_session(req.session_id)
    await broadcast_event(WebSocketEvent(type="session_changed", payload=active_orchestrator.get_state()))
    return {"ok": True}


# ─── Pause / Resume ───

@app.post("/api/pause")
async def pause():
    await active_orchestrator.pause()
    return {"state": "paused"}

@app.post("/api/resume")
async def resume():
    await active_orchestrator.resume()
    return {"state": "running"}


# ─── Mode ───

class ModeReq(BaseModel):
    mode: str

@app.post("/api/mode")
async def change_mode(req: ModeReq):
    await active_orchestrator.change_mode(req.mode)
    return {"mode": req.mode}


# ─── GitHub Auto-Manager ───

from backend import github_manager

@app.get("/api/github/status")
async def github_status():
    return await github_manager.full_status()


class ConnectRepoReq(BaseModel):
    clone_url: str
    branch: str = "main"

@app.post("/api/github/connect")
async def github_connect(req: ConnectRepoReq):
    workspace = str(active_orchestrator._get_workspace())
    return await github_manager.connect_existing_repo(clone_url=req.clone_url, branch=req.branch, workspace=workspace)

@app.get("/api/github/repos")
async def github_repos():
    return await github_manager.list_repos()


class AutoPushReq(BaseModel):
    repo_name: str = ""
    description: str = ""
    private: bool = False
    branch: str = "main"
    message: str = ""

@app.post("/api/github/auto-push")
async def github_auto_push(req: AutoPushReq):
    """Auto: create repo if needed → commit → push."""
    return await github_manager.auto_setup_and_push(
        repo_name=req.repo_name, description=req.description,
        private=req.private, branch=req.branch, message=req.message,
    )


class PRReq(BaseModel):
    branch_name: str
    title: str
    body: str = ""
    base: str = "main"

@app.post("/api/github/pr")
async def github_create_pr(req: PRReq):
    return await github_manager.create_branch_and_pr(
        branch_name=req.branch_name, title=req.title, body=req.body, base=req.base,
    )


class MergeReq(BaseModel):
    pr_number: int

@app.post("/api/github/merge")
async def github_merge(req: MergeReq):
    return await github_manager.merge_pr(req.pr_number)


# ─── WebSocket ───

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, session: str = ""):
    """Each browser tab can connect with ?session=ID to watch a specific session."""
    await ws.accept()
    connected_clients.append(ws)

    # Determine which session this tab watches
    my_orch = active_orchestrator
    if session and session in orchestrators:
        my_orch = orchestrators[session]
    elif session:
        my_orch = get_or_create_orchestrator(session)
        if not my_orch.session_id:
            await my_orch.load_session(session)

    client_sessions[ws] = my_orch.session_id or ""
    await ws.send_json({"type": "init", "payload": my_orch.get_state()})

    def get_my_orch():
        sid = client_sessions.get(ws, "")
        if sid and sid in orchestrators:
            return orchestrators[sid]
        return active_orchestrator

    try:
        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                continue
            msg_type = msg.get("type")
            orch = get_my_orch()

            if msg_type == "user_command":
                text = msg.get("payload", {}).get("content", "")
                files = msg.get("payload", {}).get("files", [])
                if text.strip() or files:
                    asyncio.create_task(orch.handle_user_input(text, files))
            elif msg_type == "pause":
                await orch.pause()
            elif msg_type == "resume":
                await orch.resume()
            elif msg_type == "change_mode":
                mode = msg.get("payload", {}).get("mode", "web")
                await orch.change_mode(mode)
            elif msg_type == "new_session":
                mode = msg.get("payload", {}).get("mode", "web")
                name = msg.get("payload", {}).get("name", "")
                new_orch = Orchestrator()
                new_sid = await new_orch.new_session(mode=mode, name=name)
                new_orch.set_event_callback(make_session_broadcaster(new_sid))
                orchestrators[new_sid] = new_orch
                set_active(new_orch)
                # This tab now watches the new session
                client_sessions[ws] = new_sid
                await ws.send_json({"type": "session_changed", "payload": new_orch.get_state()})
            elif msg_type == "load_session":
                load_sid = msg.get("payload", {}).get("session_id", "")
                load_orch = get_or_create_orchestrator(load_sid)
                if not load_orch.session_id:
                    await load_orch.load_session(load_sid)
                set_active(load_orch)
                # This tab now watches the loaded session
                client_sessions[ws] = load_sid
                await ws.send_json({"type": "session_changed", "payload": load_orch.get_state()})

    except WebSocketDisconnect:
        connected_clients.remove(ws)
        client_sessions.pop(ws, None)
    except Exception:
        if ws in connected_clients:
            connected_clients.remove(ws)
        client_sessions.pop(ws, None)


# ─── File upload ───

@app.post("/api/upload")
async def upload_files(files: list[UploadFile] = File(...)):
    results = []
    for f in files:
        ext = Path(f.filename).suffix
        file_id = str(uuid.uuid4())[:8]
        save_path = UPLOAD_DIR / f"{file_id}{ext}"
        content = await f.read()
        save_path.write_bytes(content)
        preview = None
        if f.content_type and f.content_type.startswith("image/"):
            b64 = base64.b64encode(content).decode()
            preview = f"data:{f.content_type};base64,{b64}"
        results.append({"id": file_id, "name": f.filename, "size": len(content), "type": f.content_type, "path": str(save_path), "preview": preview})
    return results


# ─── Static files ───

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/static", StaticFiles(directory="frontend/src"), name="static")

@app.get("/")
async def serve_frontend():
    return FileResponse("frontend/src/index.html")
