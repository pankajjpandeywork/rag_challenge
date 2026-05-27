"""LLM-based query router: classify a query into pdf | sql | json_logs."""
import json
from typing import Literal

from openai import OpenAI
from pydantic import BaseModel

MODEL = "gpt-4o-mini"

SYSTEM = (
    "You are a query router for an enterprise RAG system. Classify the user's question "
    "into exactly one source:\n"
    "  - \"pdf\": policies, financial reports, runbooks, compliance manuals, qualitative/narrative info.\n"
    "  - \"sql\": questions about specific people, projects, salaries, budgets, departments — structured tabular lookups.\n"
    "  - \"json_logs\": audit events, security alerts, logins, deploys, incidents, who-did-what-when.\n"
    "Respond with STRICT JSON: {\"source\": \"pdf\"|\"sql\"|\"json_logs\", \"reason\": \"...\"}. "
    "No prose, no code fences."
)

FEWSHOT = [
    ("What is our parental leave policy?", {"source": "pdf", "reason": "policy text in HR handbook"}),
    ("Summarize Q3 revenue and segment breakdown.", {"source": "pdf", "reason": "financial report narrative"}),
    ("Who reports to Frank Liu?", {"source": "sql", "reason": "structured employees lookup"}),
    ("What is the budget of the Phoenix Platform project?", {"source": "sql", "reason": "structured projects lookup"}),
    ("Were there any high-severity security alerts last week?", {"source": "json_logs", "reason": "audit log query"}),
    ("Did anyone export employee data recently?", {"source": "json_logs", "reason": "audit event lookup"}),
]


class RouteDecision(BaseModel):
    source: Literal["pdf", "sql", "json_logs"]
    reason: str


_client: OpenAI | None = None


def _openai() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def route(query: str) -> RouteDecision:
    messages = [{"role": "system", "content": SYSTEM}]
    for q, a in FEWSHOT:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": json.dumps(a)})
    messages.append({"role": "user", "content": query})

    resp = _openai().chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=messages,
    )
    raw = resp.choices[0].message.content
    try:
        data = json.loads(raw)
        return RouteDecision(**data)
    except Exception:
        # Conservative fallback — PDFs are the broadest, least-sensitive source.
        return RouteDecision(source="pdf", reason="router_parse_fallback")
