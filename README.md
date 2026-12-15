# Cortex ChatAgent

24/7 website and WhatsApp AI assistant trained on business data.
Features: RAG over FAQs/docs, multi-channel chat (Web + WhatsApp), human handoff, admin knowledge panel, and conversation analytics.

**Stack:** Python, FastAPI, LangChain, Groq LLM API, Chroma vector DB, SQLite, React widget.

## Architecture

- **Ingestion (`src/ingest.py`):** Loads `.md`, `.txt`, and `.pdf` documents from `data/docs/`, splits into overlapping chunks, embeds with `sentence-transformers/all-MiniLM-L6-v2`, and stores in Chroma (`data/chroma/`).
- **RAG Chain (`src/rag.py`):** Retrieves top-k passages from Chroma and answers strictly from context via Groq (`langchain-groq`), replying in the customer's language (including Roman Urdu) or returning a fallback if not found.
- **Multi-Channel Gateway (`api/main.py`, `src/whatsapp.py`):**
  - Website chat (`POST /chat`)
  - WhatsApp Cloud API / Twilio webhook (`GET/POST /whatsapp/webhook`) + local simulator (`POST /whatsapp/simulate`)
  - Human handoff router (`customer_request` keywords or 2 consecutive unanswered questions)
  - Admin Knowledge Base API (`GET/POST/DELETE /kb/docs*`, `POST /kb/reingest`)
  - Analytics & session logs (`GET /analytics`, `GET /sessions`, `GET /handoffs`)
- **Admin Knowledge & Operations Panel (`admin/index.html`):** Served at `http://127.0.0.1:8000/admin` with tabs for Handoffs & Chats, Knowledge Base upload/delete/re-index, WhatsApp Channel Simulator, and Analytics.
- **React Chat Widget (`widget/`):** Floating customer chat widget on a Cortex AI Academy demo site with quick suggestions, source citations, session restore, and live human-agent polling.

## Setup & Run

### 1. Backend
```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # add your GROQ_API_KEY
```

Ingest sample business docs into Chroma:
```powershell
python -m src.ingest
```

Start the FastAPI server (also serves the Admin Panel at `/admin` and API docs at `/docs`):
```powershell
uvicorn api.main:app --reload --port 8000
```

### 2. React Chat Widget
```powershell
cd widget
npm install
npm run dev
```

### 3. Tests
```powershell
pytest -v
```

## Deployment URLs

- Vercel frontend: set `VITE_API_URL` to `https://cortex-chatagent-production-0b712d36.up.railway.app`.
- Railway allows `https://cortex-chatagent.vercel.app` and `https://cortex-chatagent.netlify.app` by default.
- Set `FRONTEND_URL` or comma-separated `FRONTEND_URLS` on Railway to allow additional frontend origins.
- Netlify deploy-preview URLs for this site are also allowed by the backend CORS configuration.
- Set `ADMIN_USERNAME` and a strong `ADMIN_PASSWORD` in Railway to enable the protected admin panel at `/admin`; the public widget does not display an Admin link.

API URL and CORS origins have production defaults in code; local frontend development continues to use `http://127.0.0.1:8000`.
