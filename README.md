# 🌐 WikiRAG — Local Wikipedia RAG Assistant

A fully local ChatGPT-style system that answers questions about famous people and places using Retrieval-Augmented Generation (RAG). Everything runs on your laptop — no external APIs, no cloud services.

---

## 📋 Table of Contents

- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Running the System](#running-the-system)
  - [1. Start Ollama](#1-start-ollama)
  - [2. Ingest Wikipedia Data](#2-ingest-wikipedia-data)
  - [3. Build the Vector Store](#3-build-the-vector-store)
  - [4. Launch the Chat Interface](#4-launch-the-chat-interface)
- [Example Queries](#example-queries)
- [Project Structure](#project-structure)
- [Design Decisions](#design-decisions)
- [Troubleshooting](#troubleshooting)

---

## Architecture

```
Wikipedia API ──▶ SQLite (raw text) ──▶ Chunker (1500c / 200c overlap)
                                              │
                                              ▼
Streamlit UI ◀── Ollama LLM (llama3.2) ◀── ChromaDB (nomic-embed-text)
```

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Data Source | MediaWiki API (via `urllib`) | Fetch Wikipedia article text |
| Storage | SQLite | Store raw articles and chunks |
| Embeddings | `nomic-embed-text` via Ollama | Generate 768-dim embeddings locally |
| Vector Store | ChromaDB (PersistentClient) | Store and search embeddings |
| LLM | `llama3.2` via Ollama | Generate answers from context |
| UI | Streamlit | ChatGPT-style chat interface |

---

## Prerequisites

- **Python 3.10+**
- **Ollama** — [Download here](https://ollama.com/download)
- ~4 GB disk space for models
- macOS, Linux, or Windows

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/deeryakgun/local-wikipedia-rag-assistant.git
cd local-wikipedia-rag-assistant
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 3. Pull the required Ollama models

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

---

## Running the System

### 1. Start Ollama

Make sure Ollama is running in the background:

```bash
ollama serve
```

> On macOS, if you installed via the desktop app, Ollama may already be running.

### 2. Ingest Wikipedia Data

Fetch articles for 20 famous people and 20 famous places:

```bash
python ingest.py
```

This downloads plain-text articles from Wikipedia and stores them in `data/wiki.db`. Takes about 1-2 minutes.

### 3. Build the Vector Store

Chunk the articles and generate embeddings:

```bash
python chunk.py
python embed_store.py
```

- `chunk.py` splits articles into ~1500-character chunks with 200-character overlap (title-prefixed)
- `embed_store.py` generates embeddings using `nomic-embed-text` and stores them in ChromaDB

This takes about 2-5 minutes depending on your hardware.

### 4. Launch the Chat Interface

```bash
streamlit run app.py
```

Open your browser at `http://localhost:8501` and start asking questions!

---

## Example Queries

### People
| Query | Expected Behavior |
|-------|-------------------|
| Who was Albert Einstein and what is he known for? | Returns info about Einstein's contributions |
| What did Marie Curie discover? | Discusses radioactivity discoveries |
| Why is Nikola Tesla famous? | Covers Tesla's inventions |
| Compare Lionel Messi and Cristiano Ronaldo | Retrieves info about both players |
| What is Frida Kahlo known for? | Discusses her art and life |

### Places
| Query | Expected Behavior |
|-------|-------------------|
| Where is the Eiffel Tower located? | Paris, France |
| Why is the Great Wall of China important? | Historical significance |
| What is Machu Picchu? | Incan citadel in Peru |
| What was the Colosseum used for? | Gladiatorial contests |
| Where is Mount Everest? | Nepal/Tibet border |

### Mixed
| Query | Expected Behavior |
|-------|-------------------|
| Which famous place is located in Turkey? | Hagia Sophia |
| Which person is associated with electricity? | Nikola Tesla |
| Compare Albert Einstein and Nikola Tesla | Both scientists' contributions |

### Failure Cases (should return "I don't know")
| Query | Expected Behavior |
|-------|-------------------|
| Who is the president of Mars? | "I don't know" |
| Tell me about John Doe | "I don't know" |

---

## Project Structure

```
hw3/
├── README.md               ← You are here
├── product_prd.md          ← Product Requirements Document
├── recommendation.md       ← Production deployment recommendations
├── requirements.txt        ← Python dependencies
├── config.py               ← Centralized configuration
├── utils.py                ← Shared helper utilities
├── ingest.py               ← Wikipedia data ingestion
├── chunk.py                ← Document chunking logic
├── embed_store.py          ← Embedding & ChromaDB storage
├── retrieve.py             ← Query classification & retrieval
├── generate.py             ← LLM answer generation
├── app.py                  ← Streamlit chat interface
└── data/
    ├── wiki.db             ← SQLite database (created at runtime)
    └── chroma_db/          ← ChromaDB persistence (created at runtime)
```

---

## Design Decisions

### Single Vector Store with Metadata (Option B)
Instead of two separate vector stores (one for people, one for places), we use a **single ChromaDB collection** with metadata filtering:
- `where={"type": "person"}` for people queries
- `where={"type": "place"}` for place queries
- No filter for mixed/comparison queries

**Why?** Simpler code, better for mixed queries, and easily extensible to new categories.

### Custom Chunking (No LangChain)
We implement chunking from scratch to satisfy the assignment's preference for language-native solutions:
- **1500-character chunks** with **200-character overlap**
- Paragraph-aware splitting (respects `\n\n` boundaries)
- Each chunk is prefixed with the article title to improve embedding relevance
- Chunks too short (< 100 chars) are filtered out

### Hybrid Retrieval
Retrieval uses a two-pronged strategy:
- **Entity matching**: If the query mentions a known entity name, directly retrieve that entity's chunks
- **Semantic search**: Run broad vector-similarity search with optional type filtering
- Results are merged, de-duplicated, and entity-matched chunks are ranked first

### Rule-Based Query Classification
Simple keyword heuristics classify queries:
- **Person keywords**: "who", "born", "discover", "invent", etc.
- **Place keywords**: "where", "located", "built", "monument", etc.
- **Entity name matching**: Checks if known person/place names appear in the query
- **Default**: Search both categories

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ConnectionRefusedError` | Make sure Ollama is running: `ollama serve` |
| `model not found` | Pull the models: `ollama pull llama3.2 && ollama pull nomic-embed-text` |
| Slow responses | First response is slower due to model loading; subsequent ones are faster |
| Empty answers | Run `python ingest.py && python chunk.py && python embed_store.py` to rebuild data |
| `sqlite3` version error | Upgrade Python to 3.10+ or install `pysqlite3-binary` |
