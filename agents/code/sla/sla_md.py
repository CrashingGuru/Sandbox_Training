"""
Round-trip between SLAFacts and a human-readable Markdown document.

Convention:
  - Scalar fields live under `## <Section>` with bullet entries `- key: value`.
  - List-of-row fields live under their own `## <Section>` as a Markdown table.

Sections (order matters for the generated .md, not for parsing):
    ## Parties
    ## Service
    ## Term
    ## Commercial
    ## Governance
    ## Incident Management        (service_level_area, sla, description, target)
    ## Problem Management         (same)
    ## Request Management         (same)
    ## Change Management          (same)
    ## Change Management Service Levels   (service_level_area, description, target)
    ## Priority                   (level, description)
    ## Availability               (service_type, parameter, target)
    ## Escalation                 (level, name, email, phone)
    ## Provider Contacts          (name, designation, phone, email)
    ## Receiver Contacts          (name, designation, phone, email)
    ## Signatories                (party, name, title, date)
"""
from __future__ import annotations
import re
from typing import List, Tuple

from sla_facts import (
    SLAFacts, Contact, EscalationContact, Signatory,
    TableRow, PriorityRow, AvailabilityRow,
)

# Map section header -> list of scalar field names
SCALAR_SECTIONS = {
    "Parties": [
        "service_provider_name", "service_provider_desc",
        "service_receiver_name", "service_receiver_addr",
        "recital_provider",     "recital_receiver",
    ],
    "Service": [
        "service_name", "service_description", "tenant_account",
    ],
    "Term": [
        "agreement_date", "effective_date", "initial_term",
        "post_term_retention_days", "fees_notice_months", "taxes_responsibility_days",
    ],
    "Commercial": [
        "include_fees", "currency", "billing_cadence", "payment_terms", "commercial_ref",
    ],
    "Governance": [
        "country_name", "breach_notice_window",
        "mediation_body", "arbitration_body", "arbitration_place", "governing_law",
    ],
}

TABLE_SECTIONS = {
    "Incident Management":     ("incident_mgmt",  TableRow,         ["service_level_area", "sla", "description", "target"]),
    "Problem Management":      ("problem_mgmt",   TableRow,         ["service_level_area", "sla", "description", "target"]),
    "Request Management":      ("request_mgmt",   TableRow,         ["service_level_area", "sla", "description", "target"]),
    "Change Management":       ("change_mgmt",    TableRow,         ["service_level_area", "sla", "description", "target"]),
    "Change Management Service Levels":
                               ("change_levels",  TableRow,         ["service_level_area", "description", "target"]),
    "Priority":                ("priority",       PriorityRow,      ["level", "description"]),
    "Availability":            ("availability",   AvailabilityRow,  ["service_type", "parameter", "target"]),
    "Escalation":              ("escalation",     EscalationContact,["level", "name", "email", "phone"]),
    "Provider Contacts":       ("provider_contacts", Contact,       ["name", "designation", "phone", "email"]),
    "Receiver Contacts":       ("receiver_contacts", Contact,       ["name", "designation", "phone", "email"]),
    "Signatories":             ("signatories",    Signatory,        ["party", "name", "title", "date"]),
}


# ------------------------------------------------------------------ to_md
def _h2(name: str) -> str:
    return f"## {name}\n"

def _scalar_bullets(facts: SLAFacts, fields: list[str]) -> str:
    d = facts.model_dump()
    out = []
    for k in fields:
        v = d.get(k, "")
        if isinstance(v, bool):
            v = "true" if v else "false"
        out.append(f"- {k}: {v}")
    return "\n".join(out) + "\n"

def _table_md(rows: list, columns: list[str]) -> str:
    # Headers with the user-friendly label; matching column name below
    hdr_labels = [c.replace("_", " ").title() for c in columns]
    lines = ["| " + " | ".join(hdr_labels) + " |",
             "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        vals = []
        for c in columns:
            v = getattr(row, c, "") if hasattr(row, c) else ""
            # Escape pipes in text so the table stays valid
            vals.append(str(v).replace("|", "\\|"))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines) + "\n"


def facts_to_md(facts: SLAFacts) -> str:
    out: list[str] = ["# SLA Facts", ""]
    for section, fields in SCALAR_SECTIONS.items():
        out.append(_h2(section))
        out.append(_scalar_bullets(facts, fields))
        out.append("")
    for section, (attr, _cls, cols) in TABLE_SECTIONS.items():
        out.append(_h2(section))
        rows = getattr(facts, attr, []) or []
        if rows:
            out.append(_table_md(rows, cols))
        else:
            out.append("_(empty — defaults will be used at render time)_\n")
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- from_md
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*-\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$")
_TABLE_ROW_RE = re.compile(r"^\s*\|(.+)\|\s*$")

def _split_sections(md: str) -> List[Tuple[str, List[str]]]:
    lines = md.splitlines()
    sections: List[Tuple[str, List[str]]] = []
    cur_name = None
    cur_lines: List[str] = []
    for ln in lines:
        m = _H2_RE.match(ln)
        if m:
            if cur_name is not None:
                sections.append((cur_name, cur_lines))
            cur_name = m.group(1).strip()
            cur_lines = []
        else:
            if cur_name is not None:
                cur_lines.append(ln)
    if cur_name is not None:
        sections.append((cur_name, cur_lines))
    return sections

def _parse_bullets(lines: List[str]) -> dict:
    out: dict = {}
    for ln in lines:
        m = _BULLET_RE.match(ln)
        if not m: continue
        key = m.group(1).strip()
        val = m.group(2).strip()
        if val.lower() in {"true", "false"}:
            out[key] = (val.lower() == "true")
        else:
            out[key] = val
    return out

def _parse_table(lines: List[str], columns: list[str]) -> list[dict]:
    """Parse rows from the first table block in `lines`, mapping by column order
       (ignores the header labels and the --- separator)."""
    rows_raw = [l for l in lines if _TABLE_ROW_RE.match(l)]
    if len(rows_raw) < 2:
        return []
    # First two lines are header + separator; remaining are data
    data_lines = [l for l in rows_raw[2:]
                  if not all(c.strip() in ("", "-", ":") for c in l.strip("|").split("|"))]
    out = []
    for dl in data_lines:
        cells = [c.strip().replace("\\|", "|") for c in dl.strip("|").split("|")]
        if len(cells) < len(columns):
            cells = cells + [""] * (len(columns) - len(cells))
        cells = cells[:len(columns)]
        row = {col: cells[i] for i, col in enumerate(columns)}
        if any(v for v in row.values()):
            out.append(row)
    return out


def md_to_facts(md: str) -> SLAFacts:
    sections = _split_sections(md)
    scalar_fields: dict = {}
    table_fields: dict = {}

    # Normalise section names for lookup (case-insensitive)
    scalar_by_norm = {k.lower(): (k, v) for k, v in SCALAR_SECTIONS.items()}
    table_by_norm  = {k.lower(): (k, v) for k, v in TABLE_SECTIONS.items()}

    for name, lines in sections:
        key = name.lower()
        if key in scalar_by_norm:
            _, fields = scalar_by_norm[key]
            parsed = _parse_bullets(lines)
            # Only accept known field names
            for fld in fields:
                if fld in parsed:
                    scalar_fields[fld] = parsed[fld]
        elif key in table_by_norm:
            _, (attr, cls, cols) = table_by_norm[key]
            raw_rows = _parse_table(lines, cols)
            table_fields[attr] = [cls(**r) for r in raw_rows]

    return SLAFacts(**scalar_fields, **table_fields)
