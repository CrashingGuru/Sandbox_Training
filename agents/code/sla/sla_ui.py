"""
SLA Generator — driven by List_of_SLA_fields.md.

To add, remove or rename a field: edit List_of_SLA_fields.md (no code change
needed). Each line is:

    <number>. <label> | <token-in-docx>

Separator can be `|`, `->` or `=>`. Lines without a token separator are
treated as a label with the token identical to the label (and a warning is
shown in the UI).

Workflow:
  1. Upload a sample SLA (.docx) that contains the tokens listed in the file.
  2. Fill the fields the .md declares.
  3. Click Generate — download the filled .docx.

Run:
    streamlit run sla_ui.py --server.address 0.0.0.0 --server.port 8502
"""
import datetime as dt
import os
import re
from pathlib import Path

import streamlit as st

from fill_simple import fill_bytes

st.set_page_config(page_title="SLA Generator", layout="centered")

# ---- field list source ----
DEFAULT_FIELDS_DIR = Path(
    os.environ.get(
        "SLA_FIELDS_DIR",
        "/home/itu-user/sandbox-stack/Datasets/Sandbox_Training-main/"
        "Dataset/UAE/PolicyData/additional_files_for_Agreements_agent",
    )
)
DEFAULT_FIELDS_FILENAME = os.environ.get(
    "SLA_FIELDS_MD_NAME", "List_of_SLA_fields.md"
)

# Accept "|", "->", "=>" as the label/token separator
_SEP_RE = re.compile(r"\s*(?:\||->|=>)\s*")
# Strip "1.", "1)", "- 1 ", etc. from the front
_NUM_RE = re.compile(r"^\s*[-\*•]?\s*\d+[\.\)]?\s*")


def parse_fields_md(text: str) -> list[dict]:
    """Return a list of {'label': str, 'token': str|None} in file order.
    Skips blank lines, markdown headings, and multi-line HTML comments."""
    out = []
    in_comment = False
    for raw in text.splitlines():
        line = raw.strip()
        # Multi-line HTML comment state tracking
        if in_comment:
            if "-->" in line:
                in_comment = False
            continue
        if line.startswith("<!--"):
            if "-->" not in line:
                in_comment = True
            continue
        if not line or line.startswith("#"):
            continue
        line = _NUM_RE.sub("", line)
        if not line:
            continue
        if _SEP_RE.search(line):
            label, token = _SEP_RE.split(line, maxsplit=1)
            out.append({"label": label.strip(), "token": token.strip() or None})
        else:
            out.append({"label": line, "token": None})
    return out


# ---- load field definitions ----
st.title("SLA Generator")

st.sidebar.subheader("Field list")
fields_dir_input = st.sidebar.text_input(
    "Folder",
    value=str(DEFAULT_FIELDS_DIR),
    help="Folder scanned for .md files. Edit if your field lists live elsewhere.",
)
fields_dir = Path(fields_dir_input).expanduser()

if not fields_dir.exists():
    st.sidebar.error(f"Folder not found: {fields_dir}")
    st.stop()

md_files = sorted(p.name for p in fields_dir.iterdir()
                  if p.is_file() and p.suffix.lower() in (".md", ".markdown"))
if not md_files:
    st.sidebar.error(f"No .md files in {fields_dir}")
    st.stop()

default_idx = md_files.index(DEFAULT_FIELDS_FILENAME) if DEFAULT_FIELDS_FILENAME in md_files else 0
chosen = st.sidebar.selectbox("File", md_files, index=default_idx)
fields_path = fields_dir / chosen

fields = parse_fields_md(fields_path.read_text(encoding="utf-8"))
if not fields:
    st.error(f"No fields found in {fields_path.name}.")
    st.stop()

missing_token = [f["label"] for f in fields if not f["token"]]
if missing_token:
    st.warning(
        "These fields have no token mapping in `List_of_SLA_fields.md` — "
        "they will be collected but not substituted into the .docx:\n\n- " +
        "\n- ".join(missing_token) +
        "\n\nAdd a token after the label, e.g. `1. Name of service provider | SERVICE PROVIDER`."
    )

st.caption(
    f"Fields loaded from `{fields_path}` ({len(fields)}). "
    "Edit that file and reload the page to change them."
)

# ---- 1. upload ----
st.subheader("1. Sample SLA")
upl = st.file_uploader("Upload sample SLA (.docx)", type=["docx"])

# ---- 2. dynamic form ----
st.subheader("2. Fields")
values: dict[str, str] = {}
for i, f in enumerate(fields):
    default = ""
    low = f["label"].lower()
    if "date" in low and "agreement" in low:
        default = dt.date.today().strftime("%d %B %Y")
    values[f["label"]] = st.text_input(f["label"], default, key=f"fld_{i}")

# ---- 3. generate ----
st.subheader("3. Generate")

all_filled = all(v.strip() for v in values.values())
ready = bool(upl is not None and all_filled)

if not ready:
    st.info("Upload a template and fill every field to enable Generate.")

go = st.button("Generate SLA.docx", type="primary", disabled=not ready)

if go and upl is not None:
    try:
        mapping = {
            f["token"]: values[f["label"]].strip()
            for f in fields if f["token"]
        }
        out_bytes = fill_bytes(upl.getvalue(), mapping)

        # Derive a reasonable filename from any field whose label hints "provider" / "receiver"
        def _slug(s: str, n=20) -> str:
            return "".join(c for c in s if c.isalnum())[:n] or "X"
        sp = sr = ""
        for f in fields:
            lab = f["label"].lower()
            if "provider" in lab and not sp:
                sp = values[f["label"]]
            if ("receiver" in lab or "parties" in lab) and not sr:
                sr = values[f["label"]]
        stem = f"SLA_{_slug(sp) or 'SP'}_{_slug(sr) or 'SR'}_{dt.date.today():%Y%m%d}.docx"

        st.success("Generated.")
        st.download_button(
            "⬇ Download SLA.docx",
            out_bytes,
            file_name=stem,
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )
    except Exception as e:
        st.error(f"Could not generate: {e}")

# ---- debug / preview ----
with st.expander("Debug — current field → token mapping"):
    st.table([{"Label": f["label"], "Token in docx": f["token"] or "(none)"} for f in fields])
