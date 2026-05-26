"""SNS Auto-Poster — Standalone web app for scheduling and posting to multiple platforms."""
import asyncio
import json
import uuid
import os
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import aiosqlite
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger

load_dotenv(Path(__file__).parent / ".env")

from platforms import ALL_PLATFORMS, get_configured_platforms

app = FastAPI(title="SNS Auto-Poster")
scheduler = AsyncIOScheduler()
DB_PATH = Path(__file__).parent / "data" / "posts.db"
MEDIA_DIR = Path(__file__).parent / "media"
MEDIA_DIR.mkdir(exist_ok=True)


async def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                text TEXT,
                media TEXT DEFAULT '[]',
                platforms TEXT DEFAULT '[]',
                scheduled_at TEXT,
                status TEXT DEFAULT 'scheduled',
                results TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await db.commit()


@app.on_event("startup")
async def startup():
    await init_db()
    scheduler.start()
    # Restore scheduled posts
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM posts WHERE status = 'scheduled' AND scheduled_at > ?", (datetime.now().isoformat(),)) as cur:
            for row in await cur.fetchall():
                schedule_post_job(dict(row))


def schedule_post_job(post: dict):
    scheduled_at = datetime.fromisoformat(post["scheduled_at"])
    if scheduled_at <= datetime.now():
        asyncio.create_task(execute_post(post["id"]))
    else:
        scheduler.add_job(
            execute_post, trigger=DateTrigger(run_date=scheduled_at),
            args=[post["id"]], id=post["id"], replace_existing=True,
        )


async def execute_post(post_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return
            post = dict(row)

    platforms = json.loads(post["platforms"])
    media = json.loads(post["media"])
    results = {}

    for platform_name in platforms:
        platform = ALL_PLATFORMS.get(platform_name)
        if platform and platform.is_configured():
            result = await platform.post(post["text"], media if media else None)
            results[platform_name] = result
        else:
            results[platform_name] = {"success": False, "error": f"{platform_name} not configured"}

    all_success = all(r.get("success") for r in results.values())
    status = "posted" if all_success else "partial" if any(r.get("success") for r in results.values()) else "failed"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE posts SET status = ?, results = ? WHERE id = ?",
            (status, json.dumps(results, ensure_ascii=False), post_id),
        )
        await db.commit()


# ─── API ───

class PostReq(BaseModel):
    text: str
    platforms: list[str] = ["demo"]
    scheduled_at: str = ""  # ISO format, empty = post now
    media: list[str] = []

@app.post("/api/post")
async def create_post(req: PostReq):
    post_id = str(uuid.uuid4())[:8]
    scheduled = req.scheduled_at or datetime.now().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO posts (id, text, media, platforms, scheduled_at, status) VALUES (?, ?, ?, ?, ?, ?)",
            (post_id, req.text, json.dumps(req.media), json.dumps(req.platforms), scheduled, "scheduled"),
        )
        await db.commit()

    post = {"id": post_id, "text": req.text, "media": req.media, "platforms": req.platforms, "scheduled_at": scheduled}

    if not req.scheduled_at:
        await execute_post(post_id)
    else:
        schedule_post_job(post)

    return {"id": post_id, "status": "scheduled" if req.scheduled_at else "posting"}


@app.get("/api/posts")
async def list_posts():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM posts ORDER BY created_at DESC LIMIT 50") as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


@app.delete("/api/posts/{post_id}")
async def delete_post(post_id: str):
    try:
        scheduler.remove_job(post_id)
    except Exception:
        pass
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        await db.commit()
    return {"ok": True}


@app.get("/api/platforms")
async def list_platforms():
    return {k: {"name": k, "configured": v.is_configured()} for k, v in ALL_PLATFORMS.items()}


