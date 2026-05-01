"""
Query Classification & Retrieval Module
========================================
Given a user query, determines whether it's about a person, a place, or both,
then retrieves the most relevant chunks from ChromaDB.

Uses a **hybrid retrieval** strategy:
  1.  Entity name matching — if the query mentions a known entity, directly
      fetch that entity's chunks and rank them semantically.
  2.  Semantic search — additionally run a vector-similarity search across
      all relevant chunks.
  3.  Merge & de-duplicate — combine both result sets, preferring entity-
      matched chunks when available.

The classification is rule-based (keyword heuristics) as permitted by the
assignment.  No ML classifier is needed.

Usage (as a library):
    from retrieve import retrieve
    results = retrieve("Who was Albert Einstein?")
"""

import ollama

from config import EMBED_MODEL, TOP_K, PEOPLE, PLACES
from embed_store import get_chroma_collection


# ── Keyword lists for query classification ─────────────────────────────────────

_PERSON_KEYWORDS = [
    "who", "born", "discover", "invent", "famous for", "known for",
    "scientist", "artist", "player", "singer", "composer", "writer",
    "author", "leader", "president", "king", "queen", "emperor",
    "died", "biography", "life", "career", "achievements",
    "footballer", "athlete", "physicist", "chemist", "painter",
]

_PLACE_KEYWORDS = [
    "where", "located", "built", "visit", "monument", "tower",
    "mountain", "river", "city", "country", "temple", "church",
    "mosque", "statue", "pyramid", "wall", "canyon", "reef",
    "falls", "forest", "desert", "island", "ruins", "ancient",
    "height", "tall", "architecture", "construction",
]

# Build entity lookup: map lowercased name → original title
_PERSON_MAP = {name.lower(): name for name in PEOPLE}
_PLACE_MAP = {name.lower(): name for name in PLACES}
_ALL_ENTITIES = {**_PERSON_MAP, **_PLACE_MAP}

# Location aliases: map country/city names to their associated entities
# so queries like "Which place is in Turkey?" resolve to Hagia Sophia.
_LOCATION_ALIASES = {
    "turkey": ["Hagia Sophia"],
    "istanbul": ["Hagia Sophia"],
    "france": ["Eiffel Tower"],
    "paris": ["Eiffel Tower"],
    "china": ["Great Wall of China"],
    "india": ["Taj Mahal"],
    "agra": ["Taj Mahal"],
    "arizona": ["Grand Canyon"],
    "peru": ["Machu Picchu"],
    "rome": ["Colosseum"],
    "italy": ["Colosseum"],
    "new york": ["Statue of Liberty"],
    "egypt": ["Giza pyramid complex"],
    "giza": ["Giza pyramid complex"],
    "nepal": ["Mount Everest"],
    "tibet": ["Mount Everest"],
    "jordan": ["Petra"],
    "cambodia": ["Angkor Wat"],
    "england": ["Stonehenge"],
    "brazil": ["Christ the Redeemer (statue)"],
    "rio": ["Christ the Redeemer (statue)"],
    "mexico": ["Chichen Itza"],
    "greece": ["Acropolis of Athens"],
    "athens": ["Acropolis of Athens"],
    "australia": ["Great Barrier Reef"],
    "canada": ["Niagara Falls"],
    "africa": ["Sahara"],
    "amazon": ["Amazon rainforest"],
    "south america": ["Amazon rainforest", "Machu Picchu"],
    "germany": ["Albert Einstein"],
    "poland": ["Marie Curie"],
    "serbia": ["Nikola Tesla"],
    "argentina": ["Lionel Messi"],
    "portugal": ["Cristiano Ronaldo"],
}


def _find_mentioned_entities(query: str) -> list[str]:
    """Return list of known entity titles mentioned in the query.
    Also checks location aliases (country/city → entity)."""
    q = query.lower()
    mentioned = []

    # 1) Direct entity name matching
    # Sort by length descending so "Martin Luther King Jr." matches before "King"
    for key in sorted(_ALL_ENTITIES.keys(), key=len, reverse=True):
        if key in q:
            mentioned.append(_ALL_ENTITIES[key])
            # Remove matched substring to avoid sub-matches
            q = q.replace(key, " ")

    # 2) Location alias matching (only if no direct entity was found)
    if not mentioned:
        for alias, entities in _LOCATION_ALIASES.items():
            if alias in q:
                for ent in entities:
                    if ent not in mentioned:
                        mentioned.append(ent)

    return mentioned


