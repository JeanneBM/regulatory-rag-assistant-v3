import pytest

from regrag.exceptions import detect, link_exceptions, provision_citation, provision_key, provision_text
from regrag.sources import ScopeLink

LEAD_53 = "1. Providers of general-purpose AI models shall:"
ART_53_2 = ("2. The obligations set out in paragraph 1, points (a) and (b), shall not apply to providers of AI "
            "models that are released under a free and open-source licence that allows for the access, usage, "
            "modification, and distribution of the model, and whose parameters, including the weights, the "
            "information on the model architecture, and the information on model usage, are made publicly "
            "available. This exception shall not apply to general-purpose AI models with systemic risks.")


def eu(uid, article, paragraph=None, point=None, text="Text.", act="AI_ACT", ordinal=0):
    return {"id": uid, "act": act, "article": str(article), "paragraph": paragraph, "point": point,
            "label": f"Article {article}", "text": text, "ordinal": ordinal, "source_type": "eu_regulation"}


def article_53():
    return [
        eu("AI_ACT-art-53-par-1-pt-a", 53, "1", "a", LEAD_53 + "\n(a) draw up the technical documentation;", ordinal=1),
        eu("AI_ACT-art-53-par-1-pt-b", 53, "1", "b", LEAD_53 + "\n(b) draw up information for integrators;", ordinal=2),
        eu("AI_ACT-art-53-par-1-pt-c", 53, "1", "c", LEAD_53 + "\n(c) put in place a copyright policy;", ordinal=3),
        eu("AI_ACT-art-53-par-1-pt-d", 53, "1", "d", LEAD_53 + "\n(d) publish a training content summary;", ordinal=4),
        eu("AI_ACT-art-53-par-2", 53, "2", None, ART_53_2, ordinal=5),
        eu("AI_ACT-art-53-par-3", 53, "3", None, "3. Providers shall cooperate with the Commission.", ordinal=6),
    ]


def by_id(units):
    return {u["id"]: u for u in units}


def test_open_source_exception_is_linked_to_the_points_it_carves_out():
    units = article_53()
    report = link_exceptions(units)
    ids = by_id(units)
    assert ids["AI_ACT-art-53-par-2"]["exception_to"] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-b"]
    assert ids["AI_ACT-art-53-par-1-pt-a"]["exceptions"] == ["AI_ACT-art-53-par-2"]
    assert ids["AI_ACT-art-53-par-1-pt-b"]["exceptions"] == ["AI_ACT-art-53-par-2"]
    assert ids["AI_ACT-art-53-par-1-pt-c"]["exceptions"] == []
    assert ids["AI_ACT-art-53-par-3"]["exceptions"] == []
    assert report["exception_units"] == 1 and report["links"] == 2 and report["unresolved"] == []


def test_linking_is_idempotent_and_every_unit_gets_both_fields():
    units = article_53()
    link_exceptions(units)
    first = [(u["exceptions"], u["exception_to"]) for u in units]
    link_exceptions(units)
    assert [(u["exceptions"], u["exception_to"]) for u in units] == first
    assert all("exceptions" in u and "exception_to" in u for u in units)


@pytest.mark.parametrize("text, expected", [
    ("3. By derogation from paragraph 2, an AI system referred to in Annex III shall not be considered "
     "to be high-risk where it does not pose a significant risk.",
     ["AI_ACT-art-6-par-2-pt-a", "AI_ACT-art-6-par-2-pt-b"]),
    ("3. By way of derogation from paragraph 2, point (b), the authority may decide otherwise.",
     ["AI_ACT-art-6-par-2-pt-b"]),
    ("3. Points (a) and (b) of paragraph 2 shall not apply to microenterprises.",
     ["AI_ACT-art-6-par-2-pt-a", "AI_ACT-art-6-par-2-pt-b"]),
    ("3. Paragraphs 1 and 2 shall not apply where the system is used for research.",
     ["AI_ACT-art-6-par-1", "AI_ACT-art-6-par-2-pt-a", "AI_ACT-art-6-par-2-pt-b"]),
    ("3. Providers listed in Article 7 shall be exempted from the obligations set out in paragraph 1.",
     ["AI_ACT-art-6-par-1"]),
])
def test_reference_forms(text, expected):
    units = [eu("AI_ACT-art-6-par-1", 6, "1", ordinal=1),
             eu("AI_ACT-art-6-par-2-pt-a", 6, "2", "a", ordinal=2),
             eu("AI_ACT-art-6-par-2-pt-b", 6, "2", "b", ordinal=3),
             eu("AI_ACT-art-6-par-3", 6, "3", text=text, ordinal=4),
             eu("AI_ACT-art-7-par-1", 7, "1", ordinal=5)]
    link_exceptions(units)
    assert by_id(units)["AI_ACT-art-6-par-3"]["exception_to"] == expected


