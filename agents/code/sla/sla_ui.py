"""
Streamlit form for the SLA generator — template-based, deterministic.

No chat, no LLM-in-the-loop. Fill (or upload) the fields, click Generate,
download the rendered .docx.

Upload / download format: Markdown. See `sla_facts.sample.md` for the schema.

Run:
    streamlit run sla_ui.py --server.address 0.0.0.0 --server.port 8502
"""
import time
from pathlib import Path

import streamlit as st
import pandas as pd

from sla_facts import (
    SLAFacts, is_complete,
    Contact, EscalationContact, Signatory, TableRow, PriorityRow, AvailabilityRow,
    default_incident_rows, default_problem_rows, default_request_rows,
    default_change_rows, default_change_levels,
    default_priority_rows, default_availability_rows, default_escalation,
)
from fill_template import fill, DEFAULT_TEMPLATE, DEFAULT_OUTPUT_DIR
from sla_md import facts_to_md, md_to_facts

st.set_page_config(page_title="SLA Generator", layout="wide")

# ---------- state init ----------
if "facts" not in st.session_state:
    st.session_state.facts = SLAFacts(
        incident_mgmt=default_incident_rows(),
        problem_mgmt=default_problem_rows(),
        request_mgmt=default_request_rows(),
        change_mgmt=default_change_rows(),
        change_levels=default_change_levels(),
        priority=default_priority_rows(),
        availability=default_availability_rows(),
        escalation=default_escalation(),
        provider_contacts=[Contact() for _ in range(3)],
        receiver_contacts=[Contact() for _ in range(3)],
        signatories=[Signatory(party="Service Provider"), Signatory(party="Service Receiver")],
    )
if "generated_path" not in st.session_state:
    st.session_state.generated_path = None


# ---------- sidebar ----------
with st.sidebar:
    st.title("SLA Generator")
    st.caption("Template-based. Fill the form, click Generate.")

    st.subheader("Load / Save (Markdown)")
    upl = st.file_uploader("Upload facts .md", type=["md", "markdown", "txt"], key="upl_md")
    if upl is not None:
        try:
            text = upl.getvalue().decode("utf-8")
            st.session_state.facts = md_to_facts(text)
            st.success("Loaded facts from Markdown.")
        except Exception as e:
            st.error(f"Could not parse Markdown: {e}")

    # Export current facts as md
    cur_md = facts_to_md(st.session_state.facts)
    st.download_button(
        "Download current facts (.md)",
        cur_md, file_name="sla_facts.md", mime="text/markdown",
    )

    # Sample
    sample_path = Path(__file__).parent / "sla_facts.sample.md"
    if sample_path.exists():
        st.download_button(
            "Download sample .md",
            sample_path.read_text(encoding="utf-8"),
            file_name="sla_facts.sample.md",
            mime="text/markdown",
        )

    st.divider()
    st.subheader("Template")
    st.code(DEFAULT_TEMPLATE)
    st.caption(f"Output folder: `{DEFAULT_OUTPUT_DIR}`")

    st.divider()
    if st.button("Reset all fields"):
        for k in ("facts", "generated_path"):
            st.session_state.pop(k, None)
        st.rerun()


# ---------- main — form ----------
st.title("SLA Generator — form")

f = st.session_state.facts

with st.expander("1. Parties and recitals", expanded=True):
    c1, c2 = st.columns(2)
    with c1:
        f.service_provider_name = st.text_input("Service Provider name", f.service_provider_name)
        f.service_provider_desc = st.text_input("Service Provider description (one line)", f.service_provider_desc)
        f.recital_provider = st.text_area(
            "Recital — what the Service Provider does",
            f.recital_provider, height=70,
        )
    with c2:
        f.service_receiver_name = st.text_input("Service Receiver name", f.service_receiver_name)
        f.service_receiver_addr = st.text_input("Service Receiver address", f.service_receiver_addr)
        f.recital_receiver = st.text_area(
            "Recital — what the Service Receiver does",
            f.recital_receiver, height=70,
        )

with st.expander("2. Service and tenant"):
    f.service_name        = st.text_input("Service name", f.service_name)
    f.service_description = st.text_area("Service description", f.service_description, height=80)
    f.tenant_account      = st.text_input("Tenant / account name", f.tenant_account)

with st.expander("3. Term and dates"):
    c1, c2, c3 = st.columns(3)
    with c1:
        f.agreement_date = st.text_input("Agreement date", f.agreement_date, placeholder="DD Month YYYY")
        f.effective_date = st.text_input("Effective date", f.effective_date, placeholder="DD Month YYYY")
    with c2:
        f.initial_term               = st.text_input("Initial term", f.initial_term, placeholder="twelve (12) months")
        f.post_term_retention_days   = st.text_input("Post-term data retention (days)", f.post_term_retention_days, placeholder="ninety (90)")
    with c3:
        f.fees_notice_months         = st.text_input("Fees notice (months)", f.fees_notice_months, placeholder="eighteen (18)")
        f.taxes_responsibility_days  = st.text_input("Taxes responsibility (days)", f.taxes_responsibility_days, placeholder="thirty (30)")

