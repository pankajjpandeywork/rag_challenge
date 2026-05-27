"""Chunk PDFs, embed with OpenAI, load into ChromaDB with role metadata."""
import json
import os
import sys
from pathlib import Path

import chromadb
import tiktoken
from dotenv import load_dotenv
from openai import OpenAI
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PDFS = DATA / "pdfs"
CHROMA_DIR = ROOT / "chroma_db"
COLLECTION = "enterprise_docs"
EMBED_MODEL = "text-embedding-3-small"
CHUNK_TOKENS = 500
OVERLAP_TOKENS = 50

load_dotenv(ROOT / ".env")
if not os.getenv("OPENAI_API_KEY"):
    print("ERROR: OPENAI_API_KEY not set. Put it in .env or export it.", file=sys.stderr)
    sys.exit(1)

client = OpenAI()
enc = tiktoken.get_encoding("cl100k_base")


def chunk_text(text: str, chunk_tokens: int = CHUNK_TOKENS, overlap: int = OVERLAP_TOKENS) -> list[str]:
    tokens = enc.encode(text)
    chunks = []
    step = chunk_tokens - overlap
    for start in range(0, len(tokens), step):
        piece = tokens[start:start + chunk_tokens]
        if not piece:
            break
        chunks.append(enc.decode(piece))
        if start + chunk_tokens >= len(tokens):
            break
    return chunks


def read_pdf_pages(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    return [(p.extract_text() or "").strip() for p in reader.pages]


def embed_batch(texts: list[str]) -> list[list[float]]:
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


def main():
    with open(DATA / "access_policy.json") as f:
        policy = json.load(f)

    chroma = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        chroma.delete_collection(COLLECTION)
    except Exception:
        pass
    coll = chroma.create_collection(name=COLLECTION, metadata={"hnsw:space": "cosine"})

    ids, docs, metas = [], [], []
    for pdf_path in sorted(PDFS.glob("*.pdf")):
        doc_id = pdf_path.name
        allowed_roles = policy.get(doc_id, [])
        if not allowed_roles:
            print(f"WARN: no policy entry for {doc_id}, skipping")
            continue
        pages = read_pdf_pages(pdf_path)
        for page_idx, page_text in enumerate(pages, start=1):
            if not page_text:
                continue
            for chunk_idx, chunk in enumerate(chunk_text(page_text)):
                chunk_id = f"{doc_id}::p{page_idx}::c{chunk_idx}"
                ids.append(chunk_id)
                docs.append(chunk)
                # Chroma metadata values must be primitives; encode role list as CSV
                # plus a per-role boolean flag for portable filtering.
                meta = {
                    "doc_id": doc_id,
                    "page": page_idx,
                    "chunk_id": chunk_id,
                    "allowed_roles_csv": ",".join(allowed_roles),
                }
                for r in allowed_roles:
                    meta[f"role_{r}"] = True
                metas.append(meta)

    print(f"Embedding {len(docs)} chunks...")
    BATCH = 64
    embeddings: list[list[float]] = []
    for i in range(0, len(docs), BATCH):
        embeddings.extend(embed_batch(docs[i:i + BATCH]))

    coll.add(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)
    print(f"Ingested {len(docs)} chunks into '{COLLECTION}' at {CHROMA_DIR}")


if __name__ == "__main__":
    main()
