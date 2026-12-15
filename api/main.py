"""FastAPI gateway: multi-channel RAG chat, knowledge base ingestion, WhatsApp webhook, handoff, analytics."""
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel

from src import db, ingest, rag, whatsapp
from src.config import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    BASE_DIR,
    FRONTEND_URLS,
    WHATSAPP_VERIFY_TOKEN,
)

ADMIN_HTML = BASE_DIR / "admin" / "index.html"

MAX_MISSES = 2  # unanswered questions in a row before handing off
HANDOFF_WORDS = ("human", "agent", "real person", "representative", "support staff",
                 "insaan", "insan", "banda", "admi", "aadmi", "انسان")
HANDOFF_REPLY = ("Sure, I'm connecting you to a human agent. "
                 "Please wait, someone will reply shortly.")
WAIT_REPLY = "A human agent has been notified and will reply here shortly."
admin_auth = HTTPBasic(auto_error=False)


def require_admin(credentials: HTTPBasicCredentials | None = Depends(admin_auth)) -> None:
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        raise HTTPException(status_code=503, detail="Admin authentication is not configured")

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Administrator authentication required",
            headers={"WWW-Authenticate": 'Basic realm="Cortex Admin"'},
        )

    username_matches = secrets.compare_digest(
        credentials.username.encode("utf-8"),
        ADMIN_USERNAME.encode("utf-8"),
    )
    password_matches = secrets.compare_digest(
        credentials.password.encode("utf-8"),
        ADMIN_PASSWORD.encode("utf-8"),
    )
    if not username_matches or not password_matches:
        raise HTTPException(
            status_code=401,
            detail="Invalid administrator credentials",
            headers={"WWW-Authenticate": 'Basic realm="Cortex Admin"'},
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    try:
        ingest.ensure_ingested()
    except Exception as exc:
        print(f"Startup ingestion skipped: {exc}")
    yield


app = FastAPI(title="Cortex ChatAgent API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        *FRONTEND_URLS,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"https://[a-z0-9-]+--cortex-chatagent\.netlify\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)

db.init_db()


def wants_human(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in HANDOFF_WORDS)


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"
    channel: str = "web"


class ChatResponse(BaseModel):
    answer: str
    found: bool
    sources: list[str]
    session_id: str
    status: str = "bot"  # bot / handoff


class AgentReply(BaseModel):
    text: str


class WhatsAppSimRequest(BaseModel):
    from_number: str = "+923001112233"
    message: str


def handle_customer_message(sid: str, ch: str, msg: str) -> ChatResponse:
    """Shared multi-channel router: RAG answer, human handoff escalation, and DB logging."""
    session = db.get_session(sid, ch)

    if session["status"] == "resolved":  # customer came back, bot takes over again
        db.set_status(sid, "bot")
        session["status"] = "bot"

    # 1. Already with a human: just store the message
    if session["status"] == "handoff":
        db.add_message(sid, ch, "customer", msg)
        return ChatResponse(answer=WAIT_REPLY, found=False, sources=[],
                            session_id=sid, status="handoff")

    # 2. Customer asks for a human
    if wants_human(msg):
        db.add_message(sid, ch, "customer", msg)
        db.set_status(sid, "handoff", "customer_request")
        db.add_message(sid, ch, "bot", HANDOFF_REPLY)
        return ChatResponse(answer=HANDOFF_REPLY, found=False, sources=[],
                            session_id=sid, status="handoff")

    # 3. Normal RAG answer
    result = rag.answer_question(msg)
    db.add_message(sid, ch, "customer", msg, found=result["found"])
    answer, status = result["answer"], "bot"

    if result["found"]:
        db.set_misses(sid, 0)
    else:
        misses = session["miss_count"] + 1
        if misses >= MAX_MISSES:
            db.set_status(sid, "handoff", "unanswered_twice")
            answer, status = HANDOFF_REPLY, "handoff"
        else:
            db.set_misses(sid, misses)

    db.add_message(sid, ch, "bot", answer, found=result["found"], sources=result["sources"])
    return ChatResponse(answer=answer, found=result["found"], sources=result["sources"],
                        session_id=sid, status=status)


@app.get("/")
def root():
    return {
        "name": "Cortex ChatAgent API",
        "status": "ok",
        "docs_url": "/docs",
        "health_url": "/health",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/admin", include_in_schema=False, dependencies=[Depends(require_admin)])
def admin_panel():
    if not ADMIN_HTML.exists():
        raise HTTPException(status_code=404, detail="Admin panel not found")
    return FileResponse(ADMIN_HTML)


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    return handle_customer_message(req.session_id, req.channel, msg)


# --- Knowledge Base (Admin Ingestion) ---

@app.get("/kb/docs", dependencies=[Depends(require_admin)])
def list_knowledge_docs():
    docs = ingest.list_docs()
    return {"docs": docs, "total_docs": len(docs), "total_chunks": sum(d["chunks"] for d in docs)}


@app.post("/kb/docs/upload", dependencies=[Depends(require_admin)])
async def upload_knowledge_doc(file: UploadFile = File(...)):
    content = await file.read()
    try:
        info = ingest.save_doc(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    rag.reset_store()
    return {"ok": True, "doc": info}


@app.delete("/kb/docs/{filename}", dependencies=[Depends(require_admin)])
def delete_knowledge_doc(filename: str):
    safe = Path(filename).name
    if safe != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    existed = ingest.delete_doc(safe)
    if not existed:
        raise HTTPException(status_code=404, detail="Document not found")
    rag.reset_store()
    return {"ok": True, "deleted": safe}


@app.post("/kb/reingest", dependencies=[Depends(require_admin)])
def reingest_knowledge_base():
    chunks = ingest.ingest_all(reset=True)
    rag.reset_store()
    return {"ok": True, "total_chunks": chunks}


# --- WhatsApp Channel ---

@app.get("/whatsapp/webhook")
def verify_whatsapp_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN and challenge is not None:
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Invalid WhatsApp webhook verification token")


@app.post("/whatsapp/webhook")
async def receive_whatsapp_webhook(request: Request):
    content_type = (request.headers.get("content-type") or "").lower()

    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        incoming = whatsapp.parse_twilio_webhook(dict(form))
        if not incoming:
            return Response(content=whatsapp.format_twiml_reply(""), media_type="application/xml")
        sid = whatsapp.session_id_for_phone(incoming["from_number"])
        reply = handle_customer_message(sid, "whatsapp", incoming["text"])
        return Response(content=whatsapp.format_twiml_reply(reply.answer), media_type="application/xml")

    payload = await request.json()
    incoming_list = whatsapp.parse_meta_webhook(payload)
    replies = []
    for item in incoming_list:
        sid = whatsapp.session_id_for_phone(item["from_number"])
        reply = handle_customer_message(sid, "whatsapp", item["text"])
        delivery = whatsapp.send_whatsapp_reply(item["from_number"], reply.answer)
        replies.append({
            "session_id": sid,
            "to": item["from_number"],
            "answer": reply.answer,
            "status": reply.status,
            "sources": reply.sources,
            "delivery": delivery,
        })
    return {"ok": True, "processed": len(replies), "replies": replies}


@app.post(
    "/whatsapp/simulate",
    response_model=ChatResponse,
    dependencies=[Depends(require_admin)],
)
def simulate_whatsapp_message(req: WhatsAppSimRequest):
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    sid = whatsapp.session_id_for_phone(req.from_number)
    return handle_customer_message(sid, "whatsapp", msg)


# --- Sessions, Human Handoff & Analytics ---

@app.get("/sessions", dependencies=[Depends(require_admin)])
def list_all_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    channel: str | None = None,
    status: str | None = None,
):
    return db.list_sessions(limit=limit, channel=channel, status=status)


@app.get("/sessions/{session_id}/messages")
def session_messages(session_id: str, after_id: int = 0):
    """Widget/channel polls this to show agent replies. Pass the last message id it has seen."""
    session = db.find_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": session["status"], "channel": session["channel"], "messages": db.get_messages(session_id, after_id)}


@app.get("/handoffs", dependencies=[Depends(require_admin)])
def handoffs():
    return db.list_handoffs()


@app.post("/handoffs/{session_id}/reply", dependencies=[Depends(require_admin)])
def agent_reply(session_id: str, body: AgentReply):
    session = db.find_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["status"] != "handoff":
        raise HTTPException(status_code=409, detail="Session is not waiting for a human")
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Reply cannot be empty")
    text = body.text.strip()
    db.add_message(session_id, session["channel"], "agent", text)
    delivery = None
    if session["channel"] == "whatsapp":
        phone = session_id.removeprefix("wa-")
        delivery = whatsapp.send_whatsapp_reply(phone, text)
    return {"ok": True, "delivery": delivery}


@app.post("/handoffs/{session_id}/resolve", dependencies=[Depends(require_admin)])
def resolve(session_id: str):
    if not db.find_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    db.set_status(session_id, "resolved")
    return {"ok": True}


@app.get("/analytics", dependencies=[Depends(require_admin)])
def analytics():
    return db.analytics()
