"""Generate synthetic dataset: 4 PDFs, SQLite db, audit logs, users, access policy."""
import json
import os
import sqlite3
from pathlib import Path

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PDFS = DATA / "pdfs"
PDFS.mkdir(parents=True, exist_ok=True)


def write_pdf(path: Path, title: str, sections: list[tuple[str, str]]):
    doc = SimpleDocTemplate(str(path), pagesize=LETTER)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
    for heading, body in sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        story.append(Paragraph(body, styles["BodyText"]))
        story.append(Spacer(1, 10))
    doc.build(story)


def gen_pdfs():
    write_pdf(
        PDFS / "hr_policy.pdf",
        "Acme Corp HR Policy Handbook",
        [
            ("Leave Policy",
             "Full-time employees accrue 20 days of paid vacation annually plus 10 sick days. "
             "Unused vacation up to 5 days carries over to the next calendar year. "
             "Parental leave is 16 weeks fully paid for the primary caregiver and 6 weeks for the secondary caregiver. "
             "Bereavement leave is 5 days for immediate family."),
            ("Remote Work",
             "Acme operates a hybrid model. Employees are expected onsite Tuesday through Thursday. "
             "Fully remote arrangements require VP-level approval and a documented business case. "
             "Home office stipend is $750 per year, reimbursable through Workday."),
            ("Code of Conduct",
             "All employees must complete annual anti-harassment training within 30 days of hire. "
             "Conflicts of interest must be disclosed to HR within 5 business days. "
             "Violations are reviewed by the Ethics Committee and may result in termination."),
            ("Performance Reviews",
             "Reviews occur twice yearly in June and December. Compensation adjustments are effective January 1. "
             "Promotions require manager sponsorship and skip-level approval."),
        ],
    )

    write_pdf(
        PDFS / "q3_financials.pdf",
        "Acme Corp Q3 2025 Financial Report",
        [
            ("Executive Summary",
             "Q3 2025 revenue reached $48.2M, a 17% year-over-year increase. "
             "Operating margin expanded to 22.4% driven by SaaS gross margin improvements. "
             "Free cash flow for the quarter was $9.1M."),
            ("Revenue by Segment",
             "Enterprise SaaS contributed $31.5M (65% of revenue). "
             "Professional Services contributed $11.2M. "
             "Hardware and licensing contributed $5.5M, down 4% YoY as expected given the planned wind-down."),
            ("Operating Expenses",
             "Total operating expenses were $37.4M. R&D spend was $12.1M, up 22% YoY reflecting hiring in the AI platform team. "
             "Sales and marketing was $14.8M. G&A was $10.5M including a one-time $1.2M legal settlement."),
            ("Outlook",
             "Q4 guidance is $51M to $53M in revenue. Full year 2025 guidance is reaffirmed at $185M to $190M. "
             "We expect operating margin of 23% for the full year."),
        ],
    )

    write_pdf(
        PDFS / "engineering_runbook.pdf",
        "Acme Engineering Runbook",
        [
            ("Deployment Process",
             "All production deploys go through the staging environment first. "
             "Canary rollout is required for any service with more than 100 RPS, starting at 5% for 30 minutes. "
             "Rollback must be possible within 2 minutes via the deploy dashboard."),
            ("Incident Response",
             "Sev1 incidents page the primary on-call immediately via PagerDuty. "
             "The Incident Commander declares severity within 10 minutes. "
             "A blameless postmortem is required within 5 business days for all Sev1 and Sev2 events."),
            ("On-Call Rotation",
             "Each service team maintains a primary and secondary rotation. "
             "Shifts are 7 days, Monday 9am handoff. "
             "Compensation is $500 per week of primary on-call plus time-in-lieu for incidents handled outside business hours."),
            ("Database Migrations",
             "All schema changes require review by the data platform team. "
             "Migrations on tables larger than 10M rows must use online schema change tooling. "
             "Destructive migrations (DROP, TRUNCATE) require sign-off from the service owner and on-call."),
        ],
    )

    write_pdf(
        PDFS / "compliance_manual.pdf",
        "Acme Corp Compliance Manual",
        [
            ("Data Classification",
             "Data is classified as Public, Internal, Confidential, or Restricted. "
             "Customer PII is always Restricted and must be encrypted at rest using AES-256. "
             "Access to Restricted data requires documented business justification and quarterly access reviews."),
            ("Audit Requirements",
             "SOC 2 Type II audit is conducted annually. Evidence collection runs from January to October. "
             "All production access events are logged and retained for 7 years. "
             "Audit log integrity is verified monthly via cryptographic hash chain."),
            ("Vendor Risk",
             "New vendors handling Confidential or Restricted data require a security questionnaire and DPA. "
             "Annual reassessment is mandatory for tier-1 vendors. "
             "Vendor offboarding must complete data deletion within 30 days of contract termination."),
            ("Incident Disclosure",
             "Security incidents involving customer data require notification to affected customers within 72 hours. "
             "Regulatory notifications follow jurisdiction-specific timelines (GDPR: 72h, CCPA: without unreasonable delay)."),
        ],
    )


