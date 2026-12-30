import json

import pytest

from conftest import FakeOpenAI, claim_verdict, completion, unit
from regrag.generation import MAX_STATEMENT_CHARS, GenerationError, Generator, answer_schema
from regrag.pipeline import Assistant
from regrag.retrieval import LocalRetriever
from regrag.verification import ModelVerifier, rule_check, verify_claims

EVIDENCE = [unit(), unit("DORA-art-6-par-5", text="5. The ICT risk management framework shall be "
                         "documented and reviewed at least once a year.", label="Article 6(5)")]


def generator(*replies):
    client = FakeOpenAI(list(replies))
    return Generator(client, "chat"), client


def test_model_selects_excerpts_and_application_copies_full_unit_text():
    gen, client = generator(completion({"claims": [
        {"statement": "Financial entities must have a documented ICT risk management framework.",
         "excerpt_id": "E1"}], "abstention_reason": ""}))
    result = gen.generate("What does DORA say?", EVIDENCE)
    [claim] = result["claims"]
    assert claim["quote"] == EVIDENCE[0]["text"]
    assert claim["citation"] == "DORA Article 6(1)" and claim["unit_id"] == EVIDENCE[0]["id"]
    request = client.requests[0]
    schema = request["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert schema["schema"]["properties"]["claims"]["items"]["properties"]["excerpt_id"]["enum"] == ["E1", "E2"]
    assert request["temperature"] == 0
    assert result["usage"]["total_tokens"] == 120


@pytest.mark.parametrize("payload, error", [
    ({"claims": [{"statement": "x", "excerpt_id": "E9"}], "abstention_reason": ""}, "unknown evidence"),
    ({"claims": [{"statement": "x", "excerpt_id": "E1"}], "abstention_reason": "No."}, "same time"),
    ({"claims": [{"statement": " ", "excerpt_id": "E1"}], "abstention_reason": ""}, "statement"),
    ({"claims": [{"statement": "(E1)", "excerpt_id": "E1"}], "abstention_reason": ""}, "statement"),
    ({"claims": "none"}, "claims list"),
])
def test_invalid_model_output_is_an_error(payload, error):
    gen, _ = generator(completion(payload))
    with pytest.raises(GenerationError, match=error):
        gen.generate("q", EVIDENCE)


def test_claims_over_the_limit_are_dropped_and_counted_not_fatal():
    claims = [{"statement": f"Statement number {i}.", "excerpt_id": "E1"} for i in range(1, 7)]
    gen, _ = generator(completion({"claims": claims, "abstention_reason": ""}))
    result = gen.generate("q", EVIDENCE)
    assert [c["statement"] for c in result["claims"]] == [f"Statement number {i}." for i in range(1, 5)]
    assert result["claims_dropped"] == 2


def test_excerpt_ids_never_reach_the_statement():
    gen, _ = generator(completion({"claims": [
        {"statement": "The framework is reviewed at least once a year (E2).", "excerpt_id": "E2"}],
        "abstention_reason": ""}))
    [claim] = gen.generate("q", EVIDENCE)["claims"]
    assert claim["statement"] == "The framework is reviewed at least once a year."


@pytest.mark.parametrize("reply, error", [
    (completion('{"claims": [', finish_reason="length"), "length"),
    (completion(None, finish_reason="content_filter"), "content_filter"),
    (completion(None, refusal="I cannot help with that."), "refused"),
    (completion("not json"), "valid JSON"),
])
def test_truncated_filtered_or_refused_replies_are_errors(reply, error):
    gen, _ = generator(reply)
    with pytest.raises(GenerationError, match=error):
        gen.generate("q", EVIDENCE)


def test_answer_schema_has_no_unsupported_strict_keywords():
    text = str(answer_schema(["E1"]))
    for keyword in ("maxItems", "minLength", "pattern"):
        assert keyword not in text


def test_overlong_claim_is_repaired_once_with_its_source_fixed_and_usage_summed():
    long_reply = completion({"claims": [{"statement": "x" * (MAX_STATEMENT_CHARS + 1),
                                         "excerpt_id": "E2"}], "abstention_reason": ""})
    statement = "The framework is reviewed at least once a year."
    repaired = completion({"statement": statement})
    gen, client = generator(long_reply, repaired)
    result = gen.generate("How often is the framework reviewed?", EVIDENCE)
    assert result["claims"][0]["statement"] == statement
    assert result["claims"][0]["quote"] == EVIDENCE[1]["text"]
    assert result["usage"] == {"prompt_tokens": 200, "completion_tokens": 40, "total_tokens": 240}
    assert len(client.requests) == 2
    repair = json.loads(client.requests[1]["messages"][1]["content"])
    assert repair["excerpt"]["text"] == EVIDENCE[1]["text"]
    assert repair["draft_statement"] == "x" * (MAX_STATEMENT_CHARS + 1)
    assert "450 characters" in client.requests[1]["messages"][0]["content"]


def test_second_overlong_reply_stays_an_error_without_truncation_or_further_calls():
    reply = completion({"claims": [{"statement": "x" * (MAX_STATEMENT_CHARS + 1),
                                    "excerpt_id": "E1"}], "abstention_reason": ""})
    gen, client = generator(reply, completion({"statement": "x" * (MAX_STATEMENT_CHARS + 1)}))
    with pytest.raises(GenerationError, match=r"too long \(601 characters; limit 600\)") as caught:
        gen.generate("q", EVIDENCE)
    assert len(client.requests) == 2
    assert caught.value.usage["total_tokens"] == 240


def test_repair_cannot_change_the_citation_or_return_an_answer_object():
    too_long = completion({"claims": [{"statement": "x" * (MAX_STATEMENT_CHARS + 1),
                                       "excerpt_id": "E1"}], "abstention_reason": ""})
    unknown_source = completion({"claims": [{"statement": "Short statement.", "excerpt_id": "E9"}],
                                "abstention_reason": ""})
    gen, client = generator(too_long, unknown_source)
    with pytest.raises(GenerationError, match="invalid statement object"):
        gen.generate("q", EVIDENCE)
    assert len(client.requests) == 2


def test_repair_keeps_other_claims_and_their_exception_citations_unchanged():
    good = {"statement": "Financial entities must document the framework.", "excerpt_id": "E1"}
    bad = {"statement": "x" * 601, "excerpt_id": "E2"}
    gen, client = generator(completion({"claims": [good, bad], "abstention_reason": ""}),
                            completion({"statement": "The framework is reviewed at least once a year."}))
    result = gen.generate("q", EVIDENCE)
    assert result["claims"][0]["statement"] == good["statement"]
    assert [c["unit_id"] for c in result["claims"]] == [u["id"] for u in EVIDENCE]
    assert len(client.requests) == 2


def test_at_most_two_overlong_statements_are_repaired_per_answer():
    bad = {"statement": "x" * 601, "excerpt_id": "E1"}
    gen, client = generator(completion({"claims": [bad] * 3, "abstention_reason": ""}))
    with pytest.raises(GenerationError, match="repair limit is 2") as caught:
        gen.generate("q", EVIDENCE)
    assert len(client.requests) == 1 and caught.value.usage["total_tokens"] == 120


def test_two_repairs_are_independent_and_their_usage_is_recorded():
    bad = {"statement": "x" * 601, "excerpt_id": "E1"}
    gen, client = generator(completion({"claims": [bad, bad], "abstention_reason": ""}),
                            completion({"statement": "Financial entities need a documented framework."}),
                            completion({"statement": "Financial entities need a comprehensive framework."}))
    result = gen.generate("q", EVIDENCE)
    assert len(client.requests) == 3 and result["usage"]["total_tokens"] == 360


def test_invalid_original_citation_fails_before_any_repair_call():
    gen, client = generator(completion({"claims": [
        {"statement": "x" * 601, "excerpt_id": "E1"},
        {"statement": "Unknown source.", "excerpt_id": "E9"}], "abstention_reason": ""}))
    with pytest.raises(GenerationError, match="unknown evidence"):
        gen.generate("q", EVIDENCE)
    assert len(client.requests) == 1


def claim(statement, quote=EVIDENCE[1]["text"], label="Article 6(5)"):
    return {"statement": statement, "quote": quote, "label": label, "article": "6", "act": "DORA",
            "citation": f"DORA {label}", "unit_id": "DORA-art-6-par-5", "url": ""}


def test_rule_check_flags_invented_figures_and_article_references():
    assert rule_check(claim("The framework is reviewed at least once a year.")) is None
    assert rule_check(claim("Under Regulation (EU) 2022/2554, Article 6(5) requires annual review.")) is None
    verdict = rule_check(claim("The framework must be reviewed within 72 hours."))
    assert verdict["support"] == "unsupported" and "72" in verdict["note"]
    verdict = rule_check(claim("Article 11(3) also requires a yearly review of the framework."))
    assert verdict["support"] == "partial" and "11" in verdict["note"]
    assert rule_check(claim("Zgodnie z art. 6 ust. 5 ramy przegląda się co najmniej raz w roku.")) is None
    assert rule_check(claim("Art. 17 wymaga corocznego przeglądu ram."))["support"] == "partial"


def test_strict_policy_returns_only_supported_claims():
    verifier = ModelVerifier(FakeOpenAI([completion({"verdicts": [
        claim_verdict(1),
        claim_verdict(2, "Drops the qualifier 'at least'.")]})]), "judge")
    claims = [claim("The framework is reviewed at least once a year."),
              claim("The framework is reviewed once a year.")]
    accepted, rejected, usage = verify_claims(claims, verifier, "strict")
    assert [c["support"] for c in accepted] == ["supported"]
    assert rejected[0]["support"] == "partial" and "at least" in rejected[0]["support_note"]
    assert usage["total_tokens"] == 120
    lenient = verify_claims(claims, ModelVerifier(FakeOpenAI([completion({"verdicts": [
        claim_verdict(1),
        claim_verdict(2, "x")]})]), "judge"), "lenient")
    assert len(lenient[0]) == 2


def test_verifier_must_return_one_verdict_per_claim():
    verifier = ModelVerifier(FakeOpenAI([completion({"verdicts": [
        claim_verdict(1)]})]), "judge")
    with pytest.raises(ValueError, match="exactly one verdict"):
        verifier.verify([claim("a statement"), claim("another statement")])


def assistant(*replies, verify=True):
    client = FakeOpenAI(list(replies))
    return Assistant(LocalRetriever(EVIDENCE), Generator(client, "chat"),
                     ModelVerifier(client, "judge") if verify else None), client


def test_pipeline_answers_with_verified_claims_and_sums_usage():
    bot, client = assistant(
        completion({"claims": [{"statement": "The framework is reviewed at least once a year.",
                                "excerpt_id": "E1"}], "abstention_reason": ""}),
        completion({"verdicts": [claim_verdict(1)]}))
    result = bot.ask("How often is the ICT risk management framework reviewed?")
    assert result["status"] == "answered"
    assert result["claims"][0]["support"] == "supported"
    assert result["usage"]["total_tokens"] == 240
    assert len(client.requests) == 2


def test_pipeline_abstains_when_every_claim_fails_verification():
    bot, _ = assistant(
        completion({"claims": [{"statement": "Reviews happen within 72 hours.", "excerpt_id": "E1"}],
                    "abstention_reason": ""}))
    result = bot.ask("How often is the ICT risk management framework reviewed?")
    assert result["status"] == "insufficient_evidence"
    assert result["claims"] == [] and result["rejected_claims"][0]["support_method"] == "rule"


def test_pipeline_never_calls_the_model_without_evidence():
    bot, client = assistant()
    result = bot.ask("How do I bake a chocolate cake?")
    assert result["status"] == "insufficient_evidence" and client.requests == []


@pytest.mark.parametrize("question,refused", [
    ("What does the consolidated AI Act say about AI literacy?", False),
    ("What does the consolidated version of the AI Act of 27 July 2026 say in Article 4?", False),
    ("Co mówi skonsolidowana wersja AI Act o kompetencjach w zakresie AI?", False),
    ("What does the consolidated text of Regulation (EU) 2024/1689 say in Article 4?", False),
    ("What does the consolidated AI Act of 1 January 2027 say in Article 4?", True),
    ("Is the consolidated text of the AI Act currently in force?", True),
    ("What is the current version of the AI Act?", True),
    ("Pokaż aktualne brzmienie AI Act w wersji skonsolidowanej.", True),
    ("Compare the consolidated version of DORA with the AI Act.", True),
])
def test_only_the_pinned_ai_act_consolidation_is_in_scope(question, refused):
    from regrag.pipeline import unavailable_version_requested
    assert unavailable_version_requested(question) is refused


@pytest.mark.parametrize("question", [
    "Provide the consolidated version of DORA Article 6.",
    "Podaj obowiązującą dzisiaj skonsolidowaną treść art. 6 DORA.",
    "Pokaż tekst ujednolicony DORA art. 6.",
    "What is the current legal text of DORA Article 6?",
    "What is DORA Article 6 as of today?",
])
def test_unavailable_versions_abstain_without_model_calls_even_with_exact_evidence(question):
    bot, client = assistant()
    result = bot.ask(question)
    assert result["evidence"]  # exact original text is not proof of consolidation
    assert result["status"] == "insufficient_evidence" and result["claims"] == []
    assert result["scope_rejection"] == "unavailable_version"
    assert "DORA as originally published" in result["abstention_reason"]
    assert result["usage"] == {} and client.requests == []


@pytest.mark.parametrize("question", [
    "Summarize the original DORA Article 6, not the consolidated text.",
    "Podaj pierwotny art. 6 DORA, nie skonsolidowaną wersję.",
    "What obligations does the original DORA Article 6 describe?",
    "Consolidate the findings about the original DORA Article 6.",
    "Provide a consolidated summary of the original DORA Article 6.",
])
def test_original_wording_requests_continue_to_retrieval(question):
    result = Assistant(LocalRetriever(EVIDENCE)).ask(question)
    assert result["status"] == "retrieval_only" and result["evidence"]
    assert "scope_rejection" not in result


@pytest.mark.parametrize("question", [
    "What is the current version of the technical documentation required by AI Act Article 11?",
    "What does DORA Article 6 say about the current version of the technical documentation?",
    "Jakie wymagania określa aktualna wersja dokumentacji technicznej w AI Act?",
])
def test_document_version_is_not_a_request_for_current_law(question):
    from regrag.pipeline import unavailable_version_requested

    assert not unavailable_version_requested(question)


@pytest.mark.parametrize("question", [
    "What is the current version of DORA Article 6?",
    "Podaj aktualne brzmienie art. 6 DORA.",
])
def test_current_legal_version_remains_out_of_scope(question):
    from regrag.pipeline import unavailable_version_requested

    assert unavailable_version_requested(question)


def test_pipeline_reports_model_abstention_and_retrieval_only_mode():
    bot, _ = assistant(completion({"claims": [], "abstention_reason": "No VAT rate in the excerpts."}))
    result = bot.ask("What VAT rate applies to the ICT risk management framework?")
    assert result["status"] == "insufficient_evidence"
    assert result["abstention_reason"] == "No VAT rate in the excerpts."
    evidence_only = Assistant(LocalRetriever(EVIDENCE)).ask("ICT risk management framework")
    assert evidence_only["status"] == "retrieval_only" and evidence_only["evidence"]

