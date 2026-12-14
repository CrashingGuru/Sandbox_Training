"""
SLA interactive agent — chat loop driven by Qwen 32B on local vLLM.

Not a LangGraph with branching nodes; the state is a plain SLAFacts object
plus the current round index. For each turn:

    next_prompt(facts, round_idx) -> str        # what the assistant says
    extract_facts(user_msg, facts, round_idx) -> SLAFacts   # update facts

The LLM is used in two modes:
  - Phrased questions (temperature 0.3, short)
  - Structured extraction (temperature 0.0, JSON mode)

Rounds are defined in sla_facts.ROUNDS. Final generation is handled in the UI
by calling fill_template.fill(facts, template_path, output_path).
"""
import json, re, httpx
from typing import Tuple
from sla_facts import (
    SLAFacts, ROUNDS, is_complete,
    default_incident_rows, default_problem_rows, default_request_rows,
    default_change_rows, default_change_levels,
    default_priority_rows, default_availability_rows, default_escalation,
    Contact, EscalationContact, Signatory, TableRow, PriorityRow, AvailabilityRow,
)

VLLM  = "http://localhost:8000/v1"
MODEL = "Qwen/Qwen2.5-32B-Instruct-AWQ"


def _llm(messages, temperature=0.3, max_tokens=400, json_mode=False):
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    r = httpx.post(f"{VLLM}/chat/completions", json=payload, timeout=120)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


SYSTEM_PROMPT = """You are an SLA intake assistant for the ITU AI for Good Sandbox.
You collect facts round by round to fill a Service Level Agreement template.
Rules:
- Ask ONE short question at a time (no more than two sentences).
- Confirm in one line when a user answers, then ask the next item in the round.
- If the user says "skip" or "I don't know", record that field as empty and continue.
- When all items in the current round are collected, ask "Ready to move on?" before
  advancing.
- Keep a warm, professional tone — you are drafting a legal document.
- Do not make up facts. Do not invent names, dates, or amounts.
"""


# ---------------- Question generation per round ---------------------------

def _round_system(round_key: str, facts: SLAFacts) -> str:
    sec = {
      "parties":    "Round 1 of 7 — Parties and recitals.",
      "service":    "Round 2 of 7 — Service identification.",
      "term":       "Round 3 of 7 — Dates and retention.",
      "commercial": "Round 4 of 7 — Fees and payment (optional — user can skip).",
      "governance": "Round 5 of 7 — Governance (data residency, dispute resolution).",
      "tables":     "Round 6 of 7 — Service Operation tables. Propose defaults first.",
      "contacts":   "Round 7 of 7 — Escalation matrix, points of contact, signatories.",
    }[round_key]
    return SYSTEM_PROMPT + "\n\n" + sec + "\n\nFacts so far:\n" + facts.model_dump_json(indent=2)


def opening_message() -> str:
    return (
        "Hello — I'll help you draft a Service Level Agreement. "
        "We'll go through seven short rounds together: parties, service, "
        "term, fees (optional), governance, service-level tables, and contacts. "
        "You can say 'skip' for any field you don't know, and 'use defaults' when "
        "I offer suggestions. Ready to start?"
    )


def next_prompt(facts: SLAFacts, round_idx: int, user_last: str) -> str:
    """Produce the next assistant message given current state + user's last reply."""
    if round_idx >= len(ROUNDS):
        return ("All seven rounds are complete. Say 'review' to see a summary, "
                "'generate' to build the SLA document, or tell me anything to adjust.")
    key, hint = ROUNDS[round_idx]
    messages = [
        {"role": "system", "content": _round_system(key, facts)},
        {"role": "user",   "content": f"[hint for the assistant] {hint}"},
        {"role": "user",   "content": user_last or "(start of round)"},
    ]
    return _llm(messages, temperature=0.3, max_tokens=250)


# ---------------- Fact extraction (structured) -----------------------------

EXTRACT_PROMPT = """You extract SLA facts from the user's reply and output STRICT JSON ONLY.

Rules:
- Use EXACT field names from the schema.
- Omit a field entirely if the user didn't mention it.
- A bare value (e.g. "Ministry of Justice" with no other context) should map to the
  FIRST empty field expected in the current round, listed below.
- For list fields (contacts, escalation, signatories, incident_mgmt, etc.) output
  a list of objects with the appropriate keys.
- Do NOT invent values. No prose. No markdown fences. JSON object only.

Current round: {round_key}
Fields expected in this round (in order):
{round_fields}

User reply:
{user_msg}
"""

