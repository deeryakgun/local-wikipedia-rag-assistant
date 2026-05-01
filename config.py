"""
Centralized configuration for the Wikipedia RAG Assistant.
All tuneable parameters are defined here so they can be adjusted in one place.
"""

import os

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SQLITE_DB = os.path.join(DATA_DIR, "wiki.db")
CHROMA_DIR = os.path.join(DATA_DIR, "chroma_db")

# ── Models ─────────────────────────────────────────────────────────────────────
LLM_MODEL = "llama3.2"
EMBED_MODEL = "nomic-embed-text"

# ── Chunking ───────────────────────────────────────────────────────────────────
CHUNK_SIZE = 1500         # characters per chunk
CHUNK_OVERLAP = 200       # overlap between consecutive chunks
MIN_CHUNK_LENGTH = 100    # discard chunks shorter than this

# ── Retrieval ──────────────────────────────────────────────────────────────────
TOP_K = 5                 # number of chunks to retrieve per query
CHROMA_COLLECTION = "wiki_chunks"

# ── Entities to ingest ─────────────────────────────────────────────────────────
PEOPLE = [
    "Albert Einstein",
    "Marie Curie",
    "Leonardo da Vinci",
    "William Shakespeare",
    "Ada Lovelace",
    "Nikola Tesla",
    "Lionel Messi",
    "Cristiano Ronaldo",
    "Taylor Swift",
    "Frida Kahlo",
    "Cleopatra",
    "Mahatma Gandhi",
    "Isaac Newton",
    "Charles Darwin",
    "Wolfgang Amadeus Mozart",
    "Napoleon",
    "Martin Luther King Jr.",
    "Nelson Mandela",
    "Elon Musk",
    "Steve Jobs",
]

PLACES = [
    "Eiffel Tower",
    "Great Wall of China",
    "Taj Mahal",
    "Grand Canyon",
    "Machu Picchu",
    "Colosseum",
    "Hagia Sophia",
    "Statue of Liberty",
    "Giza pyramid complex",
    "Mount Everest",
    "Petra",
    "Angkor Wat",
    "Stonehenge",
    "Christ the Redeemer (statue)",
    "Chichen Itza",
    "Acropolis of Athens",
    "Great Barrier Reef",
    "Niagara Falls",
    "Sahara",
    "Amazon rainforest",
]