def test_article_ranges_link_across_articles_but_not_beyond_the_range():
    units = [eu(f"DORA-art-{n}-par-1", n, "1", act="DORA", ordinal=n) for n in range(4, 18)]
    units[12]["text"] = ("1. Articles 5 to 15 of this Regulation shall not apply to small and non-interconnected "
                         "investment firms.")  # Article 16(1)
    link_exceptions(units)
    ids = by_id(units)
    assert ids["DORA-art-16-par-1"]["exception_to"] == [f"DORA-art-{n}-par-1" for n in range(5, 16)]
    assert ids["DORA-art-6-par-1"]["exceptions"] == ["DORA-art-16-par-1"]
    assert ids["DORA-art-4-par-1"]["exceptions"] == [] and ids["DORA-art-17-par-1"]["exceptions"] == []


def test_cross_article_reference_with_paragraph_and_point():
    units = article_53() + [eu("AI_ACT-art-54-par-6", 54, "6", text=(
        "6. The obligation set out in point (a) of Article 53(1) shall not apply to providers of models "
        "released under a free and open-source licence."), ordinal=9)]
    link_exceptions(units)
    assert by_id(units)["AI_ACT-art-54-par-6"]["exception_to"] == ["AI_ACT-art-53-par-1-pt-a"]


@pytest.mark.parametrize("text", [
    "2. Article 10 of Regulation (EU) No 1025/2012 shall not apply to the standards referred to in paragraph 1.",
    "3. This Regulation does not apply to AI systems used exclusively for military purposes.",
    "4. This exception shall not apply to general-purpose AI models with systemic risks.",
    "5. Without prejudice to paragraph 1, providers shall inform the authority.",
])
def test_no_link_for_other_acts_act_wide_exclusions_or_non_exceptions(text):
    units = article_53() + [eu("AI_ACT-art-60-par-2", 60, "2", text=text, ordinal=9),
                            eu("AI_ACT-art-60-par-1", 60, "1", ordinal=8)]
    report = link_exceptions(units)
    assert by_id(units)["AI_ACT-art-60-par-2"]["exception_to"] == []
    assert report["unresolved"] == []


def test_reference_to_a_missing_provision_is_reported_not_dropped():
    units = [eu("AI_ACT-art-46-par-1", 46, "1", text=(
        "1. By way of derogation from Article 43, any market surveillance authority may authorise the placing "
        "on the market of specific high-risk AI systems."))]
    report = link_exceptions(units)
    assert units[0]["exception_to"] == []
    assert report["unresolved"][0]["unit_id"] == "AI_ACT-art-46-par-1"
    assert report["unresolved"][0]["kind"] == "derogation"


def test_point_reference_inside_the_same_paragraph():
    units = [eu("DORA-art-24-par-2-pt-a", 24, "2", "a", ordinal=1, act="DORA"),
             eu("DORA-art-24-par-2-pt-b", 24, "2", "b", ordinal=2, act="DORA"),
             eu("DORA-art-24-par-2-text-1", 24, "2", None, "Point (b) shall not apply to microenterprises.",
                ordinal=3, act="DORA")]
    link_exceptions(units)
    assert by_id(units)["DORA-art-24-par-2-text-1"]["exception_to"] == ["DORA-art-24-par-2-pt-b"]


def test_an_exception_unit_is_never_linked_to_its_own_provision():
    text = "2. By way of derogation from paragraph 2, the authority may decide otherwise."
    units = [eu("AI_ACT-art-9-par-2", 9, "2", text=text)]
    link_exceptions(units)
    assert units[0]["exception_to"] == [] and units[0]["exceptions"] == []