def gen_sqlite():
    db_path = DATA / "enterprise.db"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            department TEXT NOT NULL,
            salary INTEGER NOT NULL,
            manager_id INTEGER
        );
        CREATE TABLE projects (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            status TEXT NOT NULL,
            budget INTEGER NOT NULL
        );
        """
    )
    employees = [
        (1, "Alice Nguyen", "alice@acme.com", "HR", 135000, None),
        (2, "Bob Martinez", "bob@acme.com", "Engineering", 165000, 6),
        (3, "Carol Patel", "carol@acme.com", "Finance", 155000, None),
        (4, "Dave Kim", "dave@acme.com", "Executive", 320000, None),
        (5, "Eve Johansson", "eve@acme.com", "Engineering", 142000, 6),
        (6, "Frank Liu", "frank@acme.com", "Engineering", 195000, 4),
        (7, "Grace Owens", "grace@acme.com", "Compliance", 138000, None),
        (8, "Henry Park", "henry@acme.com", "Engineering", 128000, 6),
    ]
    projects = [
        (1, "Phoenix Platform Rewrite", "Engineering", "active", 2400000),
        (2, "FY26 Audit Readiness", "Compliance", "active", 450000),
        (3, "Talent Pipeline Refresh", "HR", "active", 180000),
        (4, "Q4 Revenue Forecast Model", "Finance", "active", 95000),
        (5, "Legacy Hardware Wind-down", "Engineering", "on_hold", 320000),
    ]
    cur.executemany("INSERT INTO employees VALUES (?, ?, ?, ?, ?, ?)", employees)
    cur.executemany("INSERT INTO projects VALUES (?, ?, ?, ?, ?)", projects)
    con.commit()
    con.close()


def gen_audit_logs():
    logs = [
        {"event_id": "evt-001", "timestamp": "2026-05-20T08:14:02Z", "event_type": "login_success",
         "user": "alice", "severity": "info", "details": "MFA login from corporate IP",
         "visible_to_roles": ["hr", "compliance", "exec"]},
        {"event_id": "evt-002", "timestamp": "2026-05-20T09:02:47Z", "event_type": "login_failure",
         "user": "unknown", "severity": "medium", "details": "Five failed attempts on bob@acme.com from 185.220.x.x",
         "visible_to_roles": ["compliance", "engineer", "exec"]},
        {"event_id": "evt-003", "timestamp": "2026-05-20T11:33:10Z", "event_type": "data_export",
         "user": "carol", "severity": "info", "details": "Exported Q3 financial summary to CSV",
         "visible_to_roles": ["finance", "compliance", "exec"]},
        {"event_id": "evt-004", "timestamp": "2026-05-21T03:18:55Z", "event_type": "security_alert",
         "user": "system", "severity": "high", "details": "Anomalous outbound traffic from prod-db-02 to unknown host",
         "visible_to_roles": ["engineer", "compliance", "exec", "finance"]},
        {"event_id": "evt-005", "timestamp": "2026-05-21T07:45:12Z", "event_type": "policy_change",
         "user": "dave", "severity": "info", "details": "Updated access policy for compliance_manual.pdf",
         "visible_to_roles": ["compliance", "exec"]},
        {"event_id": "evt-006", "timestamp": "2026-05-21T14:22:01Z", "event_type": "login_success",
         "user": "bob", "severity": "info", "details": "SSO login via Okta",
         "visible_to_roles": ["engineer", "compliance", "exec"]},
        {"event_id": "evt-007", "timestamp": "2026-05-22T01:09:33Z", "event_type": "security_alert",
         "user": "system", "severity": "high", "details": "Privilege escalation detected on staging cluster, contained automatically",
         "visible_to_roles": ["engineer", "compliance", "exec", "finance"]},
        {"event_id": "evt-008", "timestamp": "2026-05-22T10:00:00Z", "event_type": "access_review",
         "user": "grace", "severity": "info", "details": "Quarterly access review completed for Restricted data",
         "visible_to_roles": ["compliance", "exec"]},
        {"event_id": "evt-009", "timestamp": "2026-05-22T15:47:18Z", "event_type": "config_change",
         "user": "frank", "severity": "low", "details": "Updated retry policy on payments-api",
         "visible_to_roles": ["engineer", "exec"]},
        {"event_id": "evt-010", "timestamp": "2026-05-23T02:11:09Z", "event_type": "security_alert",
         "user": "system", "severity": "critical", "details": "Possible data exfiltration attempt blocked at egress firewall",
         "visible_to_roles": ["engineer", "compliance", "exec", "finance"]},
        {"event_id": "evt-011", "timestamp": "2026-05-23T08:30:44Z", "event_type": "login_success",
         "user": "dave", "severity": "info", "details": "Executive dashboard access",
         "visible_to_roles": ["exec"]},
        {"event_id": "evt-012", "timestamp": "2026-05-23T12:15:22Z", "event_type": "deploy",
         "user": "bob", "severity": "info", "details": "Deployed phoenix-api v4.7.2 to production via canary",
         "visible_to_roles": ["engineer", "exec"]},
        {"event_id": "evt-013", "timestamp": "2026-05-23T19:48:01Z", "event_type": "incident_open",
         "user": "frank", "severity": "high", "details": "Sev2 incident opened: elevated 5xx on phoenix-api",
         "visible_to_roles": ["engineer", "exec"]},
        {"event_id": "evt-014", "timestamp": "2026-05-23T20:42:30Z", "event_type": "incident_close",
         "user": "frank", "severity": "info", "details": "Sev2 incident closed, rollback completed, 38 min MTTR",
         "visible_to_roles": ["engineer", "exec"]},
        {"event_id": "evt-015", "timestamp": "2026-05-24T06:00:00Z", "event_type": "audit_log_verify",
         "user": "system", "severity": "info", "details": "Monthly hash chain verification passed",
         "visible_to_roles": ["compliance", "exec"]},
        {"event_id": "evt-016", "timestamp": "2026-05-24T11:27:54Z", "event_type": "data_export",
         "user": "alice", "severity": "medium", "details": "Exported employee roster for FY26 planning",
         "visible_to_roles": ["hr", "compliance", "exec"]},
        {"event_id": "evt-017", "timestamp": "2026-05-25T09:14:11Z", "event_type": "vendor_added",
         "user": "grace", "severity": "info", "details": "Onboarded vendor: DataScrub Inc, tier-2",
         "visible_to_roles": ["compliance", "exec"]},
        {"event_id": "evt-018", "timestamp": "2026-05-25T16:03:48Z", "event_type": "security_alert",
         "user": "system", "severity": "medium", "details": "Unusual login geography for carol@acme.com (Lisbon)",
         "visible_to_roles": ["finance", "compliance", "exec"]},
        {"event_id": "evt-019", "timestamp": "2026-05-26T10:55:30Z", "event_type": "permission_grant",
         "user": "alice", "severity": "low", "details": "Granted hr_analyst role to new hire eve@acme.com",
         "visible_to_roles": ["hr", "compliance", "exec"]},
        {"event_id": "evt-020", "timestamp": "2026-05-26T22:19:07Z", "event_type": "security_alert",
         "user": "system", "severity": "high", "details": "Brute force attempt against VPN endpoint, source blocked",
         "visible_to_roles": ["engineer", "compliance", "exec", "finance"]},
    ]
    with open(DATA / "audit_logs.json", "w") as f:
        json.dump(logs, f, indent=2)


def gen_users():
    users = {
        "alice": {"name": "Alice Nguyen", "role": "hr"},
        "bob":   {"name": "Bob Martinez", "role": "engineer"},
        "carol": {"name": "Carol Patel", "role": "finance"},
        "dave":  {"name": "Dave Kim", "role": "exec"},
    }
    with open(DATA / "users.json", "w") as f:
        json.dump(users, f, indent=2)


def gen_access_policy():
    policy = {
        "hr_policy.pdf":         ["hr", "exec"],
        "q3_financials.pdf":     ["finance", "exec"],
        "engineering_runbook.pdf": ["engineer", "exec"],
        "compliance_manual.pdf": ["compliance", "exec"],
    }
    with open(DATA / "access_policy.json", "w") as f:
        json.dump(policy, f, indent=2)


if __name__ == "__main__":
    print("Generating PDFs...")
    gen_pdfs()
    print("Generating SQLite database...")
    gen_sqlite()
    print("Generating audit logs...")
    gen_audit_logs()
    print("Generating users...")
    gen_users()
    print("Generating access policy...")
    gen_access_policy()
    print(f"Done. Data written to {DATA}")
