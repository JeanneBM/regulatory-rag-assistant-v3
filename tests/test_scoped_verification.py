"""Regression cases from the December 14 exploratory P01 and E07 outputs."""
import json
from pathlib import Path

import pytest

from conftest import FakeOpenAI
from regrag.evaluation import _claim
from regrag.verification import ModelVerifier, repair_targets, rule_check, verify_claims
from test_claim_repair import assistant, repair, verdicts

CASES = json.loads((Path(__file__).parents[1] / "eval/optimality/cases.json").read_text())["cases"]


def source(case_id):
    unit, = next(c["references"] for c in CASES if c["id"] == case_id)
    return dict(unit_id=unit["id"], act=unit["act"], label=unit["label"], citation=unit["label"],
                article="4" if case_id == "P01" else "", quote=unit["text"],
                source_type="eu_regulation" if case_id == "P01" else "voluntary_code")


def literacy():
    return [dict(source("P01"), statement=s) for s in (
        "Providers and deployers of AI systems shall take measures to ensure, to their best extent, a sufficient "
        "level of AI literacy of their staff and other persons dealing with the operation and use of AI systems "
        "on their behalf.",
        "When supporting AI literacy, providers and deployers must take into account the technical knowledge, "
        "experience, education and training of their staff and other persons dealing with AI systems.",
        "Providers and deployers must consider the context in which the AI systems are to be used "
        "when ensuring AI literacy.",
        "Providers and deployers must consider the persons or groups of persons on whom the AI systems are to be used "
        "when supporting AI literacy.")]


def test_full_qualified_sentence_requires_support_in_the_original_batch():
    claims = literacy()
    client = FakeOpenAI([verdicts("partial", "supported")])
    shown, rejected, _ = verify_claims(claims, ModelVerifier(client, "judge"))
    assert not rejected and len(client.requests) == 1
    base, joint = json.loads(client.requests[0]["messages"][1]["content"])["items"]
    assert base["statement"] == claims[0]["statement"]
    assert joint["statement"] == claims[0]["quote"] == shown[0]["statement"]
    assert _claim(shown[0])["merge_strategy"] == "qualified_sentence"
    assert shown[0]["merged_from"] == [c["statement"] for c in claims]
    assert len(shown) == 1 and shown[0]["support"] == "supported"


def test_rejected_joint_claim_preserves_each_original_verdict():
    client = FakeOpenAI([verdicts("supported", "partial")])
    shown, rejected, _ = verify_claims(literacy(), ModelVerifier(client, "judge"))
    assert len(shown) == 1 and "merged_from" not in shown[0]
    assert len(rejected) == 3 and all(c["answer_level_check"]["support"] == "partial" for c in rejected)


@pytest.mark.parametrize("change", ["different_unit", "different_quote", "no_qualifier", "figure", "two_sentences",
                                     "voluntary", "rules", "repair", "missing_details"])
def test_split_qualifier_never_licenses_an_unchecked_merge(change):
    claims = literacy()
    if change == "different_unit":
        claims[0]["unit_id"] = "elsewhere"
    elif change == "different_quote":
        claims[1]["quote"] += " Other text."
    elif change == "no_qualifier":
        claims[0]["statement"] = claims[0]["statement"].replace("to their best extent,", "")
    elif change == "figure":
        claims[2]["statement"] += " Every 99 days."
    elif change == "two_sentences":
        for c in claims:
            c["quote"] += " Another obligation follows."
    elif change == "voluntary":
        for c in claims:
            c["source_type"] = "voluntary_code"
    elif change == "missing_details":
        claims = claims[:1] + claims[2:]
    client = FakeOpenAI([verdicts("supported")])
    verifier = None if change == "rules" else ModelVerifier(client, "judge")
    shown, rejected, _ = verify_claims(claims, verifier, repair_pass=change == "repair")
    assert all("merged_from" not in c for c in shown)
    assert len(rejected) >= len(claims) - 1
    if change == "no_qualifier":
        assert not shown and not client.requests


def recital():
    claim = dict(source("E07"), support="partial", failed_checks=["actor", "additions"],
                 support_note="The claim incorrectly applies the exception to all providers.",
                 statement="The text-and-data-mining exception applies on conditions of lawful access.")
    return claim, {"id": claim["unit_id"], "source_type": "voluntary_code"}


def test_dual_finding_only_retries_one_code_exception_per_unit():
    c, unit = recital()
    assert repair_targets([c, dict(c)], [unit]) == [c]
    assert repair_targets([dict(c, failed_checks=["additions", "actor"])], [unit])
    for checks in (["additions"], ["actor", "conditions", "additions"], ["actor", "modality"]):
        assert not repair_targets([dict(c, failed_checks=checks)], [unit])
    assert not repair_targets([dict(c, repair_attempt={})], [unit])
    assert not repair_targets([dict(c, statement="All providers must register.")], [unit])
    assert not repair_targets([c], [dict(unit, source_type="eu_regulation")])


@pytest.mark.parametrize("verdict", ["supported", "partial"])
def test_recital_rewrite_faces_verification(verdict):
    c, unit = recital()
    rewrite = ("The signatories acknowledge that the text-and-data-mining exception requires lawful access "
               "and that rightsholders have not expressly reserved the use in an appropriate manner.")
    bot, client = assistant([repair(rewrite), verdicts(verdict)])
    result = {}
    shown, kept = bot._repair("Which conditions apply?", [], [c], [unit], {}, result)
    assert len(client.requests) == 2 and result["claim_repair"]["attempted"] == 1
    assert bool(shown) == (verdict == "supported")
    if shown:
        assert shown[0]["unit_id"] == c["unit_id"] and shown[0]["quote"] == c["quote"] and not kept
    else:
        assert kept[0]["repair_attempt"]["statement"] == rewrite


def test_identical_rejected_recital_cannot_be_resubmitted_for_a_luckier_verdict():
    c, unit = recital()
    bot, client = assistant([repair(c["statement"])])
    shown, kept = bot._repair("Which conditions apply?", [], [c], [unit], {}, {})
    assert not shown and kept == [c] and len(client.requests) == 1
    assert rule_check(c) is None
