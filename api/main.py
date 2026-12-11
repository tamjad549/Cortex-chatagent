"""M2 - FastAPI gateway: the single entry point for web widget, WhatsApp and admin."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.rag import answer_question

app = FastAPI(title="Cortex ChatAgent API", version="0.2.0")

# Allow the React widget (different port) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"
    channel: str = "web"


class ChatResponse(BaseModel):
    answer: str
    found: bool
    sources: list[str]
    session_id: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    result = answer_question(req.message)
    return ChatResponse(**result, session_id=req.session_id)
