"""M2 - RAG chain: retrieve relevant chunks from Chroma, then let the LLM answer from them."""
import re

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from src.config import GROQ_API_KEY, GROQ_MODEL
from src.ingest import get_vectorstore

NO_ANSWER = "NO_ANSWER"
FALLBACK_REPLY = ("Sorry, I don't have information about that. "
                  "I can connect you to a human support agent if you like.")

SYSTEM_PROMPT = """You are a friendly customer support assistant for this business.
Answer the customer's question using ONLY the information in the context below.
Keep answers short and clear.
Reply in the same language and script the customer used. If they write Roman Urdu in English letters, reply in Roman Urdu in English letters, not in Urdu script.
If the context does not contain the answer, reply with exactly: NO_ANSWER

Context:
{context}"""

prompt = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "{question}"),
])

QUERY_EXPANSION_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """Convert the customer's question into a concise English search query for finding relevant passages in an English knowledge base.
Translate Roman Urdu or Urdu-English mixed wording into English while preserving the intent and named entities.
Do not answer the question. Return only the search query."""),
    ("human", "{question}"),
])

_URDU_SCRIPT = re.compile(r"[\u0600-\u06ff]")
_ROMAN_URDU_MARKERS = frozenset({
    "aap", "ap", "batao", "batayein", "btao", "chahiye", "hain", "hai", "hy",
    "ka", "kay", "ke", "ki", "kia", "kitna", "kitne", "kitni", "kya",
    "kahan", "kab", "kaise", "kar", "karein", "karo", "konsa", "konse",
    "konsi", "kyun", "mai", "mein", "mera", "meri", "mujhe", "milta",
    "milti", "mujhay", "se",
})

_llm = None
_store = None


def get_llm():
    global _llm
    if _llm is None:
        if not GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY missing in .env")
        _llm = ChatGroq(api_key=GROQ_API_KEY, model=GROQ_MODEL, temperature=0.2)
    return _llm


def get_store():
    global _store
    if _store is None:
        _store = get_vectorstore()
    return _store


def reset_store():
    """Clear the cached vectorstore reference after collection rebuild."""
    global _store
    _store = None


def _needs_query_expansion(question: str) -> bool:
    """Identify Urdu-script or Roman Urdu questions that need English retrieval terms."""
    if _URDU_SCRIPT.search(question):
        return True
    words = set(re.findall(r"[a-z]+", question.casefold()))
    return bool(words & _ROMAN_URDU_MARKERS)


def _expand_retrieval_query(question: str) -> str:
    """Translate mixed-language wording for retrieval; the original remains the answer input."""
    if not _needs_query_expansion(question):
        return ""
    try:
        messages = QUERY_EXPANSION_PROMPT.format_messages(question=question)
        expanded = get_llm().invoke(messages).content.strip()
    except Exception:
        # Keep the original search path available if the optional translation call fails.
        return ""
    if not expanded or expanded.casefold() == question.casefold():
        return ""
    return expanded


def retrieve(question: str, k: int = 3):
    store = get_store()
    if store._collection.count() == 0:
        return []

    expanded = _expand_retrieval_query(question)
    if expanded:
        matches = store.similarity_search(expanded, k=k)
        if matches:
            return matches
    return store.similarity_search(question, k=k)


def answer_question(question: str) -> dict:
    docs = retrieve(question)
    if not docs:
        return {"answer": FALLBACK_REPLY, "found": False, "sources": []}
    context = "\n\n---\n\n".join(d.page_content for d in docs)

    chain = prompt | get_llm()
    reply = chain.invoke({"context": context, "question": question}).content.strip()

    found = NO_ANSWER not in reply
    if not found:
        reply = FALLBACK_REPLY

    sources = sorted({d.metadata.get("source", "unknown") for d in docs}) if found else []
    return {"answer": reply, "found": found, "sources": sources}


if __name__ == "__main__":
    tests = [
        "What are your store timings on Sunday?",
        "kya aap phone installments pe dete ho?",
        "What is the price of iPhone 16?",
    ]
    for q in tests:
        r = answer_question(q)
        print(f"\nQ: {q}\nA: {r['answer']}\nfound={r['found']} sources={r['sources']}")
