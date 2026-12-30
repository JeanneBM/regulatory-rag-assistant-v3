"""Structural checks on the real imported corpus, run by the live-ingest workflow.

Fails when the Official Journal layout drifts in ways the parser would silently
mis-handle, and reports key statistics as GitHub annotations and a job summary.
"""
import json
import os
import re
import sys
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path

from regrag.cellar import fetch_act
from regrag.parser import corpus_stats, parse_act
from regrag.sources import ACTS, NIST_RMF, PDF_SOURCES, all_sources
from regrag.storage import LocalCorpusStore

HEADING = re.compile(r"^(CHAPTER|SECTION)\s+[IVXLC\d]+$", re.MULTILINE)
# EUR-Lex amendment arrows, and the rule that stands in for a deleted provision.
RESIDUE = re.compile(r"[▼▲►◄]|[—_]{3,}")
# Original AI Act articles whose units differ in the 27 July 2026 consolidation. Reviewed
# on 30 December 2026 from the word-level differences this script prints.
AMENDED_ARTICLES = frozenset("1 2 3 4 10 11 17 25 27 29 30 40 43 50 56 57 58 60 63 69 70 72 75 76 77 "
                             "95 96 97 99 108 111 113".split())
DELETED_LABELS = frozenset(["Article 4", *(f"Article 10(5), point ({p})" for p in "abcdef")])
# Footnote marks are numbered differently in the two editions.
FOOTNOTE = re.compile(r"\(\s*\*?\d*\s*\)")


def notice(message: str) -> None:
    print(f"::notice title=corpus::{message}".replace("\n", "%0A"))


def edition_check():
    """Look up related consolidated CELEX identifiers for both base regulations."""
    import requests

    # Cellar stores CELEX numbers as typed literals; plain strings match nothing.
    query = """
    PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
    PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
    SELECT DISTINCT ?base ?edition WHERE {
      VALUES ?base { "32024R1689"^^xsd:string "32022R2554"^^xsd:string }
      ?act cdm:resource_legal_id_celex ?base .
      { ?act ?relation ?work } UNION { ?work ?relation ?act }
      ?work cdm:resource_legal_id_celex ?edition .
      FILTER(STRSTARTS(STR(?edition), CONCAT("0", SUBSTR(STR(?base), 2), "-")))
    }"""
    try:
        response = requests.get("https://publications.europa.eu/webapi/rdf/sparql",
                                params={"query": query, "format": "application/sparql-results+json"},
                                timeout=(10, 40))
        response.raise_for_status()
        editions = {row["edition"]["value"] for row in response.json()["results"]["bindings"]}
    except (requests.RequestException, ValueError, KeyError) as exc:
        print(f"::warning::Cellar edition check unavailable: {type(exc).__name__}")
        return []
    notice(f"Consolidated CELEX editions from Cellar: {sorted(editions)}")
    if ACTS["AI_ACT"].celex not in editions:
        print("::warning::Cellar did not return the pinned AI Act. Cannot verify later editions.")
    # DORA's only consolidation so far carries its publication date, so it adds no amendment.
    reviewed = {"02024R1689": ACTS["AI_ACT"].celex, "02022R2554": "02022R2554-20221227"}
    return [f"Review newer consolidation {edition}" for edition in sorted(editions)
            if edition > reviewed[edition.split("-")[0]]]


def _by_label(units) -> dict[str, dict]:
    """Join units that share a label, such as a list point and the text that follows the list."""
    joined: dict[str, dict] = {}
    for unit in units:
        known = joined.get(unit["label"])
        joined[unit["label"]] = {**unit, "text": f"{known['text']}\n{unit['text']}"} if known else unit
    return joined


def compare_with_original(units: list[dict]) -> list[str]:
    """Check the consolidated parse against the original act, read by the older parser.

    Text outside the amended articles should be the same in both, so a difference
    there points at the parser rather than at the legislator.
    """
    original = replace(ACTS["AI_ACT"], celex="32024R1689", articles=113, version="original published act")
    before = _by_label(parse_act(fetch_act(original).html, original))
    after = _by_label(u for u in units if u["act"] == "AI_ACT" and u["article"])

    def plain(unit):
        return re.sub(r"\W+", "", FOOTNOTE.sub("", unit["text"])).casefold()

    def number(unit):
        return int(re.match(r"\d+", unit["article"])[0]), unit["article"]

    lost = [label for label in before if label not in after]
    changed = [label for label in before if label in after and plain(before[label]) != plain(after[label])]
    articles = sorted({number(before[label]) for label in lost + changed})
    notice(f"Original vs consolidated: {len(before)} -> {len(after)} units; "
           f"{len(before) - len(lost) - len(changed)} identical, {len(changed)} changed, {len(lost)} not found, "
           f"{len([x for x in after if x not in before])} new")
    notice("Articles with differences: " + ", ".join(a for _, a in articles))
    notice("Not found in the consolidation: " + "; ".join(lost))
    for label in changed:
        a, b = before[label]["text"].split(), after[label]["text"].split()
        edits = [f"[-{' '.join(a[i:j])}-]{{+{' '.join(b[k:m])}+}}"
                 for op, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]
        notice(f"Changed {label}: " + " … ".join(edits)[:900])
    failures = [f"{label} disappeared from the consolidated parse" for label in lost if label not in DELETED_LABELS]
    if unexpected := sorted({before[label]["article"] for label in changed} - AMENDED_ARTICLES):
        failures.append("Unreviewed AI Act differences in Articles " + ", ".join(unexpected))
    return failures