with st.expander("4. Commercial (optional)"):
    f.include_fees = st.checkbox("Include Fees and Payment section", value=f.include_fees)
    if f.include_fees:
        c1, c2 = st.columns(2)
        with c1:
            f.currency        = st.text_input("Currency", f.currency, placeholder="Swiss Francs (CHF)")
            f.billing_cadence = st.text_input("Billing cadence", f.billing_cadence, placeholder="quarterly in advance")
        with c2:
            f.payment_terms   = st.text_input("Payment terms", f.payment_terms, placeholder="thirty (30) days")
            f.commercial_ref  = st.text_input("Commercial schedule reference", f.commercial_ref)

with st.expander("5. Governance (data residency + dispute resolution)"):
    c1, c2 = st.columns(2)
    with c1:
        f.country_name            = st.text_input("Country (data residency + governing law)", f.country_name, placeholder="the United Arab Emirates")
        f.breach_notice_window    = st.text_input("Confirmed breach notice window", f.breach_notice_window, placeholder="seventy-two (72) hours")
        f.governing_law           = st.text_input("Governing law", f.governing_law, placeholder="the laws of the United Arab Emirates")
    with c2:
        f.mediation_body          = st.text_input("Mediation body", f.mediation_body, placeholder="Dubai International Arbitration Centre (DIAC)")
        f.arbitration_body        = st.text_input("Arbitration body", f.arbitration_body, placeholder="DIFC-LCIA Arbitration Centre")
        f.arbitration_place       = st.text_input("Place of arbitration", f.arbitration_place, placeholder="Dubai, UAE")


def _rows_editor(label: str, rows, cols, key: str, row_cls):
    st.markdown(f"**{label}**")
    df = pd.DataFrame([{c: getattr(r, c, "") for c in cols} for r in rows])
    edited = st.data_editor(df, num_rows="dynamic", key=key, use_container_width=True)
    out = []
    for _, r in edited.iterrows():
        d = {c: ("" if pd.isna(r[c]) else str(r[c])) for c in cols}
        if any(d.values()):
            out.append(row_cls(**d))
    return out


with st.expander("6. Service-level tables (defaults pre-filled — edit or accept)"):
    f.incident_mgmt   = _rows_editor("Incident Management",  f.incident_mgmt,  ["service_level_area", "sla", "description", "target"], "ed_inc", TableRow)
    f.problem_mgmt    = _rows_editor("Problem Management",   f.problem_mgmt,   ["service_level_area", "sla", "description", "target"], "ed_prb", TableRow)
    f.request_mgmt    = _rows_editor("Request Management",   f.request_mgmt,   ["service_level_area", "sla", "description", "target"], "ed_req", TableRow)
    f.change_mgmt     = _rows_editor("Change Management",    f.change_mgmt,    ["service_level_area", "sla", "description", "target"], "ed_chg", TableRow)
    f.change_levels   = _rows_editor("Change Management Service Levels", f.change_levels, ["service_level_area", "description", "target"], "ed_chl", TableRow)
    f.priority        = _rows_editor("Service Priority Levels", f.priority, ["level", "description"], "ed_pri", PriorityRow)
    f.availability    = _rows_editor("Service Availability Matrix", f.availability, ["service_type", "parameter", "target"], "ed_avl", AvailabilityRow)

with st.expander("7. Contacts and signatories"):
    f.escalation         = _rows_editor("Escalation Matrix", f.escalation, ["level", "name", "email", "phone"], "ed_esc", EscalationContact)
    f.provider_contacts  = _rows_editor("Service Provider — points of contact", f.provider_contacts, ["name", "designation", "phone", "email"], "ed_prov", Contact)
    f.receiver_contacts  = _rows_editor("Service Receiver — points of contact", f.receiver_contacts, ["name", "designation", "phone", "email"], "ed_recv", Contact)
    f.signatories        = _rows_editor("Signatories (first = Provider, second = Receiver)", f.signatories, ["party", "name", "title", "date"], "ed_sig", Signatory)


# ---------- generate ----------
st.divider()

can_go = is_complete(f)
if not can_go:
    st.warning(
        "Required fields missing: Service Provider / Receiver name, Service name, "
        "Agreement date, Country, and Post-term retention days."
    )

cols = st.columns([1, 1, 3])
with cols[0]:
    go = st.button("Generate SLA.docx", type="primary", disabled=not can_go, use_container_width=True)
with cols[1]:
    st.download_button(
        "Export filled facts (.md)",
        facts_to_md(f),
        file_name="sla_facts.filled.md",
        mime="text/markdown",
        use_container_width=True,
    )

if go:
    with st.spinner("Filling template..."):
        t0 = time.time()
        out = fill(f)
        dt = time.time() - t0
    st.session_state.generated_path = out
    st.success(f"Generated in {dt:.1f}s: `{out}`")

if st.session_state.generated_path and Path(st.session_state.generated_path).exists():
    with open(st.session_state.generated_path, "rb") as fh:
        st.download_button(
            "⬇ Download SLA.docx",
            fh.read(),
            file_name=Path(st.session_state.generated_path).name,
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )

st.divider()
with st.expander("Debug — current facts (Markdown rendered)"):
    st.code(facts_to_md(f), language="markdown")
