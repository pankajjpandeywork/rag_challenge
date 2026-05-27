# Enterprise RAG Challenge

A secure, context-aware RAG service over heterogeneous enterprise data (PDFs, SQLite, JSON audit logs) with strict role-based access control. Single FastAPI process, ChromaDB for vectors, OpenAI for embeddings and generation.

## Setup

```bash
cd rag_challenge
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and set OPENAI_API_KEY=sk-...

python scripts/gen_synthetic_data.py    # builds data/pdfs, enterprise.db, audit_logs.json, users.json, access_policy.json
python scripts/ingest.py                # chunks PDFs, embeds, loads ChromaDB at chroma_db/

uvicorn app.main:app --reload
```

Smoke test:

```bash
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/query \
  -H 'content-type: application/json' \
  -d '{"user_id":"dave","query":"What was our Q3 revenue?"}' | jq
```

## Architecture

```
                        ┌─────────────┐
                        │  POST /query │
                        └──────┬───────┘
                               │
                  ┌────────────▼────────────┐
                  │  rbac.get_user_role()    │  ← users.json
                  └────────────┬────────────┘
                               │
                  ┌────────────▼────────────┐
                  │  router.route() (LLM)    │  → {pdf | sql | json_logs}
                  └────┬──────────┬──────────┘
                       │          │          │
        ┌──────────────▼─┐   ┌────▼──────┐  ┌▼────────────────┐
        │ PDFRetriever    │   │ SQLRet.   │  │ JSONLogRetriever│
        │ Chroma + role_  │   │ NL→SELECT │  │ filter+LLM pick │
        │ flag filter     │   │ TABLE_ROLES│ │ visible_to_roles│
        └──────┬──────────┘   └────┬──────┘  └────────┬────────┘
               │                   │                   │
               └────────────┬──────┴────────┬──────────┘
                            │   RBAC-filtered context
                  ┌─────────▼──────────┐
                  │ generator.generate │  ← system prompt enforces citations
                  │  + confidence gate │       and INSUFFICIENT_CONTEXT
                  └─────────┬──────────┘
                            │
                  ┌─────────▼──────────┐
                  │ QueryResponse       │  (answer, citations, confidence,
                  └────────────────────┘    retrieved_context, refusal_reason)
```

## RBAC design

- **Source of truth.** `data/access_policy.json` controls PDF visibility. `app/rbac.TABLE_ROLES` (hardcoded) controls SQL table visibility. Audit log entries carry their own `visible_to_roles` list.
- **Enforcement happens at retrieval, never at generation.** Each retriever applies RBAC before any text reaches the LLM. The LLM is never the security boundary.
  - PDFs: ChromaDB `where={"role_<role>": True}` filter (set at ingest from `access_policy.json`), plus a defensive post-filter against `allowed_pdf_doc_ids(role)`.
  - SQL: the generated SELECT is parsed for referenced tables; if any table is not permitted for the user's role, the query is denied *before execution*. Only SELECT is allowed; anything else is rejected by regex.
  - JSON logs: in-memory filter on `visible_to_roles` before the LLM ever sees the entries it gets to rank.
- **Generator only sees authorized content.** Even a prompt-injection attempt in a document chunk cannot make the system return data the user is not allowed to read, because forbidden data was never placed in the prompt.

## Explainability

Every response includes:

- `source_type` — which sub-pipeline answered (pdf / sql / json_logs).
- `citations` — every factual claim in `answer` carries an inline tag (`[source: doc_id#chunk_id]`, `[source: sql:table]`, or `[source: log:event_id]`), and the structured `citations` field returns the corresponding sources with snippets.
- `confidence` — max similarity for PDFs, 1.0 for non-empty SQL, `min(1, len(logs)/5)` for logs. Below 0.3 the system refuses with `insufficient_context`.
- `retrieved_context` — the exact chunks / rows / log entries handed to the generator, so a reviewer can audit what informed the answer.

## Honest tradeoffs / what I'd add with more time

- **Reranker** (e.g., a cross-encoder over the top-20 ANN hits) to improve PDF precision before the generation step.
- **Query decomposition** for multi-hop questions (today the router picks exactly one source — multi-source queries get the worse half-answer).
- **Calibrated confidence.** The current score is a heuristic, not a probability. With a held-out QA set I'd fit a logistic on (max_sim, num_hits, source_type, answer_length) against correctness labels.
- **Eval harness** with a held-out QA set per role and golden citations, run in CI.
- **Streaming responses** via FastAPI SSE so users see tokens as they arrive.
- **Async retrieval** — today retrievers are sync; with `httpx.AsyncClient` and `asyncio.gather` the embedding+rerank steps could overlap.
- **Audit trail of /query itself** (who asked what, what was retrieved, what was returned). Important for any real deployment; skipped here per scope.
- **Schema-introspection for SQL** rather than a hardcoded schema string in the prompt.
- **Better SQL safety** — current defense is regex + table check. A proper sqlglot AST walk would catch CTEs and subqueries with attack surface the regex misses.
