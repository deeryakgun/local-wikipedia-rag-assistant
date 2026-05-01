# Production Deployment Recommendations

## Overview

This document outlines recommendations for deploying the WikiRAG Assistant in a production environment. The current implementation is a localhost prototype; production deployment requires significant changes across infrastructure, scalability, security, and reliability.

---

## 1. Model Serving

### Current State
- Ollama running locally as a single process
- One user at a time, no GPU sharing

### Production Recommendation
| Component | Tool | Rationale |
|-----------|------|-----------|
| LLM Serving | **vLLM** or **TGI (Text Generation Inference)** | High-throughput batched inference, GPU memory optimization via PagedAttention, OpenAI-compatible API |
| Embedding Serving | **TEI (Text Embeddings Inference)** by HuggingFace | Optimized for embedding workloads, supports batching |
| GPU Infrastructure | **NVIDIA A10G / L4 / A100** on cloud (AWS, GCP, Azure) | Consumer GPUs are insufficient for concurrent users |
| Model Management | **Ollama** (dev) → **vLLM** (prod) | vLLM offers 3-5x throughput improvement over Ollama for concurrent requests |

### Scaling Strategy
- Use **horizontal scaling** with multiple vLLM instances behind a load balancer
- Implement **request queuing** with Redis/RabbitMQ to handle traffic spikes
- Consider **model quantization** (GPTQ, AWQ) for cost-efficient deployment

---

## 2. Vector Store

### Current State
- ChromaDB PersistentClient on local disk
- Single-process access, no replication

### Production Recommendation
| Tier | Solution | Use Case |
|------|----------|----------|
| Small (< 1M vectors) | **ChromaDB Server** (self-hosted) | Low cost, simple deployment |
| Medium (1-10M vectors) | **Qdrant** or **Weaviate** (self-hosted) | Better query performance, horizontal scaling |
| Large (10M+ vectors) | **Pinecone** or **Weaviate Cloud** | Managed service, auto-scaling, minimal ops |

### Key Considerations
- **Replication**: At least 2 replicas for high availability
- **Sharding**: Partition by entity type or source for parallel queries
- **Backup**: Regular snapshots of vector data
- **Index Tuning**: HNSW parameters (ef, M) should be tuned for your recall/latency tradeoff

---

## 3. Data Pipeline

### Current State
- Manual script execution (`python ingest.py`)
- One-time ingestion, no updates

### Production Recommendation
- **Scheduled ingestion** using Apache Airflow or Prefect to re-fetch Wikipedia data weekly
- **Incremental updates**: Track article revision IDs to only re-process changed content
- **Data validation**: Automated checks for article quality, language, and completeness
- **Dead letter queue**: Failed ingestions are logged and retried automatically

---

## 4. Caching

### Current State
- No caching; every query runs full RAG pipeline

### Production Recommendation

| Layer | Tool | Cache Target |
|-------|------|--------------|
| Query Cache | **Redis** | Full query → response pairs (TTL: 1 hour) |
| Embedding Cache | **Redis** | Query text → embedding vector (TTL: 24 hours) |
| Retrieval Cache | **Redis** | Query embedding hash → retrieved chunk IDs (TTL: 1 hour) |

- **Cache invalidation**: Bust cache when underlying data is re-ingested
- **Semantic deduplication**: Use embedding similarity to match semantically equivalent queries to cached responses

---

## 5. Containerization & Orchestration

### Docker Setup
```dockerfile
# App container
FROM python:3.11-slim
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
WORKDIR /app
CMD ["streamlit", "run", "app.py", "--server.port=8501"]
```

### Docker Compose (Development)
```yaml
services:
  app:
    build: .
    ports: ["8501:8501"]
    depends_on: [chromadb, ollama]
  chromadb:
    image: chromadb/chroma
    ports: ["8000:8000"]
    volumes: ["chroma_data:/chroma/chroma"]
  ollama:
    image: ollama/ollama
    ports: ["11434:11434"]
    volumes: ["ollama_data:/root/.ollama"]
    deploy:
      resources:
        reservations:
          devices:
            - capabilities: [gpu]
```

