"""The free check must never call a model, and the paid run must stop at its limit."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import FakeOpenAI, claim_verdict, completion, unit
from regrag import retest
from regrag.config import Settings
from regrag.evaluation import load_cases
from regrag.generation import Generator
from regrag.pipeline import Assistant
from regrag.retrieval import LocalRetriever
from regrag.sources import ACTS
from regrag.verification import ModelVerifier

EVAL = Path(__file__).resolve().parents[1] / "eval"
PRICES = dict(input_usd=.44, output_usd=1.76, usd_pln=4.0, tax=1.23)
SETTINGS = Settings(openai_endpoint="https://unused.invalid", chat_deployment="mini", exception_audit=True)
CASE = {"id": "D", "question": "What does DORA require for the ICT risk management framework?", "act": "DORA",
        "expected": {"act": "DORA", "article": "6"}, "required_evidence_ids": ["DORA-art-6-par-1"],
        "review_checks": ["Keeps the actor."]}
MANIFEST = {"corpus_sha256": "c" * 64, "acts": {k: {"celex": a.celex, "version": a.version} for k, a in ACTS.items()}}


def bot(client=None, manifest=MANIFEST):
    evidence = [unit(), unit(uid="DORA-art-9-par-1", article="9", text="1. Protection and prevention measures.")]
    return Assistant(LocalRetriever(evidence), client and Generator(client, "mini"),
                     client and ModelVerifier(client, "mini"), manifest=manifest)


def answer():
    return [completion({"claims": [{"statement": "Financial entities have an ICT risk management framework.",
                                    "excerpt_id": "E1"}], "abstention_reason": ""}),
            completion({"verdicts": [claim_verdict(1)]})]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(retest, "source_revision", lambda root: {"commit": "abc", "dirty": False})


def paid(monkeypatch, tmp_path, replies, max_pln=2.0, repeats=1):
    client = FakeOpenAI(replies)
    client.options = []
    client.with_options = lambda **kw: (client.options.append(kw), client)[1]
    monkeypatch.setattr("regrag.pipeline.build_assistant",
                        lambda s, log=None: bot(client if s.openai_endpoint else None))
    output = tmp_path / "run"
    code = retest.execute(SETTINGS, [CASE], repeats, max_pln, PRICES, output, log=lambda _: None)
    return code, client, output


def test_free_check_builds_the_request_but_sends_nothing(monkeypatch):
    built = []
    monkeypatch.setattr("regrag.pipeline.build_assistant", lambda s, log=None: (built.append(s), bot())[1])
    ready = retest.preflight(SETTINGS, [CASE], 3, 2.0, PRICES)
    assert ready["ready"] and ready["answers"] == 3
    assert float(ready["cases"][0]["first_request_reservation_pln"]) > 0
    [used] = built
    assert used.openai_endpoint == "" and not used.exception_audit and used.backend == "local"


@pytest.mark.parametrize("change,problem", [
    ({"required_evidence_ids": ["DORA-art-7-par-1"]}, "missing evidence"),
    ({"question": "How do I bake bread?"}, "stops before asking"),
])
def test_missing_evidence_blocks_the_paid_run(change, problem):
    ready = retest.preflight(SETTINGS, [CASE | change], 1, 2.0, PRICES, assistant=bot())
    assert not ready["ready"] and any(problem in p for p in ready["problems"])


def test_old_edition_and_too_small_limit_are_refused():
    old = {"acts": MANIFEST["acts"] | {"AI_ACT": {"celex": "32024R1689"}}}
    ready = retest.preflight(SETTINGS, [CASE], 1, .0001, PRICES, assistant=bot(manifest=old))
    assert any("does not hold edition" in p for p in ready["problems"])
    assert any("above the limit" in p for p in ready["problems"])


def test_uncommitted_changes_stop_the_run_before_any_call(monkeypatch, tmp_path):
    monkeypatch.setattr(retest, "source_revision", lambda root: {"commit": "abc", "dirty": True})
    with pytest.raises(ValueError, match="Nothing was sent.*Commit all changes"):
        paid(monkeypatch, tmp_path, answer())
    assert not (tmp_path / "run").exists()


def test_paid_run_saves_answers_cost_and_review_sheet(monkeypatch, tmp_path):
    code, client, output = paid(monkeypatch, tmp_path, answer() * 2, repeats=2)
    assert code == 0 and client.options == [{"max_retries": 0}] and len(client.requests) == 4
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["complete"] and report["checks_by_case"] == {"D": {"citation_hit_needs_review": 2}}
    assert json.loads((output / "budget.json").read_text())["settled_calls"] == 4
    review = (output / "review.md").read_text(encoding="utf-8")
    assert "Repeat 2" in review and "Keeps the actor." in review
    assert output.with_name("run.zip").exists()


def test_provider_error_ends_the_run_without_leaking_its_message(monkeypatch, tmp_path):
    code, client, output = paid(monkeypatch, tmp_path, [RuntimeError("https://private.example")], repeats=3)
    assert code == 1 and len(client.requests) == 1
    report = (output / "report.json").read_text(encoding="utf-8")
    assert not json.loads(report)["complete"] and "private.example" not in report


def test_limit_stops_the_run_between_requests(monkeypatch, tmp_path):
    first = float(retest.preflight(SETTINGS, [CASE], 1, 2.0, PRICES, assistant=bot())["cases"][0]
                  ["first_request_reservation_pln"])
    expensive = answer()
    expensive[0].usage = SimpleNamespace(prompt_tokens=15_000, completion_tokens=1000, total_tokens=16_000)
    code, client, output = paid(monkeypatch, tmp_path, expensive, max_pln=first * 1.01)
    assert code == 1 and len(client.requests) == 1
    assert "budget" in json.loads((output / "report.json").read_text())["stopped"]


def test_questions_match_the_sets_they_come_from():
    source = {c["id"]: c for name in ("pilot", "exceptions") for c in load_cases(EVAL / f"{name}.json")}
    cases = load_cases(retest.CASES)
    assert [c["id"] for c in cases] == ["A01", "A02", "X03", "X07"]
    assert all(c["question"] == source[c["id"]]["question"] and c["review_checks"] for c in cases)
