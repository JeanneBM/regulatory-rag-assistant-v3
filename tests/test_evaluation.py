import json
from pathlib import Path

from conftest import FakeOpenAI, claim_verdict, completion, unit
from regrag.evaluation import load_cases, run
from regrag.generation import Generator
from regrag.pipeline import Assistant
from regrag.retrieval import LocalRetriever
from regrag.verification import ModelVerifier

CASES = [
    {"id": "D02", "question": "What does DORA say about the ICT risk management framework?",
     "expected": {"act": "DORA", "article": "6"}},
    {"id": "N01", "question": "How do I bake a chocolate cake?", "expected": None},
]


def test_pilot_cases_file_is_valid():
    cases = load_cases(Path(__file__).resolve().parents[1] / "eval" / "pilot.json")
    assert len(cases) == 10
    assert sum(1 for c in cases if c["expected"]) == 8


def test_retrieval_only_run_reports_hits_and_writes_files(tmp_path):
    report, code = run(Assistant(LocalRetriever([unit()])), CASES, True, tmp_path, log=lambda _: None)
    assert code == 0
    assert report["summary"]["checks"] == {"retrieval_hit": 1, "no_evidence": 1}
    assert report["summary"]["expected_article_retrieved"] == "1/1"
    assert report["summary"]["expected_article_ranked_first"] == "1/1"
    assert report["summary"]["correct_abstentions"] == "n/a"
    saved = json.loads(Path(report["files"][0]).read_text())
    assert saved["cases"][0]["retrieved"] == ["DORA-art-6-par-1"]
    assert "Manual review" in Path(report["files"][1]).read_text()


def test_full_report_preserves_scope_refusal_reason_without_model_usage(tmp_path):
    client = FakeOpenAI()
    bot = Assistant(LocalRetriever([unit()]), Generator(client, "chat"), ModelVerifier(client, "judge"))
    cases = [{"id": "SCOPE", "question": "Provide the consolidated version of DORA Article 6.", "expected": None}]
    report, code = run(bot, cases, False, tmp_path, log=lambda _: None)
    [row] = report["cases"]
    assert code == 0 and row["check"] == "abstained"
    assert row["scope_rejection"] == "unavailable_version"
    assert "DORA as originally published" in row["abstention_reason"]
    assert row["usage"] == {} and client.requests == []


def test_full_run_separates_citation_abstention_support_and_verification_effect(tmp_path):
    client = FakeOpenAI([
        completion({"claims": [
            {"statement": "Financial entities need a documented ICT risk management framework within "
                          "their overall risk management system.", "excerpt_id": "E1"},
            {"statement": "Every financial entity must use the same framework.", "excerpt_id": "E1"}],
            "abstention_reason": ""}),
        completion({"verdicts": [claim_verdict(1),
                                 claim_verdict(2, "Overgeneralises.")]}),
    ])
    bot = Assistant(LocalRetriever([unit()]), Generator(client, "chat"), ModelVerifier(client, "judge"))
    report, code = run(bot, CASES, False, tmp_path, log=lambda _: None)
    summary = report["summary"]
    assert code == 0
    assert summary["checks"] == {"citation_hit_needs_review": 1, "abstained": 1}
    assert summary["expected_article_cited"] == "1/1" and summary["correct_abstentions"] == "1/1"
    assert summary["claim_support_labels"] == {"supported": 1, "partial": 1}
    assert summary["verification"] == {
        "claims_generated": 2, "claims_shown": 1, "claims_withheld_by_exception_audit": 0,
        "claims_merged_at_answer_level": 0, "claims_repaired": 0, "claim_repair_attempts": 0,
        "claims_dropped_over_limit": 0, "rejected_by_rules": 0,
        "rejected_by_model": 1, "expected_article_cited_before": "1/1", "expected_article_cited_after": "1/1"}
    assert summary["tokens"]["total_tokens"] == 240
    rejected = report["cases"][0]["rejected_claims"][0]
    assert rejected["quote"] == unit()["text"] and rejected["support_method"] == "model"
    table = Path(report["files"][1]).read_text()
    row = "| D02 | DORA Article 6(1) | Every financial entity must use the same framework. | partial (model) | no |"
    assert row in table


