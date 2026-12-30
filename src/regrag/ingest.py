"""Automatic import of the acts: download, parse, validate, store, index.

Nothing is downloaded by hand. Any HTTP error, foreign redirect, unexpected content
type, missing article or indexing failure stops the import before the active corpus
or the search alias change.
"""
import hashlib
import json
from datetime import UTC, datetime

from regrag.cellar import fetch_act
from regrag.exceptions import LINKER_VERSION, link_exceptions
from regrag.nist import fetch_framework
from regrag.parser import PARSER_VERSION, parse_act, require_coverage
from regrag.pdf_sources import fetch_pdf_source
from regrag.sources import ACTS, PDF_SOURCES, Act, all_sources, pdf_scope_links


def corpus_digest(units: list[dict]) -> str:
    canonical = json.dumps(units, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def build_corpus(acts: list[Act] | None = None, fetch=fetch_act, now: datetime | None = None):
    include_framework = acts is None
    acts = list(ACTS.values()) if acts is None else acts
    now = now or datetime.now(UTC)
    units, documents, summary = [], [], {}
    for act in acts:
        document = fetch(act)
        parsed = parse_act(document.html, act)
        require_coverage(parsed, act)
        for unit in parsed:
            unit.update(source_sha256=document.sha256, fetched_from=document.fetched_from,
                        language="EN", version=act.version, source_type=act.source_type)
        units.extend(parsed)
        documents.append(document)
        summary[act.key] = {
            "celex": act.celex, "version": act.version, "title": act.title, "articles": act.articles,
            "units": len(parsed), "eurlex_url": act.eurlex_url,
            "fetched_from": document.fetched_from, "source_sha256": document.sha256,
        }
    if include_framework:
        for document, parsed in [fetch_framework()] + [fetch_pdf_source(spec) for spec in PDF_SOURCES.values()]:
            units.extend(parsed)
            documents.append(document)
            source = document.act
            summary[source.key] = {
                "title": source.title, "version": source.version,
                "source_type": source.source_type, "units": len(parsed),
                "fetched_from": document.fetched_from, "source_sha256": document.sha256,
            }
    # Links are derived from the text of the whole corpus, so they are computed once
    # all sources are parsed and before the digest, which therefore covers them too.
    links = link_exceptions(units, pdf_scope_links())
    if links["unresolved"] and any(item["kind"] == "scope_link" for item in links["unresolved"]):
        # A declared link that points nowhere means a source or ID changed: fail closed.
        raise ValueError("Declared scope links do not resolve: "
                         + "; ".join(i["sentence"] for i in links["unresolved"] if i["kind"] == "scope_link"))
    manifest = {
        "corpus_sha256": corpus_digest(units),
        "parser_version": PARSER_VERSION,
        "linker_version": LINKER_VERSION,
        "exception_links": {key: links[key] for key in ("detections", "exception_units", "rule_units", "links")}
        | {"unresolved": len(links["unresolved"])},
        "fetched_at": now.isoformat(),
        "units": len(units),
        "acts": summary,
        "note": "Pinned EU editions, voluntary NIST frameworks and the voluntary GPAI Code of Practice.",
    }
    return manifest, units, documents


def run_ingest(store, publisher=None, fetch=fetch_act, acts: list[Act] | None = None,
               log=print) -> dict:
    manifest, units, documents = build_corpus(acts, fetch)
    for document in documents:
        manifest["acts"][document.act.key]["raw_uri"] = store.save_raw(
            document.act.celex or document.act.key, document.sha256, document.html)
    store.save_corpus(manifest, units)
    log(f"Parsed {len(units)} citable units; corpus {manifest['corpus_sha256'][:12]}")
    if publisher is not None:
        manifest["search"] = publisher.publish(units, manifest["corpus_sha256"])
    store.activate(manifest)
    return manifest


def ensure_local_corpus(store, fetch=fetch_act, log=print) -> tuple[dict, list[dict]]:
    """Return the local corpus, importing it on first use, when ACTS gained an act or
    when the corpus predates the current exception linker."""
    current = store.active()
    if (current and set(all_sources()) <= set(current[0]["acts"])
            and current[0].get("parser_version") == PARSER_VERSION
            and all(current[0]["acts"][key].get("celex") == act.celex for key, act in ACTS.items())
            and current[0].get("linker_version") == LINKER_VERSION):
        manifest, units = current
        return manifest, [u for u in units if u["act"] in all_sources()]
    log("Importing official EU acts, NIST frameworks and GPAI Code (first use, source or linker update)")
    run_ingest(store, fetch=fetch, log=log)
    return store.active()
