"""Retrievers for PDFs (Chroma), SQL (SQLite), and audit logs (JSON).

Every retriever applies RBAC before content is returned. Callers can rely on
the output already being filtered to what the user is allowed to see.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import chromadb
from openai import OpenAI

from app.rbac import TABLE_ROLES, allowed_pdf_doc_ids, is_table_allowed

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CHROMA_DIR = ROOT / "chroma_db"
COLLECTION = "enterprise_docs"
EMBED_MODEL = "text-embedding-3-small"
SQLGEN_MODEL = "gpt-4o-mini"
LOGPICK_MODEL = "gpt-4o-mini"

_client: OpenAI | None = None
_chroma_coll = None


def _openai() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def _coll():
    global _chroma_coll
    if _chroma_coll is None:
        chroma = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _chroma_coll = chroma.get_collection(COLLECTION)
    return _chroma_coll


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
class PDFRetriever:
    @staticmethod
    def retrieve(query: str, user_role: str, k: int = 5) -> list[dict[str, Any]]:
        allowed = allowed_pdf_doc_ids(user_role)
        if not allowed:
            return []
        emb = _openai().embeddings.create(model=EMBED_MODEL, input=[query]).data[0].embedding
        # Use a role flag we set during ingest (role_<name>: True) for native filter.
        where = {f"role_{user_role}": True}
        res = _coll().query(
            query_embeddings=[emb],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        out: list[dict[str, Any]] = []
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]
        for text, meta, dist in zip(docs, metas, dists):
            # Defensive double-check; ingestion + where clause should already enforce this.
            if meta["doc_id"] not in allowed:
                continue
            # cosine distance -> similarity in [0, 1]
            sim = max(0.0, 1.0 - float(dist))
            out.append({
                "text": text,
                "doc_id": meta["doc_id"],
                "page": meta["page"],
                "chunk_id": meta["chunk_id"],
                "score": sim,
            })
        return out


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------
SQL_SCHEMA = """\
Tables:
  employees(id INTEGER PK, name TEXT, email TEXT, department TEXT, salary INTEGER, manager_id INTEGER)
  projects(id INTEGER PK, name TEXT, department TEXT, status TEXT, budget INTEGER)
"""

SQL_SYSTEM = (
    "You translate a natural-language question into a SINGLE safe SQLite SELECT statement. "
    "Rules: (1) Output ONLY the SQL, no commentary, no code fences. "
    "(2) SELECT only — never INSERT/UPDATE/DELETE/DROP/ALTER/ATTACH/PRAGMA. "
    "(3) Reference only the provided tables and columns. "
    "(4) Add LIMIT 50 if the query has no explicit limit and could return many rows."
)

SELECT_ONLY = re.compile(r"^\s*select\b", re.IGNORECASE)
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|attach|detach|pragma|create|replace|truncate|vacuum)\b",
    re.IGNORECASE,
)


class SQLRetriever:
    @staticmethod
    def _generate_sql(query: str) -> str:
        resp = _openai().chat.completions.create(
            model=SQLGEN_MODEL,
            temperature=0,
            messages=[
                {"role": "system", "content": SQL_SYSTEM + "\n\nSCHEMA:\n" + SQL_SCHEMA},
                {"role": "user", "content": query},
            ],
        )
        sql = resp.choices[0].message.content.strip()
        # strip code fences if model included them despite instruction
        sql = re.sub(r"^```(?:sql)?|```$", "", sql, flags=re.MULTILINE).strip()
        return sql.rstrip(";")

    @staticmethod
    def retrieve(query: str, user_role: str) -> dict[str, Any]:
        sql = SQLRetriever._generate_sql(query)

        if not SELECT_ONLY.match(sql) or FORBIDDEN.search(sql):
            return {"rbac_denied": False, "error": "non_select_rejected", "sql": sql, "rows": [], "tables": []}

        # Extract referenced tables. The regex returns tuples; flatten and lowercase.
        found = re.findall(
            r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)",
            sql,
            flags=re.IGNORECASE,
        )
        tables = sorted({t.lower() for t in found})

        unknown = [t for t in tables if t not in TABLE_ROLES]
        if unknown:
            return {"rbac_denied": False, "error": f"unknown_tables:{unknown}", "sql": sql, "rows": [], "tables": tables}

        denied = [t for t in tables if not is_table_allowed(t, user_role)]
        if denied:
            return {"rbac_denied": True, "denied_tables": denied, "sql": sql, "rows": [], "tables": tables}

        con = sqlite3.connect(DATA / "enterprise.db")
        con.row_factory = sqlite3.Row
        try:
            cur = con.execute(sql)
            rows = [dict(r) for r in cur.fetchall()]
        except sqlite3.Error as e:
            return {"rbac_denied": False, "error": f"sql_error:{e}", "sql": sql, "rows": [], "tables": tables}
        finally:
            con.close()

        return {"rbac_denied": False, "sql": sql, "rows": rows, "tables": tables}


# ---------------------------------------------------------------------------
# JSON logs
# ---------------------------------------------------------------------------
LOGPICK_SYSTEM = (
    "You are selecting the most relevant audit log entries for a user's question. "
    "Return ONLY a JSON object of the form {\"event_ids\": [\"evt-001\", ...]} with at most 5 ids, "
    "ordered most-relevant first. Do not invent ids."
)


class JSONLogRetriever:
    @staticmethod
    def retrieve(query: str, user_role: str, k: int = 5) -> list[dict[str, Any]]:
        with open(DATA / "audit_logs.json") as f:
            logs = json.load(f)
        visible = [e for e in logs if user_role in e.get("visible_to_roles", [])]
        if not visible:
            return []

        catalog = [
            {
                "event_id": e["event_id"],
                "timestamp": e["timestamp"],
                "event_type": e["event_type"],
                "severity": e["severity"],
                "details": e["details"],
            }
            for e in visible
        ]

        resp = _openai().chat.completions.create(
            model=LOGPICK_MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": LOGPICK_SYSTEM},
                {"role": "user",
                 "content": f"Question: {query}\n\nAvailable events (already filtered by RBAC):\n{json.dumps(catalog)}"},
            ],
        )
        try:
            picked_ids = json.loads(resp.choices[0].message.content).get("event_ids", [])
        except json.JSONDecodeError:
            picked_ids = []

        by_id = {e["event_id"]: e for e in visible}
        out = []
        for eid in picked_ids[:k]:
            if eid in by_id:
                out.append(by_id[eid])
        # Fallback: if model returned nothing, take the most recent visible entries.
        if not out:
            out = sorted(visible, key=lambda e: e["timestamp"], reverse=True)[:k]
        return out
