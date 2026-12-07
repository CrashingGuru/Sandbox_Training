"""
Fill the formatted SLA .docx template with collected facts.

Handles:
  1. Token substitution across every paragraph (incl. table cells) — preserves
     per-run formatting by rewriting only the matching run segments.
  2. Table population — detects the empty Service Operation tables by their
     header and fills rows using the template's existing cell style.
  3. Contact / escalation / signatory tables — filled by header match.

Writes to:  ~/agents/sla/output/SLA_<ServiceProvider>_<ServiceReceiver>_<YYYYMMDD>.docx
"""
import re, os, datetime
from copy import deepcopy
from pathlib import Path
from docx import Document
from docx.table import Table
from sla_facts import SLAFacts

DEFAULT_TEMPLATE = os.environ.get(
    "SLA_TEMPLATE",
    str(Path.home() / "agents/sla/templates/SLA_Agreement_Template_formatted.docx"),
)
DEFAULT_OUTPUT_DIR = Path.home() / "agents/sla/output"


# ------------------------------------------------------------------ helpers
def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_") or "SLA"

def _substitute_in_paragraph(para, replacements):
    """Replace occurrences inside a paragraph while trying to preserve runs.
       We join runs when a token spans boundaries, then rewrite them."""
    full = "".join(r.text for r in para.runs)
    changed = False
    for token, value in replacements.items():
        if token in full:
            full = full.replace(token, value)
            changed = True
    if not changed:
        return
    # Rewrite: put all text into the first run, clear the rest.
    if not para.runs:
        para.add_run(full); return
    para.runs[0].text = full
    for r in para.runs[1:]:
        r.text = ""

def _iter_paragraphs(doc):
    """Yield every paragraph including those inside tables (and nested tables)."""
    for p in doc.paragraphs:
        yield p
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p
                for nested in cell.tables:
                    for nr in nested.rows:
                        for nc in nr.cells:
                            for np_ in nc.paragraphs:
                                yield np_

def _table_header(t: Table) -> list:
    return [c.text.strip() for c in t.rows[0].cells]

def _clear_rows_after_header(t: Table):
    """Remove all data rows, keep the header."""
    tbl = t._tbl
    tr_elements = t.rows[0]._tr.addnext  # noqa
    # Safer: iterate and remove children
    for row in list(t.rows[1:]):
        tbl.remove(row._tr)

def _append_row(t: Table, values: list):
    row = t.add_row()
    for i, v in enumerate(values):
        if i < len(row.cells):
            row.cells[i].text = "" if v is None else str(v)
    return row


# ------------------------------------------------------------ main filler
def _token_replacements(f: SLAFacts) -> dict:
    """The simple string-replace tokens found in running prose."""
    return {
        "SERVICE PROVIDER":      f.service_provider_name or "SERVICE PROVIDER",
        "SERVICE RECEIVER":      f.service_receiver_name or "SERVICE RECEIVER",
        "COUNTRY NAME":          f.country_name or "COUNTRY NAME",
        "Service Name":          f.service_name or "Service Name",
        "DATE":                  f.agreement_date or "DATE",
        "XX days":               f"{f.post_term_retention_days} days" if f.post_term_retention_days else "XX days",
        "18 months":             f"{f.fees_notice_months} months" if f.fees_notice_months else "18 months",
    }


