"""One bounded repair of rejected exception claims, verified like any other claim.

Targets recorded on 2026-12-11 (X03, X07, X08: the model wrote the exception but
verification removed it) and 2026-12-14 (E01: the obligation without its
law-enforcement exception). The repaired statement must pass the same rules and
verifier; a failed repair leaves the original rejection in place.
"""
import json

from conftest import FakeOpenAI, completion
from regrag.config import Settings
from regrag.generation import Generator
from regrag.pipeline import Assistant
from regrag.verification import CHECKS, MAX_REPAIRED_PROVISIONS, ModelVerifier, repair_targets
from test_exception_answers import QUESTION, FixedRetriever, corpus, rule_and_exception_reply

REPAIRED = ("Points (a) and (b) of paragraph 1 do not apply to providers of AI models released under a free and "
            "open-source licence whose parameters are made publicly available, unless the models present "
            "systemic risks.")


def verdicts(*labels, failed="conditions"):
    return completion({"verdicts": [
        {"claim": i, "support": label, "note": "" if label == "supported" else "Omits the public-parameters condition.",
         "checks": {**dict.fromkeys(CHECKS, "ok"), **({} if label == "supported" else {failed: "problem"})},
         "omitted_quote": ""} for i, label in enumerate(labels, 1)]})


def repair(*statements):
    return completion({"repairs": [{"item": i, "statement": s} for i, s in enumerate(statements, 1)]})


def assistant(replies, claim_repair=True):
    client = FakeOpenAI(replies)
    bot = Assistant(FixedRetriever(corpus(), ["AI_ACT-art-53-par-1-pt-a"]), Generator(client, "chat"),
                    ModelVerifier(client, "judge"), claim_repair=claim_repair)
    return bot, client


def test_a_rejected_linked_exception_is_rewritten_once_and_shown_only_after_verification():
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                             repair(REPAIRED), verdicts("supported")])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 4 and result["status"] == "answered"
    assert [c["unit_id"] for c in result["claims"]] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-2"]
    repaired = result["claims"][1]
    assert repaired["statement"] == REPAIRED and repaired["support"] == "supported"
    assert repaired["repaired_from"].startswith("Points (a) and (b) do not apply")
    assert repaired["repair_reason"] == "Omits the public-parameters condition."
    assert "_repair_index" not in repaired and not result["rejected_claims"]
    assert result["claim_repair"] == {"attempted": 1, "accepted": 1}
    assert result["exception_check"]["status"] == "complete"
    # The rewrite sees the source text, the rejected statement and why it was rejected.
    payload = json.loads(client.requests[2]["messages"][1]["content"])
    [item] = payload["items"]
    assert item["rejection_reason"] == "Omits the public-parameters condition." and item["failed_checks"] == ["conditions"]
    assert "free and open-source licence" in item["source_text"]
    assert client.requests[2]["response_format"]["json_schema"]["schema"]["properties"]["repairs"]["items"][
        "properties"]["item"]["enum"] == [1]


def test_a_repair_that_fails_verification_keeps_the_original_rejection_and_records_the_attempt():
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                             repair(REPAIRED), verdicts("partial")])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 4 and [c["unit_id"] for c in result["claims"]] == ["AI_ACT-art-53-par-1-pt-a"]
    [rejected] = result["rejected_claims"]
    assert rejected["statement"].startswith("Points (a) and (b) do not apply")
    assert rejected["repair_attempt"]["statement"] == REPAIRED and rejected["repair_attempt"]["support"] == "partial"
    assert result["claim_repair"] == {"attempted": 1, "accepted": 0}
    assert result["exception_check"]["missing"][0]["claim_rejected"] is True


def test_a_repaired_statement_still_meets_the_rules_before_the_model():
    invented = REPAIRED + " The exemption ends in 2031."
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"), repair(invented)])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 3  # the rule rejects it; no model verification is spent
    assert result["rejected_claims"][0]["repair_attempt"]["method"] == "rule"


def test_an_empty_or_malformed_repair_costs_no_verification_call():
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"), repair("")])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 3 and len(result["rejected_claims"]) == 1
    assert "repair_attempt" not in result["rejected_claims"][0]
    assert result["claim_repair"] == {"attempted": 1, "accepted": 0}


def test_a_failed_repair_call_never_fails_the_answer():
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                             completion("", finish_reason="length", usage=(50, 0))])
    result = bot.ask(QUESTION)
    assert result["status"] == "answered" and len(result["claims"]) == 1
    assert "finish_reason=length" in result["claim_repair"]["failed"]
    assert result["usage"]["total_tokens"] == 120 * 2 + 50


def test_the_obligation_rejected_for_an_omitted_exception_is_eligible():
    # E01 (2026-12-14): the verifier marked the exceptions check, not a linked unit.
    units = corpus()
    obligation = {"unit_id": "AI_ACT-art-53-par-1-pt-a", "support": "partial", "failed_checks": ["exceptions"]}
    other = {"unit_id": "AI_ACT-art-53-par-1-pt-a", "support": "partial", "failed_checks": ["actor"]}
    evidence = [{**u, "modifies": [], "linked_exceptions": []} for u in units]
    assert repair_targets([obligation, other], evidence) == [obligation]


