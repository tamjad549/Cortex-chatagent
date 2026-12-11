"""M3 - FastAPI gateway: chat + conversation log + human handoff + analytics."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src import db
from src.rag import answer_question

app = FastAPI(title="Cortex ChatAgent API", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db.init_db()

MAX_MISSES = 2  # unanswered questions in a row before handing off
HANDOFF_WORDS = ("human", "agent", "real person", "representative", "support staff",
                 "insaan", "insan", "banda", "admi", "aadmi", "انسان")
HANDOFF_REPLY = ("Sure, I'm connecting you to a human agent. "
                 "Please wait, someone will reply shortly.")
WAIT_REPLY = "A human agent has been notified and will reply here shortly."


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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    sid, ch = req.session_id, req.channel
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
    result = answer_question(msg)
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


@app.get("/sessions/{session_id}/messages")
def session_messages(session_id: str, after_id: int = 0):
    """Widget polls this to show agent replies. Pass the last message id it has seen."""
    session = db.find_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": session["status"], "messages": db.get_messages(session_id, after_id)}


@app.get("/handoffs")
def handoffs():
    return db.list_handoffs()


@app.post("/handoffs/{session_id}/reply")
def agent_reply(session_id: str, body: AgentReply):
    session = db.find_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["status"] != "handoff":
        raise HTTPException(status_code=409, detail="Session is not waiting for a human")
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Reply cannot be empty")
    db.add_message(session_id, session["channel"], "agent", body.text.strip())
    return {"ok": True}


@app.post("/handoffs/{session_id}/resolve")
def resolve(session_id: str):
    if not db.find_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    db.set_status(session_id, "resolved")
    return {"ok": True}


@app.get("/analytics")
def analytics():
    return db.analytics()