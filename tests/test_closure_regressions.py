"""Known-output replay and scoped negative controls, not fresh model accuracy."""
import json
from pathlib import Path

import pytest

from conftest import FakeOpenAI, completion
from regrag.generation import Generator
from regrag.verification import CHECKS, ModelVerifier, rule_check, verify_claims

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "evidence/model-runs/2026-12-11/azure-acceptance-anonymized"


def recorded(suite, case, index):
    report = json.loads(next((RUN / suite).glob("eval-*.json")).read_text())
    row = next(c for c in report["cases"] if c["id"] == case)
    return row["claims"][index - 1]


def test_recorded_scope_error_is_stopped_before_a_supported_model_label():
    claim = recorded("exceptions-linking-on", "X01", 6)
    client = FakeOpenAI()
    accepted, rejected, _ = verify_claims([claim], ModelVerifier(client, "judge"))
    assert not accepted and rejected[0]["support_method"] == "rule" and not client.requests
    assert "representative exemption" in rejected[0]["support_note"]


def test_representative_exception_and_documentation_duty_are_not_blanket_rejected():
    assert rule_check(recorded("exceptions-linking-on", "X02", 5)) is None
    assert rule_check(recorded("exceptions-linking-on", "X01", 1)) is None
    claim = recorded("exceptions-linking-on", "X01", 6)
    assert rule_check({**claim, "act": "DORA"}) is None
    assert rule_check({**claim, "article": "53"}) is None


def test_recorded_mandatory_trailing_clause_is_rejected_without_page_wide_keyword_checks():
    claim = recorded("guidance", "GPAI01", 3)
    assert rule_check(claim)["support"] == "partial"
    kept = {**claim, "statement": "Signatories ensure information quality and integrity; following the established "
            "protocols and technical standards is encouraged."}
    assert rule_check(kept) is None
    unrelated = {**claim, "statement": "Signatories must control information quality and integrity."}
    assert rule_check(unrelated) is None


def test_each_of_two_necessary_conditions_cannot_be_presented_as_sufficient():
    for i in (1, 2):
        claim = recorded("exceptions-linking-off", "X03", i)
        assert "joint-condition" in rule_check(claim)["note"]
        kept = {**claim, "statement": "One of the two conditions is that " + claim["statement"].split("if ", 1)[1]}
        assert rule_check(kept) is None


def test_all_recorded_shown_claims_have_exactly_the_five_reviewed_new_rule_rejections():
    rejected = []
    count = 0
    for p in RUN.rglob("eval-*.json"):
        for case in json.loads(p.read_text())["cases"]:
            for i, claim in enumerate(case.get("claims", []), 1):
                count += 1
                if rule_check(claim):
                    rejected.append((p.parent.name, case["id"], i))
    assert count == 116
    assert set(rejected) == {("exceptions-linking-on", "X01", 6), ("guidance", "GPAI01", 3),
                            ("exceptions-linking-off", "X03", 1), ("exceptions-linking-off", "X03", 2),
                            ("exceptions-linking-off", "X07", 3)}


CONDITION = "including by not materially influencing decision making"
CLAIM = {"act": "AI_ACT", "article": "6", "label": "Article 6(3), point (b)", "citation": "AI Act Article 6(3)",
         "article_title": "Classification rules", "quote": "The system is not high-risk if it avoids significant harm, "
         + CONDITION + ", and improves a completed human activity.",
         "statement": "The system is not high-risk if it avoids significant harm, " + CONDITION
         + ", and improves a completed human activity."}


def verdict(support="partial", fragment=CONDITION):
    return {"verdicts": [{"claim": 1, "support": support, "note": "Condition omitted." if support != "supported" else "",
            "checks": {**dict.fromkeys(CHECKS, "ok"), "conditions": "problem" if support != "supported" else "ok"},
            "omitted_quote": fragment}]}


