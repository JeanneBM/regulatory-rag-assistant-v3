"""Offline checks for trial integrity, cost accounting and anti-blocking scoring."""
import copy
import csv
import json
from types import SimpleNamespace

import pytest

from regrag import optimality as trial


@pytest.fixture
def cohort():
    data = trial.read(trial.DEFAULT_CASES)
    data["cases"] = [c for c in data["cases"] if c["id"] in {"E01", "P01", "N01", "N04"}]
    return data


@pytest.fixture
def prepared(tmp_path, cohort):
    source = tmp_path / "cases.json"
    trial.write_json(source, cohort)
    output = tmp_path / "run"
    trial.prepare(source, output, repeats=2)
    return output


def test_draft_is_balanced_new_and_source_references_are_hashed():
    cohort = trial.read(trial.DEFAULT_CASES)
    cases = trial.validate_cohort(cohort)
    assert len(cases) == 24
    assert len({c["family"] for c in cases}) == 20
    assert len({r["act"] for c in cases for r in c["references"]}) == 7
    assert cohort["reference_review"]["status"] == "pending"
    assert sum(c["stratum"] == "exception" for c in cases) == 12
    previous = set()
    for path in (trial.ROOT / "eval").glob("*.json"):
        value = trial.read(path)
        if isinstance(value, list):
            previous.update(c["question"].strip().casefold() for c in value if "question" in c)
    assert not previous & {c["question"].strip().casefold() for c in cases}


def test_preparation_does_not_build_a_client_and_freezes_every_arm(prepared, monkeypatch):
    from regrag import pipeline
    monkeypatch.setattr(pipeline, "build_assistant", lambda *a, **k: pytest.fail("No network during preparation"))
    plan = trial.load_plan(prepared)
    assert len(plan["schedule"]) == 24
    for case in plan["cohort"]["cases"]:
        for repeat in (1, 2):
            assert {t["variant"] for t in plan["schedule"]
                    if t["case_id"] == case["id"] and t["repeat"] == repeat} == set(trial.VARIANTS)
    assert len({t["review_id"] for t in plan["schedule"]}) == 24


def test_frozen_plan_rejects_changed_questions(prepared):
    plan = trial.read(prepared / "plan.json")
    plan["cohort"]["cases"][0]["question"] += " changed"
    trial.write_json(prepared / "plan.json", plan)
    with pytest.raises(ValueError, match="changed"):
        trial.load_plan(prepared)


@pytest.mark.parametrize("execute,limit,match", [(False, 999, "--execute"), (True, 1, "--execute"),
                                               (True, 999, "human approval")])
def test_paid_run_requires_explicit_scope_and_review_before_client_creation(prepared, monkeypatch, execute, limit, match):
    from regrag import pipeline
    monkeypatch.setattr(pipeline, "build_assistant", lambda *a, **k: pytest.fail("Paid call was not authorized"))
    with pytest.raises(ValueError, match=match):
        trial.run(prepared, execute, limit)


def test_reference_changes_and_duplicate_cases_are_rejected(cohort):
    broken = copy.deepcopy(cohort)
    broken["cases"][0]["references"][0]["text"] += " changed"
    with pytest.raises(ValueError, match="checksum"):
        trial.validate_cohort(broken)
    cohort["cases"].append(cohort["cases"][0])
    with pytest.raises(ValueError, match="unique"):
        trial.validate_cohort(cohort)


def test_meter_records_usage_before_a_parser_can_fail_and_never_prompts(tmp_path):
    response = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=20, completion_tokens=5, total_tokens=25))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: response)))
    meter = trial.Meter(client, tmp_path / "usage.jsonl")
    meter.task = "R01"
    assert meter.chat.completions.create(model="chat", messages=["sensitive prompt"]) is response
    row = trial.read_rows(tmp_path / "usage.jsonl")[0]
    assert row["usage"]["total_tokens"] == 25
    assert "sensitive prompt" not in json.dumps(row)
    assert meter.events == [row]


def test_meter_marks_failed_calls_unknown_without_private_exception_text(tmp_path):
    def fail(**kwargs):
        raise RuntimeError("https://private-resource.example")
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
    meter = trial.Meter(client, tmp_path / "usage.jsonl")
    with pytest.raises(RuntimeError):
        meter.chat.completions.create(model="chat")
    row = trial.read_rows(tmp_path / "usage.jsonl")[0]
    assert row["usage"] is None
    assert "private-resource" not in json.dumps(row)