def test_misses_and_errors_fail_the_run(tmp_path):
    class Broken(Assistant):
        def ask(self, question, act=None):
            raise RuntimeError("boom")
    _, code = run(Broken(LocalRetriever([unit()])), CASES, False, tmp_path, log=lambda _: None)
    assert code == 1
    _, code = run(Assistant(LocalRetriever([unit(text="Unrelated provision about market surveillance "
                                                 "authorities and their powers.", title="Market surveillance")])),
                  CASES[:1], True, tmp_path, log=lambda _: None)
    assert code == 1


def test_a_generation_error_still_records_retrieval(tmp_path):
    client = FakeOpenAI([completion("not json")])
    bot = Assistant(LocalRetriever([unit()]), Generator(client, "chat"), ModelVerifier(client, "judge"))
    report, code = run(bot, CASES[:1], False, tmp_path, log=lambda _: None)
    [row] = report["cases"]
    assert code == 1 and row["check"] == "error"
    assert row["retrieved"] == ["DORA-art-6-par-1"] and row["expected_rank"] == 1
    assert row["retrieval_recorded_after_error"] is True
    assert report["summary"]["expected_article_retrieved"] == "1/1"
    assert "error: Model output is not valid JSON" in Path(report["files"][1]).read_text()


def test_report_names_the_models_counts_dropped_claims_and_controls_without_evidence(tmp_path):
    ok = dict.fromkeys(["actor", "modality", "conditions", "exceptions", "additions"], "ok")
    statement = ("Financial entities shall have a sound, comprehensive and well-documented ICT risk management "
                 "framework as part of their overall risk management system.")
    client = FakeOpenAI([
        completion({"claims": [{"statement": statement, "excerpt_id": "E1"}] * 5, "abstention_reason": ""}),
        completion({"verdicts": [{"claim": i, "checks": ok, "support": "supported", "note": ""}
                                 for i in range(1, 5)]}),
    ])
    bot = Assistant(LocalRetriever([unit()]), Generator(client, "gpt-chat"), ModelVerifier(client, "gpt-judge"))
    report, _ = run(bot, CASES, False, tmp_path, log=lambda _: None)
    assert report["models"] == {"chat": "gpt-chat", "verifier": "gpt-judge"}
    assert report["claim_policy"] == "strict"
    assert report["cases"][0]["claims_dropped"] == 1
    assert report["summary"]["verification"]["claims_dropped_over_limit"] == 1
    assert report["summary"]["controls_without_evidence"] == "1/1"
    saved = report["cases"][0]["claims"][0]
    assert (saved["act"], saved["article"], saved["label"]) == ("DORA", "6", "Article 6(1)")
    assert "Chat deployment: gpt-chat; verifier deployment: gpt-judge" in Path(report["files"][1]).read_text()


def test_pdf_cases_match_units_not_null_articles(tmp_path):
    from regrag.evaluation import run_case

    page = unit(text="The Framework is voluntary and rights-preserving.")
    page.update(id="NIST_AI_RMF-page-7-part-1", act="NIST_AI_RMF", article=None,
                label="PDF page 7, part 1", source_type="voluntary_framework")
    bot = Assistant(LocalRetriever([page]))
    case = {"id": "RMF01", "question": "Is the Framework voluntary?", "act": "NIST_AI_RMF",
            "expected": {"act": "NIST_AI_RMF", "unit_ids": [page["id"]]}}
    assert run_case(bot, case, True)["check"] == "retrieval_hit"
    case["expected"]["unit_ids"] = ["NIST_AI_RMF-page-25-part-1"]
    assert run_case(bot, case, True)["check"] == "retrieval_miss"
    p = tmp_path / "cases.json"
    case["expected"] = {"act": "NIST_AI_RMF", "article": None}
    p.write_text(json.dumps([case]))
    import pytest
    with pytest.raises(ValueError, match="null is not a locator"):
        load_cases(p)


