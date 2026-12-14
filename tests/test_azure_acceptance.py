"""Azure-path contracts and interrupted paid-output retention, without live calls."""
import hashlib
import json
import zipfile
from dataclasses import replace
from types import SimpleNamespace

import pytest

from conftest import FakeOpenAI, unit
from regrag import acceptance, azure_acceptance, evaluation
from regrag.config import Settings
from regrag.embeddings import AzureEmbedder
from regrag.pipeline import Assistant
from regrag.retrieval import AzureSearchRetriever, LocalRetriever
from test_acceptance import runs, v3_corpus


class QuerySearch:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return iter(self.responses.pop(0))


def hit(uid, text, score=2.0):
    return {**unit(uid=uid, text=text), "@search.score": 0.02, "@search.reranker_score": score}


@pytest.mark.parametrize("semantic", [True, False])
def test_azure_definition_recovers_a_page_missing_from_hybrid_top_k(semantic):
    ordinary = [hit(str(n), "Controls mitigate generative artificial intelligence risks.") for n in range(8)]
    definition = hit("definition-page", "Generative artificial intelligence refers to models generating content.")
    search = QuerySearch(ordinary, ordinary + [definition])
    client = FakeOpenAI()
    question = "What does generative artificial intelligence mean?"
    results = AzureSearchRetriever(search, AzureEmbedder(client, "emb", 4), semantic=semantic).retrieve(question, "DORA")
    assert results[0]["id"] == "definition-page" and len(results) == 8
    assert len({r["id"] for r in results}) == 8
    assert len(client.embedding_requests) == 1
    primary, literal = search.calls
    assert primary["top"] == literal["top"] == 50
    assert primary["filter"] == literal["filter"] == "act eq 'DORA'"
    assert literal["search_text"] == '"generative artificial intelligence"'
    assert literal["search_fields"] == ["text"] and "vector_queries" not in literal
    if semantic:
        assert literal["query_type"] == "simple" and literal["semantic_query"] == question


def test_definition_priority_keeps_threshold_and_excludes_discussion_only_supplements():
    search = QuerySearch([hit("original", "Generative artificial intelligence risks need assessment.")], [
        hit("below-floor", "Generative artificial intelligence means generated content.", 0.4),
        hit("discussion", "Mitigate generative artificial intelligence risks."),
        hit("missing-score", "Generative artificial intelligence means generated content.", None)])
    result = AzureSearchRetriever(search, AzureEmbedder(FakeOpenAI(), "emb", 4)).retrieve(
        "Define generative artificial intelligence")
    assert [r["id"] for r in result] == ["original"]


@pytest.mark.parametrize("question", ["Explain ICT risk management", "What is Article 6 of DORA?"])
def test_ordinary_or_explicit_provision_query_keeps_one_search(question):
    search = QuerySearch([hit("one", "Financial entities manage ICT risk.")])
    assert AzureSearchRetriever(search, AzureEmbedder(FakeOpenAI(), "emb", 4)).retrieve(question)
    assert len(search.calls) == 1 and search.calls[0]["top"] == 8


@pytest.mark.parametrize("changed", ["missing", "duplicate", "wrong"])
def test_complete_cohort_is_required_even_when_aggregate_ratios_look_perfect(changed):
    results = runs()
    ids = results["guidance"]["case_ids"]
    ids[-1:] = [] if changed == "missing" else [ids[0] if changed == "duplicate" else "unexpected-case"]
    rows = acceptance.criteria([], results, None)
    row = next(r for r in rows if r["criterion"] == "guidance: complete case cohort")
    assert row["required"] and not row["passed"]


@pytest.mark.parametrize("metric,value", [("expected_article_cited", "1/1"), ("correct_abstentions", "1/1")])
def test_regression_criteria_cannot_pass_by_shrinking_denominators(metric, value):
    results = runs()
    results["guidance"]["summary"][metric] = value
    row = next(r for r in acceptance.criteria([], results, None) if r["criterion"].startswith("guidance: citations"))
    assert row["required"] and not row["passed"]


