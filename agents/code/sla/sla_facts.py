"""
SLA facts schema — every field the generator needs to collect to fill the
formatted Word template. Grouped into rounds so the agent can gather in
digestible chunks rather than one giant form.

All fields default to empty string so partially-filled states are valid
during collection. Final generation must call `is_complete()` first.
"""
from pydantic import BaseModel, Field
from typing import List, Optional


# ------------------------------- Row models --------------------------------

class Contact(BaseModel):
    name:        str = ""
    designation: str = ""
    phone:       str = ""
    email:       str = ""

class EscalationContact(BaseModel):
    level: str = ""   # e.g. "Level 1 — Service Desk"
    name:  str = ""
    email: str = ""
    phone: str = ""

class Signatory(BaseModel):
    party: str = ""   # "Service Provider" or "Service Receiver"
    name:  str = ""
    title: str = ""
    date:  str = ""

class TableRow(BaseModel):
    """Generic 4-column row for Incident / Problem / Request / Change Mgmt tables.
       (3-column variants leave `sla` blank.)"""
    service_level_area: str = ""
    sla:                str = ""
    description:        str = ""
    target:             str = ""

class PriorityRow(BaseModel):
    level:       str  # "Priority 1 (P1)" ...
    description: str

class AvailabilityRow(BaseModel):
    service_type: str
    parameter:    str
    target:       str


# ------------------------------- Top-level facts ---------------------------

class SLAFacts(BaseModel):
    # --- Round 1: Parties -------------------------------------------------
    service_provider_name: str = ""
    service_provider_desc: str = ""   # e.g. "a specialized agency of the United Nations"
    service_receiver_name: str = ""
    service_receiver_addr: str = ""
    recital_provider:      str = ""   # "The SERVICE PROVIDER provides XXX Services."
    recital_receiver:      str = ""   # "The Second Party is in a position to XXX."

    # --- Round 2: Service identification ---------------------------------
    service_name:        str = ""
    service_description: str = ""
    tenant_account:      str = ""

    # --- Round 3: Term, dates, retention ---------------------------------
    agreement_date:            str = ""   # DD Month YYYY
    effective_date:            str = ""   # DD Month YYYY
    initial_term:              str = ""   # "twelve (12) months"
    post_term_retention_days:  str = ""   # "ninety (90) days"
    fees_notice_months:        str = ""   # "eighteen (18)"
    taxes_responsibility_days: str = ""   # "thirty (30)"

    # --- Round 4: Commercial (optional) ----------------------------------
    include_fees:     bool = False
    currency:         str = ""   # "Swiss Francs (CHF)"
    billing_cadence:  str = ""   # "quarterly in advance"
    payment_terms:    str = ""   # "thirty (30) days"
    commercial_ref:   str = ""

    # --- Round 5: Governance ---------------------------------------------
    country_name:            str = ""   # for data residency + governing law
    breach_notice_window:    str = ""   # "seventy-two (72) hours"
    mediation_body:          str = ""   # e.g. "Dubai International Arbitration Centre (DIAC)"
    arbitration_body:        str = ""   # e.g. "DIFC-LCIA Arbitration Centre"
    arbitration_place:       str = ""   # e.g. "Dubai, United Arab Emirates"
    governing_law:           str = ""   # "the laws of the United Arab Emirates"

    # --- Round 6: Tables (defaults suggested, user can edit) --------------
    incident_mgmt:  List[TableRow]      = Field(default_factory=list)
    problem_mgmt:   List[TableRow]      = Field(default_factory=list)
    request_mgmt:   List[TableRow]      = Field(default_factory=list)
    change_mgmt:    List[TableRow]      = Field(default_factory=list)
    change_levels:  List[TableRow]      = Field(default_factory=list)  # 3-col (sla blank)
    priority:       List[PriorityRow]   = Field(default_factory=list)
    availability:   List[AvailabilityRow] = Field(default_factory=list)

    # --- Round 7: Contacts ------------------------------------------------
    escalation: List[EscalationContact] = Field(default_factory=list)
    provider_contacts: List[Contact]    = Field(default_factory=list)
    receiver_contacts: List[Contact]    = Field(default_factory=list)
    signatories:       List[Signatory]  = Field(default_factory=list)


# ------------------------------- Round plan -------------------------------

ROUNDS = [
    ("parties",     "Who are the two parties? I'll need both legal names, the Service Receiver's address, "
                    "and one line each describing what each party does (for the recitals)."),
    ("service",     "What is the service called, a one-paragraph description, and the tenant / account name "
                    "the Service Receiver will use?"),
    ("term",        "Agreement date, effective date, initial term (e.g. twelve months), "
                    "and how many days of post-termination data retrieval (e.g. 90)?"),
    ("commercial",  "Are fees applicable? If yes: currency, billing cadence, payment terms, and commercial schedule reference. "
                    "Say 'skip' to omit the Fees section."),
    ("governance",  "Country for data residency and governing law, breach-notification window (hours), "
                    "mediation body, arbitration body, place of arbitration."),
    ("tables",      "I'll propose default content for the Incident / Problem / Request / Change Management tables, "
                    "Service Priority Levels (P1-P4), and Availability Matrix. Say 'use defaults' to accept, "
                    "or paste your own rows."),
    ("contacts",    "Escalation matrix (5 levels) and 3 contacts each for Service Provider and Service Receiver. "
                    "Also the two signatories (name + title)."),
]


def is_complete(f: SLAFacts) -> bool:
    """Minimum required to produce a valid document."""
    req = [
        f.service_provider_name, f.service_receiver_name, f.service_name,
        f.agreement_date, f.country_name, f.post_term_retention_days,
    ]
    return all(x.strip() for x in req)