def test_pdf_answer_keeps_locator_and_provenance(tmp_path):
    page = unit(text="The Framework is voluntary and rights-preserving.")
    page.update(id="NIST_AI_RMF-page-7-part-1", act="NIST_AI_RMF", article=None,
                label="PDF page 7, part 1", source_type="voluntary_framework", version="1.0",
                url="https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf#page=7")
    client = FakeOpenAI([
        completion({"claims": [{"statement": "The Framework is voluntary.", "excerpt_id": "E1"}],
                    "abstention_reason": ""}),
        completion({"verdicts": [claim_verdict(1)]}),
    ])
    bot = Assistant(LocalRetriever([page]), Generator(client, "chat"), ModelVerifier(client, "judge"))
    cases = [{"id": "RMF01", "question": "Is the Framework voluntary?", "act": "NIST_AI_RMF",
              "expected": {"act": "NIST_AI_RMF", "unit_ids": [page["id"]]}}]
    report, code = run(bot, cases, False, tmp_path, log=lambda _: None)
    assert code == 0
    assert report["summary"]["expected_article_cited"] == "1/1"
    claim = report["cases"][0]["claims"][0]
    assert (claim["unit_id"], claim["url"], claim["source_type"]) == (
        page["id"], page["url"], "voluntary_framework")


A04 = {"id": "A04", "question": "Under the AI Act, what technical documentation must providers of general-purpose "
                                "AI models prepare?",
       "expected": {"act": "AI_ACT", "article": "53"},
       "expected_exceptions": [{"act": "AI_ACT", "article": "53", "paragraph": "2"}]}


def test_retrieval_only_run_records_linked_exceptions_and_fails_without_them(tmp_path):
    from test_exception_answers import FixedRetriever, corpus
    units = corpus()
    retriever = FixedRetriever(units, ["AI_ACT-art-53-par-3", "AI_ACT-art-53-par-1-pt-a"])
    report, code = run(Assistant(retriever), [A04], True, tmp_path, log=lambda _: None)
    [row] = report["cases"]
    assert code == 0
    assert row["retrieved"] == ["AI_ACT-art-53-par-3", "AI_ACT-art-53-par-1-pt-a"]
    assert row["linked_exceptions_added"] == ["AI_ACT-art-53-par-2"]
    assert row["expected_exceptions"] == [{"exception": "AI_ACT 53(2)", "retrieved": True}]
    assert report["summary"]["exceptions"]["retrieved"] == "1/1"
    assert report["summary"]["exceptions"]["cited_in_answer"] == "n/a"
    markdown = Path(report["files"][1]).read_text()
    assert "| A04 | AI_ACT-art-53-par-3, AI_ACT-art-53-par-1-pt-a | AI_ACT-art-53-par-2 | AI_ACT 53(2): retrieved |" \
        in markdown

    logged = []
    report, code = run(Assistant(retriever, max_linked_exceptions=0), [A04], True, tmp_path, log=logged.append)
    assert code == 1 and report["summary"]["exceptions"]["retrieved"] == "0/1"
    assert "A04: expected exception AI_ACT 53(2) not in the evidence" in logged
    _, code = run(Assistant(retriever, max_linked_exceptions=0), [A04], True, tmp_path, log=lambda _: None,
                  fail_on="exceptions")
    assert code == 1


def test_fail_on_exceptions_ignores_ordinary_retrieval_misses(tmp_path):
    case = {"id": "MISS", "question": "What does DORA say about ICT risk?", "expected": {"act": "DORA", "article": "99"}}
    _, code = run(Assistant(LocalRetriever([unit()])), [case], True, tmp_path, log=lambda _: None)
    assert code == 1
    _, code = run(Assistant(LocalRetriever([unit()])), [case], True, tmp_path, log=lambda _: None, fail_on="exceptions")
    assert code == 0
    _, code = run(Assistant(LocalRetriever([unit()])), [{**case, "expected_exceptions": [
        {"act": "DORA", "article": "16"}]}], True, tmp_path, log=lambda _: None, fail_on="none")
    assert code == 0