def test_azure_mode_uses_azd_backend_and_endpoints_instead_of_stale_local_environment(monkeypatch):
    monkeypatch.setenv("REGRAG_BACKEND", "local")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://previous.example/")
    monkeypatch.setenv("AZURE_CLIENT_ID", "current-login")
    for key in ("WEB_URL", "INGEST_JOB_NAME", "AZURE_RESOURCE_GROUP"):
        monkeypatch.setenv(key, "stale")
    values = ('REGRAG_BACKEND="azure"\nAZURE_OPENAI_ENDPOINT="https://deployed.example/"\n'
              'AZURE_CLIENT_ID="workload-identity"\nWEB_URL="https://current.example/"\n'
              'INGEST_JOB_NAME="current-job"\nAZURE_RESOURCE_GROUP="current-group"\n')
    acceptance.load_azd_env(lambda *a, **k: SimpleNamespace(stdout=values), prefer_azd=True)
    import os
    assert os.environ["REGRAG_BACKEND"] == "azure"
    assert os.environ["AZURE_OPENAI_ENDPOINT"] == "https://deployed.example/"
    assert os.environ["AZURE_CLIENT_ID"] == "current-login"
    assert os.environ["WEB_URL"] == "https://current.example/"
    assert os.environ["INGEST_JOB_NAME"] == "current-job" and os.environ["AZURE_RESOURCE_GROUP"] == "current-group"


def test_missing_links_skip_the_query_embedding_probe():
    class BrokenLinks(LocalRetriever):
        def retrieve(self, *args, **kwargs):
            pytest.fail("Known missing links must stop before query embedding or search")

    units = v3_corpus()
    for item in units:
        item["exceptions"], item["exception_to"] = [], []
    checks = acceptance.preflight(Assistant(BrokenLinks(units)))
    assert not all(row["passed"] for row in checks)
    assert checks[-1]["detail"].startswith("skipped")


def azure_settings():
    return Settings(backend="azure", openai_endpoint="https://model.example/", chat_deployment="chat",
                    embedding_deployment="emb", search_endpoint="https://search.example/")


def deployed(settings):
    return {"application_commit": "a" * 40, "backend": "azure-ai-search-hybrid", "verification": "model",
            "claim_policy": "strict", "generation": True, "max_linked_exceptions": 4,
            "claim_repair_enabled": settings.claim_repair,
            "models": {"chat": "chat", "verifier": "chat"}, "runtime": {
                "search_endpoint": settings.search_endpoint, "search_alias": "regrag",
                "openai_endpoint": settings.openai_endpoint, "embedding": "emb", "embedding_dimensions": 1536,
                "top_k": 8, "semantic_ranker": True, "min_reranker_score": 1.2}}


@pytest.mark.parametrize("mismatch", [None, "commit", "backend", "model", "endpoint", "repair"])
def test_deployment_checks_compare_actual_web_configuration(mismatch, tmp_path):
    settings = azure_settings()
    info = deployed(settings)
    if mismatch == "commit":
        info["application_commit"] = "old"
    elif mismatch == "backend":
        info["backend"] = "local-tfidf"
    elif mismatch == "model":
        info["models"]["chat"] = "different-model"
    elif mismatch == "repair":
        info["claim_repair_enabled"] = not settings.claim_repair
    elif mismatch == "endpoint":
        info["runtime"]["search_endpoint"] = "https://different.example/"

    def get(url, timeout):
        assert url == "https://web.example/api/info"
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: info)
    rows = azure_acceptance.deployment_checks(settings, "https://web.example", {"commit": "a" * 40, "dirty": False},
                                              tmp_path, get=get)
    assert all(r["passed"] for r in rows) == (mismatch is None)
    assert json.loads((tmp_path / "deployed-info.json").read_text()) == info


def test_live_mode_rejects_local_settings_before_any_network_call(tmp_path):
    def forbidden(*args, **kwargs):
        pytest.fail("No network call expected")
    rows = azure_acceptance.deployment_checks(Settings(), "https://web.example", {"commit": "a", "dirty": False},
                                              tmp_path, get=forbidden)
    assert not all(r["passed"] for r in rows)


@pytest.mark.parametrize("final", ["Succeeded", "Failed", "Degraded"])
def test_wait_follows_latest_execution_and_never_uses_an_older_success(monkeypatch, tmp_path, final):
    monkeypatch.setenv("AZURE_RESOURCE_GROUP", "rg-lab")
    monkeypatch.setenv("INGEST_JOB_NAME", "ingest-lab")
    states, calls = iter(["Running", final]), []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=json.dumps([
            {"name": "old", "properties": {"startTime": "2026-12-09", "status": "Succeeded"}},
            {"name": "new", "properties": {"startTime": "2026-12-10", "status": next(states)}}]))
    if final != "Succeeded":
        with pytest.raises(RuntimeError, match=final):
            azure_acceptance.wait_for_ingest(60, tmp_path, run=run, sleep=lambda _: None)
    else:
        assert azure_acceptance.wait_for_ingest(60, tmp_path, run=run, sleep=lambda _: None)["execution"] == "new"
    assert len(calls) == 2 and all(c[1:5] == ["containerapp", "job", "execution", "list"] for c in calls)
    assert json.loads((tmp_path / "ingest-execution.json").read_text())["status"] == final