@app.post("/api/upload")
async def upload_media(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix
    file_id = str(uuid.uuid4())[:8]
    save_path = MEDIA_DIR / f"{file_id}{ext}"
    content = await file.read()
    save_path.write_bytes(content)
    return {"path": str(save_path), "name": file.filename}


# ─── Frontend ───

@app.get("/", response_class=HTMLResponse)
async def frontend():
    return """<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>SNS Auto-Poster</title>
<style>
*{margin:0;padding:0;box-sizing:border-box} body{font-family:'Segoe UI',system-ui,sans-serif;background:#0a0a0f;color:#e0e0e0;max-width:800px;margin:0 auto;padding:20px}
h1{font-size:20px;margin-bottom:20px;display:flex;align-items:center;gap:8px}
.card{background:#111118;border:1px solid #2a2a35;border-radius:10px;padding:16px;margin-bottom:12px}
label{display:block;font-size:12px;color:#888;margin-bottom:4px;margin-top:12px}
textarea,input,select{width:100%;background:#1a1a24;border:1px solid #2a2a35;border-radius:6px;padding:10px;color:#e0e0e0;font-size:13px;outline:none;font-family:inherit}
textarea{min-height:100px;resize:vertical}
textarea:focus,input:focus{border-color:#3b82f6}
.platforms{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.plat-btn{padding:6px 14px;border-radius:6px;border:1px solid #2a2a35;background:#1a1a24;color:#888;cursor:pointer;font-size:12px}
.plat-btn.selected{background:#3b82f6;color:#fff;border-color:#3b82f6}
.plat-btn.disabled{opacity:.4;cursor:not-allowed}
.btn-row{display:flex;gap:8px;margin-top:16px}
button.primary{background:#3b82f6;color:#fff;border:none;border-radius:8px;padding:10px 24px;font-size:13px;font-weight:600;cursor:pointer}
button.schedule{background:#8b5cf6;color:#fff;border:none;border-radius:8px;padding:10px 24px;font-size:13px;font-weight:600;cursor:pointer}
button:hover{opacity:.9}
.post-list h2{font-size:14px;color:#888;margin:20px 0 10px}
.post-item{background:#111118;border:1px solid #2a2a35;border-radius:8px;padding:12px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:flex-start}
.post-item .text{font-size:12px;flex:1;margin-right:12px;white-space:pre-wrap}
.post-item .meta{font-size:10px;color:#888;margin-top:4px}
.badge{font-size:9px;padding:2px 8px;border-radius:3px;font-weight:600}
.badge.posted{background:#14532d;color:#4ade80} .badge.scheduled{background:#1e3a5f;color:#60a5fa}
.badge.failed{background:#451a03;color:#fb923c} .badge.partial{background:#422006;color:#fbbf24}
.del-btn{color:#555;cursor:pointer;font-size:16px;padding:4px} .del-btn:hover{color:#ef4444}
.results{font-size:10px;color:#666;margin-top:4px}
</style></head><body>
<h1>📢 SNS Auto-Poster</h1>
<div class="card">
  <label>내용</label>
  <textarea id="text" placeholder="포스팅할 내용을 입력하세요..."></textarea>
  <label>플랫폼 선택</label>
  <div class="platforms" id="platforms"></div>
  <label>예약 시간 (비우면 즉시 포스팅)</label>
  <input type="datetime-local" id="schedule-time">
  <div class="btn-row">
    <button class="primary" onclick="postNow()">지금 포스팅</button>
    <button class="schedule" onclick="schedulePost()">예약 포스팅</button>
  </div>
</div>
<div class="post-list"><h2>포스팅 히스토리</h2><div id="posts"></div></div>
<script>
let selectedPlatforms = new Set(["demo"]);
async function init(){
  const r=await fetch("/api/platforms");const p=await r.json();
  const c=document.getElementById("platforms");
  c.innerHTML=Object.entries(p).map(([k,v])=>`<div class="plat-btn ${v.configured?"":"disabled"} ${selectedPlatforms.has(k)?"selected":""}" onclick="togglePlat(this,'${k}',${v.configured})">${k}</div>`).join("");
  loadPosts();
}
function togglePlat(el,name,configured){if(!configured)return;if(selectedPlatforms.has(name)){selectedPlatforms.delete(name);el.classList.remove("selected")}else{selectedPlatforms.add(name);el.classList.add("selected")}}
async function postNow(){
  const text=document.getElementById("text").value;if(!text)return;
  await fetch("/api/post",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text,platforms:[...selectedPlatforms]})});
  document.getElementById("text").value="";setTimeout(loadPosts,1500);
}
async function schedulePost(){
  const text=document.getElementById("text").value;const time=document.getElementById("schedule-time").value;
  if(!text||!time)return alert("내용과 시간을 입력하세요");
  await fetch("/api/post",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text,platforms:[...selectedPlatforms],scheduled_at:new Date(time).toISOString()})});
  document.getElementById("text").value="";loadPosts();
}
async function loadPosts(){
  const r=await fetch("/api/posts");const posts=await r.json();
  document.getElementById("posts").innerHTML=posts.map(p=>{
    const res=JSON.parse(p.results||"{}");const resText=Object.entries(res).map(([k,v])=>`${k}: ${v.success?"✅":"❌ "+v.error}`).join(" | ");
    const plats=JSON.parse(p.platforms||"[]").join(", ");
    const time=p.scheduled_at?new Date(p.scheduled_at).toLocaleString("ko-KR"):"즉시";
    return`<div class="post-item"><div><div class="text">${p.text}</div><div class="meta">${plats} · ${time}</div>${resText?`<div class="results">${resText}</div>`:""}</div><div style="display:flex;align-items:center;gap:8px"><span class="badge ${p.status}">${p.status}</span><span class="del-btn" onclick="delPost('${p.id}')">&times;</span></div></div>`
  }).join("")||"<p style='color:#555;font-size:12px;text-align:center;padding:20px'>아직 포스팅 없음</p>";
}
async function delPost(id){await fetch("/api/posts/"+id,{method:"DELETE"});loadPosts()}
init();
</script></body></html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
