"""Answer-level completeness: an obligation and its exception stated as separate claims.

Recorded in the 2026-12-14 exploratory comparison (E01, E02, E04, E05, E06, E09):
the omitted-exception rule rejected the obligation while the exception, stated by
another claim on the same unit, was shown. The reader got the exception only.
"""
import json
from pathlib import Path

import pytest

from conftest import FakeOpenAI, completion
from regrag.verification import CHECKS, OMITTED_EXCEPTION_NOTE, ModelVerifier, rule_check, verify_claims

QUOTE = (
    "1. Providers shall ensure that AI systems intended to interact directly with natural persons are "
    "designed and developed in such a way that the natural persons concerned are informed that they are "
    "interacting with an AI system, unless this is obvious from the point of view of a natural person who is "
    "reasonably well-informed, observant and circumspect, taking into account the circumstances and the "
    "context of use. This obligation shall not apply to AI systems authorised by law to detect, prevent, "
    "investigate or prosecute criminal offences, subject to appropriate safeguards for the rights and "
    "freedoms of third parties, unless those systems are available for the public to report a criminal offence.")


def claim(statement, unit_id="AI_ACT-art-50-par-1"):
    return {"citation": "AI Act Article 50(1)", "unit_id": unit_id, "act": "AI_ACT", "article": "50",
            "label": "Article 50(1)", "statement": statement, "quote": QUOTE,
            "source_type": "eu_regulation", "version": "original published act"}


OBLIGATION = claim("Providers shall ensure that AI systems intended to interact directly with natural persons are "
                   "designed and developed so that the natural persons concerned are informed that they are "
                   "interacting with an AI system.")
OBVIOUS = claim("The obligation to inform natural persons that they are interacting with an AI system does not "
                "apply if this is obvious from the point of view of a natural person who is reasonably "
                "well-informed, observant and circumspect, considering the circumstances and context of use.")
LAW_ENFORCEMENT = claim("The obligation to inform does not apply to AI systems authorised by law to detect, "
                        "prevent, investigate or prosecute criminal offences, subject to appropriate safeguards "
                        "for the rights and freedoms of third parties, unless those systems are available for "
                        "the public to report a criminal offence.")


def verdicts(*labels):
    return {"verdicts": [{"claim": i, "support": label, "note": "" if label == "supported" else "x",
                          "checks": dict.fromkeys(CHECKS, "ok" if label == "supported" else "problem"),
                          "omitted_quote": ""} for i, label in enumerate(labels, 1)]}


def sent_statements(request):
    return [item["statement"] for item in json.loads(request["messages"][-1]["content"])["items"]]


def test_recorded_case_the_obligation_alone_fails_the_rule_and_its_exceptions_pass():
    assert rule_check(OBLIGATION)["note"] == OMITTED_EXCEPTION_NOTE
    assert rule_check(OBVIOUS) is None and rule_check(LAW_ENFORCEMENT) is None


def test_obligation_is_verified_together_with_its_stated_exceptions_in_one_call():
    client = FakeOpenAI([completion(verdicts("supported", "supported", "supported"))])
    accepted, rejected, _ = verify_claims([OBLIGATION, OBVIOUS, LAW_ENFORCEMENT], ModelVerifier(client, "judge"))
    assert len(client.requests) == 1
    sent = sent_statements(client.requests[0])
    assert sent[:2] == [OBVIOUS["statement"], LAW_ENFORCEMENT["statement"]]
    assert sent[2].startswith(OBLIGATION["statement"]) and LAW_ENFORCEMENT["statement"] in sent[2]
    # Shown once, complete, at the obligation's position; nothing is lost or duplicated.
    assert not rejected and len(accepted) == 1
    assert accepted[0]["merged_from"] == [c["statement"] for c in (OBLIGATION, OBVIOUS, LAW_ENFORCEMENT)]
    assert accepted[0]["support"] == "supported"


def test_when_the_merged_statement_fails_the_previous_behaviour_is_kept_and_recorded():
    client = FakeOpenAI([completion(verdicts("supported", "supported", "partial"))])
    accepted, rejected, _ = verify_claims([OBLIGATION, OBVIOUS, LAW_ENFORCEMENT], ModelVerifier(client, "judge"))
    assert [c["statement"] for c in accepted] == [OBVIOUS["statement"], LAW_ENFORCEMENT["statement"]]
    assert len(rejected) == 1 and rejected[0]["support_note"] == OMITTED_EXCEPTION_NOTE
    assert rejected[0]["answer_level_check"]["support"] == "partial"


