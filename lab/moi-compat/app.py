"""Small MOI protocol adapter for isolated Merak validation, NOT original MOI.

Uses real text/PDF/DOCX extraction and Ollama embeddings. No OCR, remote URL
ingestion, vendor model endpoint, or simulated vectors. One process per PVC.
"""
import asyncio
import hmac
import io
import json
import os
from pathlib import Path
import time
import uuid
import zipfile

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

DATA = Path(os.environ.get("DATA_DIR", "/data"))
DATA.mkdir(parents=True, exist_ok=True)
MOI_KEY = os.environ["MOI_KEY"]
EMBED_KEY = os.environ["EMBEDDING_API_KEY"]
OLLAMA = os.environ.get("OLLAMA_URL", "http://merak-embedder:11434")
MODEL = os.environ.get("EMBEDDING_MODEL", "nomic-embed-text")
MAX_SIZE = 10 * 1024 * 1024
app = FastAPI(title="Merak lab MOI-compatible pipeline (not original MOI)")
gate = asyncio.Semaphore(1)


def moi_auth(moi_key: str = Header(default="", alias="moi-key")):
    if not hmac.compare_digest(moi_key, MOI_KEY):
        raise HTTPException(401, "Invalid pipeline credential")


def embed_auth(authorization: str = Header(default="")):
    if not hmac.compare_digest(authorization, "Bearer " + EMBED_KEY):
        raise HTTPException(401, "Invalid embedding credential")


def uid(value):
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(404, "Unknown artifact") from None


def state_path(job):
    return DATA / (uid(job) + ".json")


def save(job, state):
    p = state_path(job)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False))
    tmp.replace(p)


def extract(name, raw):
    ext = Path(name).suffix.lower()
    if ext in {".txt", ".md"}:
        return raw.decode("utf-8-sig")
    if ext in {".docx"}:
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist()) > 1024 or sum(i.file_size for i in z.infolist()) > 32 * 1024 * 1024:
                raise ValueError("DOCX exceeds uncompressed size limit")
        doc = Document(io.BytesIO(raw))
        return "\n".join([p.text for p in doc.paragraphs] + [" | ".join(c.text for c in r.cells) for t in doc.tables for r in t.rows])
    if ext == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted or len(pdf.pages) > 100:
            raise ValueError("Encrypted PDF or more than 100 pages is unsupported")
        return "\n".join(p.extract_text() or "" for p in pdf.pages)
    raise ValueError("Supported formats: UTF-8 TXT/MD, text PDF, DOCX; OCR is unavailable")


def chunks(text):
    text = text.strip()
    if not text:
        raise ValueError("No extractable text; scanned documents require OCR")
    if len(text) > 100_000:
        raise ValueError("Extracted text exceeds lab limit")
    return [text[i:i + 800] for i in range(0, len(text), 700)]


async def vectors(texts, purpose):
    prefix = "search_document: " if purpose == "document" else "search_query: "
    async with httpx.AsyncClient(timeout=180) as client:
        r = await client.post(OLLAMA + "/api/embed", json={"model": MODEL, "input": [prefix + s for s in texts], "truncate": False})
        r.raise_for_status()
        result = r.json()
    output = result["embeddings"]
    if len(output) != len(texts) or any(len(v) != 768 for v in output):
        raise ValueError("Unexpected embedding count or dimension")
    return output, result.get("prompt_eval_count", 0)


