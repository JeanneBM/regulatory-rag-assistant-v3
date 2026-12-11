"""Known-condition regression from retained output; no new model or human score."""
import json
from pathlib import Path

import pytest

from regrag.verification import rule_check, verify_claims

REPORT = json.loads((Path(__file__).resolve().parents[1] /
                     "evidence/model-runs/2026-12-10/completeness-134452/eval-20261210T134515Z.json").read_text())
X07 = next(c for c in REPORT["cases"] if c["id"] == "X07")
CLAIM = next(c for c in X07["claims"] if c["unit_id"] == "DORA-art-16-par-1-pt-a")


def test_original_supported_output_is_partial_when_its_source_condition_is_missing():
    assert CLAIM["support"] == "supported"  # historical output stays unchanged
    verdict = rule_check(CLAIM)
    assert verdict["support"] == "partial" and verdict["method"] == "rule"
    assert "Member State decision" in verdict["note"]


@pytest.mark.parametrize("statement", [
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 only where "
    "Member States have decided not to apply the option in Article 2(4).",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 where "
    "the Member State has chosen not to exercise the Article 2(4) option.",
    "Instytucje zwolnione na podstawie dyrektywy 2013/36/UE są wyłączone z art. 5 do 15, "
    "jeżeli państwa członkowskie postanowiły nie stosować opcji z art. 2 ust. 4.",
])
def test_kept_condition_reaches_semantic_verification(statement):
    assert rule_check({**CLAIM, "statement": statement}) is None


@pytest.mark.parametrize("statement", [
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15.",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 where "
    "Member States have decided to apply the option in Article 2(4).",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 where "
    "the Commission has decided not to apply the option in Article 2(4).",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 where "
    "Member States have not decided not to apply the option in Article 2(4).",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 where "
    "Member States have decided not to apply Articles 5 to 15.",
    "Instytucje zwolnione na podstawie dyrektywy 2013/36/UE są wyłączone z art. 5 do 15.",
])
def test_missing_inverted_or_wrong_actor_condition_is_not_accepted(statement):
    verdict = rule_check({**CLAIM, "statement": statement})
    assert verdict["support"] == "partial" and "Member State decision" in verdict["note"]


def test_qualification_is_not_attached_to_the_other_exempt_category():
    statement = "Small and non-interconnected investment firms are exempt from Articles 5 to 15 "
    "but must maintain a sound and documented ICT risk management framework."
    assert rule_check({**CLAIM, "statement": statement}) is None


def test_no_source_condition_means_no_new_decision_guard():
    statement = "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15."
    quote = "Institutions exempted under Directive 2013/36/EU shall not apply Articles 5 to 15."
    assert rule_check({**CLAIM, "statement": statement, "quote": quote}) is None


def test_model_supported_verdict_cannot_override_the_deterministic_scope_failure():
    seen = []

    class SupportedVerifier:
        def verify(self, claims):
            seen.extend(claims)
            return [{"support": "supported", "note": "", "method": "stub"} for _ in claims], {}

    claims = [c for case in REPORT["cases"] for c in case["claims"]]
    accepted, rejected, usage = verify_claims(claims, SupportedVerifier(), "strict")
    assert len(accepted) == len(seen) == 7
    assert len(rejected) == 2
    assert {c["unit_id"] for c in rejected} == {CLAIM["unit_id"], "DORA-art-6-par-4"}
    assert rejected[0]["support"] == "partial" and rejected[0]["support_method"] == "rule"
    assert usage == {}