### Kubernetes (Production)
- Use **Helm charts** for Ollama/vLLM, ChromaDB, and the Streamlit app
- **Horizontal Pod Autoscaler** on the app and LLM pods
- **PersistentVolumeClaims** for ChromaDB and SQLite data
- **Ingress controller** (NGINX) with SSL termination

---

## 6. Security

| Concern | Recommendation |
|---------|----------------|
| Authentication | OAuth 2.0 / SSO via Keycloak or Auth0 |
| Rate Limiting | NGINX or API Gateway with per-user limits |
| Input Sanitization | Validate and sanitize all user inputs before LLM prompt |
| Prompt Injection | Implement guardrails (e.g., LLM-Guard) to detect prompt injection attempts |
| Data Privacy | Encrypt data at rest (SQLite, ChromaDB) and in transit (TLS) |
| Logging | Structured logging with PII redaction |

---

## 7. Monitoring & Observability

| Component | Tool | Metrics |
|-----------|------|---------|
| Application | **Prometheus + Grafana** | Request latency, error rate, throughput |
| LLM | **Custom metrics** | Tokens/sec, time-to-first-token, generation time |
| Retrieval | **Custom metrics** | Retrieval latency, top-K relevance scores, cache hit rate |
| Infrastructure | **Datadog / CloudWatch** | CPU, memory, GPU utilization, disk I/O |
| Alerting | **PagerDuty / OpsGenie** | P1: LLM down, P2: high latency, P3: cache miss spike |

---

## 8. Cost Analysis

### Estimated Monthly Costs (AWS, moderate traffic: ~10K queries/day)

| Component | Instance/Service | Est. Cost/Month |
|-----------|-----------------|-----------------|
| LLM Serving (vLLM) | g5.xlarge (1x A10G) | ~$800 |
| Vector DB (Qdrant) | r6g.large | ~$120 |
| App Server (Streamlit) | t3.medium | ~$30 |
| Cache (Redis) | cache.t3.micro | ~$15 |
| Load Balancer | ALB | ~$20 |
| Storage | EBS + S3 | ~$15 |
| **Total** | | **~$1,000/month** |

### Cost Optimization
- Use **spot instances** for LLM serving (60-70% savings)
- Implement aggressive **caching** to reduce LLM calls
- Use **model quantization** (4-bit) to run on smaller GPUs
- Consider **serverless GPU** (Modal, RunPod) for variable workloads

---

## 9. Recommended Migration Path

```
Phase 1 (Week 1-2): Containerize
  └─ Docker Compose for local multi-container setup
  └─ Environment variables for configuration

Phase 2 (Week 3-4): Cloud Deploy
  └─ Deploy to AWS/GCP with managed services
  └─ Add Redis caching layer
  └─ Set up basic monitoring

Phase 3 (Month 2): Scale & Harden
  └─ Switch Ollama → vLLM for LLM serving
  └─ Add authentication and rate limiting
  └─ Implement scheduled data pipeline
  └─ Set up alerting

Phase 4 (Month 3+): Optimize
  └─ A/B test different models and retrieval strategies
  └─ Tune HNSW parameters for retrieval quality
  └─ Implement semantic caching
  └─ Add usage analytics
```

---

## 10. Summary

| Aspect | Localhost (Current) | Production (Recommended) |
|--------|-------------------|--------------------------|
| LLM | Ollama (single process) | vLLM (batched, GPU-optimized) |
| Embeddings | Ollama nomic-embed-text | HuggingFace TEI |
| Vector Store | ChromaDB local | Qdrant/Pinecone (replicated) |
| Database | SQLite file | PostgreSQL (managed) |
| UI | Streamlit (single user) | Streamlit + NGINX + Auth |
| Caching | None | Redis (multi-layer) |
| Deployment | `python app.py` | Kubernetes + Helm |
| Monitoring | Terminal logs | Prometheus + Grafana |
| Cost | $0 (your laptop) | ~$1,000/month |
