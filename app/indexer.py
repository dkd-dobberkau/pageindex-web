"""Background-Indexierung für PageIndex via Cloud API"""

import asyncio
import json
import os
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import AsyncGenerator

from dotenv import load_dotenv
from pageindex import PageIndexClient

load_dotenv()


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class IndexJob:
    job_id: str
    filename: str
    pdf_path: str
    doc_id: str | None = None
    tree_path: str | None = None
    status: JobStatus = JobStatus.PENDING
    progress: int = 0
    message: str = ""
    error: str | None = None


# In-Memory Job Store
jobs: dict[str, IndexJob] = {}

# Kürzlich abgeschlossene Jobs (für Toast-Benachrichtigungen)
recently_completed: dict[str, str] = {}  # job_id -> filename

# PageIndex Client
_client: PageIndexClient | None = None


def get_client() -> PageIndexClient:
    global _client
    if _client is None:
        api_key = os.getenv("PAGEINDEX_API_KEY")
        if not api_key:
            raise ValueError("PAGEINDEX_API_KEY nicht gesetzt. Hol dir einen Key von https://dash.pageindex.ai")
        _client = PageIndexClient(api_key=api_key)
    return _client


def get_data_dirs() -> tuple[Path, Path]:
    """Gibt Upload- und Tree-Verzeichnisse zurück"""
    base = Path(__file__).parent.parent / "data"
    uploads = base / "uploads"
    trees = base / "trees"
    uploads.mkdir(parents=True, exist_ok=True)
    trees.mkdir(parents=True, exist_ok=True)
    return uploads, trees


def create_job(filename: str, pdf_path: str) -> IndexJob:
    """Erstellt einen neuen Indexierungs-Job"""
    job_id = str(uuid.uuid4())[:8]
    job = IndexJob(
        job_id=job_id,
        filename=filename,
        pdf_path=pdf_path
    )
    jobs[job_id] = job
    return job


def get_job(job_id: str) -> IndexJob | None:
    return jobs.get(job_id)


def get_all_documents() -> list[dict]:
    """Gibt alle verfügbaren Dokumente zurück (fertig indexiert + in Bearbeitung)"""
    _, trees_dir = get_data_dirs()
    documents = []

    # Fertig indexierte Dokumente
    for tree_file in trees_dir.glob("*.json"):
        with open(tree_file) as f:
            tree = json.load(f)
        doc_name = tree.get("doc_name", tree_file.stem)
        structure = tree.get("structure", [])

        # Zähle Seiten und Knoten
        def count_nodes(nodes):
            count = 0
            for n in nodes:
                count += 1
                if "nodes" in n:
                    count += count_nodes(n["nodes"])
            return count

        max_page = 0
        for node in structure:
            if "end_index" in node:
                max_page = max(max_page, node["end_index"])

        documents.append({
            "id": tree_file.stem,
            "name": doc_name,
            "pages": max_page,
            "nodes": count_nodes(structure),
            "status": "completed",
            "tree_path": str(tree_file)
        })

    # Jobs in Bearbeitung
    for job in jobs.values():
        if job.status != JobStatus.COMPLETED:
            documents.append({
                "id": job.job_id,
                "name": job.filename,
                "pages": 0,
                "nodes": 0,
                "status": job.status.value,
                "progress": job.progress,
                "message": job.message
            })

    return documents


async def run_indexing(job: IndexJob) -> None:
    """Führt die PDF-Indexierung via PageIndex Cloud API aus"""
    job.status = JobStatus.RUNNING
    job.message = "Lade hoch..."
    job.progress = 10

    try:
        client = get_client()
        _, trees_dir = get_data_dirs()
        output_name = Path(job.pdf_path).stem

        # Dokument hochladen
        job.message = "Dokument wird verarbeitet..."
        job.progress = 20

        result = client.submit_document(job.pdf_path)
        doc_id = result["doc_id"]
        job.doc_id = doc_id

        # Auf Verarbeitung warten
        job.message = "Erstelle Baumstruktur..."
        job.progress = 40

        max_attempts = 120  # 10 Minuten max
        for attempt in range(max_attempts):
            await asyncio.sleep(5)

            status_result = client.get_document(doc_id)
            status = status_result.get("status", "processing")

            if status == "completed":
                job.progress = 80
                job.message = "Lade Baum herunter..."
                break
            elif status == "failed":
                raise Exception("Verarbeitung fehlgeschlagen")

            # Progress simulieren
            if job.progress < 75:
                job.progress += 5
                if job.progress == 50:
                    job.message = "Analysiere Struktur..."
                elif job.progress == 60:
                    job.message = "Generiere Zusammenfassungen..."
        else:
            raise Exception("Timeout bei der Verarbeitung")

        # Baum abrufen und speichern
        tree_result = client.get_tree(doc_id, node_summary=True)
        tree = tree_result.get("result", {})

        # Als JSON speichern
        tree_data = {
            "doc_name": job.filename,
            "doc_id": doc_id,
            "structure": tree if isinstance(tree, list) else [tree]
        }

        target_path = trees_dir / f"{output_name}_structure.json"
        with open(target_path, "w") as f:
            json.dump(tree_data, f, indent=2, ensure_ascii=False)

        job.tree_path = str(target_path)
        job.status = JobStatus.COMPLETED
        job.progress = 100
        job.message = "Indexierung abgeschlossen"
        recently_completed[job.job_id] = job.filename

    except Exception as e:
        job.status = JobStatus.FAILED
        job.error = str(e)
        job.message = f"Fehler: {e}"


def get_and_clear_completed() -> list[str]:
    """Holt kürzlich abgeschlossene Jobs und löscht sie aus der Liste"""
    completed = list(recently_completed.values())
    recently_completed.clear()
    return completed


async def sse_progress(job_id: str) -> AsyncGenerator[str, None]:
    """SSE-Generator für Indexierungs-Fortschritt"""
    job = get_job(job_id)
    if not job:
        yield f"data: {json.dumps({'status': 'failed', 'error': 'Job nicht gefunden'})}\n\n"
        return

    last_state = None
    timeout_counter = 0
    max_timeout = 600  # 5 Minuten max

    while timeout_counter < max_timeout:
        current_state = (job.status.value, job.progress, job.message)

        if current_state != last_state or timeout_counter % 4 == 0:
            last_state = current_state
            yield f"data: {json.dumps({'status': job.status.value, 'progress': job.progress, 'message': job.message})}\n\n"

        if job.status == JobStatus.COMPLETED:
            yield f"data: {json.dumps({'status': 'completed', 'progress': 100, 'message': job.message})}\n\n"
            return
        elif job.status == JobStatus.FAILED:
            yield f"data: {json.dumps({'status': 'failed', 'error': job.error or 'Unbekannter Fehler'})}\n\n"
            return

        await asyncio.sleep(0.5)
        timeout_counter += 1

    yield f"data: {json.dumps({'status': 'failed', 'error': 'Timeout'})}\n\n"
