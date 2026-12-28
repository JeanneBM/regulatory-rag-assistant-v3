"""X07: DORA Article 16(1) holds one exemption and eight duties; keep them apart.

Source text and drafts are recorded output. Verifier verdicts are simulated, so these
tests show what is submitted and displayed, not what a live model will accept.
"""
import json
from pathlib import Path

import pytest

from conftest import FakeOpenAI, completion
from regrag.carveouts import entities_named, separate_scope, split_carve_out
from regrag.evaluation import _exception_rows
from regrag.exceptions import link_exceptions
from regrag.generation import MAX_STATEMENT_CHARS, Generator
from regrag.parser import citation_label
from regrag.pipeline import Assistant
from regrag.verification import ModelVerifier, repair_targets, rule_check, verify_claims
from test_claim_repair import verdicts
from test_exception_answers import FixedRetriever
from test_exceptions import eu

RUNS = Path(__file__).resolve().parents[1] / "evidence/model-runs"
SAMPLE = next(c for c in json.loads((RUNS / "2026-12-15/sample-answers.json").read_text())["cases"]
              if c["case_id"] == "X07")
QUESTION = SAMPLE["question"]
LOCATOR = {"expected_exceptions": [{"act": "DORA", "article": "16", "paragraph": "1"}]}
PANEL = SAMPLE["source_panel"][0]["text"].split("\n")
SCOPE = PANEL[0].removeprefix("1. ")


def recorded_drafts():
    """Every distinct saved statement citing Article 16(1), whatever its verdict was."""
    found = {}

    def walk(node):
        if isinstance(node, dict):
            if str(node.get("unit_id", "")).startswith("DORA-art-16-par-1-pt-") and node.get("quote"):
                found.setdefault(node["statement"], node["unit_id"][-1])
            node = list(node.values())
        if isinstance(node, list):
            for item in node:
                walk(item)

    for path in sorted(RUNS.rglob("eval-*.json")):
        walk(json.loads(path.read_text()))
    return found


DRAFTS = recorded_drafts()
AZURE_DRAFT = next(s for s in DRAFTS if s.startswith("Articles 5 to 15 of DORA") and "must instead" in s)


def units():
    result = [eu("DORA-art-6-par-1", 6, "1", act="DORA", ordinal=1, text=SAMPLE["claims"][0]["quote"])]
    result += [eu(f"DORA-art-16-par-1-pt-{line[1]}", 16, "1", line[1], act="DORA", ordinal=2 + i,
                  text="\n".join([*PANEL[:2], line])) for i, line in enumerate(PANEL[2:])]
    for unit in result:
        unit.update(label=citation_label(unit["article"], unit["paragraph"], unit["point"]), celex="32022R2554",
                    article_title="", source_type="eu_regulation",
                    url="https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2554")
    link_exceptions(result)
    return result


def ask(draft, *replies, question=QUESTION, point="a"):
    reply = completion({"claims": [
        {"statement": SAMPLE["claims"][0]["statement"], "excerpt_id": "E1"},
        {"statement": draft, "excerpt_id": f"E{2 + ord(point) - ord('a')}"}], "abstention_reason": ""})
    client = FakeOpenAI([reply, *replies])
    bot = Assistant(FixedRetriever(units(), ["DORA-art-6-par-1"]), Generator(client, "chat"),
                    ModelVerifier(client, "judge"), claim_repair=True)
    return bot.ask(question), client.requests


def claims_for(draft, point="a"):
    by_id = {u["id"]: {**u, "modifies": u["exception_to"]} for u in units()}
    unit = by_id[f"DORA-art-16-par-1-pt-{point}"]
    claim = {"statement": draft, "unit_id": unit["id"], "act": "DORA", "article": "16", "label": unit["label"],
             "citation": "DORA " + unit["label"], "quote": unit["text"], "source_type": "eu_regulation"}
    return [claim], by_id


def test_every_point_splits_into_the_same_scope_and_its_own_duty():
    parts = [split_carve_out(u["text"]) for u in units()[1:]]
    assert [p["point"] for p in parts] == list("abcdefgh")
    assert {p["scope"] for p in parts} == {SCOPE}
    assert "in respect of which Member States have decided not to apply the option referred to in Article 2(4)" in SCOPE
    assert len(SCOPE) <= MAX_STATEMENT_CHARS
    for part, line in zip(parts, PANEL[2:], strict=True):
        assert part["body"] in line and part["duty"].endswith(f"subparagraph shall {part['body']}.")


