# Dentiq architecture (production)

## Principles
1. **Safety before probability** — deterministic red-flag rules can override LLM urgency.
2. **Single pipeline** — all inference goes through `TriagePipeline`.
3. **Provider isolation** — agents never call vendor SDKs; only `llm_service`.
4. **Auditability** — pipeline stages, models used, and rationale stored in `case_results.raw_model_output`.
5. **Graceful degradation** — missing vision weights or LLM still return a structured result.

## Stack
```
Next.js client
    → FastAPI (/api/v1)
        → Auth (JWT)
        → Dental cases
            → TriagePipeline
                → red_flag_service
                → vision_service (optional weights)
                → knowledge_base (graph retrieval)
                → literature_service (Europe PMC)
                → llm_service (ollama | rules | gemini | anthropic)
            → PostgreSQL + AuditLog
        → Platform (consent, clinics, admin)
        → Profile
```

## Pipeline stages
normalize → red_flags → vision → knowledge_graph → literature → llm → post_process

## Model registry
`GET /api/v1/models` lists active providers and versions.

## Data stores
| Store | Role |
|-------|------|
| PostgreSQL | users, patients, cases, results, audit |
| Redis | Celery broker / cache |
| MinIO | object storage (when media persistence enabled) |
| `data/knowledge/*.json` | knowledge graph |
| `data/clinics.json` | partner clinic directory |

## Scaling path
- Swap keyword KG for vector embeddings
- Persist photos to MinIO
- Load `models/oral-diseases/model.pt` for vision
- Move LLM to GPU host; keep API stateless