def classify_query(query: str) -> str:
    """
    Classify *query* as ``"person"``, ``"place"``, or ``"both"``.

    Strategy
    --------
    1.  Check if any known entity name appears in the query.
    2.  Count keyword hits for person-related and place-related terms.
    3.  If both categories have hits, or if comparison keywords are found,
        return ``"both"``.
    4.  Otherwise return whichever category has more hits, defaulting to
        ``"both"`` if neither matches.
    """
    q = query.lower()

    # Check for direct entity name mentions
    has_person_name = any(name in q for name in _PERSON_MAP)
    has_place_name = any(name in q for name in _PLACE_MAP)

    if has_person_name and has_place_name:
        return "both"
    if has_person_name and not has_place_name:
        person_score = 2  # strong signal
        place_score = 0
    elif has_place_name and not has_person_name:
        person_score = 0
        place_score = 2
    else:
        person_score = 0
        place_score = 0

    # Count keyword hits (use word boundaries to avoid false matches
    # like "electricity" matching "city")
    import re
    person_score += sum(
        1 for kw in _PERSON_KEYWORDS
        if re.search(r'\b' + re.escape(kw) + r'\b', q)
    )
    place_score += sum(
        1 for kw in _PLACE_KEYWORDS
        if re.search(r'\b' + re.escape(kw) + r'\b', q)
    )

    # Comparison queries → both
    comparison_words = ["compare", " vs ", "versus", "difference between",
                        "similarities between", " and "]
    if any(cw in q for cw in comparison_words):
        if person_score > 0 and place_score > 0:
            return "both"
        # "compare X and Y" where both are people or both are places
        # still benefits from searching both stores
        if person_score == 0 and place_score == 0:
            return "both"

    if person_score > place_score:
        return "person"
    if place_score > person_score:
        return "place"
    return "both"  # tie or no signal → search everything


def _embed_query(query: str) -> list[float]:
    """Generate embedding vector for a query string."""
    response = ollama.embed(model=EMBED_MODEL, input=[query])
    return response["embeddings"][0]


def _entity_retrieval(query_embedding: list[float],
                      entity_names: list[str],
                      collection,
                      top_k: int) -> list[dict]:
    """
    Retrieve chunks that belong to specific named entities.
    Uses semantic ranking within those entity-specific chunks.
    """
    results = []
    per_entity_k = max(3, top_k // len(entity_names)) if entity_names else top_k

    for entity_name in entity_names:
        try:
            entity_results = collection.query(
                query_embeddings=[query_embedding],
                n_results=per_entity_k,
                where={"source": entity_name},
            )
            if entity_results and entity_results["documents"]:
                for doc, meta, dist in zip(
                    entity_results["documents"][0],
                    entity_results["metadatas"][0],
                    entity_results["distances"][0],
                ):
                    results.append({
                        "text": doc,
                        "source": meta.get("source", "Unknown"),
                        "type": meta.get("type", "unknown"),
                        "distance": dist,
                        "_entity_match": True,
                    })
        except Exception:
            pass  # Entity might not exist in collection

    return results


def _semantic_retrieval(query_embedding: list[float],
                        where_filter: dict | None,
                        collection,
                        top_k: int) -> list[dict]:
    """
    Run a broad semantic search with optional type filtering.
    """
    kwargs = {
        "query_embeddings": [query_embedding],
        "n_results": top_k,
    }
    if where_filter:
        kwargs["where"] = where_filter

    results = collection.query(**kwargs)

    retrieved = []
    if results and results["documents"]:
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            retrieved.append({
                "text": doc,
                "source": meta.get("source", "Unknown"),
                "type": meta.get("type", "unknown"),
                "distance": dist,
                "_entity_match": False,
            })

    return retrieved


def retrieve(query: str, top_k: int = TOP_K) -> tuple[list[dict], str]:
    """
    Retrieve the most relevant chunks for *query* using hybrid retrieval.

    Strategy:
        1. Detect entity names mentioned in the query.
        2. If entities found → retrieve their chunks directly (entity match).
        3. Also run broad semantic search for additional relevant chunks.
        4. Merge, de-duplicate, and rank results.

    Returns a tuple of (results_list, query_type).
    Each result dict contains:
        - ``text``:     the chunk content
        - ``source``:   Wikipedia article title
        - ``type``:     "person" or "place"
        - ``distance``: similarity distance (lower = more similar)
    """
    query_type = classify_query(query)
    collection = get_chroma_collection()

    # Embed the query once
    query_embedding = _embed_query(query)

    # Find mentioned entities
    mentioned = _find_mentioned_entities(query)

    # Build type filter for semantic search
    where_filter = None
    if query_type == "person":
        where_filter = {"type": "person"}
    elif query_type == "place":
        where_filter = {"type": "place"}

    # ── Hybrid retrieval ──────────────────────────────────────────────
    all_results = []

    # 1) Entity-specific retrieval (high precision)
    if mentioned:
        entity_results = _entity_retrieval(
            query_embedding, mentioned, collection, top_k
        )
        all_results.extend(entity_results)

    # 2) Broad semantic retrieval (high recall)
    semantic_results = _semantic_retrieval(
        query_embedding, where_filter, collection, top_k
    )
    all_results.extend(semantic_results)

    # ── Merge & de-duplicate ──────────────────────────────────────────
    seen_texts = set()
    unique_results = []
    for r in all_results:
        # Use first 200 chars as dedup key
        key = r["text"][:200]
        if key not in seen_texts:
            seen_texts.add(key)
            unique_results.append(r)

    # ── Rank: entity-matched chunks first, then by distance ──────────
    unique_results.sort(
        key=lambda r: (
            0 if r.get("_entity_match") else 1,  # entity matches first
            r["distance"],                         # then by distance
        )
    )

    # Clean up internal keys and limit to top_k
    final = []
    for r in unique_results[:top_k]:
        final.append({
            "text": r["text"],
            "source": r["source"],
            "type": r["type"],
            "distance": r["distance"],
        })

    return final, query_type
