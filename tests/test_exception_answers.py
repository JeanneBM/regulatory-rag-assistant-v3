"""Linked exceptions through retrieval, generation and the completeness check."""
import json
from types import SimpleNamespace

from conftest import FakeOpenAI, completion
from regrag.exceptions import exception_coverage, link_exceptions
from regrag.generation import MAX_CLAIMS, Generator, claim_limit
from regrag.parser import citation_label
from regrag.pipeline import Assistant
from regrag.retrieval import AzureSearchRetriever, LocalRetriever, with_linked_exceptions
from test_exceptions import article_53, eu

QUESTION = "What technical documentation must providers of general-purpose AI models prepare?"


def corpus():
    units = article_53()
    for unit in units:
        unit.update(label=citation_label(unit["article"], unit["paragraph"], unit["point"]),
                    celex="32024R1689", article_title="Obligations for providers of general-purpose AI models",
                    url="https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32024R1689#art_53")
    link_exceptions(units)
    return units


class FixedRetriever(LocalRetriever):
    """Search returns the given IDs (as in the v2 A04 run); fetch is the real lookup."""

    def __init__(self, units, ids):
        super().__init__(units)
        self.ids = ids

    def retrieve(self, question, act=None):
        return self.fetch(self.ids)


def test_v2_a04_retrieval_now_carries_the_open_source_exception():
    units = corpus()
    # v2 retrieved 53(3), 53(1)(a), 53(1)(d), 53(1)(b) and never 53(2).
    search = ["AI_ACT-art-53-par-3", "AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-d", "AI_ACT-art-53-par-1-pt-b"]
    evidence = Assistant(FixedRetriever(units, search)).retrieve(QUESTION)
    assert [u["id"] for u in evidence] == search + ["AI_ACT-art-53-par-2"]
    added = evidence[-1]
    assert added["retrieval"] == "linked_exception" and added["score"] is None
    assert added["modifies"] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-b"]
    assert evidence[1]["linked_exceptions"] == ["AI_ACT-art-53-par-2"]
    assert all(u["retrieval"] == "search" for u in evidence[:4])


def test_linking_can_be_switched_off():
    units = corpus()
    evidence = Assistant(FixedRetriever(units, ["AI_ACT-art-53-par-1-pt-a"]), max_linked_exceptions=0).retrieve(QUESTION)
    assert [u["id"] for u in evidence] == ["AI_ACT-art-53-par-1-pt-a"]
    assert evidence[0]["linked_exceptions"] == []


def dora_16():
    lead = "1. Articles 5 to 15 of this Regulation shall not apply to:"
    units = [eu(f"DORA-art-{n}-par-1", n, "1", act="DORA", ordinal=n) for n in range(5, 16)]
    units += [eu(f"DORA-art-16-par-1-pt-{p}", 16, "1", p, lead + f"\n({p}) entity type {p};", act="DORA",
                 ordinal=16 + i) for i, p in enumerate("abcdefgh")]
    units += [eu("DORA-art-16-par-2", 16, "2", act="DORA", ordinal=30, text=(
        "2. Notwithstanding paragraph 1, entities with a significant market share shall apply Articles 5 to 15."))]
    link_exceptions(units)
    return units


def test_points_of_one_exception_provision_arrive_together_and_count_once():
    units = dora_16()
    evidence = with_linked_exceptions(LocalRetriever(units).fetch(["DORA-art-6-par-1"]),
                                      LocalRetriever(units).fetch, limit=1)
    ids = [u["id"] for u in evidence]
    assert ids == ["DORA-art-6-par-1"] + [f"DORA-art-16-par-1-pt-{p}" for p in "abcdefgh"]


def test_a_counter_exception_to_an_added_exception_is_added_next():
    units = dora_16()
    lookup = LocalRetriever(units).fetch
    evidence = with_linked_exceptions(lookup(["DORA-art-6-par-1"]), lookup, limit=4)
    assert evidence[-1]["id"] == "DORA-art-16-par-2"
    assert evidence[-1]["modifies"] == [f"DORA-art-16-par-1-pt-{p}" for p in "abcdefgh"]


