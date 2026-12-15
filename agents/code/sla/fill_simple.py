"""
Minimal SLA filler: take an uploaded .docx + a {token: value} mapping, swap
every occurrence of each token across paragraphs, tables, headers and footers,
and return the filled .docx as bytes.

Tokens left in the document with no value in the mapping are untouched.

Matching rules:
  - A bare token `SERVICE_PROVIDER` is matched as `<<\\s*SERVICE_PROVIDER\\s*>>`
    — the brackets are required (so `SERVICE_PROVIDER` inside
    `<<SERVICE_PROVIDER_ADDRESS>>` is not accidentally hit), but whitespace
    inside the brackets is tolerated (so `<< SERVICE_PROVIDER >>` also matches).
  - A token already written as `<<SOMETHING>>` in the field list is matched
    verbatim.
"""
from __future__ import annotations
import io
import re
from docx import Document


def _compile_mapping(mapping: dict[str, str]):
    """Return a list of (compiled-regex, replacement) tuples, longest first."""
    compiled = []
    for tok, val in mapping.items():
        if not tok:
            continue
        if tok.startswith("<<") and tok.endswith(">>"):
            # verbatim, user-supplied brackets
            pat = re.compile(re.escape(tok))
        else:
            # bare token -> require brackets, tolerate whitespace inside
            pat = re.compile(r"<<\s*" + re.escape(tok) + r"\s*>>")
        compiled.append((pat, val))
    # Longer patterns first (defensive — avoids one token being a prefix of another)
    compiled.sort(key=lambda kv: -len(kv[0].pattern))
    return compiled


def _replace_in_paragraph(p, compiled):
    """Run-level substitution first (preserves formatting); paragraph-level
    fallback for tokens that straddle runs."""
    for run in p.runs:
        for pat, val in compiled:
            if pat.search(run.text):
                run.text = pat.sub(val, run.text)
    full = p.text
    if any(pat.search(full) for pat, _ in compiled):
        new = full
        for pat, val in compiled:
            new = pat.sub(val, new)
        if new != full:
            for run in p.runs:
                run.text = ""
            if p.runs:
                p.runs[0].text = new
            else:
                p.add_run(new)


def _walk(doc, compiled):
    for p in doc.paragraphs:
        _replace_in_paragraph(p, compiled)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_in_paragraph(p, compiled)
    for section in doc.sections:
        for part in (section.header, section.footer):
            for p in part.paragraphs:
                _replace_in_paragraph(p, compiled)


def fill_bytes(template_bytes: bytes, mapping: dict[str, str]) -> bytes:
    """Return the filled .docx as bytes. `mapping` is {token_in_docx: value}."""
    compiled = _compile_mapping(mapping)
    doc = Document(io.BytesIO(template_bytes))
    _walk(doc, compiled)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
