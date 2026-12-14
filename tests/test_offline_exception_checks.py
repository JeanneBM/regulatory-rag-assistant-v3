"""Offline regression paths from the 14 December experiment. No live model."""
import json

import pytest

from conftest import FakeOpenAI, completion
from regrag.evaluation import _exception_rows
from regrag.generation import MAX_STATEMENT_CHARS, Generator
from regrag.verification import CHECKS, ModelVerifier, repair_targets, rule_check, verify_claims
from test_answer_level_completeness import QUOTE, claim
from test_claim_repair import assistant, repair, verdicts

OPEN = {
    "act": "AI_ACT", "article": "53", "label": "Article 53(2)", "citation": "AI Act Article 53(2)",
    "quote": "2. The obligations set out in paragraph 1, points (a) and (b), shall not apply to eligible providers.",
}


@pytest.mark.parametrize("ref", [
    "Article 53(2)(1)(a)", "Article 53(2) paragraph 1 points (a) and (b)",
    "Article 53 (2) (1) (a)", "art. 53 ust. 2 ust. 1", "Article 53(9)",
    "Article 53(1)(z)", "Article 53(1), point (d)",
])
def test_bad_reference_cannot_survive_repair(ref):
    client = FakeOpenAI()
    item = {**OPEN, "statement": f"The obligations in {ref} do not apply to eligible providers."}
    accepted, rejected, _ = verify_claims([item], ModelVerifier(client, "judge"), repair_pass=True)
    assert not accepted and not client.requests and rejected[0]["support_method"] == "rule"


@pytest.mark.parametrize("ref", [
    "Article 53(1)(a)", "Article 53(1)(b)", "Article 53(1), points (a) and (b)", "Article 53(2)",
    "art. 53 ust. 1", "paragraph 1, points (a) and (b)",
])
def test_source_and_relative_references_still_reach_verifier(ref):
    assert rule_check({**OPEN, "statement": f"The obligations in {ref} do not apply to eligible providers."}) is None


REVIEW = "without proper human review"
X03 = {"act": "AI_ACT", "article": "6", "label": "Article 6(3), point (c)", "citation": "AI Act Article 6(3)",
       "statement": f"The system must not replace prior assessment {REVIEW}.",
       "quote": f"The system is not meant to replace prior human assessment, {REVIEW}; or"}


def addition(note, **checks):
    return completion({"verdicts": [{"claim": 1, "support": "partial", "note": note,
                                     "checks": {**dict.fromkeys(CHECKS, "ok"), "additions": "problem", **checks},
                                     "omitted_quote": REVIEW}]})


NOTE = f'The statement adds "{REVIEW}" which is not in the evidence.'


@pytest.mark.parametrize("repeated", [False, True])
def test_disputed_addition_gets_one_fresh_verdict(repeated):
    client = FakeOpenAI([addition(NOTE), addition(NOTE) if repeated else verdicts("supported")])
    accepted, rejected, usage = verify_claims([X03], ModelVerifier(client, "judge"))
    assert len(client.requests) == 2 and usage["total_tokens"] == 240
    assert bool(rejected) == repeated and bool(accepted) != repeated
    assert (accepted + rejected)[0]["verification_recheck"]["previous_note"] == NOTE


@pytest.mark.parametrize(("item", "note", "checks"), [
    ({**X03, "quote": "There must be human review."}, NOTE, {}),
    ({**X03, "statement": "The system must not replace prior assessment."}, NOTE, {}),
    (X03, NOTE, {"actor": "problem"}),
    (X03, f'Uses "{REVIEW}" with the wrong scope.', {}),
    (X03, 'The statement adds "review" which is not in the evidence.', {}),
])
def test_no_retry_for_absence_or_other_failures(item, note, checks):
    client = FakeOpenAI([addition(note, **checks)])
    accepted, rejected, _ = verify_claims([item], ModelVerifier(client, "judge"))
    assert not accepted and rejected and len(client.requests) == 1


def test_partial_exception_keeps_warning_and_strict_metric():
    units = [dict(id=f"DORA-art-16-par-1-pt-{letter}", act="DORA", article="16", paragraph="1")
             for letter in "abcdefgh"]
    result = {"status": "answered", "claims": [{"unit_id": units[0]["id"]}],
              "exception_check": {"missing": [{"unit_ids": [u["id"] for u in units], "text": "source"}]}}
    case = {"expected_exceptions": [{"act": "DORA", "article": "16", "paragraph": "1"}]}
    [row] = _exception_rows(case, units[:1], result)
    assert row["any_unit_cited"] and (row["cited_units"], row["required_units"]) == (1, 8)
    assert not row["cited"] and row["shown_as_missing"]


def rejected_rule():
    return dict(claim(QUOTE.split(" This obligation")[0][3:]), support="partial",
                failed_checks=["exceptions"], support_note="Missing exception")


@pytest.mark.parametrize("support", ["supported", "partial"])
def test_two_source_sentences_stay_together_and_require_a_new_verdict(support):
    original = rejected_rule()
    bot, client = assistant([verdicts(support)])
    result = {}
    accepted, rejected = bot._repair("What must providers disclose?", [], [original],
                                     [{"id": original["unit_id"]}], {}, result)
    assert len(client.requests) == 1
    [item] = json.loads(client.requests[0]["messages"][1]["content"])["items"]
    assert item["statement"] == QUOTE[3:] and len(item["statement"]) > MAX_STATEMENT_CHARS
    assert item["statement"] in item["evidence"]
    if support == "supported":
        assert accepted[0]["repair_strategy"] == "source_pair" and not rejected
    else:
        assert not accepted and rejected[0]["repair_attempt"]["support"] == "partial"


@pytest.mark.parametrize(("question", "updates"), [
    ("Jakie są wymogi?", {}), ("What applies?", {"quote": QUOTE + " Another obligation follows."}),
    ("What applies?", {"failed_checks": ["actor", "exceptions"]}),
    ("What applies?", {"source_type": "voluntary_code"}),
])
def test_other_claims_keep_the_normal_bounded_rewrite(question, updates):
    client = FakeOpenAI([repair("")])
    candidates, _ = Generator(client, "chat").repair_rejected(question, [{**rejected_rule(), **updates}])
    assert not candidates and len(client.requests) == 1


def test_actor_error_on_voluntary_exception_is_repaired_once_per_unit():
    unit = {"id": "page", "source_type": "voluntary_code"}
    first = {"unit_id": "page", "support": "partial", "failed_checks": ["actor"],
             "statement": "The exception requires lawful access."}
    second = {**first, "statement": "This exception never applies."}
    assert repair_targets([first, second], [unit]) == [first]
    assert not repair_targets([first], [{**unit, "source_type": "eu_regulation"}])
    assert not repair_targets([{**first, "statement": "All providers must pay."}], [unit])