@pytest.mark.parametrize("draft", DRAFTS)
def test_recorded_summaries_of_the_exemption_become_the_full_source_sentence(draft):
    claims, by_id = claims_for(draft, DRAFTS[draft])
    result = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    if draft.startswith("The simplified ICT risk management framework for certain"):
        assert result == claims  # describes point (f) only; there is no exemption to replace
        return
    assert result[0]["statement"] == SCOPE and result[0]["drafted_as"] == draft
    assert rule_check(result[0]) is None
    assert len(result) == (1 if "framework obligations do not apply" in draft else 2)


def test_exemption_and_duty_are_verified_together_and_shown_once():
    # The recorded draft was rejected by rule for shortening the Member State condition.
    assert rule_check(claims_for(AZURE_DRAFT)[0][0])["support"] == "partial"
    # Verified: the Article 6 rule, the exemption alone, and the exemption with its duty.
    result, calls = ask(AZURE_DRAFT, verdicts("supported", "supported", "supported"))
    assert len(calls) == 2  # no rewrite and no extra model call
    assert [c["unit_id"] for c in result["claims"]] == ["DORA-art-6-par-1", "DORA-art-16-par-1-pt-a"]
    shown = result["claims"][1]
    assert shown["statement"].startswith(SCOPE + " Without prejudice to the first subparagraph, the entities")
    assert "put in place and maintain a sound and documented ICT risk management framework" in shown["statement"]
    assert shown["drafted_as"] == AZURE_DRAFT and not result["rejected_claims"]
    [missing] = result["exception_check"]["missing"]
    assert shown["passage"] == "" and shown["quote"] == units()[1]["text"]  # not printed twice, still complete
    assert missing["passage"] == SCOPE and missing["text"].count("Articles 5 to 15") == 1
    assert missing["scope_stated"] and [uid[-1] for uid in missing["uncited_unit_ids"]] == list("bcdefgh")
    [row] = _exception_rows(LOCATOR, result["evidence"], result)
    assert row["scope_stated"] and row["cited_units"] == row["points_cited"] == 1 and not row["cited"]


def test_exemption_survives_when_only_the_joint_statement_is_rejected():
    result, _ = ask(AZURE_DRAFT, verdicts("supported", "supported", "partial"))
    assert result["claims"][1]["statement"] == SCOPE
    [missing] = result["exception_check"]["missing"]
    # The exemption alone is not presented as if duty (a) had been stated.
    assert missing["scope_stated"] and len(missing["uncited_unit_ids"]) == 8
    [row] = _exception_rows(LOCATOR, result["evidence"], result)
    assert row["scope_stated"] and row["cited_units"] == 1 and row["points_cited"] == 0


def test_a_rejected_source_sentence_is_not_rewritten_or_displayed():
    result, calls = ask(AZURE_DRAFT, verdicts("supported", "partial", "partial"))
    assert len(calls) == 2 and "claim_repair" not in result
    assert [c["unit_id"] for c in result["claims"]] == ["DORA-art-6-par-1"]
    [missing] = result["exception_check"]["missing"]
    assert missing["claim_rejected"] and not missing["scope_stated"] and len(missing["uncited_unit_ids"]) == 8
    assert repair_targets(result["rejected_claims"], result["evidence"]) == []


@pytest.mark.parametrize("ending", [
    ", which are not required to monitor the security and functioning of all ICT systems.",
    ", which must not continuously monitor the security and functioning of all ICT systems.",
    ", which need not continuously monitor the security and functioning of all ICT systems.",
    ", which are exempt from monitoring the security and functioning of all ICT systems.",
    ", which must never monitor the security and functioning of all ICT systems.",
    ", which must continuously monitor the security but not the functioning of all ICT systems.",
    ". The exemption concerns the security and functioning of ICT systems.",
    ", which must keep checking that every IT system is secure and works.",
    ", which are under a duty to keep checking that every IT system is secure and works.",
    ", which are responsible for continually checking that every IT system is secure and works.",
    ", but only if they meet the listed conditions.",
    ". However, this exemption is limited to the listed entities.",
    ", which must identify their key ICT service providers.",  # point (e), not the cited point (b)
])
def test_ambiguous_draft_reaches_verification_intact(ending):
    draft = "Articles 5 to 15 do not apply to small investment firms and exempted payment institutions" + ending
    result, calls = ask(draft, verdicts("supported", "supported"), point="b")
    assert len(calls) == 2
    items = json.loads(calls[1]["messages"][-1]["content"])["items"]
    assert [item["statement"] for item in items[1:]] == [draft]
    assert result["claims"][1]["statement"] == draft
    assert "source_extract" not in result["claims"][1]


def test_permission_reaches_the_modality_rule_unchanged():
    draft = ("Articles 5 to 15 do not apply to small investment firms and exempted payment institutions, "
             "which may continuously monitor the security and functioning of all ICT systems.")
    claims, by_id = claims_for(draft, "b")
    [candidate] = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    assert candidate["statement"] == draft
    assert rule_check(candidate)["support"] == "partial"


