"""Centralized RBAC. Source of truth for who can read what.

All retrievers MUST call into this module before returning content to the
generator. The LLM is never the security boundary.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Hardcoded table policy. Kept in code (not JSON) because changes here are
# code-review gated rather than data changes.
TABLE_ROLES: dict[str, list[str]] = {
    "employees": ["hr", "exec"],
    "projects":  ["engineer", "hr", "finance", "compliance", "exec"],
}


def _load_json(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


_users_cache: dict | None = None
_policy_cache: dict | None = None


def _users() -> dict:
    global _users_cache
    if _users_cache is None:
        _users_cache = _load_json(DATA / "users.json")
    return _users_cache


def _policy() -> dict:
    global _policy_cache
    if _policy_cache is None:
        _policy_cache = _load_json(DATA / "access_policy.json")
    return _policy_cache


def get_user_role(user_id: str) -> str | None:
    rec = _users().get(user_id)
    return rec["role"] if rec else None


def is_pdf_allowed(doc_id: str, role: str) -> bool:
    return role in _policy().get(doc_id, [])


def is_table_allowed(table: str, role: str) -> bool:
    return role in TABLE_ROLES.get(table, [])


def allowed_pdf_doc_ids(role: str) -> list[str]:
    return [doc for doc, roles in _policy().items() if role in roles]
