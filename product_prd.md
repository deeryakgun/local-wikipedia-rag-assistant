# Product Requirements Document — WikiRAG Assistant

## 1. Overview

WikiRAG is a local Retrieval-Augmented Generation (RAG) system that answers user questions about famous people and places. It ingests data from Wikipedia, processes and indexes it locally, and uses a local language model to generate grounded answers — all without any external API calls.

## 2. Problem Statement

Users need quick, reliable answers about well-known people and places. While cloud-based AI services (ChatGPT, Gemini) can answer such questions, they:
- Require internet access and API keys
- Send user queries to external servers (privacy concern)
- Can hallucinate or provide outdated information
- Cost money at scale

WikiRAG solves these problems by running entirely on the user's machine, grounding every answer in real Wikipedia data.

## 3. Target Users

- Students and researchers needing quick reference information
- Developers learning to build RAG systems
- Privacy-conscious users who want local AI
- Educators demonstrating how retrieval-augmented generation works

## 4. Functional Requirements

### 4.1 Data Ingestion
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-01 | Ingest Wikipedia articles for ≥20 people and ≥20 places | Must |
| FR-02 | Store raw article text in a local SQLite database | Must |
| FR-03 | Include the 10 required people and 10 required places | Must |
| FR-04 | Idempotent ingestion (re-running skips existing data) | Should |
| FR-05 | Use language-native HTTP (urllib) instead of wrapper libraries | Should |

### 4.2 Chunking
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-06 | Split articles into chunks with a configurable size | Must |
| FR-07 | Apply overlap between chunks to preserve context | Must |
| FR-08 | Handle large documents efficiently | Must |
| FR-09 | Filter out too-short chunks (headings, stubs) | Should |

### 4.3 Embedding & Storage
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-10 | Generate embeddings using a local model (no external API) | Must |
| FR-11 | Store embeddings in ChromaDB with metadata (type, source) | Must |
| FR-12 | Support cosine similarity search | Must |
| FR-13 | Idempotent storage (skip already-embedded chunks) | Should |

### 4.4 Retrieval
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-14 | Classify queries as person / place / both | Must |
| FR-15 | Retrieve top-K relevant chunks based on query | Must |
| FR-16 | Apply metadata filtering based on query classification | Must |
| FR-17 | Return source metadata with each retrieved chunk | Should |

### 4.5 Generation
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-18 | Generate answers using a local LLM | Must |
| FR-19 | Ground answers in retrieved context | Must |
| FR-20 | Return "I don't know" when context is insufficient | Must |
| FR-21 | Support streaming responses | Should |
| FR-22 | Include chat history for conversational context | Should |

### 4.6 User Interface
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-23 | ChatGPT-style chat interface | Must |
| FR-24 | Display retrieved source chunks (toggleable) | Should |
| FR-25 | Clear/reset chat functionality | Must |
| FR-26 | Example queries for quick testing | Should |
| FR-27 | Latency measurement display | Nice |

## 5. Non-Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| NFR-01 | Run entirely on localhost — no external API calls | Must |
| NFR-02 | First response within 30 seconds on modern hardware | Should |
| NFR-03 | Ingestion completes within 5 minutes | Should |
| NFR-04 | Minimal dependencies (streamlit, chromadb, ollama) | Should |
| NFR-05 | Code is modular and well-documented | Must |

## 6. System Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Wikipedia   │────▶│   SQLite     │────▶│   Chunker    │
│  (MediaWiki  │     │  (raw text)  │     │ (1500c/200c  │
│   API)       │     │              │     │  overlap)    │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                 │
                                                 ▼
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Streamlit   │◀────│ Ollama LLM   │◀────│  ChromaDB    │
│  Chat UI     │     │ (llama3.2)   │     │ (nomic-embed │
│              │     │              │     │  -text)      │
└──────────────┘     └──────────────┘     └──────────────┘
```

## 7. Design Decisions

### Single Vector Store with Metadata (Option B)
**Rationale:**
- Simpler codebase — one collection, one embedding function
- Mixed queries ("Which place is in Turkey?") work naturally
- Adding new categories requires only new metadata values
- ChromaDB's `where` filters are a first-class feature

### Fixed-Size Chunks with Overlap
**Rationale:**
- Predictable context window size for the LLM
- Overlap prevents losing information at chunk boundaries
- Paragraph-aware splitting preserves semantic coherence

### Rule-Based Query Classification
**Rationale:**
- Simple and transparent — easy to debug and extend
- No additional ML model needed
- Effective for the known entity types (person/place)
- Keyword + entity name matching covers most query patterns
- Word-boundary matching prevents false positives (e.g., "electricity" ≠ "city")

### Hybrid Retrieval Strategy
**Rationale:**
- Pure semantic search can miss the correct entity when the vector space is large
- Entity name matching provides a strong precision signal
- Combining both approaches gives high precision AND high recall
- Entity-matched chunks are ranked first, then semantic results fill remaining slots

## 8. Success Criteria

1. All 10 required people queries return relevant, grounded answers
2. All 10 required place queries return relevant, grounded answers
3. Mixed queries correctly retrieve from both categories
4. Failure cases ("president of Mars") return "I don't know"
5. System runs without internet after initial data ingestion
6. Response latency is acceptable (< 30s on modern hardware)
