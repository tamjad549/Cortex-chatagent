"""M1 - Ingestion pipeline: load docs -> split into chunks -> embed -> store in Chroma."""
from datetime import datetime, timezone
import os
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import (CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE,
                        COLLECTION_NAME, DOCS_DIR, EMBED_MODEL)

SUPPORTED = {".txt", ".md", ".pdf"}
_embeddings = None
_vectorstore = None

# Keep CPU inference from creating large worker pools on small hosts.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def get_embeddings():
    """Load the embedding model once and reuse it, preferring local cache when available."""
    global _embeddings
    if _embeddings is None:
        # Delay PyTorch/Sentence Transformers imports until embeddings are needed.
        import torch
        from langchain_huggingface import HuggingFaceEmbeddings

        torch.set_num_threads(1)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            # PyTorch only allows this before parallel work has started.
            pass
        try:
            _embeddings = HuggingFaceEmbeddings(
                model_name=EMBED_MODEL,
                model_kwargs={"local_files_only": True},
            )
        except Exception:
            _embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
    return _embeddings


def get_vectorstore():
    global _vectorstore
    if _vectorstore is None:
        from langchain_chroma import Chroma

        _vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=get_embeddings(),
            persist_directory=str(CHROMA_DIR),
        )
    return _vectorstore


def _collection_count_without_model() -> int:
    """Check whether startup ingestion is needed without loading embeddings."""
    from langchain_chroma import Chroma

    store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=None,
        persist_directory=str(CHROMA_DIR),
    )
    return store._collection.count()


def load_file(path: Path):
    """Load one file and tag every page with its file name."""
    if path.suffix.lower() == ".pdf":
        docs = PyPDFLoader(str(path)).load()
    else:
        docs = TextLoader(str(path), encoding="utf-8").load()
    for d in docs:
        d.metadata["source"] = path.name
    return docs


def split_documents(docs):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    return splitter.split_documents(docs)


def _delete_source_chunks(store, filename: str):
    """Remove existing chunks for a source filename to avoid duplicates on re-upload."""
    existing = store._collection.get(where={"source": filename})
    ids = existing.get("ids") if existing else None
    if ids:
        store.delete(ids=ids)


def ingest_file(path: Path) -> int:
    """Add or replace a single file in the vector DB (used by admin upload)."""
    chunks = split_documents(load_file(path))
    store = get_vectorstore()
    _delete_source_chunks(store, path.name)
    if chunks:
        store.add_documents(chunks)
    return len(chunks)


def save_doc(filename: str, content: bytes) -> dict:
    """Validate, save, and ingest an uploaded business document."""
    safe_name = Path(filename or "").name
    if not safe_name:
        raise ValueError("Filename cannot be empty")
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED))}")
    if not content:
        raise ValueError("Uploaded file is empty")

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    target = DOCS_DIR / safe_name
    target.write_bytes(content)
    chunks_added = ingest_file(target)
    return {
        "name": safe_name,
        "size_bytes": len(content),
        "extension": ext,
        "chunks": chunks_added,
    }


def delete_doc(filename: str) -> bool:
    """Delete a business document from disk and remove its chunks from Chroma."""
    safe_name = Path(filename or "").name
    if not safe_name:
        return False
    target = DOCS_DIR / safe_name
    existed = target.exists() and target.is_file()
    if existed:
        target.unlink()
    store = get_vectorstore()
    _delete_source_chunks(store, safe_name)
    return existed


def list_docs() -> list[dict]:
    """List knowledge-base files in data/docs along with their indexed chunk counts."""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    store = get_vectorstore()
    data = store._collection.get(include=["metadatas"])
    chunk_counts: dict[str, int] = {}
    for meta in (data.get("metadatas") or []):
        if meta and meta.get("source"):
            src = meta["source"]
            chunk_counts[src] = chunk_counts.get(src, 0) + 1

    docs = []
    for path in sorted(DOCS_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in SUPPORTED:
            stat = path.stat()
            docs.append({
                "name": path.name,
                "extension": path.suffix.lower(),
                "size_bytes": stat.st_size,
                "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(timespec="seconds"),
                "chunks": chunk_counts.get(path.name, 0),
            })
    return docs


def ensure_ingested() -> int:
    """Ingest docs from data/docs if the vector collection is currently empty."""
    if _collection_count_without_model() > 0:
        return 0
    return ingest_all(reset=False)


def ingest_all(reset: bool = True) -> int:
    """Rebuild the vector DB from every file in data/docs."""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    docs = []
    for path in sorted(DOCS_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in SUPPORTED:
            loaded = load_file(path)
            docs.extend(loaded)
            print(f"Loaded: {path.name} ({len(loaded)} page/s)")

    store = get_vectorstore()
    if reset:
        store.reset_collection()

    if not docs:
        print("No documents found in data/docs")
        return 0

    chunks = split_documents(docs)
    store.add_documents(chunks)
    print(f"Stored {len(chunks)} chunks in Chroma at {CHROMA_DIR}")
    return len(chunks)


if __name__ == "__main__":
    ingest_all()

    # Quick retrieval test
    question = "What is the fee for ML Foundations?"
    print(f"\nTest question: {question}")
    results = get_vectorstore().similarity_search(question, k=2)
    for i, doc in enumerate(results, 1):
        print(f"\n--- Result {i} (from {doc.metadata['source']}) ---")
        print(doc.page_content)
