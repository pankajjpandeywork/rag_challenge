"""Build prompts, call the LLM, enforce citation format, compute confidence."""
from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from app.schemas import Citation

MODEL = "gpt-4o-mini"
CONFIDENCE_FLOOR = 0.3
INSUFFICIENT = "INSUFFICIENT_CONTEXT"

SYSTEM_PROMPT = (
    "You are an enterprise assistant answering ONLY from the provided context blocks.\n"
    "Rules:\n"
    "  1. Use ONLY facts contained in the numbered context blocks. Do not use outside knowledge.\n"
    "  2. Every factual claim MUST end with a citation in one of these forms:\n"
    "       [source: doc_id#chunk_id]   for PDF context\n"
    "       [source: sql:table]         for SQL rows\n"
    "       [source: log:event_id]      for audit log entries\n"
    "  3. If the context does not contain enough information to answer, respond with EXACTLY: "
    f"{INSUFFICIENT}\n"
    "  4. Be concise. Do not speculate, do not apologize, do not restate the question."
)


_client: OpenAI | None = None


def _openai() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


# ---------------------------------------------------------------------------
# Context block formatting per source type
# ---------------------------------------------------------------------------
def _pdf_blocks(chunks: list[dict[str, Any]]) -> tuple[str, list[Citation]]:
    blocks, cites = [], []
    for i, c in enumerate(chunks, 1):
        tag = f"{c['doc_id']}#{c['chunk_id']}"
        blocks.append(f"[{i}] (source: {tag}, page {c['page']})\n{c['text']}")
        cites.append(Citation(source=tag, snippet=c["text"][:240]))
    return "\n\n".join(blocks), cites


def _sql_blocks(sql_result: dict[str, Any]) -> tuple[str, list[Citation]]:
    rows = sql_result["rows"]
    tables = sql_result.get("tables") or []
    table_tag = tables[0] if tables else "result"
    pretty = json.dumps(rows, indent=2, default=str)
    block = (
        f"[1] (source: sql:{table_tag})\n"
        f"SQL: {sql_result['sql']}\n"
        f"Rows ({len(rows)}):\n{pretty}"
    )
    cite = Citation(source=f"sql:{table_tag}", snippet=pretty[:240])
    return block, [cite]


def _log_blocks(logs: list[dict[str, Any]]) -> tuple[str, list[Citation]]:
    blocks, cites = [], []
    for i, e in enumerate(logs, 1):
        tag = f"log:{e['event_id']}"
        line = (f"{e['timestamp']} | {e['event_type']} | severity={e['severity']} "
                f"| user={e['user']} | {e['details']}")
        blocks.append(f"[{i}] (source: {tag})\n{line}")
        cites.append(Citation(source=tag, snippet=line[:240]))
    return "\n\n".join(blocks), cites


# ---------------------------------------------------------------------------
# Confidence
# ---------------------------------------------------------------------------
def _confidence(source_type: str, payload: Any) -> float:
    if source_type == "pdf":
        return max((c["score"] for c in payload), default=0.0)
    if source_type == "sql":
        return 1.0 if payload.get("rows") else 0.0
    if source_type == "json_logs":
        return min(1.0, len(payload) / 5.0)
    return 0.0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def generate(query: str, source_type: str, payload: Any) -> dict[str, Any]:
    """payload shape:
      - pdf:       list[dict] of chunks
      - sql:       dict with rows/sql/tables
      - json_logs: list[dict] of events
    """
    confidence = _confidence(source_type, payload)

    empty = (
        (source_type == "pdf" and not payload)
        or (source_type == "sql" and not payload.get("rows"))
        or (source_type == "json_logs" and not payload)
    )
    if empty or confidence < CONFIDENCE_FLOOR:
        return {
            "answer": None,
            "refused": True,
            "refusal_reason": "insufficient_context",
            "citations": [],
            "confidence": confidence,
        }

    if source_type == "pdf":
        context, cites = _pdf_blocks(payload)
    elif source_type == "sql":
        context, cites = _sql_blocks(payload)
    else:
        context, cites = _log_blocks(payload)

    resp = _openai().chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Question: {query}\n\nContext:\n{context}"},
        ],
    )
    answer = resp.choices[0].message.content.strip()

    if answer == INSUFFICIENT:
        return {
            "answer": None,
            "refused": True,
            "refusal_reason": "insufficient_context",
            "citations": [],
            "confidence": confidence,
        }

    return {
        "answer": answer,
        "refused": False,
        "refusal_reason": None,
        "citations": cites,
        "confidence": confidence,
    }