def test_full_run_counts_cited_and_shown_exceptions_separately(tmp_path):
    from test_exception_answers import DECLINED_SUPPLEMENT, FixedRetriever, corpus, rule_and_exception_reply
    units = corpus()
    retriever = FixedRetriever(units, ["AI_ACT-art-53-par-1-pt-a"])
    client = FakeOpenAI([rule_and_exception_reply(False), DECLINED_SUPPLEMENT, rule_and_exception_reply(True)])
    bot = Assistant(retriever, Generator(client, "chat"))
    second = {**A04, "id": "A04b"}
    report, code = run(bot, [A04, second], False, tmp_path, log=lambda _: None)
    first_row, second_row = report["cases"]
    assert first_row["expected_exceptions"] == [{"exception": "AI_ACT 53(2)", "retrieved": True, "cited": False,
                                                 "shown_as_missing": True, "answered": True,
                                                 "any_unit_cited": False, "cited_units": 0, "required_units": 1}]
    assert second_row["expected_exceptions"][0]["cited"] is True
    assert first_row["exception_check"]["status"] == "incomplete"
    summary = report["summary"]["exceptions"]
    assert summary == {"expected": 2, "retrieved": "2/2", "cited_in_answer": "1/2", "cited_or_shown_to_reader": "2/2",
                       "answers_with_unstated_linked_exceptions": 1, "any_unit_cited": "1/2"}
    assert code == 0


def test_invalid_expected_exceptions_are_rejected(tmp_path):
    import pytest
    path = tmp_path / "cases.json"
    for bad in ["53(2)", [{"act": "AI_ACT"}], [{"article": "53"}]]:
        path.write_text(json.dumps([{**A04, "expected_exceptions": bad}]))
        with pytest.raises(ValueError):
            load_cases(path)


def test_exception_metrics_keep_abstentions_in_the_denominator(tmp_path):
    from test_exception_answers import FixedRetriever, corpus, rule_and_exception_reply
    client = FakeOpenAI([rule_and_exception_reply(True)] + [
        completion({"claims": [], "abstention_reason": "Insufficient evidence."}) for _ in range(7)])
    bot = Assistant(FixedRetriever(corpus(), ["AI_ACT-art-53-par-1-pt-a"]), Generator(client, "chat"))
    cases = [{**A04, "id": f"A04-{i}"} for i in range(8)]
    report, code = run(bot, cases, False, tmp_path, log=lambda _: None)
    assert code == 1
    assert report["summary"]["checks"]["expected_answer_missing"] == 7
    metrics = report["summary"]["exceptions"]
    assert metrics["retrieved"] == "8/8"
    assert metrics["cited_in_answer"] == metrics["cited_or_shown_to_reader"] == "1/8"


def test_exception_metrics_require_all_points_but_allow_citations_plus_displayed_text():
    from regrag.evaluation import _exception_rows
    from regrag.exceptions import exception_coverage, link_exceptions
    from test_exception_answers import dora_16
    units = dora_16()[:-1]
    link_exceptions(units)
    case = {"expected_exceptions": [{"act": "DORA", "article": "16", "paragraph": "1"}]}
    claims = [{"unit_id": "DORA-art-6-par-1"}, {"unit_id": "DORA-art-16-par-1-pt-a"}]
    result = {"status": "answered", "claims": claims, "exception_check": {"missing": []}}
    [row] = _exception_rows(case, units, result)
    assert row["cited"] is False and row["shown_as_missing"] is False
    result["exception_check"] = exception_coverage(claims, units)
    [row] = _exception_rows(case, units, result)
    assert row["cited"] is False and row["shown_as_missing"] is True
    assert row["any_unit_cited"] and row["cited_units"] == 1 and row["required_units"] > 1
    from regrag.evaluation import _exception_description
    assert "1/8 units cited, source shown in panel" in _exception_description(row)
    # A citation without loadable source text cannot count as showing the exception.
    result["exception_check"]["missing"][0]["text"] = None
    assert _exception_rows(case, units, result)[0]["shown_as_missing"] is False


def test_explicit_exception_unit_list_requires_every_listed_unit():
    from regrag.evaluation import _exception_rows
    case = {"expected_exceptions": [{"act": "AI_ACT", "unit_ids": [
        "AI_ACT-art-6-par-3-pt-a", "AI_ACT-art-6-par-3-text-1"]}]}
    evidence = [{"id": "AI_ACT-art-6-par-3-pt-a", "act": "AI_ACT", "article": "6", "paragraph": "3"}]
    result = {"status": "answered", "claims": [{"unit_id": evidence[0]["id"]}]}
    [row] = _exception_rows(case, evidence, result)
    assert row["retrieved"] is False and row["cited"] is False