def default_incident_rows() -> List[TableRow]:
    return [
        TableRow(service_level_area="Incident acknowledgement",
                 sla="Response time to logged incident",
                 description="Service desk acknowledges the ticket and assigns a priority.",
                 target="Per Service Priority Levels"),
        TableRow(service_level_area="Incident resolution",
                 sla="Time to restore the Service",
                 description="Resolution or acceptable workaround applied.",
                 target="Per Service Priority Levels"),
        TableRow(service_level_area="Major-incident communication",
                 sla="Updates to the Second Party",
                 description="Written status updates issued at agreed intervals.",
                 target="Every 30 min (P1) / 4 h (P2)"),
        TableRow(service_level_area="Root-cause analysis",
                 sla="Post-incident report delivery",
                 description="Written RCA for every P1 incident.",
                 target="Within 5 business days"),
    ]

def default_problem_rows() -> List[TableRow]:
    return [
        TableRow(service_level_area="Problem identification",
                 sla="Known-error record creation",
                 description="Recurring incidents grouped into a problem record.",
                 target="Within 3 business days of trend detection"),
        TableRow(service_level_area="Root-cause investigation",
                 sla="Problem investigation lead-time",
                 description="Formal RCA for each problem record.",
                 target="Within 15 business days"),
        TableRow(service_level_area="Permanent fix",
                 sla="Implementation of corrective action",
                 description="Fix rolled out and problem closed.",
                 target="Per agreed change schedule"),
    ]

def default_request_rows() -> List[TableRow]:
    return [
        TableRow(service_level_area="Request acknowledgement",
                 sla="Initial response",
                 description="Service desk acknowledges and classifies the request.",
                 target="1 business day"),
        TableRow(service_level_area="Standard requests",
                 sla="Pre-approved, low-risk requests",
                 description="Executed without CAB approval.",
                 target="3 business days"),
        TableRow(service_level_area="Non-standard requests",
                 sla="Requests requiring assessment",
                 description="Quoted and scheduled.",
                 target="10 business days to quote"),
    ]

def default_change_rows() -> List[TableRow]:
    return [
        TableRow(service_level_area="Change submission",
                 sla="Time to log an RFC",
                 description="RFC logged with required details.",
                 target="Prior to CAB window"),
        TableRow(service_level_area="Change assessment",
                 sla="Risk and impact assessment",
                 description="Change Advisory Board reviews.",
                 target="Weekly CAB"),
        TableRow(service_level_area="Change implementation",
                 sla="Implementation on agreed date",
                 description="Change delivered in the approved window.",
                 target="≥ 95% of RFCs on schedule"),
        TableRow(service_level_area="Emergency changes",
                 sla="Approval of urgent changes",
                 description="Expedited approval by emergency CAB.",
                 target="Within 4 h of submission"),
    ]

def default_change_levels() -> List[TableRow]:
    return [
        TableRow(service_level_area="Change success rate",
                 description="Changes implemented without incident.", target="≥ 95%"),
        TableRow(service_level_area="Emergency change ratio",
                 description="Emergency changes as a share of total.", target="≤ 5%"),
        TableRow(service_level_area="Failed-change rollback",
                 description="Rollback completed cleanly where a change fails.",
                 target="100% within SLA"),
        TableRow(service_level_area="Change notification",
                 description="Notice to the Second Party before a standard change.",
                 target="≥ 5 business days"),
    ]

def default_priority_rows() -> List[PriorityRow]:
    return [
        PriorityRow(level="Priority 1 (P1)",
                    description="Complete loss of the Service or major business impact; no workaround. "
                                "Response: 15 min. Resolution target: 4 hours."),
        PriorityRow(level="Priority 2 (P2)",
                    description="Significant degradation; a major function unusable; workaround may exist. "
                                "Response: 1 hour. Resolution target: 8 business hours."),
        PriorityRow(level="Priority 3 (P3)",
                    description="Minor degradation; limited user impact; workaround available. "
                                "Response: 4 business hours. Resolution target: 3 business days."),
        PriorityRow(level="Priority 4 (P4)",
                    description="Cosmetic issue or general service request. "
                                "Response: 1 business day. Resolution target: 10 business days."),
    ]

def default_availability_rows() -> List[AvailabilityRow]:
    return [
        AvailabilityRow(service_type="Platinum (production, mission-critical)",
                        parameter="Monthly availability %", target="99.95%"),
        AvailabilityRow(service_type="Platinum",
                        parameter="P1 response time", target="15 minutes"),
        AvailabilityRow(service_type="Platinum",
                        parameter="P1 resolution target", target="4 hours"),
        AvailabilityRow(service_type="Gold (production, standard)",
                        parameter="Monthly availability %", target="99.9%"),
        AvailabilityRow(service_type="Gold",
                        parameter="P1 resolution target", target="8 hours"),
        AvailabilityRow(service_type="Silver (non-production / UAT)",
                        parameter="Monthly availability %", target="99.5%"),
        AvailabilityRow(service_type="All tiers",
                        parameter="Monthly service report",
                        target="By the 5th business day of the following month"),
        AvailabilityRow(service_type="All tiers",
                        parameter="Customer satisfaction (CSAT)", target="≥ 4.0 / 5.0"),
    ]

def default_escalation() -> List[EscalationContact]:
    return [
        EscalationContact(level="Level 1 — Service Desk"),
        EscalationContact(level="Level 2 — Technical / Domain Lead"),
        EscalationContact(level="Level 3 — Service Delivery Manager"),
        EscalationContact(level="Level 4 — Account Executive"),
        EscalationContact(level="Level 5 — Executive Sponsor"),
    ]
