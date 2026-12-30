from types import SimpleNamespace

import pytest
from azure.core.exceptions import ResourceNotFoundError

from conftest import FakeOpenAI, unit
from regrag.embeddings import AzureEmbedder, embedding_text
from regrag.retrieval import AzureSearchRetriever, LocalRetriever
from regrag.search_index import SEMANTIC_CONFIG, VECTOR_FIELD, SearchPublisher, index_definition, index_name


class FakeSearchClient:
    def __init__(self, service, name):
        self.service, self.name = service, name

    def upload_documents(self, documents):
        if self.service.reject:
            return [SimpleNamespace(key=d["id"], succeeded=False) for d in documents]
        self.service.documents.setdefault(self.name, []).extend(documents)
        return [SimpleNamespace(key=d["id"], succeeded=True) for d in documents]

    def get_document_count(self):
        return len(self.service.documents.get(self.name, []))


class FakeIndexService:
    def __init__(self):
        self.indexes, self.documents, self.aliases = {}, {}, {}
        self.reject = False

    def list_index_names(self):
        return list(self.indexes)

    def create_index(self, index):
        self.indexes[index.name] = index

    def delete_index(self, name):
        assert name not in self.aliases.values(), "aliased index must not be deleted"
        self.indexes.pop(name)
        self.documents.pop(name, None)

    def get_search_client(self, name):
        return FakeSearchClient(self, name)

    def get_alias(self, name):
        if name not in self.aliases:
            raise ResourceNotFoundError("no alias")
        return SimpleNamespace(indexes=[self.aliases[name]])

    def create_or_update_alias(self, alias):
        self.aliases[alias.name] = alias.indexes[0]


def publisher(service, client):
    return SearchPublisher(service, AzureEmbedder(client, "emb", 4), alias="regrag", prefix="regrag",
                           dimensions=4, sleep=lambda _: None, log=lambda _: None)


UNITS = [unit(), unit("AI_ACT-art-4", "AI_ACT", "4", "Providers and deployers of AI systems shall take "
                      "measures to ensure a sufficient level of AI literacy of their staff.", "Article 4",
                      "AI literacy")]


def test_index_definition_is_hybrid_and_semantic():
    definition = index_definition("regrag-abc", 1536).as_dict()
    fields = {f["name"]: f for f in definition["fields"]}
    assert fields["id"]["key"] is True
    assert fields["act"]["filterable"] is True
    assert fields["text"]["analyzer"] == "en.microsoft"
    assert fields[VECTOR_FIELD]["dimensions"] == 1536
    assert definition["semantic"]["defaultConfiguration"] == SEMANTIC_CONFIG
    assert "semantic" not in index_definition("regrag-abc", 1536, semantic=False).as_dict()


def test_index_name_changes_with_corpus_or_embedding():
    assert index_name("regrag", "a" * 64, "emb:4") != index_name("regrag", "b" * 64, "emb:4")
    assert index_name("regrag", "a" * 64, "emb:4") != index_name("regrag", "a" * 64, "emb:8")


def test_publish_builds_swaps_alias_and_prunes_old_indexes():
    service, client = FakeIndexService(), FakeOpenAI()
    service.indexes = {"regrag-old1": None, "regrag-old2": None, "other-index": None}
    service.aliases["regrag"] = "regrag-old2"
    result = publisher(service, client).publish(UNITS, "d" * 64)
    assert result["built"] and result["previous"] == "regrag-old2"
    assert service.aliases["regrag"] == result["index"]
    assert set(service.indexes) == {result["index"], "regrag-old2", "other-index"}
    assert result["pruned"] == ["regrag-old1"]
    stored = service.documents[result["index"]]
    assert [d["id"] for d in stored] == [u["id"] for u in UNITS]
    assert stored[0][VECTOR_FIELD] == [float(len(embedding_text(UNITS[0])) % 7), 1.0, 0.0, 0.5]


def test_unchanged_corpus_reuses_index_without_embedding():
    service, client = FakeIndexService(), FakeOpenAI()
    first = publisher(service, client).publish(UNITS, "d" * 64)
    client.embedding_requests.clear()
    second = publisher(service, client).publish(UNITS, "d" * 64)
    assert second["index"] == first["index"] and not second["built"]
    assert client.embedding_requests == []


