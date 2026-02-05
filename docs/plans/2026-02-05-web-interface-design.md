# PageIndex Web Interface Design

## Übersicht

FastAPI + HTMX Web-Interface für PageIndex mit PDF-Upload, Indexierung und Tree Search.

## Technologien

- **Backend:** FastAPI + Jinja2 Templates
- **Frontend:** HTMX für dynamische Updates, Pico CSS (CDN)
- **Echtzeit:** SSE für Indexierungs-Fortschritt
- **Storage:** Filesystem (kein DB)

## Architektur

```
┌─────────────────────────────────────────────────────────┐
│                      Browser                             │
│  ┌─────────────────┐  ┌───────────────────────────────┐ │
│  │  Dokument-Liste │  │  Chat-Interface               │ │
│  │  + Upload       │  │  - Frage-Input                │ │
│  │                 │  │  - Antworten (HTMX)           │ │
│  │  [HTMX Updates] │  │  - SSE für Indexierung        │ │
│  └─────────────────┘  └───────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│                    FastAPI Backend                       │
│                                                          │
│  POST /upload          - PDF hochladen, Job starten     │
│  GET  /documents       - Liste aller Dokumente          │
│  GET  /documents/{id}  - Dokument-Details + Baum        │
│  POST /search          - Tree Search + Antwort          │
│  GET  /sse/{job_id}    - SSE Stream für Indexierung     │
└─────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│  Storage (Filesystem)                                    │
│  ./data/uploads/       - Hochgeladene PDFs              │
│  ./data/trees/         - Generierte JSON-Bäume          │
└─────────────────────────────────────────────────────────┘
```

## UI Layout

**Zwei-Spalten-Layout:**
- Linke Spalte (30%): Dokument-Liste + Upload
- Rechte Spalte (70%): Chat-Interface

**Linke Spalte:**
```
┌──────────────────────┐
│ 📄 PageIndex         │  ← Header
├──────────────────────┤
│ [Datei auswählen]    │  ← Upload-Zone
│ [Hochladen]          │
├──────────────────────┤
│ Dokumente            │  ← Liste
│ ──────────────────── │
│ ● Annual Report 2023 │  ← Aktiv
│   50 Seiten, 6 Knoten│
│ ○ Technical Manual   │  ← Inaktiv
│   Indexierung: 45%   │  ← SSE-Status
└──────────────────────┘
```

**Rechte Spalte:**
```
┌────────────────────────────────────────┐
│ Annual Report 2023                     │
│ Struktur: Preface → Overview → ...     │
├────────────────────────────────────────┤
│ 🔍 Was sind die Inflationstrends?      │  ← Frage
│ 💭 Reasoning: Knoten 0003-0005...      │  ← Tree Search
│ ✅ Die Inflation hat sich von...       │  ← Antwort
│ ─────────────────────────────────────  │
│ [Neue Frage eingeben...        ] [▶]  │
└────────────────────────────────────────┘
```

## Dateistruktur

```
pageindex-repo/
├── app/
│   ├── __init__.py
│   ├── main.py              ← FastAPI App, Routes
│   ├── indexer.py           ← Background-Indexierung
│   ├── search.py            ← Tree Search Logik
│   └── templates/
│       ├── base.html        ← Layout mit Pico CSS
│       ├── index.html       ← Hauptseite
│       └── partials/
│           ├── doc_list.html
│           ├── chat.html
│           └── message.html
├── data/
│   ├── uploads/             ← PDFs
│   └── trees/               ← JSON-Bäume
└── requirements.txt
```

## API Endpoints

| Methode | Endpoint | Beschreibung |
|---------|----------|--------------|
| GET | `/` | Hauptseite |
| POST | `/upload` | PDF hochladen, startet Indexierung |
| GET | `/documents` | HTMX-Partial: Dokument-Liste |
| GET | `/documents/{id}` | HTMX-Partial: Chat für Dokument |
| POST | `/search` | Tree Search + Antwort generieren |
| GET | `/sse/{job_id}` | SSE Stream für Indexierungs-Status |

## Datenfluss

**Upload:**
1. User wählt PDF → `POST /upload`
2. Backend speichert PDF, erstellt Job-ID, startet Background-Task
3. SSE `/sse/{job_id}` sendet Fortschritt
4. Bei Abschluss → HTMX refresht Dokument-Liste

**Frage:**
1. User tippt Frage → `POST /search` mit `doc_id` + `query`
2. Backend: Tree Search → Antwort-Generierung
3. HTML-Partial zurück → HTMX fügt in Chat ein

## Fehlerbehandlung

- Upload fehlgeschlagen → Fehlermeldung in Dokument-Liste
- Indexierung fehlgeschlagen → Status "Fehler" + Retry-Button
- Kein Dokument ausgewählt → "Wähle ein Dokument"
- API Fehler → Benutzerfreundliche Meldung im Chat

## Limits

- Max. Dateigröße: 50 MB
- Formate: PDF

## Nicht im Scope

- Authentifizierung
- Datenbank
- Chat-Historie persistieren
- Multi-Dokument-Vergleich
