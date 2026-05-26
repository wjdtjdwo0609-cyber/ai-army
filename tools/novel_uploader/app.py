"""Web Novel Auto-Uploader — Standalone web app for uploading chapters to multiple platforms."""
import asyncio
import json
import uuid
import os
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import aiosqlite

load_dotenv(Path(__file__).parent / ".env")

from uploaders import ALL_UPLOADERS, get_configured_uploaders

app = FastAPI(title="Novel Auto-Uploader")
DB_PATH = Path(__file__).parent / "data" / "novels.db"


async def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS chapters (
                id TEXT PRIMARY KEY,
                novel_id TEXT DEFAULT '',
                title TEXT,
                content TEXT,
                platforms TEXT DEFAULT '[]',
                status TEXT DEFAULT 'pending',
                results TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await db.commit()


@app.on_event("startup")
async def startup():
    await init_db()


async def execute_upload(chapter_id: str):
    """Upload a chapter to all selected platforms."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM chapters WHERE id = ?", (chapter_id,)) as cur:
            row = await cur.fetchone()
            if not row:
                return
            chapter = dict(row)

    platforms = json.loads(chapter["platforms"])
    results = {}

    try:
        from playwright.async_api import async_playwright
        from stealth import stealth_page

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                locale="ko-KR",
            )

            for platform_name in platforms:
                uploader = ALL_UPLOADERS.get(platform_name)
                if not uploader:
                    results[platform_name] = {"success": False, "error": "Unknown platform"}
                    continue

                page = await context.new_page()
                await stealth_page(page)

                try:
                    logged_in = await uploader.login(page)
                    if not logged_in:
                        results[platform_name] = {"success": False, "error": "Login failed"}
                        continue

                    result = await uploader.upload_chapter(
                        page, chapter["novel_id"], chapter["title"], chapter["content"]
                    )
                    results[platform_name] = result
                except Exception as e:
                    results[platform_name] = {"success": False, "error": str(e)}
                finally:
                    await page.close()

            await browser.close()

    except ImportError:
        for pn in platforms:
            if pn == "demo":
                uploader = ALL_UPLOADERS["demo"]
                results["demo"] = await uploader.upload_chapter(None, chapter["novel_id"], chapter["title"], chapter["content"])
            else:
                results[pn] = {"success": False, "error": "playwright not installed. Run: pip install playwright && playwright install chromium"}

    all_ok = all(r.get("success") for r in results.values())
    status = "uploaded" if all_ok else "partial" if any(r.get("success") for r in results.values()) else "failed"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE chapters SET status = ?, results = ? WHERE id = ?",
            (status, json.dumps(results, ensure_ascii=False), chapter_id),
        )
        await db.commit()


# ─── API ───

class ChapterReq(BaseModel):
    novel_id: str = ""
    title: str
    content: str
    platforms: list[str] = ["demo"]

@app.post("/api/upload")
async def upload_chapter(req: ChapterReq):
    chapter_id = str(uuid.uuid4())[:8]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO chapters (id, novel_id, title, content, platforms, status) VALUES (?, ?, ?, ?, ?, 'uploading')",
            (chapter_id, req.novel_id, req.title, req.content, json.dumps(req.platforms)),
        )
        await db.commit()
    asyncio.create_task(execute_upload(chapter_id))
    return {"id": chapter_id, "status": "uploading"}


class BulkReq(BaseModel):
    novel_id: str = ""
    chapters: list[dict]  # [{"title": "1화", "content": "..."}, ...]
    platforms: list[str] = ["demo"]
    delay_seconds: int = 60  # Delay between uploads to avoid detection

@app.post("/api/upload/bulk")
async def upload_bulk(req: BulkReq):
    ids = []
    for ch in req.chapters:
        chapter_id = str(uuid.uuid4())[:8]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO chapters (id, novel_id, title, content, platforms, status) VALUES (?, ?, ?, ?, ?, 'queued')",
                (chapter_id, req.novel_id, ch["title"], ch["content"], json.dumps(req.platforms)),
            )
            await db.commit()
        ids.append(chapter_id)

    asyncio.create_task(bulk_upload_worker(ids, req.delay_seconds))
    return {"ids": ids, "count": len(ids), "delay": req.delay_seconds}


async def bulk_upload_worker(chapter_ids: list[str], delay: int):
    for i, cid in enumerate(chapter_ids):
        if i > 0:
            await asyncio.sleep(delay)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE chapters SET status = 'uploading' WHERE id = ?", (cid,))
            await db.commit()
        await execute_upload(cid)


@app.get("/api/chapters")
async def list_chapters():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id, novel_id, title, platforms, status, results, created_at FROM chapters ORDER BY created_at DESC LIMIT 50") as cur:
            return [dict(r) for r in await cur.fetchall()]


@app.delete("/api/chapters/{chapter_id}")
async def delete_chapter(chapter_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM chapters WHERE id = ?", (chapter_id,))
        await db.commit()
    return {"ok": True}


@app.get("/api/uploaders")
async def list_uploaders():
    return {k: {"name": v.name, "risk": v.risk_level, "configured": k in get_configured_uploaders()} for k, v in ALL_UPLOADERS.items()}


# ─── Frontend ───

@app.get("/", response_class=HTMLResponse)
async def frontend():
    return """<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Novel Auto-Uploader</title>
<style>
*{margin:0;padding:0;box-sizing:border-box} body{font-family:'Segoe UI',system-ui,sans-serif;background:#0a0a0f;color:#e0e0e0;max-width:900px;margin:0 auto;padding:20px}
h1{font-size:20px;margin-bottom:20px}
.tabs{display:flex;gap:4px;margin-bottom:16px} .tab{padding:8px 16px;border-radius:6px;border:1px solid #2a2a35;background:#111118;color:#888;cursor:pointer;font-size:12px} .tab.active{background:#8b5cf6;color:#fff;border-color:#8b5cf6}
.card{background:#111118;border:1px solid #2a2a35;border-radius:10px;padding:16px;margin-bottom:12px}
label{display:block;font-size:12px;color:#888;margin-bottom:4px;margin-top:12px}
input,textarea,select{width:100%;background:#1a1a24;border:1px solid #2a2a35;border-radius:6px;padding:10px;color:#e0e0e0;font-size:13px;outline:none;font-family:inherit}
textarea{min-height:200px;resize:vertical} textarea:focus,input:focus{border-color:#8b5cf6}
.platforms{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.plat-btn{padding:6px 14px;border-radius:6px;border:1px solid #2a2a35;background:#1a1a24;color:#888;cursor:pointer;font-size:12px;display:flex;align-items:center;gap:4px}
.plat-btn.selected{background:#8b5cf6;color:#fff;border-color:#8b5cf6}
.plat-btn .risk{font-size:8px;padding:1px 4px;border-radius:2px}
.risk.low{background:#14532d;color:#4ade80} .risk.medium{background:#422006;color:#fbbf24} .risk.high{background:#451a03;color:#fb923c} .risk.none{background:#1e3a5f;color:#60a5fa}
button.primary{background:#8b5cf6;color:#fff;border:none;border-radius:8px;padding:10px 24px;font-size:13px;font-weight:600;cursor:pointer;margin-top:16px}
button:hover{opacity:.9}
.chapter-item{background:#111118;border:1px solid #2a2a35;border-radius:8px;padding:10px;margin-bottom:6px;display:flex;justify-content:space-between;align-items:center}
.chapter-item .info{flex:1} .chapter-item .title{font-size:12px;font-weight:600} .chapter-item .meta{font-size:10px;color:#888;margin-top:2px}
.badge{font-size:9px;padding:2px 8px;border-radius:3px;font-weight:600}
.badge.uploaded{background:#14532d;color:#4ade80} .badge.uploading{background:#1e3a5f;color:#60a5fa}
.badge.queued{background:#333;color:#aaa} .badge.failed{background:#451a03;color:#fb923c} .badge.partial{background:#422006;color:#fbbf24}
.del-btn{color:#555;cursor:pointer;font-size:16px;padding:4px} .del-btn:hover{color:#ef4444}
.bulk-area{margin-top:12px} .bulk-area textarea{min-height:300px}
.help{font-size:10px;color:#555;margin-top:4px}
#panel-single,#panel-bulk{display:none} #panel-single.active,#panel-bulk.active{display:block}
</style></head><body>
<h1>📚 Novel Auto-Uploader</h1>
<div class="tabs">
  <div class="tab active" onclick="switchTab('single')">단일 업로드</div>
  <div class="tab" onclick="switchTab('bulk')">일괄 업로드</div>
</div>

<div id="panel-single" class="active">
  <div class="card">
    <label>작품 ID (플랫폼 URL에서 확인)</label>
    <input id="novel-id" placeholder="예: 12345">
    <label>회차 제목</label>
    <input id="ch-title" placeholder="예: 1화 - 시작">
    <label>내용</label>
    <textarea id="ch-content" placeholder="소설 내용을 붙여넣으세요..."></textarea>
    <label>플랫폼</label>
    <div class="platforms" id="platforms"></div>
    <button class="primary" onclick="uploadSingle()">업로드</button>
  </div>
</div>

<div id="panel-bulk">
  <div class="card">
    <label>작품 ID</label>
    <input id="bulk-novel-id" placeholder="예: 12345">
    <label>회차들 (JSON 형식)</label>
    <textarea id="bulk-chapters" placeholder='[
  {"title": "1화 - 시작", "content": "첫 번째 화 내용..."},
  {"title": "2화 - 전개", "content": "두 번째 화 내용..."}
]'></textarea>
    <div class="help">각 회차 사이 업로드 간격: <input id="bulk-delay" type="number" value="60" style="width:60px;display:inline;padding:4px">초</div>
    <label>플랫폼</label>
    <div class="platforms" id="bulk-platforms"></div>
    <button class="primary" onclick="uploadBulk()">일괄 업로드</button>
  </div>
</div>

<h2 style="font-size:14px;color:#888;margin:20px 0 10px">업로드 히스토리</h2>
<div id="chapters"></div>

<script>
let selPlat=new Set(["demo"]);
function switchTab(t){document.querySelectorAll(".tab").forEach((el,i)=>el.classList.toggle("active",["single","bulk"][i]===t));document.getElementById("panel-single").classList.toggle("active",t==="single");document.getElementById("panel-bulk").classList.toggle("active",t==="bulk")}
async function init(){
  const r=await fetch("/api/uploaders");const u=await r.json();
  ["platforms","bulk-platforms"].forEach(id=>{
    document.getElementById(id).innerHTML=Object.entries(u).map(([k,v])=>`<div class="plat-btn ${selPlat.has(k)?"selected":""}" onclick="togPlat(this,'${k}')"><span class="risk ${v.risk}">${v.risk}</span>${v.name}</div>`).join("");
  });
  loadChapters();
}
function togPlat(el,name){if(selPlat.has(name)){selPlat.delete(name);el.classList.remove("selected")}else{selPlat.add(name);el.classList.add("selected")}}
async function uploadSingle(){
  const nid=document.getElementById("novel-id").value,title=document.getElementById("ch-title").value,content=document.getElementById("ch-content").value;
  if(!title||!content)return alert("제목과 내용을 입력하세요");
  await fetch("/api/upload",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({novel_id:nid,title,content,platforms:[...selPlat]})});
  document.getElementById("ch-title").value="";document.getElementById("ch-content").value="";
  setTimeout(loadChapters,2000);
}
async function uploadBulk(){
  const nid=document.getElementById("bulk-novel-id").value,delay=parseInt(document.getElementById("bulk-delay").value)||60;
  let chapters;try{chapters=JSON.parse(document.getElementById("bulk-chapters").value)}catch(e){return alert("JSON 형식이 올바르지 않습니다")}
  await fetch("/api/upload/bulk",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({novel_id:nid,chapters,platforms:[...selPlat],delay_seconds:delay})});
  setTimeout(loadChapters,2000);
}
async function loadChapters(){
  const r=await fetch("/api/chapters");const chs=await r.json();
  document.getElementById("chapters").innerHTML=chs.map(c=>{
    const plats=JSON.parse(c.platforms||"[]").join(", ");
    const res=JSON.parse(c.results||"{}");const resText=Object.entries(res).map(([k,v])=>`${k}: ${v.success?"✅":"❌"}`).join(" ");
    return`<div class="chapter-item"><div class="info"><div class="title">${c.title}</div><div class="meta">${plats} · ${resText||"대기 중"}</div></div><div style="display:flex;align-items:center;gap:8px"><span class="badge ${c.status}">${c.status}</span><span class="del-btn" onclick="delCh('${c.id}')">&times;</span></div></div>`
  }).join("")||"<p style='color:#555;font-size:12px;text-align:center;padding:20px'>업로드 히스토리 없음</p>";
}
async function delCh(id){await fetch("/api/chapters/"+id,{method:"DELETE"});loadChapters()}
init();setInterval(loadChapters,5000);
</script></body></html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