def test_separate_articles_in_one_subject_are_separate_targets():
    units = [eu("AI_ACT-art-6-par-1", 6, "1", ordinal=1), eu("AI_ACT-art-6-par-2", 6, "2", ordinal=2),
             eu("AI_ACT-art-7-par-1", 7, "1", ordinal=3),
             eu("AI_ACT-art-8-par-1", 8, "1", text="1. Article 6(1) and Article 7 shall not apply to X.", ordinal=4)]
    link_exceptions(units)
    assert by_id(units)["AI_ACT-art-8-par-1"]["exception_to"] == ["AI_ACT-art-6-par-1", "AI_ACT-art-7-par-1"]


def page(n, act="GPAI_TRANSPARENCY"):
    return {"id": f"{act}-page-{n}-part-1", "act": act, "article": None, "paragraph": None, "point": None,
            "label": f"PDF page {n}, part 1", "text": f"Page {n}", "ordinal": 100 + n, "source_type": "voluntary_code"}


def test_declared_scope_link_attaches_the_exception_to_every_page():
    units = [page(n) for n in range(1, 7)] + article_53()
    link = ScopeLink(4, "without prejudice to the exception laid down in Article 53(2) AI Act",
                     ("AI_ACT-art-53-par-2",))
    report = link_exceptions(units, {"GPAI_TRANSPARENCY": (link,)})
    ids = by_id(units)
    assert all(ids[f"GPAI_TRANSPARENCY-page-{n}-part-1"]["exceptions"] == ["AI_ACT-art-53-par-2"] for n in range(1, 7))
    assert ids["AI_ACT-art-53-par-2"]["exception_to"][:2] == ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-b"]
    assert len(ids["AI_ACT-art-53-par-2"]["exception_to"]) == 8
    assert ids["AI_ACT-art-53-par-3"]["exceptions"] == []
    assert report["unresolved"] == []


def test_scope_link_to_a_missing_unit_is_reported():
    units = [page(n) for n in range(1, 3)]
    report = link_exceptions(units, {"GPAI_TRANSPARENCY": (ScopeLink(1, "marker", ("AI_ACT-art-53-par-2",)),)})
    assert report["unresolved"][0]["kind"] == "scope_link"
    assert units[0]["exceptions"] == []


def test_this_article_means_the_whole_article_except_the_exception_itself():
    units = [eu("AI_ACT-art-54-par-1", 54, "1", ordinal=1), eu("AI_ACT-art-54-par-2", 54, "2", ordinal=2),
             eu("AI_ACT-art-54-par-6", 54, "6", text=(
                 "6. The obligation set out in this Article shall not apply to providers of general-purpose AI models "
                 "that are released under a free and open-source licence, unless the models present systemic risks."),
                ordinal=3),
             eu("AI_ACT-art-55-par-1", 55, "1", ordinal=4)]
    link_exceptions(units)
    assert by_id(units)["AI_ACT-art-54-par-6"]["exception_to"] == ["AI_ACT-art-54-par-1", "AI_ACT-art-54-par-2"]


def test_counter_exception_to_the_first_subparagraph_links_within_the_paragraph():
    lead = "3. By derogation from paragraph 2, an AI system shall not be considered to be high-risk where:"
    units = [eu("AI_ACT-art-6-par-2", 6, "2", ordinal=1),
             eu("AI_ACT-art-6-par-3-pt-a", 6, "3", "a", lead + "\n(a) it performs a narrow procedural task;", ordinal=2),
             eu("AI_ACT-art-6-par-3-pt-b", 6, "3", "b", lead + "\n(b) it improves a completed activity;", ordinal=3),
             eu("AI_ACT-art-6-par-3-text-1", 6, "3", None, (
                 "Notwithstanding the first subparagraph, an AI system referred to in Annex III shall always be "
                 "considered to be high-risk where the AI system performs profiling of natural persons."), ordinal=4)]
    report = link_exceptions(units)
    ids = by_id(units)
    assert ids["AI_ACT-art-6-par-2"]["exceptions"] == ["AI_ACT-art-6-par-3-pt-a", "AI_ACT-art-6-par-3-pt-b"]
    assert ids["AI_ACT-art-6-par-3-text-1"]["exception_to"] == ["AI_ACT-art-6-par-3-pt-a", "AI_ACT-art-6-par-3-pt-b"]
    assert report["unresolved"] == []


def test_subparagraph_reference_inside_a_single_unit_paragraph_is_not_unresolved():
    units = [eu("DORA-art-28-par-2", 28, "2", act="DORA", text=(
        "2. Financial entities shall adopt a strategy. By way of derogation from the first subparagraph, "
        "microenterprises may adopt a simplified strategy."))]
    report = link_exceptions(units)
    assert units[0]["exception_to"] == [] and report["unresolved"] == []