@pytest.mark.parametrize("point", list("abcdefgh"))
def test_an_affirmative_duty_can_be_extracted_but_its_negation_cannot(point):
    lead = "Articles 5 to 15 do not apply to small investment firms and exempted payment institutions, which must "
    body = PANEL[2 + ord(point) - ord("a")][4:]
    claims, by_id = claims_for(lead + body, point)
    result = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    assert [c["source_extract"] for c in result] == ["carve_out", "carve_out_duty"]
    negative, _ = claims_for(lead + "not " + body, point)
    assert separate_scope(QUESTION, negative, by_id, MAX_STATEMENT_CHARS) == negative


def test_scope_only_and_clear_duty_on_the_same_point():
    lead = "Articles 5 to 15 do not apply to small investment firms and exempted payment institutions"
    claims, by_id = claims_for(lead + ".", "b")
    [scope] = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    assert scope["statement"] == SCOPE
    draft = lead + ", which must continuously monitor the security and functioning of all ICT systems."
    claims, by_id = claims_for(draft, "b")
    scope, duty = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    assert scope["statement"] == SCOPE and duty["source_extract"] == "carve_out_duty"
    assert duty["statement"].endswith("shall continuously monitor the security and functioning of all ICT systems.")


@pytest.mark.parametrize("draft", [
    "Articles 5 to 15 do not apply to small investment firms in Member States.",
    "Articles 5 to 15 do not apply to small investment firms in respect of which Member States have decided "
    "not to apply the option referred to in Article 2(4).",
    "Articles 5 to 15 do not apply to small investment firms or other investment firms in Member States.",
    "Articles 5 to 15 do not apply to electronic money institutions exempted under Directive 2009/110/EC.",
    "Articles 5 to 15 do not apply to small institutions for occupational retirement provision.",
    "Payment institutions exempted under Directive (EU) 2015/2366 are not subject to Articles 5 to 15.",
    "Institutions exempted under Directive 2013/36/EU are exempt from Articles 5 to 15 only where Member States "
    "have decided not to apply the option in Article 2(4).",
])
def test_a_narrow_answer_about_one_entity_is_left_alone(draft):
    claims, by_id = claims_for(draft)
    assert entities_named(SCOPE, draft) == 1
    assert separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS) == claims


def test_entities_require_distinct_names_in_the_source_and_the_exemption():
    assert entities_named(SCOPE, SCOPE) == 5
    assert entities_named(SCOPE, "Member States, Directive 2013/36/EU and the option in Article 2(4)") == 0
    assert entities_named(SCOPE, "Exempted payment and electronic money institutions") == 2
    assert entities_named(SCOPE, "Payment institutions and institutions exempted under Directive 2013/36/EU") == 2
    narrow = "Articles 5 to 15 shall not apply to investment firms."
    assert entities_named(narrow, "Investment firms and payment institutions") == 1


def test_a_duty_cannot_supply_a_second_entity_for_a_narrow_exemption():
    draft = ("Articles 5 to 15 do not apply to small investment firms, but payment institutions must "
             "continuously monitor the security and functioning of all ICT systems.")
    claims, by_id = claims_for(draft, "b")
    assert separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS) == claims


def test_other_languages_layouts_and_unlinked_units_keep_the_usual_pipeline():
    claims, by_id = claims_for(AZURE_DRAFT)
    assert separate_scope("Czego DORA wymaga w art. 6?", claims, by_id, MAX_STATEMENT_CHARS) == claims
    assert separate_scope(QUESTION, claims, by_id, len(SCOPE) - 1) == claims
    unlinked = {uid: {**u, "modifies": []} for uid, u in by_id.items()}
    assert separate_scope(QUESTION, claims, unlinked, MAX_STATEMENT_CHARS) == claims
    text = claims[0]["quote"]
    for changed in (text.replace("shall not apply to", "shall apply to"),
                    text.replace("\nWithout prejudice", "\nMember States may extend this list.\nWithout prejudice"),
                    text.replace("provision.\n", "provision. This is subject to Article 4.\n"),
                    text.replace("subparagraph shall:", "subparagraph may:"),
                    text + "\n(i) a nested condition;", text.split("\n")[0]):
        assert changed != text and split_carve_out(changed) is None


def test_repeated_exemptions_are_replaced_once():
    claims, by_id = claims_for(AZURE_DRAFT)
    result = separate_scope(QUESTION, claims + claims, by_id, MAX_STATEMENT_CHARS)
    assert [c.get("source_extract") for c in result] == ["carve_out", "carve_out_duty", None]


