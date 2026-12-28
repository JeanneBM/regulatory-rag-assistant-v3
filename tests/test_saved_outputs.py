"""Offline regression replay of saved outputs, not a new model-quality measurement."""
import hashlib
import json
from pathlib import Path

from conftest import FakeOpenAI, completion
from regrag.generation import Generator
from regrag.verification import rule_check

RUNS = Path(__file__).resolve().parents[1] / "evidence/model-runs/2026-12-10"


def load_report(path):
    return json.loads((RUNS / path).read_text())


def x07_replay():
    """Use recorded final statements and their full quotes, not invented model replies.

    E IDs and the small evidence selection are reconstructed for this stub. This is
    not a saved raw provider payload or a fresh answer to X07.
    """
    latest = load_report("retest/eval-20261210T112129Z.json")
    pilot = load_report("acceptance/pilot/eval-20261210T100944Z.json")
    case = next(c for c in latest["cases"] if c["id"] == "X07")
    exception = next(c for c in pilot["cases"] if c["id"] == "D02")["claims"][-1]
    other = next(c for c in latest["cases"] if c["id"] == "D03")["claims"][-1]
    ids = [exception["unit_id"], other["unit_id"]]
    main_ids = [c["unit_id"] for c in case["claims"]]
    evidence = []
    for c in [*case["claims"], exception, other]:
        is_exception = c["unit_id"] in ids
        evidence.append({**c, "id": c["unit_id"], "text": c["quote"],
                         "paragraph": "1" if is_exception else None,
                         "modifies": main_ids if is_exception else [],
                         "linked_exceptions": [] if is_exception else ids})
    reply = {"claims": [{"statement": c["statement"], "excerpt_id": f"E{i}"}
                         for i, c in enumerate(case["claims"], 1)], "abstention_reason": ""}
    extra = {"claims": [{"statement": exception["statement"], "excerpt_id": "E7"}], "abstention_reason": ""}
    return case, evidence, reply, extra


def test_original_artifacts_match_their_frozen_checksums():
    manifest = json.loads((RUNS / "manifest.json").read_text())
    files = [f for archive in manifest["archives"] for f in archive["files"]]
    assert len(files) == 18
    for item in files:
        data = (RUNS / item["path"]).read_bytes()
        assert len(data) == item["bytes"]
        assert hashlib.sha256(data).hexdigest() == item["sha256"]


def test_saved_shown_claims_change_only_for_reviewed_scope_errors():
    checked, corrected = 0, 0
    for path in RUNS.rglob("eval-*.json"):
        for case in json.loads(path.read_text())["cases"]:
            for claim in case.get("claims", []):
                verdict = rule_check(claim)
                if (path.parent.name == "completeness-134452" and case["id"] == "X07"
                        and claim["unit_id"] == "DORA-art-16-par-1-pt-a"):
                    assert verdict["support"] == "partial" and "Member State decision" in verdict["note"]
                    corrected += 1
                elif (case["id"] == "X07" and claim["unit_id"] == "DORA-art-6-par-4"
                      and path.parent.name in {"retest", "completeness-134452"}):
                    assert verdict["support"] == "partial" and "segregation duty" in verdict["note"]
                    corrected += 1
                else:
                    assert verdict is None, (path, case["id"], claim["citation"])
                checked += 1
    assert checked == 136 and corrected == 4


def test_saturated_x07_replay_adds_exception_instead_of_spending_every_slot_on_rules():
    case, evidence, reply, extra = x07_replay()
    client = FakeOpenAI([completion(reply), completion(extra)])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    assert len(client.requests) == 2
    # Four rules plus one exception draft, submitted as its exemption and its duty.
    assert len(generated["claims"]) == 6
    assert [c.get("source_extract") for c in generated["claims"][4:]] == ["carve_out", "carve_out_duty"]
    assert generated["claims"][-1]["unit_id"] == "DORA-art-16-par-1-pt-a"
    assert generated["claims"][-1]["quote"] == evidence[-2]["text"]
    assert [c["statement"] for c in generated["claims"][:4]] == [c["statement"] for c in case["claims"][:4]]
    assert generated["claims_dropped"] == 2
    assert generated["generation_stats"] == {
        "statement_repairs": 0, "exception_completion_calls": 1, "claims_replaced_for_exceptions": 2,
        "carve_out_extracts": 1}
    assert generated["usage"]["total_tokens"] == 240
    request = client.requests[-1]
    allowed = request["response_format"]["json_schema"]["schema"]["properties"]["claims"]["items"]["properties"]
    assert allowed["excerpt_id"]["enum"] == ["E7", "E8"]


def test_existing_exception_claim_avoids_an_extra_model_request():
    case, evidence, reply, extra = x07_replay()
    reply["claims"] = reply["claims"][:4] + extra["claims"]
    client = FakeOpenAI([completion(reply)])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    assert len(client.requests) == 1 and generated["generation_stats"]["exception_completion_calls"] == 0


def test_empty_supplement_keeps_original_answer_and_warning_path():
    case, evidence, reply, _ = x07_replay()
    client = FakeOpenAI([completion(reply), completion({"claims": [], "abstention_reason": "Not relevant."})])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    assert len(generated["claims"]) == 6 and generated["claims_dropped"] == 0
    assert generated["generation_stats"]["exception_completion_calls"] == 1