def test_false_missing_condition_reason_gets_one_fresh_review_not_automatic_approval():
    client = FakeOpenAI([completion(verdict()), completion(verdict("supported", ""))])
    accepted, rejected, usage = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert accepted and not rejected and len(client.requests) == 2 and usage["total_tokens"] == 240
    assert accepted[0]["verification_recheck"]["previous_support"] == "partial"
    payload = json.loads(client.requests[0]["messages"][1]["content"])
    assert payload["items"][0]["article_title"] == "Classification rules"


def test_a_second_contradiction_stays_rejected_without_recursive_retry():
    client = FakeOpenAI([completion(verdict()), completion(verdict())])
    accepted, rejected, usage = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and "inconsistent" in rejected[0]["support_note"]
    assert len(client.requests) == 2 and usage["total_tokens"] == 240


def test_a_genuinely_missing_condition_does_not_trigger_a_lexical_recheck():
    claim = {**CLAIM, "statement": "The system is not high-risk if it improves a completed human activity."}
    client = FakeOpenAI([completion(verdict())])
    accepted, rejected, _ = verify_claims([claim], ModelVerifier(client, "judge"))
    assert not accepted and rejected and len(client.requests) == 1


def test_a_new_problem_found_on_recheck_is_not_silently_waived():
    revised = verdict("supported", "")
    revised["verdicts"][0]["checks"]["actor"] = "problem"
    client = FakeOpenAI([completion(verdict()), completion(revised)])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and rejected[0]["failed_checks"] == ["actor"]


def test_unfounded_source_fragments_are_rejections_not_support():
    client = FakeOpenAI([completion(verdict(fragment="Not present in the source at all"))])
    accepted, rejected, usage = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and rejected[0]["support"] == "partial" and usage["total_tokens"] == 120
    assert rejected[0]["verifier_fragment_discarded"] == "not verbatim source text"


def test_failed_recheck_preserves_completed_and_failed_response_usage():
    client = FakeOpenAI([completion(verdict()), completion(verdict(), finish_reason="length")])
    with pytest.raises(RuntimeError) as exc:
        ModelVerifier(client, "judge").verify([CLAIM])
    assert exc.value.usage["total_tokens"] == 240 and len(client.requests) == 2


def test_new_generation_keeps_article_context_without_rewriting_the_quote():
    excerpt = {**CLAIM, "id": "scope-unit", "text": CLAIM["quote"]}
    client = FakeOpenAI([completion({"claims": [{"statement": CLAIM["statement"], "excerpt_id": "E1"}],
                                    "abstention_reason": ""})])
    result = Generator(client, "chat").generate("Explain scope", [excerpt])
    assert result["claims"][0]["article_title"] == CLAIM["article_title"]
    assert result["claims"][0]["quote"] == CLAIM["quote"]


