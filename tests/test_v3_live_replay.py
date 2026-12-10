"""Regression replay, not an independent fidelity judgment of the captured claims."""
import json
from pathlib import Path

import pytest

from regrag.verification import rule_check

CAPTURED = json.loads((Path(__file__).parent / "fixtures" / "v3-live-rejected-2026-12-10.json").read_text())


@pytest.mark.parametrize("item", CAPTURED, ids=[f"{r['case_id']}-{i}" for i, r in enumerate(CAPTURED)])
def test_captured_exception_paraphrases_reach_semantic_verification(item):
    # None means the cheap rules defer to the model, not that the claim is supported.
    assert rule_check(item["claim"]) is None


def test_a_non_high_risk_carve_out_cannot_be_invented_for_an_unconditional_rule():
    original = CAPTURED[0]["claim"]
    claim = {**original, "quote": "AI systems referred to in Annex III shall be considered to be high-risk."}
    assert rule_check(claim)["support"] == "partial"


def test_omitting_a_real_exception_is_still_rejected():
    claim = {**CAPTURED[-1]["claim"], "statement": "Financial entities shall have a crisis management function."}
    assert rule_check(claim)["support"] == "partial"
