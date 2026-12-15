"""
Minimal SLA filler: take an uploaded .docx + a {token: value} mapping, swap
every occurrence of each token across paragraphs, tables, headers and footers,
and return the filled .docx as bytes.

Tokens left in the document with no value in the mapping are untouched.
"""
from __future__ import annotations
import io
from docx import Document


def _replace_in_paragraph(p, mapping: dict[str, str]) -> None:
    """Try run-level first (preserves formatting); fall back to paragraph-level
    when a token is split across runs."""
    for run in p.runs:
        for tok, val in mapping.items():
            if tok and tok in run.text:
                run.text = run.text.replace(tok, val)
    # Fallback for tokens that straddle runs
    full = p.text
    if any(tok and tok in full for tok in mapping):
        new = full
        for tok, val in mapping.items():
            if tok:
                new = new.replace(tok, val)
        if new != full:
            for run in p.runs:
                run.text = ""
            if p.runs:
                p.runs[0].text = new
            else:
                p.add_run(new)


def _walk(doc, mapping: dict[str, str]) -> None:
    for p in doc.paragraphs:
        _replace_in_paragraph(p, mapping)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_in_paragraph(p, mapping)
    for section in doc.sections:
        for part in (section.header, section.footer):
            for p in part.paragraphs:
                _replace_in_paragraph(p, mapping)


def fill_bytes(template_bytes: bytes, mapping: dict[str, str]) -> bytes:
    """Return the filled .docx as bytes. `mapping` is {token_in_docx: value}.

    Tokens are auto-wrapped with `<<...>>` to match the template's convention.
    ONLY the bracketed form `<<TOKEN>>` is substituted — a bare `TOKEN`
    occurrence is left alone (otherwise `SERVICE_PROVIDER` would corrupt
    `<<SERVICE_PROVIDER_ADDRESS>>` and similar).

    If a token already starts with `<<`, it is used verbatim.
    """
    wrapped: dict[str, str] = {}
    for tok, val in mapping.items():
        if not tok:
            continue
        if tok.startswith("<<") and tok.endswith(">>"):
            wrapped[tok] = val
        else:
            wrapped[f"<<{tok}>>"] = val
    # Longer keys first — defensive, so no key is a prefix of another
    ordered = dict(sorted(wrapped.items(), key=lambda kv: -len(kv[0])))
    doc = Document(io.BytesIO(template_bytes))
    _walk(doc, ordered)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
