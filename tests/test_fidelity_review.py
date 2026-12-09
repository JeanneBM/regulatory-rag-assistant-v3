import importlib.util
import json
from pathlib import Path

import pytest

from conftest import unit
from regrag import cli

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fidelity_review", ROOT / "scripts" / "run_fidelity_review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


def test_new_questions_are_distinct_from_development_questions():
    cases = review.load_cases(review.DEFAULT_CASES)
    old = [c["question"] for path in cli.GATE_CASES for c in review.load_cases(path)]
    assert len(cases) == len({c["id"] for c in cases}) == 16
    assert all(c["question"] not in old for c in cases)
    assert sum(c.get("expected") is None for c in cases) == 4
    assert {c["expected"]["act"] for c in cases if c.get("expected")} == {
        "AI_ACT", "DORA", "NIST_AI_RMF", "NIST_GENAI", "GPAI_TRANSPARENCY",
        "GPAI_COPYRIGHT", "GPAI_SAFETY_SECURITY"}


def test_preparation_does_not_invent_answers_or_review_rows():
    cases = [{"id": "HF", "question": "Question", "expected": None, "review_focus": "Scope"}]
    text, claims, answers = review.review_packet(cases, [])
    assert "NIE zostały uruchomione" in text
    assert claims == answers == []


def test_review_hides_model_verdicts_but_preserves_full_quotes_and_rejected_claims(tmp_path):
    source = unit(text="The complete source, including its exception.")
    cases = [{"id": "HF", "question": "Question", "expected": {"act": "DORA", "unit_ids": [source["id"]]},
              "review_focus": "Check exceptions"}]
    claim = {"statement": "A generated assertion", "quote": source["text"], "citation": "DORA Art 6",
             "support": "secret-model-label", "support_note": "secret-model-note"}
    report = {"cases": [{"id": "HF", "check": "citation_hit_needs_review", "status": "answered",
                         "claims": [claim], "rejected_claims": [claim]}]}
    review.save_packet(tmp_path, cases, [source], report)
    text = (tmp_path / "review.md").read_text()
    assert "secret-model" not in text
    assert source["text"] in text
    assert "HF-S1 (pokazane)" in text and "HF-R1 (odrzucone)" in text
    assert "HF-S1" in (tmp_path / "claims-review.csv").read_text()
    assert report["cases"][0]["claims"][0]["support"] == "secret-model-label"


def test_missing_reference_is_an_error_not_an_empty_review():
    with pytest.raises(ValueError, match="Reference units missing"):
        review.reference_units({"id": "HF", "expected": {"unit_ids": ["missing"]}}, [])


def test_followup_requires_a_real_completed_run_and_records_its_identity(tmp_path):
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps({"model_run_executed": False}))
    with pytest.raises(ValueError, match="completed model run"):
        review.follow_up_reference(tmp_path)
    previous = {"model_run_executed": True, "execution_status": "completed_with_errors",
                "application_commit": "abc", "cases_sha256": "cases", "corpus_sha256": "corpus",
                "source_editions": {"local_path": "not for the follow-up reference"}}
    path.write_text(json.dumps(previous))
    ref = review.follow_up_reference(tmp_path)
    assert ref["application_commit"] == "abc" and len(ref["freeze_sha256"]) == 64
    assert "local_path" not in str(ref)
    assert review.follow_up_reference(None) is None