def test_unchanged_reimport_keeps_the_rollback_index():
    service, client = FakeIndexService(), FakeOpenAI()
    first = publisher(service, client).publish(UNITS, "a" * 64)["index"]
    second = publisher(service, client).publish(UNITS[:1], "b" * 64)["index"]
    assert set(service.indexes) == {first, second}
    again = publisher(service, client).publish(UNITS[:1], "b" * 64)
    assert not again["built"] and again["pruned"] == []
    assert set(service.indexes) == {first, second}, "weekly re-import must not delete the rollback index"
    third = publisher(service, client).publish(UNITS, "c" * 64)
    assert set(service.indexes) == {second, third["index"]} and third["pruned"] == [first]


def test_first_publish_without_alias_deletes_nothing():
    service, client = FakeIndexService(), FakeOpenAI()
    service.indexes = {"regrag-orphan": None}
    result = publisher(service, client).publish(UNITS, "d" * 64)
    assert service.aliases["regrag"] == result["index"]
    assert "regrag-orphan" in service.indexes and result["pruned"] == []


def test_rejected_upload_never_moves_alias():
    service, client = FakeIndexService(), FakeOpenAI()
    service.aliases["regrag"] = "regrag-live"
    service.indexes["regrag-live"] = None
    service.reject = True
    with pytest.raises(RuntimeError, match="rejected"):
        publisher(service, client).publish(UNITS, "d" * 64)
    assert service.aliases["regrag"] == "regrag-live"


def test_local_retriever_ranks_filters_and_abstains():
    retriever = LocalRetriever(UNITS)
    assert retriever.retrieve("ICT risk management framework")[0]["id"] == UNITS[0]["id"]
    assert retriever.retrieve("ICT risk management framework", "AI_ACT") == []
    assert retriever.retrieve("chocolate cake recipe") == []
    with pytest.raises(ValueError, match="Unknown act"):
        retriever.retrieve("anything", "DORA' or act ne '")


def provision(article, paragraph, point=None, act="DORA"):
    item = unit(f"{act}-art-{article}-par-{paragraph}" + (f"-pt-{point}" if point else ""),
                act=act, article=str(article), text="Only the designated authority may approve the transfer.")
    return {**item, "paragraph": str(paragraph), "point": point}


@pytest.mark.parametrize("question, act", [
    ("Czy art. 41 ust. 2 lit. c pozwala na przeniesienie?", "DORA"),
    ("Under DORA Article 41(2)(c), who may approve?", None),
    ("What does Article 41(2), point (c) allow?", "DORA"),
    ("What does AI Act Article 41(2)(c) allow?", "AI_ACT"),
])
def test_local_explicit_locator_uses_metadata_even_without_lexical_overlap(question, act):
    source = act or "DORA"
    target = provision(41, 2, "c", source)
    distractor = provision(42, 2, "c", source)
    distractor["text"] = question  # high lexical similarity cannot override the locator
    retriever = LocalRetriever([distractor, target], min_score=0.99)
    assert [u["id"] for u in retriever.retrieve(question, act)] == [target["id"]]


def test_local_paragraph_lookup_keeps_all_point_units_in_corpus_order():
    points = [provision(41, 2, p) for p in ("a", "b", "c")]
    retriever = LocalRetriever([provision(41, 1), *points, provision(42, 2)])
    assert [u["id"] for u in retriever.retrieve("DORA art. 41 ust. 2")] == [u["id"] for u in points]
    assert len(LocalRetriever(points, top_k=2).retrieve("DORA Article 41(2)")) == 2


def test_local_nonexistent_locator_does_not_substitute_a_similar_article():
    retriever = LocalRetriever([provision(41, 2)])
    for question in ("DORA Article 99", "DORA Article 41(3)", "DORA Article 41(2)(z)"):
        assert retriever.retrieve(question) == []


def test_local_ambiguous_locators_retain_lexical_search():
    from regrag.retrieval import _legal_locator

    assert _legal_locator("Compare Article 41 and Article 42", "DORA") is None
    assert _legal_locator("Compare DORA and AI Act Article 41", None) is None
    assert _legal_locator("DORA Article 41", "AI_ACT") is None
    assert _legal_locator("Article 41", None) is None
    assert _legal_locator("MEASURE 2.5", "NIST_AI_RMF") is None


def parsed_article(number, body):
    from conftest import act_document, article_html
    from regrag.parser import parse_act
    from regrag.sources import ACTS

    body = body.replace("<p>", "<p class='oj-normal'>")
    html = act_document(number, {number: article_html(number, body)}, chapters=False)
    from dataclasses import replace
    return parse_act(html, replace(ACTS["AI_ACT"], celex="32024R1689", articles=113))


