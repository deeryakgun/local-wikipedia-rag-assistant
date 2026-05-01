"""
Wikipedia Data Ingestion Script
===============================
Fetches full plain-text articles from Wikipedia using the MediaWiki API
(via Python's built-in urllib — no third-party wikipedia library).

Usage:
    python ingest.py

The script is idempotent: re-running it skips articles already in the database.
"""

import json
import time
import urllib.request
import urllib.parse
import urllib.error

from config import PEOPLE, PLACES
from utils import get_db_connection, print_progress


# ── MediaWiki API helpers ──────────────────────────────────────────────────────

API_URL = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "WikiRAGBot/1.0 (university homework project)"}


MAX_RETRIES = 8


def _api_get(params: dict) -> dict:
    """Make a GET request to the MediaWiki API and return parsed JSON.
    Includes retry with exponential backoff for rate-limiting (HTTP 429)."""
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < MAX_RETRIES - 1:
                wait = 3 * (2 ** attempt)  # 3, 6, 12, 24, 48 … seconds
                print(f"\n  ⏳ Rate limited, waiting {wait}s …", end="", flush=True)
                time.sleep(wait)
            else:
                raise


def fetch_article(title: str) -> str | None:
    """
    Fetch the full plain-text extract of a Wikipedia article.

    Uses the TextExtracts extension (prop=extracts, explaintext).
    Returns None if the page does not exist.
    """
    params = {
        "action": "query",
        "format": "json",
        "titles": title,
        "prop": "extracts",
        "explaintext": "true",   # plain text, no HTML
        "exlimit": "1",
    }
    data = _api_get(params)
    pages = data.get("query", {}).get("pages", {})
    for page_id, page in pages.items():
        if page_id == "-1":
            return None
        return page.get("extract")
    return None


# ── Ingestion logic ───────────────────────────────────────────────────────────

def ingest_entities(entities: list[str], entity_type: str, conn):
    """
    Ingest a list of entities of a given type into the SQLite database.
    Skips entities that are already present.
    """
    total = len(entities)
    for i, title in enumerate(entities, 1):
        print_progress(i, total, title)

        # Skip if already ingested
        row = conn.execute(
            "SELECT id FROM articles WHERE title = ?", (title,)
        ).fetchone()
        if row:
            continue

        content = fetch_article(title)
        if content is None:
            print(f"\n  ⚠  Could not find Wikipedia page for: {title}")
            continue

        if len(content.strip()) < 100:
            print(f"\n  ⚠  Article too short for: {title}")
            continue

        conn.execute(
            "INSERT INTO articles (title, type, content) VALUES (?, ?, ?)",
            (title, entity_type, content),
        )
        conn.commit()

        # Be polite to Wikipedia's servers
        time.sleep(2.5)


def main():
    print("=" * 60)
    print("  Wikipedia RAG Assistant — Data Ingestion")
    print("=" * 60)

    conn = get_db_connection()

    print(f"\n📥 Ingesting {len(PEOPLE)} people …")
    ingest_entities(PEOPLE, "person", conn)

    print(f"\n📥 Ingesting {len(PLACES)} places …")
    ingest_entities(PLACES, "place", conn)

    # Summary
    people_count = conn.execute(
        "SELECT COUNT(*) FROM articles WHERE type = 'person'"
    ).fetchone()[0]
    places_count = conn.execute(
        "SELECT COUNT(*) FROM articles WHERE type = 'place'"
    ).fetchone()[0]

    print(f"\n✅ Done!  {people_count} people  |  {places_count} places  |  "
          f"Total: {people_count + places_count} articles in database.\n")
    conn.close()


if __name__ == "__main__":
    main()
