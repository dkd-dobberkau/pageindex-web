"""FastAPI Web-Interface für PageIndex"""

import asyncio
import shutil
from pathlib import Path

import markdown
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .indexer import (
    create_job,
    get_all_documents,
    get_and_clear_completed,
    get_data_dirs,
    get_job,
    run_indexing,
    sse_progress,
)
from .search import get_tree_overview, load_tree, search_and_answer

app = FastAPI(title="PageIndex Web Interface")

# Templates
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


# Markdown Filter für Jinja2
def md_to_html(text: str) -> str:
    """Konvertiert Markdown zu HTML"""
    return markdown.markdown(text, extensions=["tables", "fenced_code", "nl2br"])


templates.env.filters["markdown"] = md_to_html


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Hauptseite"""
    documents = get_all_documents()
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "documents": documents, "selected_doc": None}
    )


@app.get("/documents", response_class=HTMLResponse)
async def get_documents(request: Request):
    """HTMX-Partial: Dokument-Liste"""
    documents = get_all_documents()
    completed = get_and_clear_completed()

    response = templates.TemplateResponse(
        "partials/doc_list.html",
        {"request": request, "documents": documents}
    )

    # Toast-Trigger für abgeschlossene Jobs
    if completed:
        import json
        triggers = {"showToast": [{"name": name, "type": "success"} for name in completed]}
        response.headers["HX-Trigger"] = json.dumps(triggers)

    return response


@app.get("/documents/{doc_id}", response_class=HTMLResponse)
async def get_document(request: Request, doc_id: str):
    """HTMX-Partial: Chat-Bereich für ein Dokument"""
    documents = get_all_documents()
    selected = next((d for d in documents if d["id"] == doc_id), None)

    if not selected or selected.get("status") != "completed":
        return templates.TemplateResponse(
            "partials/chat.html",
            {"request": request, "doc": None, "tree_overview": None, "messages": []}
        )

    tree = load_tree(selected["tree_path"])
    overview = get_tree_overview(tree)

    return templates.TemplateResponse(
        "partials/chat.html",
        {
            "request": request,
            "doc": selected,
            "tree_overview": overview,
            "messages": []
        }
    )


@app.post("/upload")
async def upload_document(request: Request, file: UploadFile = File(...)):
    """PDF hochladen und Indexierung starten"""
    uploads_dir, _ = get_data_dirs()

    # Datei speichern
    file_path = uploads_dir / file.filename
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Job erstellen und starten
    job = create_job(file.filename, str(file_path))
    asyncio.create_task(run_indexing(job))

    # Dokument-Liste mit neuem Job zurückgeben
    documents = get_all_documents()
    response = templates.TemplateResponse(
        "partials/doc_list.html",
        {"request": request, "documents": documents}
    )
    response.headers["HX-Trigger"] = f"jobStarted-{job.job_id}"
    return response


@app.get("/sse/{job_id}")
async def sse_endpoint(job_id: str):
    """SSE-Stream für Indexierungs-Fortschritt"""
    return StreamingResponse(
        sse_progress(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Access-Control-Allow-Origin": "*",
        }
    )


@app.post("/search", response_class=HTMLResponse)
async def search(request: Request, doc_id: str = Form(...), query: str = Form(...)):
    """Tree Search + Antwort generieren"""
    documents = get_all_documents()
    selected = next((d for d in documents if d["id"] == doc_id), None)

    if not selected or selected.get("status") != "completed":
        return templates.TemplateResponse(
            "partials/message.html",
            {"request": request, "error": "Dokument nicht gefunden oder noch nicht indexiert"}
        )

    tree = load_tree(selected["tree_path"])
    result = search_and_answer(query, tree)

    return templates.TemplateResponse(
        "partials/message.html",
        {
            "request": request,
            "query": query,
            "thinking": result["thinking"],
            "nodes": result["nodes"],
            "answer": result["answer"]
        }
    )