def test_retrieval_errors_keep_expected_exceptions_in_the_denominator(tmp_path):
    class Broken(LocalRetriever):
        def retrieve(self, question, act=None):
            raise RuntimeError("search unavailable")

    report, code = run(Assistant(Broken([unit()])), [A04], False, tmp_path, log=lambda _: None)
    assert code == 1 and report["summary"]["checks"] == {"error": 1}
    metrics = report["summary"]["exceptions"]
    assert metrics["expected"] == 1
    assert metrics["retrieved"] == metrics["cited_in_answer"] == metrics["cited_or_shown_to_reader"] == "0/1"


def test_model_usage_is_preserved_when_a_statement_repair_still_fails(tmp_path):
    bad = {"statement": "x" * 601, "excerpt_id": "E1"}
    client = FakeOpenAI([completion({"claims": [bad], "abstention_reason": ""}),
                         completion({"statement": "x" * 601})])
    bot = Assistant(LocalRetriever([unit()]), Generator(client, "chat"))
    report, code = run(bot, [CASES[0]], False, tmp_path, log=lambda _: None)
    assert code == 1
    assert report["summary"]["tokens"]["total_tokens"] == 240
    assert "601 characters" in report["cases"][0]["error"]


def test_exception_case_file_is_valid_and_every_case_expects_an_exception():
    cases = load_cases(Path(__file__).resolve().parents[1] / "eval" / "exceptions.json")
    assert len(cases) >= 6 and all(case["expected_exceptions"] for case in cases)
    assert len({case["id"] for case in cases}) == len(cases)


def test_fail_on_exceptions_still_fails_on_technical_errors(tmp_path):
    class Broken(LocalRetriever):
        def retrieve(self, question, act=None):
            raise RuntimeError("search down")
    case = {"id": "ERR", "question": "What does DORA say?", "expected": {"act": "DORA", "article": "6"}}
    _, code = run(Assistant(Broken([unit()])), [case], True, tmp_path, log=lambda _: None, fail_on="exceptions")
    assert code == 1



def test_x07_retest_requires_every_point_even_in_retrieval_only_mode():
    from regrag.evaluation import _exception_rows
    from test_carveouts import units

    [case] = load_cases(Path(__file__).resolve().parents[1] / "eval" / "x07-retest.json")
    evidence = units()
    assert _exception_rows(case, evidence, None)[0]["retrieved"]
    for i in range(1, len(evidence)):
        assert not _exception_rows(case, evidence[:i] + evidence[i + 1:], None)[0]["retrieved"]


def test_partial_retrieval_does_not_get_credit_for_panel_only_lookups():
    from regrag.evaluation import _exception_rows
    from regrag.exceptions import exception_coverage
    from test_carveouts import LOCATOR, units

    corpus = units()
    evidence = corpus[:2]
    claims = [{"unit_id": u["id"]} for u in evidence]
    check = exception_coverage(claims, evidence, LocalRetriever(corpus).fetch)
    [row] = _exception_rows(LOCATOR, evidence, {"status": "answered", "claims": claims, "exception_check": check})
    assert row["required_units"] == 8 and row["shown_as_missing"] and not row["retrieved"]


def test_x03_requires_annex_even_when_article_is_found(cellar, tmp_path):
    from regrag.evaluation import run_case
    from regrag.ingest import ensure_local_corpus
    from regrag.sources import ANNEX_IDS
    from regrag.storage import LocalCorpusStore

    cases = load_cases(Path(__file__).resolve().parents[1] / "eval" / "exceptions.json")
    case = next(c for c in cases if c["id"] == "X03")
    _, units = ensure_local_corpus(LocalCorpusStore(tmp_path))
    bot = Assistant(LocalRetriever(units))
    result = run_case(bot, case, True)
    assert result["linked_annex_added"] == list(ANNEX_IDS)
    assert result["check"] == "retrieval_hit"
    broken = Assistant(LocalRetriever([u for u in units if u["id"] != ANNEX_IDS[3]]))
    result = run_case(broken, case, True)
    assert result["check"] == "retrieval_miss" and result["missing_evidence_ids"] == [ANNEX_IDS[3]]
    assert broken.ask(case["question"], case["act"])["scope_rejection"] == "incomplete_annex"