def main() -> int:
    active = LocalCorpusStore(Path(os.getenv("REGRAG_LOCAL_DIR") or ".local")).active()
    if not active:
        print("No local corpus; run `python -m regrag ingest` first", file=sys.stderr)
        return 1
    manifest, units = active
    stats = corpus_stats(units)
    by_label = {(u["act"], u["label"]): u for u in units}
    failures = edition_check()
    for key, source in manifest["acts"].items():
        notice(f"{key} edition: {source.get('version')} sha256={source['source_sha256']}")
    for label in ("Article 4(1)", "Article 4(2)", "Article 4(3)", "Article 5(1), point (ba)",
                  "Article 5(1), point (bb)", "Article 5(1a), point (a)", "Article 5(1b)",
                  "Article 6(1a)", "Article 6(1b)", "Article 6(1c)", "Article 6(2)"):
        if ("AI_ACT", label) not in by_label:
            failures.append(f"Missing amended AI Act locator {label}")
    literacy = by_label.get(("AI_ACT", "Article 4(1)"), {}).get("text", "")
    if "guarantee any specific level" not in literacy:
        failures.append("Article 4(1) lacks the individual AI literacy qualification")
    notice("AI Act Article 4(1): " + literacy[:900])
    for unit in units:
        if unit["act"] == "AI_ACT" and (residue := RESIDUE.search(unit["text"])):
            failures.append(f"{unit['id']}: consolidation markup in the quotation: "
                            f"{unit['text'][max(0, residue.start() - 60):residue.end() + 60]!r}")
    failures.extend(compare_with_original(units))

    for key, act in ACTS.items():
        entry = stats.get(key)
        if not entry or entry["articles"] != act.articles:
            failures.append(f"{key}: expected {act.articles} articles, found {entry and entry['articles']}")
            continue
        notice(f"{key}: {json.dumps(entry)}")
        if entry["with_point"] == 0:
            failures.append(f"{key}: no point-level units; table layout not recognised")
        if entry["with_title"] < 0.9 * entry["units"]:
            failures.append(f"{key}: article titles missing for many units")
    for unit in units:
        if unit["act"] in ACTS and HEADING.search(unit["text"]):
            failures.append(f"{unit['id']}: contains a chapter or section heading")
            break

    for key in all_sources():
        if key not in manifest["acts"]:
            failures.append(f"Missing registered source {key}")
    for key, pages in {NIST_RMF.key: 48, **{k: s.pages for k, s in PDF_SOURCES.items()}}.items():
        source_units = [u for u in units if u["act"] == key]
        observed = {int(u["id"].split("-page-")[1].split("-")[0]) for u in source_units}
        if observed != set(range(1, pages + 1)):
            failures.append(f"{key}: incomplete PDF page coverage")
        if key in PDF_SOURCES and any(u.get("source_sha256") != PDF_SOURCES[key].sha256 for u in source_units):
            failures.append(f"{key}: unexpected PDF edition hash")
        notice(f"{key}: {len(source_units)} units, {len(observed)}/{pages} viewer pages")

    social_scoring = by_label.get(("AI_ACT", "Article 5(1), point (c)"))
    if not social_scoring or not re.search(r"^\(i\) ", social_scoring["text"], re.MULTILINE) \
            or not re.search(r"^\(ii\) ", social_scoring["text"], re.MULTILINE):
        failures.append("AI Act Article 5(1), point (c) should carry sub-points (i) and (ii)")
    else:
        notice("AI Act Art. 5(1)(c): " + social_scoring["text"][:900])
    definitions = [u for u in units if u["act"] == "AI_ACT" and u["article"] == "3" and u["point"]]
    if len(definitions) < 60:
        failures.append(f"AI Act Article 3 should have about 68 definition points, found {len(definitions)}")
    for label in [("DORA", "Article 6(1)"), ("DORA", "Article 17(1)"), ("AI_ACT", "Article 50(1)")]:
        if label not in by_label:
            failures.append(f"Missing citable unit {label}")
    shapes = {
        "unmarked_rows": sum("-pt-row" in u["id"] for u in units),
        "text_after_points": sum("-text-" in u["id"] for u in units),
        "split_parts": sum("-part-" in u["id"] for u in units),
        "duplicate_markers": sum("-dup" in u["id"] for u in units),
    }
    unusual = [u for u in units if "-pt-row" in u["id"] or "-dup" in u["id"]]
    notice(f"unit shapes: {json.dumps(shapes)}; unusual: "
           + " | ".join(f"{u['id']}: {u['text'][:160]}" for u in unusual[:6]))
    longest = max(units, key=lambda u: len(u["text"]))
    notice(f"corpus {manifest['corpus_sha256'][:12]}: {len(units)} units; longest {longest['id']} "
           f"({len(longest['text'])} chars); sample ids: "
           + ", ".join(u["id"] for u in units[100:106]))

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("| Act | Articles | Units | With paragraph | With point | Anchored |\n|---|---|---|---|---|---|\n")
            for key, entry in stats.items():
                out.write(f"| {key} | {entry['articles']} | {entry['units']} | {entry['with_paragraph']} | "
                          f"{entry['with_point']} | {entry['anchored']} |\n")
    for failure in failures:
        print(f"::error title=corpus::{failure}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