def test_exception_supplement_cannot_cite_an_ordinary_rule():
    case, evidence, reply, extra = x07_replay()
    extra["claims"][0]["excerpt_id"] = "E1"
    client = FakeOpenAI([completion(reply), completion(extra)])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    # The invalid supplement is discarded, not the valid draft; its tokens still count.
    assert [c["statement"] for c in generated["claims"]] == [c["statement"] for c in case["claims"][:6]]
    assert "unknown evidence" in generated["generation_stats"]["exception_completion_failed"]
    assert generated["usage"]["total_tokens"] == 240


def test_a_short_draft_that_omits_a_linked_exception_gets_the_supplement():
    # X06 (2026-12-11): one rule cited, DORA 31(8) omitted; the full-budget gate never fired.
    case, evidence, reply, extra = x07_replay()
    reply["claims"] = reply["claims"][:1]
    client = FakeOpenAI([completion(reply), completion(extra)])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    assert len(client.requests) == 2 and generated["generation_stats"]["exception_completion_calls"] == 1
    assert [c["unit_id"] for c in generated["claims"]][:1] == [case["claims"][0]["unit_id"]]
    assert generated["claims"][-1]["unit_id"] == "DORA-art-16-par-1-pt-a"
    assert generated["claims_dropped"] == 0 and generated["generation_stats"]["claims_replaced_for_exceptions"] == 0


def test_a_failed_supplement_call_keeps_the_draft():
    case, evidence, reply, _ = x07_replay()
    reply["claims"] = reply["claims"][:1]
    client = FakeOpenAI([completion(reply), completion("", finish_reason="length", usage=(50, 0))])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    assert len(generated["claims"]) == 1 and generated["usage"]["total_tokens"] == 170
    assert "finish_reason=length" in generated["generation_stats"]["exception_completion_failed"]


def test_supplement_still_goes_through_normal_support_verification():
    from regrag.pipeline import Assistant
    from test_exception_answers import FixedRetriever

    case, evidence, reply, extra = x07_replay()
    ids = [u["id"] for u in evidence[-2:]]
    main_ids = [u["id"] for u in evidence[:-2]]
    for u in evidence:
        u["exceptions"] = [] if u["id"] in ids else ids
        u["exception_to"] = main_ids if u["id"] in ids else []
    extra["claims"][0]["statement"] = "The exemption applies within 99 days."
    client = FakeOpenAI([completion(reply), completion(extra)])
    bot = Assistant(FixedRetriever(evidence, main_ids), Generator(client, "saved-output-stub"))
    result = bot.ask(case["question"])
    assert result["status"] == "answered"
    assert any("99" in c["statement"] for c in result["rejected_claims"])
    assert result["exception_check"]["status"] == "incomplete"


def test_overlong_supplement_is_dropped_after_two_draft_repairs():
    case, evidence, reply, extra = x07_replay()
    originals = [c["statement"] for c in reply["claims"][:2]]
    for c in reply["claims"][:2]:
        c["statement"] = "x" * 601
    extra["claims"][0]["statement"] = "x" * 601
    client = FakeOpenAI([completion(reply), *[completion({"statement": s}) for s in originals], completion(extra)])
    generated = Generator(client, "saved-output-stub").generate(case["question"], evidence)
    # The budget still holds: the overlong supplement is not repaired, it is dropped
    # and the repaired draft is kept.
    assert len(client.requests) == 4 and generated["usage"]["total_tokens"] == 480
    assert generated["generation_stats"]["statement_repairs"] == 2
    assert "too long" in generated["generation_stats"]["exception_completion_failed"]
    assert [c["statement"] for c in generated["claims"][:2]] == originals


def test_definition_priority_uses_source_wording_not_a_registered_page():
    from regrag.retrieval import LocalRetriever

    def page(uid, text, act="NIST_GENAI"):
        return {"id": uid, "act": act, "article": None, "text": text, "article_title": ""}

    definition = page("arbitrary-page-917", '4.2. Calibration\n“Calibration” refers to agreement of '
                      'predicted and observed frequencies.')
    distractor = page("discussion-page", "What does the Framework mean by calibration? Monitor calibration errors.")
    units = [distractor, definition, page("foreign", '“Calibration” means a different concept.', "NIST_AI_RMF")]
    retriever = LocalRetriever(units)
    for question in ("What does the Framework mean by calibration?", "What is calibration?",
                     "Define calibration in the Framework.", "What does calibration mean?"):
        assert retriever.retrieve(question, "NIST_GENAI")[0]["id"] == definition["id"]
    assert retriever.retrieve("What is calibration?", "NIST_AI_RMF")[0]["id"] == "foreign"
    assert LocalRetriever(units, min_score=1.1).retrieve("What is calibration?") == []


def test_supplement_never_uses_an_extra_length_repair_or_discloses_a_transport_error():
    case, evidence, reply, extra = x07_replay()
    extra["claims"][0]["statement"] = "x" * 601
    for response in (completion(extra), TimeoutError("private endpoint")):
        client = FakeOpenAI([completion(reply), response])
        result = Generator(client, "stub").generate(case["question"], evidence)
        assert len(client.requests) == 2 and result["generation_stats"]["statement_repairs"] == 0
        assert result["generation_stats"]["exception_completion_failed"]
        assert "private endpoint" not in json.dumps(result)
        assert len(result["claims"]) == 6
