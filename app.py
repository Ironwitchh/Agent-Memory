"""Agent Memory — a private, local second brain for you and your AI agents."""
import io, os, re, sqlite3, time

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

DB = os.environ.get("MEMORY_DB", "memory.db")
HERE = os.path.dirname(os.path.abspath(__file__))
CHUNK = 900  # characters per searchable chunk

DEFAULTS = {
    "base_url": os.environ.get("MEMORY_LLM_URL", "http://localhost:11434/v1"),  # Ollama
    "api_key": os.environ.get("MEMORY_LLM_KEY", ""),
    "model": os.environ.get("MEMORY_LLM_MODEL", "llama3.2"),
}


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, title TEXT, source TEXT, tags TEXT, content TEXT, created REAL);
    CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(text, memory_id UNINDEXED, tokenize='unicode61 remove_diacritics 2');
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
    """)


def setting(k):
    with db() as c:
        r = c.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return r["v"] if r else DEFAULTS[k]


def split(text):
    """Split on paragraphs, packing them into ~CHUNK-sized pieces."""
    out, cur = [], ""
    for p in re.split(r"\n\s*\n", text):
        p = p.strip()
        if not p:
            continue
        while len(p) > CHUNK:
            out.append(p[:CHUNK]); p = p[CHUNK:]
        if len(cur) + len(p) > CHUNK and cur:
            out.append(cur); cur = ""
        cur = (cur + "\n\n" + p).strip()
    if cur:
        out.append(cur)
    return out


def remember(title, content, source="note", tags=""):
    with db() as c:
        mid = c.execute("INSERT INTO memories(title,source,tags,content,created) VALUES(?,?,?,?,?)",
                        (title, source, tags, content, time.time())).lastrowid
        c.executemany("INSERT INTO chunks(text,memory_id) VALUES(?,?)",
                      [(f"{title}\n{tags}\n{ch}", mid) for ch in split(content)])
    return mid


def search(q, k=8):
    words = re.findall(r"\w{2,}", q.lower())
    if not words:
        return []
    fts = " OR ".join(f'"{w}"*' for w in words)
    with db() as c:
        rows = c.execute("""SELECT chunks.text, chunks.memory_id, m.title, m.source, bm25(chunks) AS score
                            FROM chunks JOIN memories m ON m.id = chunks.memory_id
                            WHERE chunks MATCH ? ORDER BY score LIMIT ?""", (fts, k)).fetchall()
    return [dict(r) for r in rows]


app = FastAPI(title="Agent Memory")


class Note(BaseModel):
    title: str = ""
    content: str
    tags: str = ""


class Question(BaseModel):
    question: str


class Settings(BaseModel):
    base_url: str
    api_key: str = ""
    model: str


@app.post("/api/memories")
def add(n: Note):
    title = n.title or n.content.strip().split("\n")[0][:60]
    return {"id": remember(title, n.content, "note", n.tags)}


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    done = []
    for f in files:
        raw = await f.read()
        name = f.filename or "file"
        if name.lower().endswith(".pdf"):
            from pypdf import PdfReader
            text = "\n\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
        else:
            text = raw.decode("utf-8", errors="ignore")
        if text.strip():
            done.append({"id": remember(name, text, "file"), "name": name})
    return done


@app.get("/api/memories")
def list_memories(q: str = ""):
    with db() as c:
        if q:
            ids = list(dict.fromkeys(r["memory_id"] for r in search(q, 50)))
            rows = [c.execute("SELECT * FROM memories WHERE id=?", (i,)).fetchone() for i in ids]
        else:
            rows = c.execute("SELECT * FROM memories ORDER BY id DESC LIMIT 200").fetchall()
    return [{**dict(r), "content": r["content"][:300]} for r in rows if r]


@app.get("/api/memories/{mid}")
def get(mid: int):
    with db() as c:
        r = c.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone()
    if not r:
        raise HTTPException(404)
    return dict(r)


@app.delete("/api/memories/{mid}")
def forget(mid: int):
    with db() as c:
        c.execute("DELETE FROM memories WHERE id=?", (mid,))
        c.execute("DELETE FROM chunks WHERE memory_id=?", (mid,))
    return {"ok": True}


@app.get("/api/search")
def api_search(q: str, k: int = 8):
    """Plain retrieval endpoint — other agents (e.g. AgentHub) can call this."""
    return search(q, k)


@app.post("/api/ask")
async def ask(qn: Question):
    hits = search(qn.question)
    if not hits:
        return {"answer": "I couldn't find anything about that in your memory yet.", "sources": []}
    ctx = "\n\n".join(f"[{i+1}] ({h['title']})\n{h['text']}" for i, h in enumerate(hits))
    msgs = [
        {"role": "system", "content": "You answer using ONLY the user's saved memories below. Cite sources like [1]. "
                                      "If the memories don't contain the answer, say so. Reply in the user's language."},
        {"role": "user", "content": f"Memories:\n{ctx}\n\nQuestion: {qn.question}"},
    ]
    key = setting("api_key")
    try:
        async with httpx.AsyncClient(timeout=300) as h:
            r = await h.post(setting("base_url").rstrip("/") + "/chat/completions",
                             headers={"Authorization": f"Bearer {key}"} if key else {},
                             json={"model": setting("model"), "messages": msgs})
            r.raise_for_status()
            answer = r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        raise HTTPException(502, f"AI model error: {e}. Check Settings — search still works without a model.")
    return {"answer": answer, "sources": [{"n": i + 1, "id": h["memory_id"], "title": h["title"]} for i, h in enumerate(hits)]}


@app.get("/api/settings")
def get_settings():
    k = setting("api_key")
    return {"base_url": setting("base_url"), "model": setting("model"), "api_key": "••••" + k[-4:] if k else ""}


@app.put("/api/settings")
def put_settings(s: Settings):
    d = s.model_dump()
    if d["api_key"].startswith("••••"):
        d.pop("api_key")
    with db() as c:
        c.executemany("INSERT OR REPLACE INTO settings(k,v) VALUES(?,?)", d.items())
    return {"ok": True}


@app.get("/api/stats")
def stats():
    with db() as c:
        return {"memories": c.execute("SELECT count(*) FROM memories").fetchone()[0],
                "chunks": c.execute("SELECT count(*) FROM chunks").fetchone()[0]}


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))