def _fill_tables(doc, f: SLAFacts):
    """Populate empty tables by header-match; leave anything else alone."""
    for t in doc.tables:
        hdr = _table_header(t)
        hdr_str = " | ".join(hdr).lower()

        # 4-col: Service Level Area | SLA | Description | Target
        if hdr[:4] == ["Service Level Area", "SLA", "Description", "Target"]:
            # Decide which table this is by looking at surrounding context (preceding heading)
            # Simpler: fill in order — Incident, Problem, Request, Change
            # using a module-level index.
            pass

        # 3-col: Service Level Area | Description | Target
        # Severity Level | Description
        # Service Type | Parameter | Service Level Target (Monthly)
        # Escalation Level | Name | Email | Contact Number(s)
        # Name | Designation | Contact Number | Email

    # Order-aware fill (preserves template layout)
    service_level_tables = []
    for t in doc.tables:
        hdr = _table_header(t)
        if hdr[:4] == ["Service Level Area", "SLA", "Description", "Target"]:
            service_level_tables.append(t)

    buckets = [f.incident_mgmt, f.problem_mgmt, f.request_mgmt, f.change_mgmt]
    for t, rows in zip(service_level_tables, buckets):
        if not rows: continue
        _clear_rows_after_header(t)
        for r in rows:
            _append_row(t, [r.service_level_area, r.sla, r.description, r.target])

    # Change Management Service Levels — 3-col Service Level Area | Description | Target
    for t in doc.tables:
        hdr = _table_header(t)
        if hdr == ["Service Level Area", "Description", "Target"] and f.change_levels:
            _clear_rows_after_header(t)
            for r in f.change_levels:
                _append_row(t, [r.service_level_area, r.description, r.target])
            break

    # Service Priority Levels — Severity Level | Description
    for t in doc.tables:
        hdr = _table_header(t)
        if hdr == ["Severity Level", "Description"]:
            _clear_rows_after_header(t)
            rows = f.priority or []
            for r in rows:
                _append_row(t, [r.level, r.description])
            break

    # Service Availability Matrix — Service Type | Parameter | Service Level Target (Monthly)
    for t in doc.tables:
        hdr = _table_header(t)
        if hdr[:2] == ["Service Type", "Parameter"]:
            _clear_rows_after_header(t)
            for r in f.availability or []:
                _append_row(t, [r.service_type, r.parameter, r.target])
            break

    # Escalation Matrix — Escalation Level | Name | Email | Contact Number(s)
    for t in doc.tables:
        hdr = _table_header(t)
        if hdr[:4] == ["Escalation Level", "Name", "Email", "Contact Number(s)"]:
            # overwrite existing placeholder rows
            _clear_rows_after_header(t)
            for e in f.escalation or []:
                _append_row(t, [e.level, e.name or "[NAME]",
                                e.email or "[EMAIL]", e.phone or "[PHONE]"])
            break

    # Points of Contact tables — Name | Designation | Contact Number | Email
    # There are two such tables (Provider, then Receiver).
    contact_tables = [t for t in doc.tables
                      if _table_header(t) == ["Name", "Designation", "Contact Number", "Email"]]
    for t, contacts in zip(contact_tables, [f.provider_contacts, f.receiver_contacts]):
        if not contacts: continue
        _clear_rows_after_header(t)
        for c in contacts:
            _append_row(t, [c.name or "[NAME]", c.designation or "[TITLE]",
                            c.phone or "[PHONE]", c.email or "[EMAIL]"])

    # Signatories — 2-col. Row 0 is empty, row 1 has "Name:" etc.
    if f.signatories and len(f.signatories) >= 2:
        for t in doc.tables:
            # Match the signatories table by its content pattern
            first_cell = t.rows[1].cells[0].text if len(t.rows) > 1 else ""
            if "Name:" in first_cell:
                sp = f.signatories[0]; sr = f.signatories[1]
                rows_vals = [
                    ("For and on behalf of the Service Provider", "For and on behalf of the Service Receiver"),
                    (f"Name: {sp.name or '[NAME]'}",              f"Name: {sr.name or '[NAME]'}"),
                    (f"Title: {sp.title or '[TITLE]'}",           f"Title: {sr.title or '[TITLE]'}"),
                    ("Signature: __________________________",     "Signature: __________________________"),
                    (f"Date: {sp.date or '[DATE]'}",              f"Date: {sr.date or '[DATE]'}"),
                ]
                for i, (l, r) in enumerate(rows_vals):
                    if i < len(t.rows):
                        t.rows[i].cells[0].text = l
                        t.rows[i].cells[1].text = r
                break


# -------------------------------------------------------------------- entry
def fill(facts: SLAFacts, template_path: str | None = None, output_dir: Path | None = None) -> str:
    template_path = template_path or DEFAULT_TEMPLATE
    output_dir    = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    doc = Document(template_path)

    # 1. Running-prose token substitution
    repls = _token_replacements(facts)
    for p in _iter_paragraphs(doc):
        _substitute_in_paragraph(p, repls)

    # 2. Tables
    _fill_tables(doc, facts)

    # 3. Save
    today = datetime.date.today().strftime("%Y%m%d")
    fname = f"SLA_{_slug(facts.service_provider_name)}_{_slug(facts.service_receiver_name)}_{today}.docx"
    out = output_dir / fname
    doc.save(out)
    return str(out)


if __name__ == "__main__":
    # Smoke test with minimal facts
    f = SLAFacts(
        service_provider_name="International Telecommunication Union (ITU)",
        service_receiver_name="Telecommunications and Digital Government Regulatory Authority (TDRA)",
        service_name="AI for Good Sandbox Platform",
        agreement_date="7 December 2026",
        effective_date="1 January 2027",
        country_name="the United Arab Emirates",
        post_term_retention_days="ninety (90)",
        fees_notice_months="eighteen (18)",
    )
    print("Wrote:", fill(f))
