from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader

from backend.rag import DEFAULT_GEMINI_MODEL, CollegeRAG

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

load_dotenv(BASE_DIR / "backend" / ".env")

app = FastAPI(title="GEHU Dehradun AI Chatbot", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

rag = CollegeRAG()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list)
    api_key: str | None = None


class KnowledgeCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="General", max_length=80)
    content: str = Field(..., min_length=5)
    source: str = Field(default="Admin Entry", max_length=200)


class UrlIngestRequest(BaseModel):
    url: str = Field(..., min_length=8)
    category: str = Field(default="Web Page", max_length=80)
    title: str | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "college": "Graphic Era Hill University (GEHU), Dehradun - Clement Town",
        "total_entries": len(rag.entries),
        "gemini_configured": bool((os.getenv("GEMINI_API_KEY") or "").strip()),
        "model": DEFAULT_GEMINI_MODEL,
    }


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, Any]:
    history = [{"role": m.role, "content": m.content} for m in payload.history]
    return rag.answer(payload.message, history=history, api_key=payload.api_key)


@app.get("/api/knowledge")
def list_knowledge() -> dict[str, Any]:
    return {"entries": rag.entries, "total": len(rag.entries)}


@app.get("/api/pyqs")
def search_pyqs(q: str = "", limit: int = 20) -> dict[str, Any]:
    items = rag.search_pyqs(q, limit=min(limit, 100)) if q.strip() else rag.pyqs[: min(limit, 100)]
    return {"items": items, "total_archive": len(rag.pyqs)}


@app.get("/api/pyqs/tree")
def pyqs_tree() -> dict[str, Any]:
    tree: dict[str, dict[str, dict[str, list[dict[str, str]]]]] = {}
    for item in rag.pyqs:
        c = item["course"]
        b = item.get("branch", "")
        s = f"{b} · {item['semester']}" if b else item["semester"]
        subj = item["subject"]
        tree.setdefault(c, {}).setdefault(s, {}).setdefault(subj, []).append(
            {"file_name": item["file_name"], "url": item["url"]}
        )
    return {"tree": tree, "total": len(rag.pyqs)}


@app.post("/api/knowledge")
def add_knowledge(payload: KnowledgeCreate) -> dict[str, Any]:
    added = rag.add_entry(
        title=payload.title,
        category=payload.category,
        content=payload.content,
        source=payload.source,
    )
    return {"added": added, "total": len(rag.entries)}


@app.delete("/api/knowledge/{entry_id}")
def delete_knowledge(entry_id: str) -> dict[str, Any]:
    deleted = rag.delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"deleted": entry_id, "total": len(rag.entries)}


@app.post("/api/upload")
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form("Uploaded Document"),
) -> dict[str, Any]:
    filename = file.filename or "document.txt"
    ext = Path(filename).suffix.lower()
    raw = await file.read()

    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    text = ""
    if ext == ".pdf":
        from io import BytesIO

        reader = PdfReader(BytesIO(raw))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    elif ext in {".txt", ".md"}:
        text = raw.decode("utf-8", errors="ignore").strip()
    elif ext == ".json":
        try:
            parsed = json.loads(raw.decode("utf-8", errors="ignore"))
            if isinstance(parsed, list):
                added_all = []
                for item in parsed:
                    if isinstance(item, dict) and item.get("content"):
                        added_all.extend(
                            rag.add_entry(
                                title=str(item.get("title") or filename),
                                category=str(item.get("category") or category),
                                content=str(item["content"]),
                                source=str(item.get("source") or filename),
                            )
                        )
                return {"added_count": len(added_all), "total": len(rag.entries)}
            text = json.dumps(parsed, indent=2)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc
    else:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Upload PDF, TXT, MD, or JSON.",
        )

    if not text:
        raise HTTPException(status_code=400, detail="No readable text found in file")

    added = rag.add_entry(
        title=Path(filename).stem,
        category=category,
        content=text,
        source=f"Uploaded: {filename}",
    )
    return {"added_count": len(added), "total": len(rag.entries)}


@app.post("/api/ingest-url")
async def ingest_url(payload: UrlIngestRequest) -> dict[str, Any]:
    url = payload.url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "GEHU-Campus-Bot/1.0"})
            resp.raise_for_status()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to fetch URL: {exc}") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()

    page_title = payload.title or (soup.title.string.strip() if soup.title and soup.title.string else url)
    text = " ".join(soup.get_text(separator=" ").split())
    if len(text) < 40:
        raise HTTPException(status_code=400, detail="Not enough readable text extracted from URL")

    added = rag.add_entry(
        title=page_title[:180],
        category=payload.category,
        content=text[:15000],
        source=url,
    )
    return {"added_count": len(added), "title": page_title, "total": len(rag.entries)}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / "index.html"))
