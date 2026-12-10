"""M1 - Ingestion pipeline: load docs -> split into chunks -> embed -> store in Chroma."""
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma

from src.config import (CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE,
                        COLLECTION_NAME, DOCS_DIR, EMBED_MODEL)

SUPPORTED = {".txt", ".md", ".pdf"}
_embeddings = None


def get_embeddings():
    """Load the embedding model once and reuse it."""
    global _embeddings
    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
    return _embeddings


def get_vectorstore():
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=str(CHROMA_DIR),
    )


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


def ingest_file(path: Path) -> int:
    """Add a single new file to the vector DB (used later by admin upload)."""
    chunks = split_documents(load_file(path))
    get_vectorstore().add_documents(chunks)
    return len(chunks)


def ingest_all(reset: bool = True) -> int:
    """Rebuild the vector DB from every file in data/docs."""
    docs = []
    for path in sorted(DOCS_DIR.iterdir()):
        if path.suffix.lower() in SUPPORTED:
            loaded = load_file(path)
            docs.extend(loaded)
            print(f"Loaded: {path.name} ({len(loaded)} page/s)")

    if not docs:
        print("No documents found in data/docs")
        return 0

    chunks = split_documents(docs)
    store = get_vectorstore()
    if reset:
        store.reset_collection()
    store.add_documents(chunks)
    print(f"Stored {len(chunks)} chunks in Chroma at {CHROMA_DIR}")
    return len(chunks)


if __name__ == "__main__":
    ingest_all()

    # Quick retrieval test
    question = "Do you deliver to Karachi and how long does it take?"
    print(f"\nTest question: {question}")
    results = get_vectorstore().similarity_search(question, k=2)
    for i, doc in enumerate(results, 1):
        print(f"\n--- Result {i} (from {doc.metadata['source']}) ---")
        print(doc.page_content)
