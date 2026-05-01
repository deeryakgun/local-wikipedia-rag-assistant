"""
Embedding & Vector Store Module
================================
Reads chunks from SQLite, generates embeddings via Ollama's nomic-embed-text
model, and stores everything in a ChromaDB persistent collection.

Usage:
    python embed_store.py
"""

import ollama
import chromadb

from config import (
    EMBED_MODEL,
    CHROMA_DIR,
    CHROMA_COLLECTION,
)
from utils import get_db_connection, ensure_data_dir, print_progress


def get_chroma_collection():
    """Return (or create) the ChromaDB collection."""
    ensure_data_dir()
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection = client.get_or_create_collection(
        name=CHROMA_COLLECTION,
        metadata={"hnsw:space": "cosine"},  # cosine similarity
    )
    return collection


def embed_texts(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """
    Generate embeddings for a list of texts using Ollama's nomic-embed-text.
    Processes in batches to avoid memory issues with large datasets.
    """
    all_embeddings = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = ollama.embed(model=EMBED_MODEL, input=batch)
        all_embeddings.extend(response["embeddings"])
    return all_embeddings


def build_vector_store():
    """
    Read chunks from SQLite, embed them, and upsert into ChromaDB.
    Idempotent — skips chunks whose IDs already exist.
    """
    conn = get_db_connection()

    # Join chunks with articles to get metadata
    rows = conn.execute("""
        SELECT c.id          AS chunk_id,
               c.chunk_index,
               c.content,
               a.title,
               a.type
        FROM   chunks c
        JOIN   articles a ON a.id = c.article_id
        ORDER  BY a.id, c.chunk_index
    """).fetchall()

    if not rows:
        print("⚠  No chunks found.  Run `python chunk.py` first.")
        return

    collection = get_chroma_collection()

    # Determine which chunks are already in ChromaDB
    all_ids = [f"{row['title']}_{row['chunk_index']}" for row in rows]
    existing_ids = set()
    # ChromaDB get() has a limit; query in batches
    for start in range(0, len(all_ids), 500):
        batch_ids = all_ids[start : start + 500]
        try:
            result = collection.get(ids=batch_ids)
            existing_ids.update(result["ids"])
        except Exception:
            pass  # IDs don't exist yet — that's fine

    # Filter to only new chunks
    new_rows = []
    new_ids = []
    for row, doc_id in zip(rows, all_ids):
        if doc_id not in existing_ids:
            new_rows.append(row)
            new_ids.append(doc_id)

    if not new_rows:
        print(f"✅ All {len(rows)} chunks are already embedded.  Nothing to do.")
        conn.close()
        return

    print(f"📐 Embedding {len(new_rows)} new chunks "
          f"(skipping {len(existing_ids)} existing) …")

    # Embed in batches and upsert
    batch_size = 32
    total = len(new_rows)
    for start in range(0, total, batch_size):
        end = min(start + batch_size, total)
        batch_rows = new_rows[start:end]
        batch_ids_slice = new_ids[start:end]

        texts = [r["content"] for r in batch_rows]
        metadatas = [
            {
                "type": r["type"],
                "source": r["title"],
                "chunk_index": r["chunk_index"],
            }
            for r in batch_rows
        ]

        embeddings = embed_texts(texts, batch_size=batch_size)

        collection.add(
            ids=batch_ids_slice,
            documents=texts,
            metadatas=metadatas,
            embeddings=embeddings,
        )
        print_progress(end, total)

    total_in_db = collection.count()
    print(f"\n✅ Done!  ChromaDB now contains {total_in_db} vectors.\n")
    conn.close()


def main():
    print("=" * 60)
    print("  Wikipedia RAG Assistant — Embed & Store")
    print("=" * 60)
    build_vector_store()


if __name__ == "__main__":
    main()