def rule_and_exception_reply(with_exception: bool):
    claims = [{"statement": "Providers of general-purpose AI models must draw up the technical documentation.",
               "excerpt_id": "E1"}]
    if with_exception:
        claims.append({"statement": "Points (a) and (b) do not apply to providers of models released under a free and "
                                    "open-source licence with public parameters, unless the models have systemic "
                                    "risks.", "excerpt_id": "E2"})
    return completion({"claims": claims, "abstention_reason": ""})


# The draft omits the linked exception and the supplement declines to add it, so the
# reader-facing warning path is what these tests exercise.
DECLINED_SUPPLEMENT = completion({"claims": [], "abstention_reason": "The question rules the exception out."})


def ask(with_exception: bool):
    units = corpus()
    replies = [rule_and_exception_reply(with_exception)] + ([] if with_exception else [DECLINED_SUPPLEMENT])
    client = FakeOpenAI(replies)
    assistant = Assistant(FixedRetriever(units, ["AI_ACT-art-53-par-1-pt-a"]), Generator(client, "chat"))
    return assistant.ask(QUESTION), client


def test_answer_without_the_exception_is_flagged_with_the_exception_text():
    result, client = ask(with_exception=False)
    assert result["status"] == "answered" and len(client.requests) == 2
    assert result["generation_stats"]["exception_completion_calls"] == 1
    check = result["exception_check"]
    assert check["status"] == "incomplete" and check["linked"] == 1 and check["covered"] == []
    [missing] = check["missing"]
    assert missing["citation"] == "AI Act Article 53(2)"
    assert missing["unit_ids"] == ["AI_ACT-art-53-par-2"]
    assert "free and open-source licence" in missing["text"]
    assert missing["exception_to"] == ["AI Act Article 53(1), point (a)"]
    assert missing["in_evidence"] is True and missing["claim_rejected"] is False
    json.dumps(result)  # the API returns it as JSON


def test_answer_citing_every_linked_exception_unit_has_complete_citation_coverage():
    result, _ = ask(with_exception=True)
    assert [c["unit_id"] for c in result["claims"]] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-2"]
    assert result["exception_check"]["status"] == "complete"
    assert result["exception_check"]["missing"] == []


def test_model_sees_the_relation_and_gets_room_for_the_exception_claim():
    _, client = ask(with_exception=False)
    request = client.requests[0]
    payload = json.loads(request["messages"][1]["content"])
    assert payload["excerpts"]["E1"]["exceptions"] == ["E2"]
    assert payload["excerpts"]["E2"]["exception_to"] == ["E1"]
    assert "exceptions" not in payload["excerpts"]["E2"]
    prompt = request["messages"][0]["content"]
    assert f"Return at most {MAX_CLAIMS + 1} claims" in prompt
    assert "add a separate claim for each listed" in prompt


def test_claim_limit_grows_only_with_linked_exceptions_and_is_bounded():
    assert claim_limit([{"modifies": []}]) == MAX_CLAIMS
    assert claim_limit([{"modifies": ["x"]}] * 5) == MAX_CLAIMS + 2


def test_rejected_exception_claim_is_reported_as_missing_and_rejected():
    units = corpus()
    evidence = with_linked_exceptions(LocalRetriever(units).fetch(["AI_ACT-art-53-par-1-pt-a"]), LocalRetriever(units).fetch)
    shown = [{"unit_id": "AI_ACT-art-53-par-1-pt-a"}]
    rejected = [{"unit_id": "AI_ACT-art-53-par-2"}]
    check = exception_coverage(shown, evidence, None, rejected)
    assert check["missing"][0]["claim_rejected"] is True


def test_exception_beyond_the_evidence_limit_is_fetched_for_display():
    units = corpus()
    lookup = LocalRetriever(units).fetch
    evidence = with_linked_exceptions(lookup(["AI_ACT-art-53-par-1-pt-a"]), lookup, limit=0)
    check = exception_coverage([{"unit_id": "AI_ACT-art-53-par-1-pt-a"}], evidence, lookup)
    assert check["missing"][0]["in_evidence"] is False
    assert "open-source" in check["missing"][0]["text"]


