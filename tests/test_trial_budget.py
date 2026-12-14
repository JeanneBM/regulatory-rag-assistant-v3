"""No paid requests: explicit exploratory policy and per-request spend reservations."""
import copy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from regrag import optimality as trial
from regrag.trial_budget import BudgetStop, TrialBudget


def request():
    return {"model": "mini", "max_tokens": 100, "messages": [{"role": "user", "content": "Test zażółć"}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "trial", "schema": {}}}}


def test_exploratory_preparation_keeps_references_pending_and_freezes_the_policy(tmp_path):
    output = tmp_path / "run"
    trial.prepare(trial.DEFAULT_CASES, output, exploratory=True)
    plan = trial.load_plan(output)
    assert plan["cohort"]["reference_review"] == {"status": "pending", "reviewer": "", "reviewed_at": ""}
    assert plan["reference_policy"] == "exploratory_unreviewed"
    assert trial.reference_policy(plan, True) == "exploratory_unreviewed"
    with pytest.raises(ValueError, match="also requires"):
        trial.reference_policy(plan, False)


def test_exploratory_switch_cannot_relabel_an_existing_strict_plan(tmp_path):
    output = tmp_path / "run"
    trial.prepare(trial.DEFAULT_CASES, output)
    plan = trial.load_plan(output)
    with pytest.raises(ValueError, match="fresh plan"):
        trial.reference_policy(plan, True)
    with pytest.raises(ValueError, match="human approval"):
        trial.reference_policy(plan, False)
    old_plan = copy.deepcopy(plan)
    old_plan.pop("reference_policy")
    with pytest.raises(ValueError, match="human approval"):
        trial.reference_policy(old_plan, False)


def test_spend_is_reserved_before_dispatch_and_settled_from_returned_tokens(tmp_path):
    budget = TrialBudget(tmp_path / "budget.json", 15, ["mini"])
    budget.reserve("chat", request())
    assert budget.pending > budget.cost(1000, 100)
    assert trial.read(tmp_path / "budget.json")["reserved_pln"] != "0"
    budget.settle({"prompt_tokens": 1000, "completion_tokens": 100})
    assert budget.spent == Decimal("0.00303072")
    assert budget.pending == 0
    assert budget.calls == 1
    assert budget.stopped == ""


def test_next_request_is_refused_before_any_provider_call(tmp_path):
    calls = []
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: calls.append(k))))
    budget = TrialBudget(tmp_path / "budget.json", .001, ["mini"])
    meter = trial.Meter(client, tmp_path / "usage.jsonl", budget)
    with pytest.raises(BudgetStop, match="exceed"):
        meter.chat.completions.create(**request())
    assert calls == []
    assert not (tmp_path / "usage.jsonl").exists()
    assert budget.pending == 0


def test_unknown_usage_retains_reservation_and_blocks_subsequent_calls(tmp_path):
    budget = TrialBudget(tmp_path / "budget.json", 15, ["mini"])
    budget.reserve("chat", request())
    reserved = budget.pending
    budget.settle(None)
    assert budget.pending == reserved
    with pytest.raises(BudgetStop, match="unknown"):
        budget.reserve("chat", request())


