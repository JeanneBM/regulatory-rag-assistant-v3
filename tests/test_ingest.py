import json

import pytest

from conftest import EXTRA_ACTS, FakeCellar, act_document
from regrag import ingest
from regrag.cellar import SourceError, fetch_act
from regrag.parser import ParseError
from regrag.sources import ACTS, CELLAR_HOST, PDF_SOURCES
from regrag.storage import LocalCorpusStore


def test_fetch_upgrades_cellar_redirects_to_https(cellar):
    document = fetch_act(ACTS["DORA"])
    assert all(call.startswith(f"https://{CELLAR_HOST}/") for call in cellar.calls)
    assert document.fetched_from == FakeCellar.item("32022R2554")
    assert len(document.sha256) == 64


@pytest.mark.parametrize("fake, error", [
    (FakeCellar(location="https://example.com/DOC_1"), "redirect outside"),
    (FakeCellar(status=202), "HTTP 202"),
    (FakeCellar(content_type="application/pdf"), "content type"),
])
def test_fetch_fails_closed(monkeypatch, fake, error):
    monkeypatch.setattr("regrag.cellar.requests.get", fake)
    with pytest.raises(SourceError, match=error):
        fetch_act(ACTS["DORA"])


def test_ingest_stores_raw_sources_corpus_and_manifest(cellar, tmp_path):
    store = LocalCorpusStore(tmp_path)
    manifest = ingest.run_ingest(store, log=lambda _: None)
    assert manifest["units"] == 2 * (119 + 64) + 3 + 1 + 8 + 1 + len(PDF_SOURCES)
    assert set(manifest["acts"]) == {"AI_ACT", "DORA", "NIST_AI_RMF", *PDF_SOURCES}
    dora = manifest["acts"]["DORA"]
    assert dora["fetched_from"] == FakeCellar.item("32022R2554")
    assert (tmp_path / "raw" / "32022R2554" / f"{dora['source_sha256']}.xhtml").exists()
    active_manifest, units = store.active()
    assert active_manifest["corpus_sha256"] == manifest["corpus_sha256"]
    assert units[0]["source_sha256"] and units[0]["version"] == "consolidated 2026-07-27"
    assert all("fetched_at" not in u for u in units)


def test_corpus_digest_ignores_fetch_time(cellar, tmp_path):
    first = ingest.run_ingest(LocalCorpusStore(tmp_path / "a"), log=lambda _: None)
    second = ingest.run_ingest(LocalCorpusStore(tmp_path / "b"), log=lambda _: None)
    assert first["corpus_sha256"] == second["corpus_sha256"]


def test_failed_import_keeps_previous_corpus(monkeypatch, cellar, tmp_path):
    store = LocalCorpusStore(tmp_path)
    previous = ingest.run_ingest(store, log=lambda _: None)
    cellar.documents["DORA"] = act_document(63)
    with pytest.raises(ParseError, match="DORA: incomplete article coverage"):
        ingest.run_ingest(store, log=lambda _: None)
    assert store.active()[0]["corpus_sha256"] == previous["corpus_sha256"]


def test_failed_indexing_does_not_activate_corpus(cellar, tmp_path):
    class Broken:
        def publish(self, units, digest):
            raise RuntimeError("search unavailable")

    store = LocalCorpusStore(tmp_path)
    with pytest.raises(RuntimeError, match="search unavailable"):
        ingest.run_ingest(store, publisher=Broken(), log=lambda _: None)
    assert store.active() is None


def test_first_use_imports_once_and_new_acts_join_automatically(monkeypatch, cellar, tmp_path):
    store = LocalCorpusStore(tmp_path)
    _, units = ingest.ensure_local_corpus(store, log=lambda _: None)
    calls = len(cellar.calls)
    assert len(ingest.ensure_local_corpus(store, log=lambda _: None)[1]) == len(units)
    assert len(cellar.calls) == calls  # stored corpus re-used

    monkeypatch.setitem(ACTS, "NIS2", EXTRA_ACTS["NIS2"])
    cellar.documents["NIS2"] = act_document(46)
    manifest, units = ingest.ensure_local_corpus(store, log=lambda _: None)
    assert {u["act"] for u in units} == {"AI_ACT", "DORA", "NIS2", "NIST_AI_RMF", *PDF_SOURCES}
    assert len(cellar.calls) > calls
    assert json.loads((tmp_path / "active.json").read_text())["acts"]["NIS2"]["celex"] == "32022L2555"


