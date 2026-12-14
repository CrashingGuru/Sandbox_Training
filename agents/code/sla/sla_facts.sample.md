# SLA Facts

<!--
This file is the input to the SLA Generator.

Rules:
  - Each `## Section` block maps to a group of fields in the schema.
  - Scalar fields use bullets:  `- field_name: value`
  - Table-based fields use Markdown tables (column order matters).
  - Unknown keys and extra text are ignored.
  - An empty table under one of the Service-level sections falls back to the
    built-in defaults when the document is rendered.
-->

## Parties

- service_provider_name: International Telecommunication Union (ITU)
- service_provider_desc: a specialized agency of the United Nations for information and communication technologies
- service_receiver_name: Telecommunications and Digital Government Regulatory Authority (TDRA)
- service_receiver_addr: TDRA, Al Wuheida Street, Al Mamzar, Deira, Dubai, United Arab Emirates
- recital_provider: The SERVICE PROVIDER provides the AI for Good Sandbox platform services and supports its deployment across ITU member states.
- recital_receiver: The Second Party is in a position to host a national AI sandbox for the United Arab Emirates.

## Service

- service_name: AI for Good Sandbox Platform
- service_description: A federated, standards-based sandbox for government AI use cases, implementing ITU-T Y.317x and the ITU AI Readiness framework.
- tenant_account: tdra-sandbox-uae

## Term

- agreement_date: 1 January 2027
- effective_date: 1 January 2027
- initial_term: twelve (12) months
- post_term_retention_days: ninety (90)
- fees_notice_months: eighteen (18)
- taxes_responsibility_days: thirty (30)

## Commercial

- include_fees: false
- currency:
- billing_cadence:
- payment_terms:
- commercial_ref:

## Governance

- country_name: the United Arab Emirates
- breach_notice_window: seventy-two (72) hours
- mediation_body: the Dubai International Arbitration Centre (DIAC)
- arbitration_body: the DIFC-LCIA Arbitration Centre
- arbitration_place: Dubai, United Arab Emirates
- governing_law: the laws of the United Arab Emirates

## Incident Management

_(leave empty to use built-in defaults, or provide rows below)_

| Service Level Area | Sla | Description | Target |
|---|---|---|---|

## Problem Management

| Service Level Area | Sla | Description | Target |
|---|---|---|---|

## Request Management

| Service Level Area | Sla | Description | Target |
|---|---|---|---|

## Change Management

| Service Level Area | Sla | Description | Target |
|---|---|---|---|

## Change Management Service Levels

| Service Level Area | Description | Target |
|---|---|---|

## Priority

| Level | Description |
|---|---|

## Availability

| Service Type | Parameter | Target |
|---|---|---|

## Escalation

| Level | Name | Email | Phone |
|---|---|---|---|
| Level 1 — Service Desk              |  |  |  |
| Level 2 — Technical / Domain Lead   |  |  |  |
| Level 3 — Service Delivery Manager  |  |  |  |
| Level 4 — Account Executive         |  |  |  |
| Level 5 — Executive Sponsor         |  |  |  |

## Provider Contacts

| Name | Designation | Phone | Email |
|---|---|---|---|
| Vishnu Ram OV |  Programme Manager    | +41 22 730 5000 | vishnu.ram@itu.int |
|               |  Technical Lead       |                 |                    |
|               |  Commercial Contact   |                 |                    |

## Receiver Contacts

| Name | Designation | Phone | Email |
|---|---|---|---|
| Humaid Al Basti | Director       | +971 4 123 4567 | humaid.albasti@tdra.gov.ae |
|                 | Administrator  |                 |                            |
|                 | Billing Contact|                 |                            |

## Signatories

| Party | Name | Title | Date |
|---|---|---|---|
| Service Provider | Seizo Onoe      | Director, Telecommunication Standardization Bureau, ITU | 1 January 2027 |
| Service Receiver | Humaid Al Basti | Director, TDRA                                          | 1 January 2027 |