@pytest.mark.parametrize("predicate", [
    "are not exempt from", "are not exempted from", "are never exempt from",
    "shall not be exempt from", "are no longer exempt from", "are not excluded from",
    "are not subject to an exemption from", "may be exempt from",
    "are exempt from Article 5 but subject to", "are exempt from Article 5 and not from",
])
def test_negative_or_qualified_exemption_is_not_rewritten(predicate):
    draft = f"Small investment firms and exempted payment institutions {predicate} Articles 5 to 15."
    claims, by_id = claims_for(draft)
    assert separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS) == claims


@pytest.mark.parametrize("predicate", ["are exempt from", "are exempted from", "are not subject to"])
def test_predicate_controls_whether_the_source_can_replace_a_summary(predicate):
    draft = f"Small investment firms and exempted payment institutions {predicate} Articles 5 to 15."
    claims, by_id = claims_for(draft)
    [candidate] = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    assert candidate["statement"] == SCOPE and candidate["drafted_as"] == draft


def test_opposite_statements_do_not_collapse_to_the_same_verifier_input():
    inputs = []
    for predicate in ("are exempt from", "are not exempt from"):
        draft = f"Small investment firms and exempted payment institutions {predicate} Articles 5 to 15."
        _, calls = ask(draft, verdicts("supported", "supported"))
        inputs.append(json.loads(calls[1]["messages"][-1]["content"])["items"][1]["statement"])
    assert inputs == [SCOPE, draft]  # the second, negated draft reaches the verifier unchanged


@pytest.mark.parametrize("draft", [
    "Articles 5 to 15 do not apply to small investment firms and not to exempted payment institutions.",
    "Articles 5 to 15 do not apply to small investment firms. Payment institutions are subject to Articles 5 to 15.",
    "Articles 5 to 15 do not apply to investment firms and payment institutions where Member States opted in.",
    "Articles 5 to 15 do not apply to small investment firms and institutions exempted under Directive 2013/36/EU "
    "where Member States have decided to apply the option referred to in Article 2(4).",
    "Articles 5 to 15 do not apply to small investment firms and payment institutions?",
    "Articles 5 to 15 do not apply to small investment firms and payment institutions, which must not apply Article 5.",
    "Articles 5 to 15 do not apply to small investment firms and payment institutions, which must apply Article 5.",
    "Articles 5 to 15 do not apply to small investment firms and payment institutions from Article 2(4).",
    "Articles 5 to 15 of Directive 2013/36/EU do not apply to small investment firms and payment institutions.",
    "Articles 5 to 15 shall not apply to payment institutions and small investment firms except in Member States.",
    "Articles 5 to 15 do not apply to payment institutions and small investment firms or to other entities.",
    "Articles 5 to 15 do not apply to payment institutions and small investment firms, which are not exempt from Article 6.",
    "Articles 5 to 15 do not apply to small investment firms and payment institutions in respect of Article 2(4).",
    "Articles 5 to 15 do not apply to small investment firms and exempted payment institutions, and Article 5 applies.",
    "Articles 5 to 15 do not apply to small investment firms and exempted payment institutions in any Member State.",
    "Article 5 does not apply to small investment firms and payment institutions.",
    "Articles 15 to 5 do not apply to small investment firms and payment institutions.",
])
def test_ambiguous_scope_or_different_reference_stays_intact(draft):
    claims, by_id = claims_for(draft)
    assert separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS) == claims


def test_unrelated_provision_with_the_same_layout_is_not_rewritten():
    claims, by_id = claims_for(AZURE_DRAFT)
    for field, value in (("act", "AI_ACT"), ("article", "17"), ("paragraph", "2")):
        unit = {**by_id[claims[0]["unit_id"]], field: value}
        assert separate_scope(QUESTION, claims, {unit["id"]: unit}, MAX_STATEMENT_CHARS) == claims


@pytest.mark.parametrize("scope_first", [True, False])
def test_merged_scope_metadata_does_not_depend_on_draft_order(scope_first):
    draft = "Small investment firms and exempted payment institutions are exempt from Articles 5 to 15."
    scope, by_id = claims_for(draft, "b")
    duty, _ = claims_for("The entities must continuously monitor the security and functioning of all ICT systems.", "b")
    claims = scope + duty if scope_first else duty + scope
    candidates = separate_scope(QUESTION, claims, by_id, MAX_STATEMENT_CHARS)
    [merged], rejected, _ = verify_claims(candidates, None)
    assert not rejected and merged["source_extract"] == "carve_out"
    assert merged["drafted_as"] == draft and SCOPE in merged["merged_from"]
    [row] = _exception_rows(LOCATOR, units(), {"claims": [merged], "status": "answered"})
    assert row["scope_stated"] and row["points_cited"] == 1