def test_failed_new_guidance_import_keeps_the_active_corpus(cellar, monkeypatch, tmp_path):
    store = LocalCorpusStore(tmp_path)
    before = ingest.run_ingest(store, log=lambda _: None)

    def broken(spec):
        raise SourceError("changed PDF edition")

    monkeypatch.setattr("regrag.ingest.fetch_pdf_source", broken)
    with pytest.raises(SourceError, match="changed PDF"):
        ingest.run_ingest(store, log=lambda _: None)
    assert store.active()[0]["corpus_sha256"] == before["corpus_sha256"]


def test_corpus_from_an_older_exception_linker_is_reimported(cellar, tmp_path):
    from regrag.exceptions import LINKER_VERSION
    store = LocalCorpusStore(tmp_path)
    manifest, units = ingest.ensure_local_corpus(store, log=lambda _: None)
    assert manifest["linker_version"] == LINKER_VERSION
    assert set(manifest["exception_links"]) == {"detections", "exception_units", "rule_units", "links", "unresolved"}
    assert all("exceptions" in u and "exception_to" in u for u in units)
    stale = {**manifest, "linker_version": "0"}
    store.activate(stale)
    calls = len(cellar.calls)
    logged = []
    ingest.ensure_local_corpus(store, log=logged.append)
    assert len(cellar.calls) > calls and any("linker update" in m for m in logged)


def test_declared_scope_link_to_a_missing_unit_fails_the_import(cellar, monkeypatch, tmp_path):
    from dataclasses import replace

    from regrag.sources import ScopeLink
    spec = PDF_SOURCES["GPAI_TRANSPARENCY"]
    monkeypatch.setitem(PDF_SOURCES, "GPAI_TRANSPARENCY",
                        replace(spec, scope_links=(ScopeLink(4, "marker", ("AI_ACT-art-999-par-9",)),)))
    store = LocalCorpusStore(tmp_path)
    with pytest.raises(ValueError, match="scope links do not resolve"):
        ingest.run_ingest(store, log=lambda _: None)
    assert store.active() is None


def test_consolidated_ai_edition(cellar, tmp_path):
    store = LocalCorpusStore(tmp_path)
    manifest, units = ingest.ensure_local_corpus(store, log=lambda _: None)
    lookup = {u["id"]: u for u in units}
    assert len({u["article"] for u in units if u["act"] == "AI_ACT" and u["article"]}) == 119
    assert "AI_ACT-art-4a-par-1" in lookup and "AI_ACT-art-75d-par-2" in lookup
    assert "AI_ACT-art-6-par-1c" in lookup
    assert "▼" not in lookup["AI_ACT-art-5-par-1-pt-ba"]["text"]
    assert lookup["AI_ACT-annex-III-8"]["url"].endswith("#anx_III")
    for key in ("parser_version", "celex"):
        if key == "celex":
            manifest["acts"]["AI_ACT"]["celex"] = "32024R1689"
        else:
            manifest[key] = "2"
        store.activate(manifest)
        calls = len(cellar.calls)
        manifest, units = ingest.ensure_local_corpus(store, log=lambda _: None)
        assert len(cellar.calls) > calls
        assert manifest["acts"]["AI_ACT"]["celex"] == "02024R1689-20260727"


@pytest.mark.parametrize("old,new", [("27.07.2026", "01.01.2020"), ("Article 4a", "Article 4"),
                                     ('id="anx_III"', 'id="anx_II"'), ("Use case 7", "")])
def test_bad_consolidation_does_not_activate(old, new, cellar, tmp_path):
    store = LocalCorpusStore(tmp_path)
    cellar.documents["AI_ACT"] = cellar.documents["AI_ACT"].replace(old, new)
    with pytest.raises(ParseError):
        ingest.run_ingest(store, log=lambda _: None)
    assert store.active() is None