def test_failed_provider_request_remains_unknown_and_is_not_retried(tmp_path):
    calls = []
    def fail(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("Private provider endpoint")
    budget = TrialBudget(tmp_path / "budget.json", 15, ["mini"])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
    meter = trial.Meter(client, tmp_path / "usage.jsonl", budget)
    with pytest.raises(RuntimeError):
        meter.chat.completions.create(**request())
    with pytest.raises(BudgetStop):
        meter.chat.completions.create(**request())
    assert len(calls) == 1
    assert len(meter.events) == 1
    assert meter.events[0]["usage"] is None
    assert budget.pending > 0


@pytest.mark.parametrize("kind,change", [("embedding", {}), ("chat", {"model": "unpriced"}),
                                        ("chat", {"max_tokens": None}),
                                        ("chat", {"messages": [{"role": "user", "content": [{"type": "image"}]}]})])
def test_unpriced_or_unbounded_calls_are_never_sent(tmp_path, kind, change):
    budget = TrialBudget(tmp_path / "budget.json", 15, ["mini"])
    with pytest.raises(BudgetStop):
        budget.reserve(kind, {**request(), **change})
    assert budget.calls == 0


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf")])
def test_invalid_price_or_budget_is_rejected(tmp_path, value):
    with pytest.raises(ValueError, match="positive finite"):
        TrialBudget(tmp_path / "budget.json", value, ["mini"])
    with pytest.raises(ValueError, match="positive finite"):
        TrialBudget(tmp_path / "budget.json", 15, ["mini"], input_usd=value)


def test_usage_exceeding_reservation_is_reported_and_stops_future_calls(tmp_path):
    budget = TrialBudget(tmp_path / "budget.json", 15, ["mini"])
    budget.reserve("chat", request())
    budget.settle({"prompt_tokens": 10_000_000, "completion_tokens": 100})
    assert "exceeded" in budget.stopped
    with pytest.raises(BudgetStop):
        budget.reserve("chat", request())


def test_budget_stop_is_sticky_even_when_pipeline_catches_the_exception(tmp_path):
    source = trial.read(trial.DEFAULT_CASES)
    source["cases"] = [source["cases"][0]]
    trial.write_json(tmp_path / "cases.json", source)
    output = tmp_path / "run"
    plan = trial.prepare(tmp_path / "cases.json", output, repeats=1, exploratory=True)
    budget = TrialBudget(output / "budget.json", .001, ["mini"])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **k: pytest.fail("No paid request should be dispatched"))))
    meter = trial.Meter(client, output / "usage.jsonl", budget)
    class CatchingAssistant:
        comparison_auditor = object()

        def ask(self, question, act=None):
            try:
                meter.chat.completions.create(**request())
            except BudgetStop:
                pass
            return {"status": "review_required", "claims": [], "rejected_claims": [], "evidence": [], "usage": {}}
    assert trial.collect(plan, output, CatchingAssistant(), meter, log=lambda _: None) is False
    assert len(trial.read_rows(output / "results.jsonl")) == 1
    assert not (output / "complete.json").exists()


def test_budgeted_exploratory_run_records_pending_status_and_disables_sdk_retries(tmp_path, monkeypatch):
    from regrag import pipeline
    from regrag.config import Settings
    source = trial.read(trial.DEFAULT_CASES)
    source["cases"] = [source["cases"][0]]
    trial.write_json(tmp_path / "cases.json", source)
    output = tmp_path / "run"
    trial.prepare(tmp_path / "cases.json", output, repeats=1, exploratory=True)
    retry_options = []
    def create(**kwargs):
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=100, total_tokens=1100))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    client.with_options = lambda **kwargs: (retry_options.append(kwargs), client)[1]
    class Assistant:
        manifest = {"corpus_sha256": source["corpus_sha256"]}
        retriever = SimpleNamespace(name="offline-stub")
        generator = SimpleNamespace(client=client)
        verifier = SimpleNamespace(client=client)

        def ask(self, question, act=None):
            self.generator.client.chat.completions.create(**request())
            return {"status": "insufficient_evidence", "claims": [], "rejected_claims": [], "evidence": [], "usage": {}}
    monkeypatch.setattr(pipeline, "build_assistant", lambda *a, **k: Assistant())
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: Settings(
        openai_endpoint="https://unused.invalid", chat_deployment="mini")))
    monkeypatch.setattr(trial, "source_revision", lambda root: {"commit": "offline", "dirty": False})
    trial.run(output, execute=True, max_answers=3, exploratory=True, max_pln=15)
    runtime = trial.read(output / "runtime.json")
    assert runtime["reference_policy"] == "exploratory_unreviewed"
    assert runtime["reference_review"]["status"] == "pending"
    assert retry_options == [{"max_retries": 0}]
    assert (output / "complete.json").exists()
    assert trial.read(output / "budget.json")["settled_calls"] == 3