def test_no_linked_exception_means_status_none():
    units = corpus()
    lookup = LocalRetriever(units).fetch
    evidence = with_linked_exceptions(lookup(["AI_ACT-art-53-par-3"]), lookup)
    assert exception_coverage([{"unit_id": "AI_ACT-art-53-par-3"}], evidence, lookup)["status"] == "none"


def high_risk_units():
    lead = "3. By derogation from paragraph 2, an AI system shall not be considered to be high-risk where:"
    units = [eu("AI_ACT-art-6-par-2", 6, "2", ordinal=1),
             eu("AI_ACT-art-6-par-3-pt-a", 6, "3", "a", lead + "\n(a) narrow procedural task;", ordinal=2),
             eu("AI_ACT-art-6-par-3-pt-b", 6, "3", "b", lead + "\n(b) improves a completed activity;", ordinal=3),
             eu("AI_ACT-art-6-par-3-text-1", 6, "3", None, (
                 "Notwithstanding the first subparagraph, an AI system referred to in Annex III shall always be "
                 "considered to be high-risk where the AI system performs profiling of natural persons."), ordinal=4)]
    link_exceptions(units)
    return units


def test_missing_derogation_keeps_its_profiling_counter_exception_in_the_warning():
    units = high_risk_units()
    lookup = LocalRetriever(units).fetch
    # Also exercise limits that keep the counter-exception out of generation.
    for limit in (0, 1, 4):
        evidence = with_linked_exceptions(lookup([units[0]["id"]]), lookup, limit=limit)
        check = exception_coverage([{"unit_id": units[0]["id"]}], evidence, lookup)
        [missing] = check["missing"]
        assert check["status"] == "incomplete"
        assert set(missing["unit_ids"]) == {u["id"] for u in units[1:]}
        assert "profiling of natural persons" in missing["text"]
        assert missing["uncited_unit_ids"] == missing["unit_ids"]


def test_one_cited_entity_type_does_not_cover_the_other_seven_dora_exclusions():
    units = dora_16()[:-1]  # isolate the eight entity types from the synthetic override
    link_exceptions(units)
    lookup = LocalRetriever(units).fetch
    evidence = with_linked_exceptions(lookup(["DORA-art-6-par-1"]), lookup)
    shown = [{"unit_id": "DORA-art-6-par-1"}, {"unit_id": "DORA-art-16-par-1-pt-a"}]
    check = exception_coverage(shown, evidence, lookup)
    assert check["status"] == "incomplete" and check["covered"] == []
    [missing] = check["missing"]
    assert missing["uncited_unit_ids"] == [f"DORA-art-16-par-1-pt-{p}" for p in "bcdefgh"]
    assert all(f"entity type {p}" in missing["text"] for p in "abcdefgh")
    shown += [{"unit_id": uid} for uid in missing["uncited_unit_ids"]]
    full = exception_coverage(shown, evidence, lookup)
    assert full["status"] == "complete"
    assert full["covered_details"] == [{"citation": missing["citation"], "unit_ids": missing["unit_ids"],
                                        "uncited_unit_ids": []}]


def test_missing_counter_exception_is_reported_when_the_derogation_was_cited():
    units = high_risk_units()
    check = exception_coverage([{"unit_id": u["id"]} for u in units[:-1]], units)
    assert check["status"] == "incomplete"
    assert check["missing"][0]["uncited_unit_ids"] == [units[-1]["id"]]
    assert "profiling" in check["missing"][0]["text"]


def test_link_cycles_terminate_and_unavailable_exceptions_remain_missing():
    units = corpus()
    units[0]["exceptions"] = [units[-2]["id"]]
    units[-2]["exceptions"] = [units[0]["id"], "AI_ACT-art-99-par-1"]
    calls = []
    by_id = {u["id"]: u for u in units}

    def fetch(ids):
        calls.extend(ids)
        return [by_id[uid] for uid in ids if uid in by_id]

    check = exception_coverage([{"unit_id": units[0]["id"]}], units[:1], fetch)
    assert check["status"] == "incomplete"
    assert calls == [units[-2]["id"], "AI_ACT-art-99-par-1"]
    assert any(m["unit_ids"] == ["AI_ACT-art-99-par-1"] and m["text"] is None for m in check["missing"])


