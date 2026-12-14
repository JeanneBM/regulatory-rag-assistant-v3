"""The acceptance command: azd settings, preflight, criteria and the summary."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from regrag import acceptance
from regrag.cli import main as cli_main
from regrag.exceptions import link_exceptions
from regrag.pipeline import Assistant
from regrag.retrieval import LocalRetriever
from regrag.sources import pdf_scope_links
from test_exception_answers import corpus


def v3_corpus():
    units = corpus() + [{"id": f"GPAI_TRANSPARENCY-page-{n}-part-1", "act": "GPAI_TRANSPARENCY", "article": None,
                         "paragraph": None, "point": None, "label": f"PDF page {n}, part 1",
                         "text": "Signatories commit to drawing up model documentation." if n == 5 else f"Page {n}",
                         "ordinal": 100 + n, "source_type": "voluntary_code", "url": ""} for n in range(1, 7)]
    link_exceptions(units, pdf_scope_links())
    return units


def test_azd_values_are_loaded_without_overriding_explicit_settings(monkeypatch):
    output = ('AZURE_OPENAI_ENDPOINT="https://example.openai.azure.com/"\n'
              'REGRAG_BACKEND="azure"\nWEB_URL="https://web.example"\nQUOTED="a \\"b\\" c"\n# comment\n')
    monkeypatch.setenv("REGRAG_BACKEND", "local")
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.delenv("QUOTED", raising=False)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=output)
    values = acceptance.load_azd_env(run)
    assert calls == [["azd", "env", "get-values"]]
    assert values["WEB_URL"] == "https://web.example" and values["QUOTED"] == 'a "b" c'
    assert os.environ["AZURE_OPENAI_ENDPOINT"] == "https://example.openai.azure.com/"
    assert os.environ["REGRAG_BACKEND"] == "local"  # explicit setting wins
    for key in ("WEB_URL", "QUOTED", "AZURE_OPENAI_ENDPOINT"):
        monkeypatch.delenv(key, raising=False)


def test_preflight_passes_on_a_linked_corpus():
    checks = acceptance.preflight(Assistant(LocalRetriever(v3_corpus())))
    assert [c["passed"] for c in checks] == [True, True, True]


def test_preflight_explains_a_pre_v3_index():
    class OldIndex(LocalRetriever):
        def fetch(self, ids):
            raise RuntimeError("Could not find a property named 'exceptions'")
    checks = acceptance.preflight(Assistant(OldIndex(v3_corpus())))
    assert not checks[0]["passed"] and "predates schema v3" in checks[0]["detail"]


def test_preflight_fails_when_links_are_missing():
    units = v3_corpus()
    for unit in units:
        unit["exceptions"], unit["exception_to"] = [], []
    checks = acceptance.preflight(Assistant(LocalRetriever(units), max_linked_exceptions=4))
    # In a six-unit corpus plain search finds 53(2) anyway; the link checks still fail.
    assert [c["passed"] for c in checks[:2]] == [False, False]


def summary(retrieved, cited, shown, unstated, article_cited="8/8", abstained="2/2", errors=0):
    checks = {"citation_hit_needs_review": 8, **({"error": errors} if errors else {})}
    return {"summary": {"checks": checks, "expected_article_cited": article_cited, "correct_abstentions": abstained,
                        "exceptions": {"retrieved": retrieved, "cited_in_answer": cited,
                                       "cited_or_shown_to_reader": shown,
                                       "answers_with_unstated_linked_exceptions": unstated},
                        "verification": {"claims_shown": 20}, "tokens": {"total_tokens": 1000}},
            "files": ["/tmp/eval-1.json", "/tmp/eval-1.md"]}


def runs(**overrides):
    base = {"exceptions-linking-on": summary("8/8", "6/8", "8/8", 2),
            "exceptions-linking-off": summary("0/8", "0/8", "0/8", 0),
            "pilot": summary("2/2", "2/2", "2/2", 0, "8/8", "2/2"),
            "guidance": summary("1/1", "1/1", "1/1", 0, "10/10", "2/2")}
    base.update(overrides)
    for name, run in base.items():
        filename = {"pilot": "pilot.json", "guidance": "ai-guidance.json"}.get(name, "exceptions.json")
        run["case_ids"] = [c["id"] for c in json.loads((acceptance.EVAL_DIR / filename).read_text())]
    return base


def test_criteria_pass_and_fail_on_the_required_items():
    checks = [{"name": "links", "passed": True, "detail": ""}]
    rows = acceptance.criteria(checks, runs(), {"passed": True, "status": "answered"})
    assert all(r["passed"] for r in rows if r["required"])
    failing = acceptance.criteria(checks, runs(**{"exceptions-linking-on": summary("8/8", "5/8", "7/8", 3)}), None)
    assert [r["criterion"] for r in failing if r["required"] and not r["passed"]] == [
        "Linking on: every expected exception is cited or shown to the reader"]
    errors = acceptance.criteria(checks, runs(pilot=summary("2/2", "2/2", "2/2", 0, errors=1)), None)
    assert not next(r for r in errors if r["criterion"] == "No technical errors in any run")["passed"]
    worse = acceptance.criteria(checks, runs(guidance=summary("1/1", "1/1", "1/1", 0, "9/10", "2/2")), None)
    gate = next(r for r in worse if r["criterion"].startswith("guidance: citations"))
    assert gate["passed"] is False and gate["required"] is True


def test_summary_markdown_lists_criteria_runs_and_reports():
    info = {"utc": "2026-12-10T09:00:00+00:00", "backend": "azure-ai-search-hybrid", "chat": "chat",
            "verifier": "chat", "max_linked_exceptions": 4, "corpus": "abc"}
    reports = runs()
    reports["exceptions-linking-on"]["summary"]["exceptions"]["any_unit_cited"] = "7/8"
    text = acceptance.markdown(info, acceptance.criteria([], reports, None), reports)
    assert "| Any unit cited | All units cited |" in text
    assert "| exceptions-linking-on | 8/8 | 2/2 | 8/8 | 7/8 | 6/8 | 8/8 |" in text
    assert "| exceptions-linking-off | 8/8 | 2/2 | 0/8 | n/a | 0/8 | 0/8 | 0 | 20 | 1000 |" in text
    assert "| Linking on: every expected exception reaches the model | yes | pass | 8/8 |" in text
    assert "eval-1.md" in text and "manual column" in text


def test_acceptance_rejects_abstentions_even_with_a_legacy_one_of_one_metric():
    partial = summary("8/8", "1/1", "1/1", 0, article_cited="1/8")
    partial["summary"]["exceptions"]["expected"] = 8
    partial["summary"]["checks"] = {"citation_hit_needs_review": 1, "expected_answer_missing": 7}
    rows = acceptance.criteria([], runs(**{"exceptions-linking-on": partial}), None)
    required = [r for r in rows if r["required"]]
    assert not all(r["passed"] for r in required)
    assert not next(r for r in required if r["criterion"] ==
                    "Linking on: every expected exception is cited or shown to the reader")["passed"]
    assert not next(r for r in required if r["criterion"] ==
                    "Linking on: every answerable exception case has an answer citing its expected source")["passed"]


def test_web_smoke_reads_the_exception_check():
    def post(url, json, timeout):
        assert url == "https://web.example/api/ask" and "general-purpose AI models" in json["question"]
        body = {"status": "answered", "claims": [{"statement": "Documentation is required."}],
                "exception_check": {"status": "incomplete", "missing": [
            {"citation": "AI Act Article 53(2)"}]}, "evidence": [{"id": "AI_ACT-art-53-par-2",
                                      "text": "Qualifying open-source models are exempt unless systemic risk.",
                                      "retrieval": "linked_exception"}]}
        return SimpleNamespace(status_code=200, headers={"content-type": "application/json"}, json=lambda: body)
    result = acceptance.web_smoke("https://web.example/", post)
    assert result["passed"] and result["missing"] == ["AI Act Article 53(2)"]
    assert result["linked_in_evidence"] == ["AI_ACT-art-53-par-2"]

    def blocked(url, json, timeout):
        return SimpleNamespace(status_code=403, headers={"content-type": "text/html"}, json=lambda: {})
    assert acceptance.web_smoke("https://web.example", blocked)["passed"] is False


def test_failed_preflight_stops_before_any_model_call(monkeypatch, tmp_path):
    from conftest import FakeOpenAI
    from regrag.config import Settings
    from regrag.generation import Generator
    units = v3_corpus()
    for unit in units:
        unit["exceptions"], unit["exception_to"] = [], []
    client = FakeOpenAI()
    monkeypatch.setattr("regrag.pipeline.build_assistant",
                        lambda settings, log=print: Assistant(LocalRetriever(units), Generator(client, "chat")))
    settings = Settings(openai_endpoint="https://example.openai.azure.com/", chat_deployment="chat", local_dir=tmp_path)
    code = acceptance.main(settings, tmp_path / "out", log=lambda _: None)
    assert code == 1 and client.requests == []
    assert "FAIL" in (tmp_path / "out" / "acceptance-summary.md").read_text()


def test_full_acceptance_flow_with_stubbed_runs(monkeypatch, tmp_path):
    from regrag.config import Settings
    monkeypatch.setattr("regrag.pipeline.build_assistant", lambda settings, log=print: Assistant(
        LocalRetriever(v3_corpus()), SimpleNamespace(deployment="chat")))
    monkeypatch.setattr(acceptance, "run_suite", lambda assistant, output, log: runs())
    settings = Settings(openai_endpoint="https://example.openai.azure.com/", chat_deployment="chat", local_dir=tmp_path)
    assert acceptance.main(settings, tmp_path / "out", log=lambda _: None) == 0
    saved = json.loads((tmp_path / "out" / "acceptance-summary.json").read_text())
    assert saved["info"]["chat"] == "chat" and saved["web"] is None


def test_cli_requires_generation_settings(monkeypatch, capsys):
    for key in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_CHAT_DEPLOYMENT", "REGRAG_BACKEND"):
        monkeypatch.delenv(key, raising=False)
    assert cli_main(["acceptance", "--no-web"]) == 1
    assert "needs AZURE_OPENAI_ENDPOINT" in capsys.readouterr().err


@pytest.mark.parametrize("value, expected", [("8/8", (8, 8)), ("n/a", (0, 0)), (None, (0, 0))])
def test_share_parsing(value, expected):
    assert acceptance._share(value) == expected


class AnyQuestionOpenAI:
    """Answers every generation request with one claim on the first excerpt."""

    def __init__(self):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        from conftest import completion
        self.calls += 1
        return completion({"claims": [{"statement": "Providers shall draw up the documentation as quoted.",
                                       "excerpt_id": "E1"}], "abstention_reason": ""})


def test_run_suite_runs_all_four_sets_and_restores_the_linking_limit(tmp_path):
    from regrag.generation import Generator
    client = AnyQuestionOpenAI()
    assistant = Assistant(LocalRetriever(v3_corpus(), min_score=0.0), Generator(client, "chat"))
    logged = []
    result = acceptance.run_suite(assistant, tmp_path, logged.append)
    assert list(result) == ["exceptions-linking-on", "exceptions-linking-off", "pilot", "guidance"]
    assert assistant.max_linked_exceptions == 4
    on, off = result["exceptions-linking-on"]["summary"], result["exceptions-linking-off"]["summary"]
    assert on["exceptions"]["expected"] == off["exceptions"]["expected"] == 8
    # In this tiny corpus only AI Act 53(2) exists; linking adds it, plain search may or may not.
    assert _done(on["exceptions"]["retrieved"]) >= _done(off["exceptions"]["retrieved"])
    assert all(Path(f).exists() for run in result.values() for f in run["files"])
    assert client.calls > 0 and any("== guidance" in m for m in logged)


def _done(value):
    return int(value.split("/")[0])

