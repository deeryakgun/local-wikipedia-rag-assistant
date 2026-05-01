"""
Document Chunking Module
=========================
Splits Wikipedia articles into smaller, overlapping chunks suitable for
embedding and retrieval.

Strategy:
    1. Split article by paragraph boundaries (\\n\\n)
    2. Merge short paragraphs into chunks up to CHUNK_SIZE
    3. If a single paragraph exceeds CHUNK_SIZE, split it with CHUNK_OVERLAP
    4. Filter out chunks shorter than MIN_CHUNK_LENGTH

This is a custom implementation — no LangChain or similar libraries.

Usage:
    python chunk.py          # chunks all articles in the database
"""

from config import CHUNK_SIZE, CHUNK_OVERLAP, MIN_CHUNK_LENGTH
from utils import get_db_connection, print_progress


def chunk_text(text: str,
               chunk_size: int = CHUNK_SIZE,
               overlap: int = CHUNK_OVERLAP,
               min_length: int = MIN_CHUNK_LENGTH) -> list[str]:
    """
    Split *text* into overlapping chunks.

    Algorithm
    ---------
    1.  Break the text into paragraphs (split on blank lines).
    2.  Walk through paragraphs and accumulate them into a buffer.
        - When adding the next paragraph would exceed *chunk_size*,
          yield the current buffer as a chunk and start a new buffer
          that begins with the last *overlap* characters of the
          previous chunk (to preserve context across boundaries).
        - If a single paragraph is longer than *chunk_size*, force-split
          it at the character level with the specified overlap.
    3.  Discard any chunk shorter than *min_length*.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    buffer = ""

    for para in paragraphs:
        # If the paragraph itself is too long, force-split it first.
        if len(para) > chunk_size:
            # Flush whatever is in the buffer first.
            if buffer:
                chunks.append(buffer.strip())
                buffer = ""

            # Force-split the long paragraph.
            start = 0
            while start < len(para):
                end = start + chunk_size
                piece = para[start:end]
                chunks.append(piece.strip())
                start = end - overlap
            continue

        # Try to append paragraph to the current buffer.
        candidate = (buffer + "\n\n" + para).strip() if buffer else para
        if len(candidate) <= chunk_size:
            buffer = candidate
        else:
            # Buffer is full — flush it.
            if buffer:
                chunks.append(buffer.strip())
            # Start new buffer with overlap from the end of the old buffer.
            if overlap > 0 and buffer:
                overlap_text = buffer[-overlap:]
                buffer = (overlap_text + "\n\n" + para).strip()
            else:
                buffer = para

    # Don't forget the last buffer.
    if buffer.strip():
        chunks.append(buffer.strip())

    # Filter out too-short chunks (headings, stubs, etc.)
    chunks = [c for c in chunks if len(c) >= min_length]
    return chunks


def chunk_all_articles():
    """
    Read every article from SQLite, chunk it, and store the chunks back
    in the `chunks` table.  Idempotent — skips articles that already
    have chunks.
    """
    conn = get_db_connection()
    articles = conn.execute("SELECT id, title, content FROM articles").fetchall()
    total = len(articles)

    if total == 0:
        print("⚠  No articles found. Run `python ingest.py` first.")
        return

    print(f"✂️  Chunking {total} articles …")

    total_chunks = 0
    for i, article in enumerate(articles, 1):
        article_id = article["id"]
        title = article["title"]
        content = article["content"]

        # Skip if already chunked
        existing = conn.execute(
            "SELECT COUNT(*) FROM chunks WHERE article_id = ?", (article_id,)
        ).fetchone()[0]
        if existing > 0:
            print_progress(i, total, f"{title} (already chunked)")
            total_chunks += existing
            continue

        pieces = chunk_text(content)
        for idx, piece in enumerate(pieces):
            # Prefix each chunk with the article title to improve retrieval
            prefixed = f"{title}: {piece}"
            conn.execute(
                "INSERT INTO chunks (article_id, chunk_index, content) "
                "VALUES (?, ?, ?)",
                (article_id, idx, prefixed),
            )
        conn.commit()
        total_chunks += len(pieces)
        print_progress(i, total, f"{title} → {len(pieces)} chunks")

    print(f"\n✅ Done!  {total_chunks} total chunks across {total} articles.\n")
    conn.close()


def main():
    print("=" * 60)
    print("  Wikipedia RAG Assistant — Chunking")
    print("=" * 60)
    chunk_all_articles()


if __name__ == "__main__":
    main()