def test_azure_fetch_reads_documents_by_key_and_skips_missing_ones():
    from azure.core.exceptions import ResourceNotFoundError

    from regrag.sources import AI_CELEX
    documents = {u["id"]: dict(u, celex=AI_CELEX) for u in corpus()}

    def get_document(key, selected_fields):
        assert "exceptions" in selected_fields and "exception_to" in selected_fields
        if key not in documents:
            raise ResourceNotFoundError("missing")
        return documents[key]

    retriever = AzureSearchRetriever(SimpleNamespace(get_document=get_document), embedder=None)
    fetched = retriever.fetch(["AI_ACT-art-53-par-2", "AI_ACT-art-99-par-1"])
    assert [u["id"] for u in fetched] == ["AI_ACT-art-53-par-2"]
    assert fetched[0]["exception_to"] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-b"]


def test_counter_exception_in_the_same_paragraph_completes_the_added_provision():
    lead = "3. By derogation from paragraph 2, an AI system shall not be considered to be high-risk where:"
    units = [eu("AI_ACT-art-6-par-2", 6, "2", ordinal=1),
             eu("AI_ACT-art-6-par-3-pt-a", 6, "3", "a", lead + "\n(a) narrow procedural task;", ordinal=2),
             eu("AI_ACT-art-6-par-3-pt-b", 6, "3", "b", lead + "\n(b) improves a completed activity;", ordinal=3),
             eu("AI_ACT-art-6-par-3-text-1", 6, "3", None, (
                 "Notwithstanding the first subparagraph, an AI system referred to in Annex III shall always be "
                 "considered to be high-risk where the AI system performs profiling of natural persons."), ordinal=4),
             eu("AI_ACT-art-7-par-1", 7, "1", text="1. By way of derogation from Article 6, the Commission may act.",
                ordinal=5)]
    link_exceptions(units)
    lookup = LocalRetriever(units).fetch
    evidence = with_linked_exceptions(lookup(["AI_ACT-art-6-par-2"]), lookup, limit=1)
    assert [u["id"] for u in evidence] == ["AI_ACT-art-6-par-2", "AI_ACT-art-6-par-3-pt-a", "AI_ACT-art-6-par-3-pt-b",
                                           "AI_ACT-art-6-par-3-text-1"]
    assert evidence[-1]["modifies"] == ["AI_ACT-art-6-par-3-pt-a", "AI_ACT-art-6-par-3-pt-b"]
    # A different provision still counts against the limit.
    evidence = with_linked_exceptions(lookup(["AI_ACT-art-6-par-2"]), lookup, limit=2)
    assert "AI_ACT-art-7-par-1" in [u["id"] for u in evidence]



def test_later_search_hits_can_complete_an_already_selected_exception():
    rules = [dict(eu("r1", 1, "1"), exceptions=["a"]), dict(eu("r2", 2, "1"), exceptions=["b", "c"])]
    points = [eu("a", 3, "1", "a"), eu("b", 3, "1", "b"), eu("c", 4, "1", "a")]
    evidence = with_linked_exceptions(rules, LocalRetriever(points).fetch, limit=1)
    assert [u["id"] for u in evidence] == ["r1", "r2", "a", "b"]
    assert evidence[1]["linked_exceptions"] == ["b"]


def test_the_unit_cap_applies_across_fetches_and_overflow_is_still_shown():
    from regrag.retrieval import MAX_UNITS_PER_EXCEPTION
    size = MAX_UNITS_PER_EXCEPTION + 2
    points = [eu(f"p{i}", 3, "1", str(i), text=f"Condition {i}") for i in range(size)]
    ids = [p["id"] for p in points]
    rules = [dict(eu("r1", 1, "1"), exceptions=ids[:7]), dict(eu("r2", 2, "1"), exceptions=ids[7:])]
    fetch = LocalRetriever(points).fetch
    evidence = with_linked_exceptions(rules, fetch, limit=2)
    assert [u["id"] for u in evidence[2:]] == ids[:MAX_UNITS_PER_EXCEPTION]
    coverage = exception_coverage([{"unit_id": u["id"]} for u in rules], evidence, fetch)
    [missing] = coverage["missing"]
    assert missing["unit_ids"] == ids and not missing["in_evidence"]
    assert f"Condition {size - 1}" in missing["text"]