# Which fields each round is responsible for, in priority order
ROUND_FIELDS = {
    "parties": [
        "service_provider_name", "service_receiver_name",
        "service_receiver_addr", "recital_provider", "recital_receiver",
        "service_provider_desc",
    ],
    "service": [
        "service_name", "service_description", "tenant_account",
    ],
    "term": [
        "agreement_date", "effective_date", "initial_term",
        "post_term_retention_days", "fees_notice_months", "taxes_responsibility_days",
    ],
    "commercial": [
        "include_fees", "currency", "billing_cadence", "payment_terms", "commercial_ref",
    ],
    "governance": [
        "country_name", "breach_notice_window",
        "mediation_body", "arbitration_body", "arbitration_place", "governing_law",
    ],
    "tables": [
        "incident_mgmt", "problem_mgmt", "request_mgmt",
        "change_mgmt", "change_levels", "priority", "availability",
    ],
    "contacts": [
        "escalation", "provider_contacts", "receiver_contacts", "signatories",
    ],
}

def extract_facts(user_msg: str, facts: SLAFacts, round_idx: int) -> SLAFacts:
    if not user_msg.strip():
        return facts
    key, _ = ROUNDS[round_idx] if round_idx < len(ROUNDS) else ("", "")

    # Handle "use defaults" shortcuts for the tables round
    low = user_msg.strip().lower()
    if key == "tables" and ("use defaults" in low or "accept" in low or "defaults" in low):
        if not facts.incident_mgmt:  facts.incident_mgmt = default_incident_rows()
        if not facts.problem_mgmt:   facts.problem_mgmt  = default_problem_rows()
        if not facts.request_mgmt:   facts.request_mgmt  = default_request_rows()
        if not facts.change_mgmt:    facts.change_mgmt   = default_change_rows()
        if not facts.change_levels:  facts.change_levels = default_change_levels()
        if not facts.priority:       facts.priority      = default_priority_rows()
        if not facts.availability:   facts.availability  = default_availability_rows()
        return facts
    if key == "contacts" and ("default escalation" in low or "default contacts" in low):
        if not facts.escalation:  facts.escalation = default_escalation()
        return facts
    if key == "commercial" and low in {"skip", "no fees", "no"}:
        facts.include_fees = False
        return facts

    schema_hint = facts.model_dump_json(indent=2)
    round_fields = ROUND_FIELDS.get(key, [])
    # Only list the empty fields so the LLM focuses on what's missing
    current_dict = facts.model_dump()
    empty_round_fields = [fld for fld in round_fields
                          if (current_dict.get(fld) in ("", None, False, []))]
    fields_block = ", ".join(empty_round_fields) or "(all round fields already filled)"

    prompt_filled = EXTRACT_PROMPT.format(
        round_key=key, round_fields=fields_block, user_msg=user_msg,
    )
    messages = [
        {"role": "system", "content":
            "You are a strict JSON extractor. Return {} if nothing to extract. JSON ONLY. No prose.\n\n"
            "Full facts schema (for field names and types):\n" + schema_hint[:3500]},
        {"role": "user", "content": prompt_filled},
    ]
    try:
        raw = _llm(messages, temperature=0.0, max_tokens=800, json_mode=True)
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m: return facts
        data = json.loads(m.group(0))
    except Exception:
        return facts

    # Fallback: if the LLM returned nothing AND the user reply is a single short
    # phrase AND the round has exactly one empty required field, assume mapping.
    COMMAND_WORDS = {"skip", "next", "review", "generate", "ready", "move on", "advance",
                     "use defaults", "defaults", "default escalation", "default contacts",
                     "accept", "yes", "no", "ok"}
    if (not data and empty_round_fields
            and len(user_msg.split()) <= 10
            and user_msg.strip().lower() not in COMMAND_WORDS):
        data = {empty_round_fields[0]: user_msg.strip()}

    # Merge extracted data into facts
    current = facts.model_dump()
    for k, v in data.items():
        if k not in current:
            continue
        # Lists: replace if non-empty
        if isinstance(current[k], list) and isinstance(v, list) and v:
            current[k] = v
        # Scalars: fill if currently empty
        elif isinstance(v, (str, bool, int, float)) and (current[k] in ("", False) or current[k] is None):
            current[k] = v
    try:
        return SLAFacts(**current)
    except Exception:
        return facts


# ---------------- Review summary -------------------------------------------

def summarise(facts: SLAFacts) -> str:
    return _llm(
        [
            {"role": "system", "content": "Summarise these SLA facts as a short bullet list for human review. "
                                          "Flag any fields that are still empty."},
            {"role": "user",   "content": facts.model_dump_json(indent=2)},
        ],
        temperature=0.2, max_tokens=600,
    )