def test_linked_exceptions_come_first_and_at_most_three_provisions_are_repaired():
    evidence = [{"id": "rule", "modifies": [], "linked_exceptions": ["x1"]},
                *({"id": f"x{i}", "modifies": ["rule"], "linked_exceptions": []} for i in range(1, 5))]
    rule = {"unit_id": "rule", "support": "partial", "failed_checks": ["conditions"]}
    exceptions = [{"unit_id": f"x{i}", "support": "unsupported"} for i in range(1, 5)]
    targets = repair_targets([rule, *exceptions], evidence)
    assert len(targets) == MAX_REPAIRED_PROVISIONS and all(t["unit_id"].startswith("x") for t in targets)


def test_unverified_or_already_attempted_claims_are_not_repaired():
    evidence = [{"id": "x", "modifies": ["rule"]}]
    assert repair_targets([{"unit_id": "x", "support": "unverified"},
                           {"unit_id": "x", "support": "partial", "repair_attempt": {}}], evidence) == []


def test_repair_is_on_by_default_in_settings_and_reported_by_the_assistant(monkeypatch):
    monkeypatch.delenv("REGRAG_CLAIM_REPAIR", raising=False)
    assert Settings.from_env().claim_repair is True
    monkeypatch.setenv("REGRAG_CLAIM_REPAIR", "false")
    assert Settings.from_env().claim_repair is False
    bot, _ = assistant([])
    assert bot.info()["claim_repair_enabled"] is True
    bot, _ = assistant([], claim_repair=False)
    assert bot.info()["claim_repair_enabled"] is False


def test_switched_off_repair_spends_no_call():
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial")], claim_repair=False)
    result = bot.ask(QUESTION)
    assert len(client.requests) == 2 and "claim_repair" not in result


def test_rewrite_verification_does_not_spend_a_third_call_on_a_consistency_recheck():
    fragment = "free and open-source licence"
    checks = {**dict.fromkeys(CHECKS, "ok"), "conditions": "problem"}
    retained = completion({"verdicts": [{"claim": 1, "support": "partial", "note": "Missing licence",
                                         "checks": checks, "omitted_quote": fragment}]})
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                             repair(REPAIRED), retained])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 4
    assert result["claim_repair"]["accepted"] == 0
    assert result["rejected_claims"][0]["repair_attempt"]["support"] == "partial"


def test_rewrite_cannot_pass_without_five_verifier_checks():
    broken = completion({"verdicts": [{"claim": 1, "support": "supported", "note": ""}]})
    bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                             repair(REPAIRED), broken])
    result = bot.ask(QUESTION)
    assert len(client.requests) == 4 and result["usage"]["total_tokens"] == 480
    assert result["claim_repair"]["failed"] == "ValueError"
    assert result["claim_repair"]["accepted"] == 0 and result["exception_check"]["status"] == "incomplete"


def test_timeout_keeps_the_original_answer_and_does_not_expose_provider_details():
    for step in ([], [repair(REPAIRED)]):
        bot, client = assistant([rule_and_exception_reply(True), verdicts("supported", "partial"),
                                 *step, TimeoutError("private endpoint")])
        result = bot.ask(QUESTION)
        assert len(client.requests) == 3 + len(step) and result["usage"]["total_tokens"] == 120 * (2 + len(step))
        assert result["claim_repair"]["failed"] == "TimeoutError" and "private endpoint" not in json.dumps(result)
        assert result["status"] == "answered" and result["exception_check"]["status"] == "incomplete"


def test_rules_only_does_not_spend_a_rewrite_or_show_an_unverified_repair():
    client = FakeOpenAI([completion({"claims": [
        {"statement": "The obligations do not apply until 2099.", "excerpt_id": "E2"}],
        "abstention_reason": ""})])
    bot = Assistant(FixedRetriever(corpus(), ["AI_ACT-art-53-par-1-pt-a"]), Generator(client, "chat"),
                    claim_repair=True)
    result = bot.ask(QUESTION)
    assert not bot.info()["claim_repair_enabled"]
    assert not result["claims"] and len(client.requests) == 1 and "claim_repair" not in result


def test_rewrites_are_checked_individually_even_when_their_source_unit_is_shared():
    from test_answer_level_completeness import OBLIGATION, OBVIOUS

    claims = [{**c, "support": "partial", "support_note": "Missing an exception.",
               "failed_checks": ["exceptions"]} for c in [OBLIGATION, OBVIOUS]]
    claims[0]["answer_level_check"] = {"note": "Missing safeguards."}
    bot, client = assistant([repair(OBLIGATION["statement"], OBVIOUS["statement"]), verdicts("supported")])
    accepted, rejected = bot._repair(QUESTION, [], claims, [{"id": OBLIGATION["unit_id"]}], {}, {})
    assert len(client.requests) == 2 and len(accepted) == len(rejected) == 1
    assert accepted[0]["repaired_from"] == OBVIOUS["statement"]
    assert rejected[0]["repair_attempt"]["statement"] == OBLIGATION["statement"]
    items = json.loads(client.requests[0]["messages"][1]["content"])["items"]
    assert items[0]["joint_rejection_reason"] == "Missing safeguards."