def test_interrupted_acceptance_keeps_first_paid_case_and_archives_exact_bytes(monkeypatch, tmp_path):
    assistant = Assistant(LocalRetriever(v3_corpus()), SimpleNamespace(deployment="chat"))
    monkeypatch.setattr("regrag.pipeline.build_assistant", lambda *a, **k: assistant)
    calls = []
    paid = {"id": "X01", "check": "citation_hit_needs_review", "usage": {"total_tokens": 123},
            "claims": [{"statement": "Previously paid answer", "quote": "Original source"}]}

    def run_case(*args):
        calls.append(args)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return paid
    monkeypatch.setattr(evaluation, "run_case", run_case)
    output = tmp_path / "interrupted"
    settings = Settings(openai_endpoint="https://model.example/", chat_deployment="chat", openai_api_key="secret-sentinel")
    with pytest.raises(KeyboardInterrupt):
        acceptance.main(settings, output, log=lambda _: None)
    checkpoint = next(output.rglob("*.jsonl"))
    assert json.loads(checkpoint.read_text()) == paid
    summary = json.loads((output / "acceptance-summary.json").read_text())
    assert summary["info"]["state"] == "interrupted"
    assert any(not r["passed"] for r in summary["criteria"] if r["required"])
    hashes = json.loads((output / "checksums.json").read_text())["files"]
    with zipfile.ZipFile(tmp_path / "interrupted.zip") as archive:
        for path, digest in hashes.items():
            original = (output / path).read_bytes()
            assert hashlib.sha256(original).hexdigest() == digest
            assert archive.read("interrupted/" + path) == original
            assert b"secret-sentinel" not in original
    with pytest.raises(ValueError, match="Evidence already exists"):
        acceptance.main(settings, output)
    assert json.loads(checkpoint.read_text()) == paid


def test_disabled_model_verification_stops_before_build_and_retains_failure(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        pytest.fail("No assistant or model call expected")
    monkeypatch.setattr("regrag.pipeline.build_assistant", forbidden)
    output = tmp_path / "rules-only"
    assert acceptance.main(replace(azure_settings(), verify_claims=False), output, log=lambda _: None) == 1
    assert json.loads((output / "acceptance-summary.json").read_text())["info"]["state"] == "preflight_failed"
    assert (tmp_path / "rules-only.zip").exists()


@pytest.mark.parametrize("backend,digest,passed", [("azure-ai-search-hybrid", "abc", True),
                                                  ("local-tfidf", "abc", False),
                                                  ("azure-ai-search-hybrid", "different", False)])
def test_full_live_flow_checks_cli_backend_and_corpus_before_paid_suite(monkeypatch, tmp_path, backend, digest, passed):
    settings = azure_settings()
    info = deployed(settings)
    info["corpus"] = {"corpus_sha256": "abc"}
    monkeypatch.setattr(azure_acceptance.requests, "get", lambda *a, **k: SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: info))
    monkeypatch.setattr(acceptance, "source_revision", lambda _: {"commit": "a" * 40, "dirty": False})
    retriever = LocalRetriever(v3_corpus())
    retriever.name = backend
    assistant = Assistant(retriever, SimpleNamespace(deployment="chat"), manifest={"corpus_sha256": digest})
    monkeypatch.setattr("regrag.pipeline.build_assistant", lambda *a, **k: assistant)
    calls = []

    def run_suite(*args):
        calls.append("suite")
        return runs()
    monkeypatch.setattr(acceptance, "run_suite", run_suite)
    monkeypatch.setattr(acceptance, "web_smoke", lambda *a, **k: {"passed": True})
    output = tmp_path / "live"
    assert acceptance.main(settings, output, "https://web.example", log=lambda _: None, azure_live=True) == int(not passed)
    assert calls == (["suite"] if passed else [])
    result = json.loads((output / "acceptance-summary.json").read_text())
    assert result["info"]["state"] == ("passed" if passed else "preflight_failed")
    assert result["info"]["source"]["commit"] == "a" * 40
