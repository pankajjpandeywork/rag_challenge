"""FastAPI entrypoint: POST /query, GET /health."""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from app import rbac, router
from app.generator import generate
from app.retrievers import JSONLogRetriever, PDFRetriever, SQLRetriever
from app.schemas import QueryRequest, QueryResponse

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

app = FastAPI(title="Enterprise RAG", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    role = rbac.get_user_role(req.user_id)
    if role is None:
        raise HTTPException(status_code=404, detail=f"unknown user: {req.user_id}")

    decision = router.route(req.query)
    source = decision.source

    if source == "pdf":
        chunks = PDFRetriever.retrieve(req.query, role)
        if not chunks:
            # No retrievable PDF context for this role at all -> RBAC denial if the
            # role has no readable PDFs, otherwise insufficient context.
            if not rbac.allowed_pdf_doc_ids(role):
                return QueryResponse(
                    answer=None, refused=True, refusal_reason="rbac_denied",
                    source_type="pdf", citations=[], confidence=0.0, retrieved_context=[],
                )
            # role has docs but none matched -> let generator return insufficient
        gen = generate(req.query, "pdf", chunks)
        return QueryResponse(
            **gen,
            source_type="pdf",
            retrieved_context=chunks,
        )

    if source == "sql":
        result = SQLRetriever.retrieve(req.query, role)
        if result.get("rbac_denied"):
            return QueryResponse(
                answer=None, refused=True, refusal_reason="rbac_denied",
                source_type="sql", citations=[], confidence=0.0,
                retrieved_context=[{"sql": result["sql"], "denied_tables": result["denied_tables"]}],
            )
        if result.get("error"):
            return QueryResponse(
                answer=None, refused=True, refusal_reason="insufficient_context",
                source_type="sql", citations=[], confidence=0.0,
                retrieved_context=[{"sql": result["sql"], "error": result["error"]}],
            )
        gen = generate(req.query, "sql", result)
        return QueryResponse(
            **gen,
            source_type="sql",
            retrieved_context=[{"sql": result["sql"], "rows": result["rows"], "tables": result["tables"]}],
        )

    # json_logs
    logs = JSONLogRetriever.retrieve(req.query, role)
    if not logs:
        return QueryResponse(
            answer=None, refused=True, refusal_reason="insufficient_context",
            source_type="json_logs", citations=[], confidence=0.0, retrieved_context=[],
        )
    gen = generate(req.query, "json_logs", logs)
    return QueryResponse(
        **gen,
        source_type="json_logs",
        retrieved_context=logs,
    )
