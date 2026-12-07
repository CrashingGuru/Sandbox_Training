"""
CLI test harness — feeds scripted answers through the SLA agent without the
Streamlit UI. Useful for iterating prompts without touching the browser.

    python test_sla.py
"""
from sla_facts import SLAFacts, ROUNDS, is_complete
from sla_agent import opening_message, next_prompt, extract_facts, summarise
from fill_template import fill

SCRIPT = [
    # One reply per round
    "ITU is the Service Provider, TDRA the Service Receiver. "
    "ITU provides the AI for Good Sandbox platform. "
    "TDRA is positioned to host a national AI sandbox for the UAE. Ready to move on.",

    "Service name: AI for Good Sandbox Platform. "
    "Description: a federated, standards-based sandbox for government AI use cases. "
    "Tenant account: tdra-sandbox-uae. next",

    "Agreement date 7 December 2026. Effective date 1 January 2027. "
    "Initial term twelve (12) months. Post-termination retrieval: ninety (90) days. "
    "Fees notice: eighteen (18) months. Taxes responsibility: thirty (30) days. next",

    "skip",  # commercial

    "Country: the United Arab Emirates. "
    "Breach notice: seventy-two (72) hours. "
    "Mediation body: Dubai International Arbitration Centre (DIAC). "
    "Arbitration body: DIFC-LCIA Arbitration Centre. Place: Dubai, UAE. "
    "Governing law: the laws of the United Arab Emirates. next",

    "use defaults",   # tables

    "default escalation. "
    "Provider contacts: Vishnu Ram, Programme Manager, +41 22 730 5000, vishnu@itu.int. "
    "Receiver contacts: Humaid Al Basti, Director, +971 4 123 4567, humaid.albasti@tdra.gov.ae. "
    "Signatories: Seizo Onoe for ITU, title Director TSB; Humaid Al Basti for TDRA, title Director. next",
]


def main():
    facts = SLAFacts()
    round_idx = 0
    print("--- OPENING ---")
    print(opening_message())
    for i, reply in enumerate(SCRIPT, 1):
        print(f"\n--- ROUND {i}: user ---")
        print(reply)
        facts = extract_facts(reply, facts, round_idx)
        print("--- assistant ---")
        print(next_prompt(facts, round_idx, reply))
        round_idx = min(round_idx + 1, len(ROUNDS))

    print("\n--- SUMMARY ---")
    print(summarise(facts))
    print("\nis_complete:", is_complete(facts))
    print("facts:", facts.model_dump())
    if is_complete(facts):
        out = fill(facts)
        print("\nWrote:", out)


if __name__ == "__main__":
    main()
