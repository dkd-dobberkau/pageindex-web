# PageIndex Web

Web-Interface für [PageIndex](https://github.com/VectifyAI/PageIndex) - Vectorless RAG mit hierarchischem Tree Search.

## Features

- 📄 PDF-Upload per Drag & Drop
- 🌳 Automatische Baum-Indexierung via PageIndex Cloud API
- 🔍 Tree Search mit LLM-Reasoning
- 💬 Chat-Interface für Dokument-Fragen
- ⚡ Echtzeit-Fortschrittsanzeige

## Setup

```bash
# Virtuelle Umgebung
python -m venv .venv
source .venv/bin/activate

# Dependencies
pip install -r requirements.txt

# Konfiguration
cp .env.example .env
# PAGEINDEX_API_KEY von https://dash.pageindex.ai eintragen
# OPENAI_API_KEY für Tree Search eintragen
```

## Starten

```bash
uvicorn app.main:app --reload --port 8000
```

Öffne http://localhost:8000

## Technologien

- **Backend:** FastAPI + Jinja2
- **Frontend:** HTMX + Pico CSS
- **APIs:** PageIndex Cloud API, OpenAI GPT-4o

## Lizenz

MIT
