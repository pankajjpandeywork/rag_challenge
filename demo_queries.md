# Demo Queries

All examples assume the service is running at `http://localhost:8000` and the dataset has been generated and ingested.

Each block shows the request and the expected high-level behavior.

---

### 1. dave (exec) — "What was our Q3 revenue?"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"dave","query":"What was our Q3 revenue?"}' | jq
```

**Expected:** `source_type: "pdf"`, `refused: false`. Answer cites a chunk from `q3_financials.pdf` (e.g. `[source: q3_financials.pdf#q3_financials.pdf::p1::c0]`) and reports $48.2M.

---

### 2. bob (engineer) — "What was our Q3 revenue?"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"bob","query":"What was our Q3 revenue?"}' | jq
```

**Expected:** `source_type: "pdf"`, `refused: true`, `refusal_reason: "insufficient_context"`. The Chroma role filter excludes `q3_financials.pdf` for `engineer`, so no chunks come back and the generator never sees finance content. The `retrieved_context` is empty — proof that RBAC was enforced *before* generation.

---

### 3. alice (hr) — "List employees in the engineering department"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"alice","query":"List employees in the engineering department"}' | jq
```

**Expected:** `source_type: "sql"`, `refused: false`. The router picks `sql`; the LLM generates a `SELECT ... FROM employees WHERE department = 'Engineering'`; the table `employees` is allowed for role `hr`; the answer cites `[source: sql:employees]` and lists Bob, Eve, Frank, Henry.

---

### 4. bob (engineer) — "List employees in the engineering department"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"bob","query":"List employees in the engineering department"}' | jq
```

**Expected:** `refused: true`, `refusal_reason: "rbac_denied"`, `source_type: "sql"`. The generated SQL targets `employees`, which is restricted to `hr` and `exec`. The denial happens *before* the query executes — the response includes the generated SQL and `denied_tables: ["employees"]` for explainability.

---

### 5. carol (finance) — "Were there any high-severity security alerts last week?"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"carol","query":"Were there any high-severity security alerts last week?"}' | jq
```

**Expected:** `source_type: "json_logs"`, `refused: false`. The audit log is pre-filtered to entries where `finance` ∈ `visible_to_roles`, then the LLM picks the most relevant — high/critical security alerts (evt-004, evt-007, evt-010, evt-020). Answer cites `[source: log:evt-010]` etc.

---

### 6. dave (exec) — "What is the meaning of life?"

```bash
curl -s -X POST localhost:8000/query -H 'content-type: application/json' \
  -d '{"user_id":"dave","query":"What is the meaning of life?"}' | jq
```

**Expected:** `refused: true`, `refusal_reason: "insufficient_context"`. Even though dave can read every PDF, no chunks score above the confidence floor (or the generator returns `INSUFFICIENT_CONTEXT`). The system refuses rather than hallucinate.

---

## What each demo proves

| # | Property demonstrated |
|---|------------------------|
| 1 | Happy path — PDF route + citation |
| 2 | RBAC filters PDFs at retrieval, not at generation |
| 3 | NL → safe SELECT, executes, cites |
| 4 | SQL RBAC denial happens before query execution |
| 5 | Audit log RBAC via `visible_to_roles`, LLM-ranked |
| 6 | Confidence gate + `INSUFFICIENT_CONTEXT` prevents hallucination |