def test_saved_x07_and_x08_prioritise_the_rejected_exception_and_preserve_its_source():
    from test_closure_regressions import RUN

    recorded = json.loads(next((RUN / "exceptions-linking-on").glob("eval-*.json")).read_text())
    for case_id, unit_id in [("X07", "DORA-art-16-par-1-pt-a"), ("X08", "AI_ACT-art-53-par-2")]:
        row = next(r for r in recorded["cases"] if r["id"] == case_id)
        evidence = [{"id": c["unit_id"], "modifies": [row["claims"][0]["unit_id"]]
                     if c["unit_id"] == unit_id else []} for c in row["rejected_claims"]]
        targets = repair_targets(row["rejected_claims"], evidence)
        assert targets[0]["unit_id"] == unit_id
        client = FakeOpenAI([repair("")])
        Generator(client, "chat").repair_rejected(row["question"], targets)
        first = json.loads(client.requests[0]["messages"][1]["content"])["items"][0]
        assert first["source_text"] == targets[0]["quote"]
        assert first["rejection_reason"] == targets[0]["support_note"]


def test_recorded_x06_short_draft_requests_only_the_missing_dora_provision():
    from test_closure_regressions import RUN

    recorded = json.loads(next((RUN / "exceptions-linking-on").glob("eval-*.json")).read_text())
    row = next(r for r in recorded["cases"] if r["id"] == "X06")
    [rule] = row["claims"]
    [missing] = row["exception_check"]["missing"]
    ids = missing["unit_ids"]
    assert len(ids) == 4 and all(uid.startswith("DORA-art-31-par-8-") for uid in ids)
    # Reconstruct the relation from the panel. The recorded panel groups the four points.
    evidence = [{**rule, "id": rule["unit_id"], "text": rule["quote"], "linked_exceptions": ids}]
    evidence.extend({"id": uid, "article": "31", "paragraph": "8", "act": "DORA", "label": missing["citation"],
                     "text": missing["text"], "modifies": [rule["unit_id"]]} for uid in ids)
    reply = completion({"claims": [{"statement": rule["statement"], "excerpt_id": "E1"}], "abstention_reason": ""})
    client = FakeOpenAI([reply, completion({"claims": [], "abstention_reason": "No addition"})])
    result = Generator(client, "chat").generate(row["question"], evidence)
    assert len(client.requests) == 2 and result["generation_stats"]["exception_completion_calls"] == 1
    assert [c["unit_id"] for c in result["claims"]] == [rule["unit_id"]]
    payload = json.loads(client.requests[-1]["messages"][1]["content"])
    assert set(payload["excerpts"]) == {"E2", "E3", "E4", "E5"}


def test_repair_budget_includes_late_siblings_but_excludes_a_fourth_provision():
    units = [{"id": uid, "act": act, "article": article, "paragraph": par, "modifies": ["rule"]}
             for uid, act, article, par in [
                 ("a", "AI_ACT", "6", "3"), ("b", "DORA", "6", "3"),
                 ("c", "AI_ACT", "6", "4"), ("d", "AI_ACT", "7", "3"), ("e", "AI_ACT", "6", "3")]]
    rejected = [{"unit_id": u["id"], "support": "partial"} for u in units]
    assert [t["unit_id"] for t in repair_targets(rejected, units)] == list("abce")


def test_x03_four_points_share_one_rewrite_call_and_one_verification():
    units = [{"id": f"AI_ACT-art-6-par-3-pt-{p}", "act": "AI_ACT", "article": "6",
              "paragraph": "3", "modifies": ["AI_ACT-art-6-par-2"]} for p in "abcd"]
    statements = [f"The exclusion applies only under condition {p}." for p in "abcd"]
    rejected = [{"unit_id": u["id"], "act": u["act"], "citation": u["id"], "label": "Article 6(3)",
                 "article": "6", "support": "partial",
                 "statement": "The exclusion applies.", "quote": s} for u, s in zip(units, statements)]
    bot, client = assistant([repair(*statements), verdicts("supported", "supported", "supported", "partial")])
    result = {}
    passed, kept = bot._repair("Which conditions apply?", [], rejected, units, {}, result)
    assert len(client.requests) == 2
    items = json.loads(client.requests[0]["messages"][1]["content"])["items"]
    assert [i["citation"] for i in items] == [u["id"] for u in units]
    assert result["claim_repair"] == {"attempted": 4, "accepted": 3}
    assert [c["unit_id"] for c in passed] == [u["id"] for u in units[:3]]
    assert kept == rejected[3:] and kept[0]["repair_attempt"]["statement"] == statements[3]