def test_frozen_development_cases_have_traceable_unmodified_reference_excerpts():
    import hashlib

    from regrag.evaluation import load_cases

    p = ROOT / "eval/closure-regression.json"
    cases = load_cases(p)
    refs = json.loads((ROOT / "evidence/closure-2026-12-11/reference-excerpts.json").read_text())
    assert refs["case_file_sha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
    assert len(cases) == len({c["id"] for c in cases}) == 8
    for case in cases:
        assert case["review_rubric"] and "not held-out" in case["cohort_type"]
        for key in case["reference_excerpt_keys"]:
            excerpt = refs["excerpts"][key]
            assert hashlib.sha256(excerpt["quote"].encode()).hexdigest() == excerpt["quote_sha256"]
            original = json.loads((ROOT / excerpt["provenance_file"]).read_text())
            def strings(value):
                if isinstance(value, str):
                    yield value
                elif isinstance(value, dict):
                    for v in value.values():
                        yield from strings(v)
                elif isinstance(value, list):
                    for v in value:
                        yield from strings(v)
            assert excerpt["quote"] in set(strings(original))


def test_anonymized_paid_artifacts_remain_byte_identical_to_their_manifest():
    import hashlib

    manifest = json.loads((RUN / "checksums.json").read_text())
    assert all(hashlib.sha256((RUN / name).read_bytes()).hexdigest() == sha
               for name, sha in manifest["files"].items())


def test_an_unrelated_both_does_not_satisfy_the_joint_condition_guard():
    claim = recorded("exceptions-linking-off", "X03", 1)
    changed = {**claim, "statement": claim["statement"] + " It concerns both buyers and sellers."}
    assert rule_check(changed)["support"] == "partial"


def test_recheck_subset_ids_are_remapped_without_replacing_other_verdicts():
    first = verdict("supported", "")["verdicts"][0]
    second = {**verdict()["verdicts"][0], "claim": 2}
    client = FakeOpenAI([completion({"verdicts": [first, second]}), completion(verdict("supported", ""))])
    accepted, rejected, usage = verify_claims([CLAIM, CLAIM], ModelVerifier(client, "judge"))
    assert len(accepted) == 2 and not rejected and usage["total_tokens"] == 240
    assert "verification_recheck" not in accepted[0] and "verification_recheck" in accepted[1]
    payload = json.loads(client.requests[1]["messages"][1]["content"])
    assert [item["claim"] for item in payload["items"]] == [1]


def test_supported_label_cannot_hide_a_contradictory_failed_condition_check():
    first = verdict()["verdicts"][0]
    first["support"] = "supported"
    client = FakeOpenAI([completion({"verdicts": [first]}), completion(verdict("supported", ""))])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert accepted and not rejected and len(client.requests) == 2


def test_model_cannot_supply_an_omitted_condition_while_marking_all_checks_ok():
    # Self-contradictory output is never support, and it is not a technical error either.
    client = FakeOpenAI([completion(verdict("supported", CONDITION))])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and rejected[0]["support"] == "partial" and len(client.requests) == 1
    assert rejected[0]["verifier_fragment_discarded"] == "no failed condition check"


def test_a_fragment_reported_under_exceptions_rejects_without_error_or_recheck():
    item = verdict()["verdicts"][0]
    item["checks"] = {**item["checks"], "conditions": "ok", "exceptions": "problem"}
    client = FakeOpenAI([completion({"verdicts": [item]})])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and rejected[0]["failed_checks"] == ["exceptions"] and len(client.requests) == 1


@pytest.mark.parametrize("fragment", [CONDITION[0].upper() + CONDITION[1:], CONDITION + ".", f'"{CONDITION}"'])
def test_case_and_edge_punctuation_do_not_block_the_grounded_recheck(fragment):
    client = FakeOpenAI([completion(verdict(fragment=fragment)), completion(verdict("supported", ""))])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert accepted and not rejected and len(client.requests) == 2


@pytest.mark.parametrize("value", [None, 7])
def test_a_non_text_fragment_keeps_the_rejection_without_a_technical_error(value):
    payload = verdict()
    payload["verdicts"][0]["omitted_quote"] = value
    client = FakeOpenAI([completion(payload)])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and len(client.requests) == 1
    assert rejected[0]["verifier_fragment_discarded"] == "not text"


def test_a_non_verbatim_fragment_keeps_the_rejection_without_a_technical_error():
    client = FakeOpenAI([completion(verdict(fragment="including by not influencing any decision at all"))])
    accepted, rejected, _ = verify_claims([CLAIM], ModelVerifier(client, "judge"))
    assert not accepted and len(client.requests) == 1
    assert rejected[0]["verifier_fragment_discarded"] == "not verbatim source text"
    assert "verification_recheck" not in rejected[0]


def test_scope_qualification_does_not_spill_into_a_different_sentence():
    claim = recorded("exceptions-linking-off", "X07", 3)
    assert "segregation duty" in rule_check(claim)["note"]
    corrected = {**claim, "statement": "Financial entities, other than microenterprises, shall assign ICT risk "
                 "to an independent control function. Financial entities shall ensure appropriate segregation "
                 "and independence of risk management, control and audit functions."}
    assert rule_check(corrected) is None


def test_a_claim_only_about_the_second_duty_does_not_inherit_the_first_dutys_exclusion():
    claim = recorded("exceptions-linking-off", "X07", 3)
    corrected = {**claim, "statement": "Financial entities shall ensure appropriate segregation and independence "
                 "of ICT risk management, control and internal audit functions."}
    assert rule_check(corrected) is None
    missing = {**claim, "statement": "Financial entities shall assign ICT risk to an independent control function."}
    assert rule_check(missing)["support"] == "partial"


def test_recorded_x03_false_omission_can_reach_a_fresh_verdict_without_rewriting_history():
    report = json.loads(next((RUN / "exceptions-linking-on").glob("eval-*.json")).read_text())
    case = next(c for c in report["cases"] if c["id"] == "X03")
    claim = next(c for c in case["rejected_claims"] if c["unit_id"] == "AI_ACT-art-6-par-3-pt-a")
    fragment = "does not pose a significant risk of harm"
    assert fragment in claim["quote"] and fragment in claim["statement"]
    client = FakeOpenAI([completion(verdict(fragment=fragment)), completion(verdict("supported", ""))])
    accepted, rejected, _ = verify_claims([claim], ModelVerifier(client, "judge"))
    assert accepted and not rejected and len(client.requests) == 2
    assert claim["support"] == "partial"  # captured historical verdict is untouched


X03_FRAGMENT = ("does not pose a significant risk of harm to the health, safety or fundamental rights of natural "
                "persons, including by not materially influencing the outcome of decision making")


def x03_claim():
    """Recorded X03 (2026-12-11 Azure acceptance): rejected although the condition is retained."""
    report = json.loads(next((RUN / "exceptions-linking-on").glob("eval-*.json")).read_text())
    row = next(c for c in report["cases"] if c["id"] == "X03")
    claim = next(c for c in row["rejected_claims"] if c["citation"] == "AI Act Article 6(3), point (a)")
    assert X03_FRAGMENT in claim["quote"] and X03_FRAGMENT not in claim["statement"]
    return claim


def test_x03_a_paraphrased_retained_condition_earns_the_single_recheck():
    client = FakeOpenAI([completion(verdict(fragment=X03_FRAGMENT)), completion(verdict("supported", ""))])
    accepted, rejected, _ = verify_claims([x03_claim()], ModelVerifier(client, "judge"))
    assert len(client.requests) == 2 and accepted and not rejected
    assert accepted[0]["verification_recheck"]["omitted_quote"] == X03_FRAGMENT


def test_x03_overlap_alone_never_approves():
    client = FakeOpenAI([completion(verdict(fragment=X03_FRAGMENT)), completion(verdict(fragment=X03_FRAGMENT))])
    accepted, rejected, _ = verify_claims([x03_claim()], ModelVerifier(client, "judge"))
    assert not accepted and "remained inconsistent" in rejected[0]["support_note"]


def test_a_dropped_negation_is_not_a_paraphrase():
    claim = {**x03_claim(), "statement": x03_claim()["statement"].replace("does not pose", "poses")
                                                              .replace("by not materially", "by materially")}
    client = FakeOpenAI([completion(verdict(fragment=X03_FRAGMENT))])
    accepted, rejected, _ = verify_claims([claim], ModelVerifier(client, "judge"))
    assert not accepted and len(client.requests) == 1


def test_a_genuinely_missing_condition_is_not_rechecked():
    claim = {**x03_claim(), "statement": "An AI system referred to in Annex III shall not be considered high-risk "
                                         "if it is intended to perform a narrow procedural task."}
    client = FakeOpenAI([completion(verdict(fragment=X03_FRAGMENT))])
    accepted, rejected, _ = verify_claims([claim], ModelVerifier(client, "judge"))
    assert not accepted and len(client.requests) == 1


def test_second_not_cannot_mask_one_dropped_negation_in_x03():
    from regrag.verification import _retained

    # Almost identical wording, but one of the source's two negations is gone.
    assert not _retained(X03_FRAGMENT, X03_FRAGMENT.replace("does not pose", "does pose"))