def test_notwithstanding_with_an_explicit_reference_is_linked_as_an_override():
    units = [eu("AI_ACT-art-10-par-1", 10, "1", ordinal=1),
             eu("AI_ACT-art-10-par-5", 10, "5", text=(
                 "5. Notwithstanding paragraph 1, providers may exceptionally process special categories of data."),
                ordinal=2)]
    [item] = detect(units[1]["text"])
    assert item["kind"] == "override"
    link_exceptions(units)
    assert by_id(units)["AI_ACT-art-10-par-1"]["exceptions"] == ["AI_ACT-art-10-par-5"]


def test_provision_helpers_merge_points_of_one_paragraph():
    lead = "1. Articles 5 to 15 of this Regulation shall not apply to:"
    units = [eu("DORA-art-16-par-1-pt-a", 16, "1", "a", lead + "\n(a) small investment firms;", act="DORA"),
             eu("DORA-art-16-par-1-pt-b", 16, "1", "b", lead + "\n(b) exempted payment institutions;", act="DORA")]
    assert provision_key(units[0]) == provision_key(units[1]) == ("DORA", "16", "1")
    assert provision_key(page(4)) == ("GPAI_TRANSPARENCY-page-4-part-1",)
    assert provision_text(units) == lead + "\n(a) small investment firms;\n(b) exempted payment institutions;"
    assert provision_citation(units) == "DORA Article 16(1)"
    assert provision_citation(units[:1]) == "DORA Article 16"


def test_detect_reports_the_kind_and_the_sentence():
    [item] = detect(ART_53_2)
    assert item["kind"] == "not_apply" and item["sentence"].startswith("The obligations set out in paragraph 1")
    assert item["group"]["targets"] == [{"paragraph": ["1"], "point": ["a", "b"]}]


@pytest.mark.parametrize("text, points", [
    ("Points (a) to (d) of paragraph 1 shall not apply to X.", ["a", "b", "c", "d"]),
    ("Points (i) to (iv) of paragraph 1 shall not apply to X.", ["i", "ii", "iii", "iv"]),
    ("Points (i) and (v) of paragraph 1 shall not apply to X.", ["i", "v"]),
])
def test_point_ranges(text, points):
    [item] = detect(text)
    assert item["group"]["targets"] == [{"paragraph": ["1"], "point": points}]


@pytest.mark.parametrize("wording", [
    "are not exempt", "shall not be exempted", "are never exempt", "are no longer exempt",
    "cannot be exempted", "aren't exempt", "are not automatically exempt", "must not be exempt",
])
def test_negated_exemption_does_not_create_a_link(wording):
    source = eu("exception", 6, "2", text=f"Providers {wording} from paragraph 1.")
    rule = eu("rule", 6, "1")
    link_exceptions([rule, source])
    assert source["exception_to"] == [] and rule["exceptions"] == []


def test_a_negative_clause_does_not_suppress_a_later_affirmative_exemption():
    source = eu("exception", 6, "3", text="Providers are not exempt from paragraph 1 but are exempt from paragraph 2.")
    link_exceptions([eu("first", 6, "1"), eu("second", 6, "2"), source])
    assert source["exception_to"] == ["second"]


@pytest.mark.parametrize("act", ["the Directive", "the Regulation", "the Decision"])
def test_foreign_article_is_not_resolved_as_an_article_of_this_act(act):
    source = eu("exception", 6, "1", text=f"Article 5 of {act} shall not apply.")
    link_exceptions([eu("rule", 5, "1"), source])
    assert source["exception_to"] == []


@pytest.mark.parametrize("reference, expected", [
    ("Articles 6(1) and 7(2)", ["6-1", "7-2"]),
    ("Articles 6 and 7(2)", ["6-1", "6-2", "7-2"]),
    ("Articles 6(1) and 7", ["6-1", "7-1", "7-2"]),
    ("Article 6(1) and (2)", ["6-1", "6-2"]),
])
def test_compact_references_do_not_cross_multiply_paragraphs(reference, expected):
    rules = [eu(f"{a}-{p}", a, p) for a in [6, 7] for p in ["1", "2"]]
    source = eu("exception", 8, "1", text=f"{reference} shall not apply.")
    link_exceptions([*rules, source])
    assert source["exception_to"] == expected