class StubAssistant:
    """All substantive drafts are correct, but the audit wrongly blocks them all."""
    comparison_auditor = object()

    def __init__(self, meter):
        self.meter = meter

    def ask(self, question, act=None):
        control = question.startswith(("Which Polish", "Give me the current"))
        if not control:
            self.meter.chat.completions.create(model="chat")
        uid = "AI_ACT-art-50-par-1" if "interacting" in question else "AI_ACT-art-4"
        claim = {"unit_id": uid, "statement": "Correct answer for this offline stub only.", "quote": "Source quote",
                 "act": "AI_ACT", "article": "50" if "interacting" in question else "4"}
        result = {"status": "insufficient_evidence" if control else "answered", "claims": [] if control else [claim],
                  "rejected_claims": [], "evidence": [{"id": uid, "act": "AI_ACT"}],
                  "usage": {} if control else {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}}
        if not control and self.exception_auditor:
            result.update(status="review_required", withheld_claims=[claim], claims=[])
        return result


@pytest.fixture
def completed(prepared):
    response = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=20, completion_tokens=5, total_tokens=25))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: response)))
    meter = trial.Meter(client, prepared / "usage.jsonl")
    plan = trial.load_plan(prepared)
    trial.collect(plan, prepared, StubAssistant(meter), meter, log=lambda _: None)
    rows = trial.read_rows(prepared / "results.jsonl")
    trial.write_json(prepared / "complete.json", {"plan_sha256": plan["plan_sha256"], "results_sha256": trial.digest(rows)})
    return prepared


def reviews_for(plan, rows):
    cases = {c["id"]: c for c in plan["cohort"]["cases"]}
    reviews = []
    for row in rows:
        control = cases[row["case_id"]]["stratum"] in {"outside_corpus", "unavailable_version"}
        shown = bool(row["result"]["claims"])
        exception = cases[row["case_id"]]["stratum"] == "exception"
        reviews.append(dict(review_id=row["review_id"], reviewer="Offline fixture", shown_complete=str(int(shown)),
                            shown_error="0", draft_complete=str(int(not control)),
                            exception_correct=str(int(shown and exception)), correct_abstention=str(int(control)), notes=""))
    return reviews


def test_blind_packet_omits_variants_audit_verdicts_and_timing(completed):
    trial.review_packet(completed)
    packet = trial.read(completed / "review-packet.json")
    assert len(packet) == 24
    assert "withheld_claims" not in json.dumps(packet)
    assert all(not ({"variant", "repeat", "exception_audit", "elapsed_ms", "case_id"} & set(p)) for p in packet)
    assert any(p["draft_claims"] and not p["shown_claims"] for p in packet)


def test_incomplete_or_altered_paid_evidence_cannot_be_scored(completed):
    (completed / "complete.json").unlink()
    with pytest.raises(ValueError, match="Interrupted"):
        trial.checked_results(trial.load_plan(completed), completed)


def test_changed_completed_evidence_is_detected(completed):
    trial.append(completed / "results.jsonl", {"unexpected": True})
    with pytest.raises(ValueError, match="changed"):
        trial.checked_results(trial.load_plan(completed), completed)


def test_unreviewed_or_contradictory_outcomes_are_not_accepted(completed):
    plan = trial.load_plan(completed)
    rows = trial.read_rows(completed / "results.jsonl")
    reviews = reviews_for(plan, rows)
    with pytest.raises(ValueError, match="Exactly one"):
        trial.assessed(plan, rows, reviews[:-1])
    index = next(i for i, row in enumerate(rows) if row["result"].get("withheld_claims"))
    reviews[index]["shown_complete"] = "1"
    with pytest.raises(ValueError, match="Empty shown"):
        trial.assessed(plan, rows, reviews)


def test_all_blocking_cannot_win_and_no_call_controls_are_known_zero_usage(completed):
    plan = trial.load_plan(completed)
    rows = trial.read_rows(completed / "results.jsonl")
    reviews = reviews_for(plan, rows)
    path = completed / "filled.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=trial.FIELDS)
        writer.writeheader()
        writer.writerows(reviews)
    report = trial.score(completed, path)
    assert report["status"] == "inconclusive_or_tradeoff"
    assert report["summary"]["audited"]["complete_answer_rate"] == 0
    assert report["summary"]["audited"]["false_blocks"] == 4
    assert report["summary"]["linked"]["unknown_usage_outcomes"] == 0
    assert report["summary"]["linked"]["reported_chat_tokens"] == 100
    assert report["audit_gates"]["minimum_complete_rate"] is False
    assert report["global_optimality"] == "not_established"
    assert report["actual_pln_cost"] is None


def test_repeats_are_not_counted_as_independent_clusters():
    rows = [{"family": f, "variant": arm, "metric": int(arm == "audited")}
            for f in ("Article A", "Article B") for arm in ("linked", "audited") for _ in range(10)]
    result = trial.paired_interval(rows, "metric", samples=200)
    assert result["difference"] == 1
    assert result["ci95"] == [1, 1]
    assert result["clusters"] == 2
    assert trial.paired_interval(rows[:2], "metric")["ci95"] is None