@pytest.mark.parametrize("question", [
    "Article 3(1) of the AI Act", "What is the AI system in AI Act Article 3(1)?",
])
def test_local_definition_reference_resolves_parser_numeric_point(question):
    from conftest import point_table

    units = parsed_article(3, "<p>For the purposes of this Regulation:</p>" + point_table([
        ("1", "AI system means a machine-based system."), ("2", "Risk means potential harm."),
    ]))
    hits = LocalRetriever(units).retrieve(question)
    assert len(hits) == 1 and hits[0]["point"] == "1" and hits[0]["paragraph"] is None
    assert LocalRetriever(units).retrieve("AI Act Article 3(99)") == []


@pytest.mark.parametrize("suffix, expected", [
    ("points (a) and (b)", {"a", "b"}),
    ("points (a), (b) and (c)", {"a", "b", "c"}),
    ("points (a), (b), and (c)", {"a", "b", "c"}),
    ("point (b)", {"b"}),
])
def test_local_point_references_use_parser_metadata(suffix, expected):
    from conftest import point_table

    units = parsed_article(5, "<p>1. The following practices shall be prohibited:</p>" + point_table([
        ("a", "Manipulative techniques."), ("b", "Exploiting vulnerabilities."),
        ("c", "Social scoring."),
    ]))
    hits = LocalRetriever(units).retrieve(f"Article 5(1), {suffix} of the AI Act")
    assert {u["point"] for u in hits} == expected


def test_local_whole_article_ranks_late_paragraph_before_top_k():
    body = "".join(f"<p>{n}. General oversight duties for providers.</p>" for n in range(1, 10))
    body += "<p>10. Deployers must inform affected persons about biometric identification.</p>"
    units = parsed_article(26, body)
    hits = LocalRetriever(units).retrieve(
        "Under Article 26 of the AI Act, who must inform affected persons about biometric identification?")
    assert len(hits) == 8 and hits[0]["paragraph"] == "10"


def test_local_definition_fallback_does_not_override_real_paragraphs():
    from conftest import point_table

    units = parsed_article(5, "<p>1. Duties apply.</p>" + point_table([("2", "Nested point.")]))
    assert LocalRetriever(units).retrieve("AI Act Article 5(2)") == []


class RecordingSearch:
    def __init__(self, results):
        self.results, self.calls = results, []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return iter(self.results)


def test_azure_retriever_runs_hybrid_semantic_query_and_applies_threshold():
    results = [{**UNITS[0], "@search.score": 0.03, "@search.reranker_score": 2.7},
               {**UNITS[1], "@search.score": 0.02, "@search.reranker_score": 0.4}]
    search = RecordingSearch(results)
    hits = AzureSearchRetriever(search, AzureEmbedder(FakeOpenAI(), "emb", 4)).retrieve(
        "ICT framework?", "DORA")
    assert [h["id"] for h in hits] == [UNITS[0]["id"]]
    assert hits[0]["reranker_score"] == 2.7
    call = search.calls[0]
    assert call["search_text"] == "ICT framework?"
    assert call["filter"] == "act eq 'DORA'"
    assert call["query_type"] == "semantic" and call["semantic_configuration_name"] == SEMANTIC_CONFIG
    assert call["vector_queries"][0].as_dict()["fields"] == VECTOR_FIELD


def test_azure_retriever_without_semantic_ranker_keeps_fused_results():
    search = RecordingSearch([{**UNITS[0], "@search.score": 0.03, "@search.reranker_score": None}])
    hits = AzureSearchRetriever(search, AzureEmbedder(FakeOpenAI(), "emb", 4), semantic=False).retrieve("x?")
    assert len(hits) == 1 and "query_type" not in search.calls[0]


def test_stale_search_edition_is_rejected():
    old = {**UNITS[1], "celex": "32024R1689", "@search.score": 1.0}
    backend = AzureSearchRetriever(RecordingSearch([old]), AzureEmbedder(FakeOpenAI(), "emb", 4), semantic=False)
    with pytest.raises(RuntimeError, match="edition mismatch"):
        backend.retrieve("AI literacy")


@pytest.mark.parametrize("locator,expected", [
    ("Article 4a", ("AI_ACT", "4a", None, ())),
    ("Article 6(1b)", ("AI_ACT", "6", "1b", ())),
    ("Article 5(1)(ba)", ("AI_ACT", "5", "1", ("ba",))),
])
def test_inserted_legal_locators(locator, expected):
    from regrag.retrieval import _legal_locator
    assert _legal_locator(locator, "AI_ACT") == expected