async def process(job, uploads):
    async with gate:
        state = json.loads(state_path(job).read_text())
        state["status"] = "processing"
        save(job, state)
        try:
            for item, (name, raw) in zip(state["files"], uploads):
                parts = chunks(await asyncio.to_thread(extract, name, raw))
                embeddings = []
                for start in range(0, len(parts), 8):
                    vs, _ = await vectors(parts[start:start + 8], "document")
                    embeddings.extend(vs)
                document = {"filename": name + "_chunk_embedding", "blocks": [
                    {"index": i, "content": text, "embedding": v}
                    for i, (text, v) in enumerate(zip(parts, embeddings))
                ]}
                artifact = DATA / (item["file_id"] + ".zip")
                with zipfile.ZipFile(artifact, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr(item["file_id"] + "_chunk_embedding.json", json.dumps(document, ensure_ascii=False))
                item["file_status"] = "completed"
                item["chunk_count"] = len(parts)
            state["status"] = "completed"
            state["msg"] = "Real extraction and embedding complete"
        except Exception as exc:
            state["status"] = "failed"
            # No credentials, request payloads, or full HTTP exception strings.
            state["msg"] = "Processing failed: " + type(exc).__name__
            for item in state["files"]:
                item["file_status"] = "failed"
                item["error_message"] = state["msg"]
        save(job, state)


@app.on_event("startup")
def interrupted_jobs():
    for p in DATA.glob("*.json"):
        state = json.loads(p.read_text())
        if state["status"] in {"pending", "processing"}:
            state["status"] = "failed"
            state["msg"] = "Lab service restarted; submit the file again"
            for item in state["files"]:
                item["file_status"] = "failed"
            save(p.stem, state)


@app.get("/health")
def health():
    return {"status": "healthy", "implementation": "merak-lab-moi-compat"}


@app.post("/v1/genai/pipeline", dependencies=[Depends(moi_auth)])
async def pipeline(background_tasks: BackgroundTasks, payload: str = Form(...), files: list[UploadFile] = File(...)):
    try:
        config = json.loads(payload)
    except ValueError:
        raise HTTPException(422, "Invalid pipeline payload") from None
    if config.get("file_urls") or not 1 <= len(files) <= 4:
        raise HTTPException(422, "Only 1-4 local files are supported")
    if [n.get("node") for n in config.get("steps", [])] != ["ParseNode", "ChunkNode", "EmbedNode"]:
        raise HTTPException(422, "Only ParseNode/ChunkNode/EmbedNode are supported")
    if len(list(DATA.glob("*.json"))) >= 128:
        raise HTTPException(507, "Lab job limit reached; archive artifacts first")
    uploads = []
    for f in files:
        if not f.filename or Path(f.filename).name != f.filename or "\\" in f.filename:
            raise HTTPException(422, "Invalid filename")
        if Path(f.filename).suffix.lower() not in {".txt", ".md", ".pdf", ".docx"}:
            raise HTTPException(415, "Unsupported document type")
        raw = await f.read(MAX_SIZE + 1)
        if len(raw) > MAX_SIZE:
            raise HTTPException(413, "File exceeds 10 MiB lab limit")
        uploads.append((f.filename, raw))
    job = str(uuid.uuid4())
    state = {"status": "pending", "created_at": int(time.time()), "files": [
        {"file_id": str(uuid.uuid4()), "file_name": name, "file_status": "pending", "error_message": ""}
        for name, _ in uploads
    ]}
    save(job, state)
    # Use ONLY the configured local embedder, never arbitrary payload URLs.
    background_tasks.add_task(process, job, uploads)
    return {"code": 0, "msg": "Accepted by lab MOI-compatible service", "data": {"job_id": job}}


@app.get("/v1/genai/jobs/{job}", dependencies=[Depends(moi_auth)])
def job_status(job: str):
    p = state_path(job)
    if not p.exists():
        raise HTTPException(404, "Unknown job")
    state = json.loads(p.read_text())
    return {"code": 0, "msg": state.get("msg", "OK"), "data": state}


@app.get("/byoa/api/v1/explore/volumes/any/files/{file_id}/raws", dependencies=[Depends(moi_auth)])
def artifact(file_id: str):
    p = DATA / (uid(file_id) + ".zip")
    if not p.exists():
        raise HTTPException(404, "Unknown artifact")
    return FileResponse(p, media_type="application/zip", filename=p.name)


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]
    encoding_format: str = Field(default="float", pattern="^float$")


@app.post("/v1/embeddings", dependencies=[Depends(embed_auth)])
async def embedding(request: EmbeddingRequest):
    if request.model != MODEL:
        raise HTTPException(404, "Unknown local embedding model")
    texts = [request.input] if isinstance(request.input, str) else request.input
    if not 1 <= len(texts) <= 16 or any(not t or len(t) > 8000 for t in texts):
        raise HTTPException(422, "Invalid embedding input size")
    vs, count = await vectors(texts, "query")
    return {"object": "list", "model": MODEL, "data": [
        {"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vs)
    ], "usage": {"prompt_tokens": count, "total_tokens": count}}