def test_an_exception_that_fails_its_own_rules_cannot_complete_the_obligation():
    wrong = claim("The obligation to inform does not apply to AI systems used in 2019.")
    assert rule_check(wrong) is not None
    client = FakeOpenAI()
    accepted, rejected, _ = verify_claims([OBLIGATION, wrong], ModelVerifier(client, "judge"))
    assert not accepted and len(rejected) == 2 and not client.requests


def test_an_exception_on_another_unit_does_not_complete_the_obligation():
    elsewhere = {**OBVIOUS, "unit_id": "AI_ACT-art-50-par-2"}
    client = FakeOpenAI([completion(verdicts("supported"))])
    accepted, rejected, _ = verify_claims([OBLIGATION, elsewhere], ModelVerifier(client, "judge"))
    assert sent_statements(client.requests[0]) == [OBVIOUS["statement"]]
    assert accepted == [{**elsewhere, "support": "supported", "support_note": "", "support_method": "model"}]
    assert rejected[0]["support_note"] == OMITTED_EXCEPTION_NOTE and "answer_level_check" not in rejected[0]


def test_rules_only_mode_shows_the_merged_statement_as_unverified():
    accepted, rejected, _ = verify_claims([OBLIGATION, OBVIOUS, LAW_ENFORCEMENT], None)
    assert not rejected and len(accepted) == 1 and accepted[0]["support"] == "unverified"
    assert len(accepted[0]["merged_from"]) == 3


def gpai(statement):
    return {"citation": "GPAI Code: Safety and Security PDF page 3, part 1", "unit_id": "GPAI_SAFETY_SECURITY-page-3",
            "act": "GPAI_SAFETY_SECURITY", "article": "", "label": "PDF page 3, part 1", "statement": statement,
            "quote": "(h) Simplified ways of compliance for SMEs and SMCs, including startups, should be possible "
                     "as proportionate.", "source_type": "voluntary_code", "version": "Final, 10 July 2025"}


def test_the_cited_sources_edition_year_is_not_an_invented_figure():
    # Recorded E10 (2026-12-14): every attempt lost this claim over "2025".
    assert rule_check(gpai("Recital (h) of the July 2025 Safety and Security Chapter says simplified ways "
                           "of compliance should be possible for SMEs and SMCs.")) is None


def test_only_the_edition_year_is_allowed_not_other_figures_from_the_edition():
    assert "10" in rule_check(gpai("Recital (h) allows simplified compliance for SMEs with 10 employees."))["note"]
    assert "2023" in rule_check(gpai("Recital (h) of the 2023 Chapter allows simplified compliance."))["note"]
    eu = {**OBLIGATION, "statement": "Since 2025 providers shall inform natural persons that they interact "
                                     "with an AI system unless this is obvious."}
    assert "2025" in rule_check(eu)["note"]


@pytest.fixture
def recorded_e02():
    path = Path(__file__).parent / "fixtures/e02-20261214.json"
    return json.loads(path.read_text(encoding="utf-8"))["claims"]


def test_recorded_e02_keeps_marking_duty_technical_conditions_and_exception_together(recorded_e02):
    # One exception claim plus one joint candidate: no automatic support for a rule failure.
    client = FakeOpenAI([completion(verdicts("supported", "supported"))])
    accepted, rejected, _ = verify_claims(recorded_e02, ModelVerifier(client, "judge"))
    assert not rejected and len(accepted) == 1 and len(client.requests) == 1
    statement = accepted[0]["statement"]
    assert "machine-readable" in statement
    assert "technically feasible" in statement
    assert "does not apply" in statement
    assert accepted[0]["merged_from"] == [c["statement"] for c in recorded_e02]


def test_e02_without_a_stated_exception_does_not_get_a_rule_bypass(recorded_e02):
    client = FakeOpenAI()
    accepted, rejected, _ = verify_claims(recorded_e02[:2], ModelVerifier(client, "judge"))
    assert not accepted and len(rejected) == 2 and not client.requests


def test_e02_report_retains_three_generated_statements_when_only_one_is_shown(recorded_e02):
    from regrag.evaluation import _claim, summarise
    client = FakeOpenAI([completion(verdicts("supported", "supported"))])
    accepted, rejected, usage = verify_claims(recorded_e02, ModelVerifier(client, "judge"))
    shown = [_claim(c) for c in accepted]
    row = {"expected": {"act": "AI_ACT", "article": "50"}, "check": "citation_hit_needs_review",
           "elapsed_ms": 1, "claims": shown, "rejected_claims": rejected, "usage": usage}
    result = summarise([row])["verification"]
    assert result["claims_generated"] == 3
    assert result["claims_shown"] == 1
    assert result["claims_merged_at_answer_level"] == 1
    assert shown[0]["merged_from"] == [c["statement"] for c in recorded_e02]
