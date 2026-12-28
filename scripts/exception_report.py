"""Exception links on the real imported corpus, run by the live-ingest workflow.

Fails when a known rule/exception pair is not linked, so a parser or wording change
cannot silently bring back the v2 failure (an answer on AI Act Article 53(1) with no
way to see Article 53(2)). Lists every link and every unresolved detection as
GitHub annotations and in the job summary, for review.
"""
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

from regrag.carveouts import split_carve_out
from regrag.exceptions import link_exceptions
from regrag.sources import PDF_SOURCES, pdf_scope_links
from regrag.storage import LocalCorpusStore

# (act, exception provision) -> provisions that must be among its targets.
# A provision is "article(paragraph)" or "article(paragraph)(point)".
REQUIRED = {
    ("AI_ACT", "53(2)"): ["53(1)(a)", "53(1)(b)"],   # open-source exception
    ("AI_ACT", "54(6)"): ["54(1)"],                  # "set out in this Article"
    ("AI_ACT", "6(3)(a)"): ["6(2)"],                 # "By derogation from paragraph 2"
    ("AI_ACT", "46(1)"): ["43(1)", "43(2)"],         # "By way of derogation from Article 43"
    ("AI_ACT", "86(2)"): ["86(1)"],
    ("DORA", "16(1)(a)"): ["5(1)", "6(1)", "15"],    # "Articles 5 to 15 ... shall not apply to:"
    ("DORA", "31(8)(i)"): ["31(1)(a)"],
}
# Units that must list these exceptions (rule provision -> exception provisions).
REQUIRED_EXCEPTIONS = {
    ("GPAI_TRANSPARENCY", "GPAI_TRANSPARENCY-page-5-part-1"): ["AI_ACT-art-53-par-2"],
}
# Printed in full for review; not enforced.
SHOW = [("AI_ACT", "54(6)"), ("AI_ACT", "6(3)"), ("AI_ACT", "74(4)"), ("AI_ACT", "74(7)"), ("DORA", "30(3)")]
SCOPE_TERMS = re.compile(r"open[- ]source|53\(2\)|exempt|shall not apply|does not apply|do not apply", re.IGNORECASE)
MAX_NOTICE = 7000


def provision(unit: dict) -> str:
    if unit.get("article") is None:
        return unit["id"]  # PDF page linked through a declared scope link
    text = f"{unit['article']}({unit['paragraph']})" if unit.get("paragraph") else str(unit.get("article"))
    return text + (f"({unit['point']})" if unit.get("point") else "")


def _natural(text: str) -> list[tuple[int, int, str]]:
    """'5(2)(a)' sorts after '5(1)' and before '15'; numbers and letters never compare directly."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|[a-z]+", text)]


def notice(title: str, message: str) -> None:
    for start in range(0, len(message), MAX_NOTICE):
        chunk = message[start:start + MAX_NOTICE]
        print(f"::notice title={title}::" + chunk.replace("%", "%25").replace("\r", "").replace("\n", "%0A"))


def main() -> int:
    active = LocalCorpusStore(Path(os.getenv("REGRAG_LOCAL_DIR") or ".local")).active()
    if not active:
        print("No local corpus; run `regrag ingest` first", file=sys.stderr)
        return 1
    manifest, units = active
    # Recompute from the text: the check covers the linker, not only stored fields.
    report = link_exceptions(units, pdf_scope_links())
    by_id = {u["id"]: u for u in units}
    by_provision = defaultdict(list)
    for unit in units:
        if unit.get("article") is not None:
            by_provision[(unit["act"], provision(unit))].append(unit)
    failures = []

    stats = {k: report[k] for k in ("detections", "exception_units", "rule_units", "links")}
    stats["unresolved"] = len(report["unresolved"])
    notice("exception links", f"corpus {manifest['corpus_sha256'][:12]}: {stats}; "
           f"manifest: {manifest.get('exception_links')}")

    for (act, source), required in REQUIRED.items():
        sources = [u for (a, p), group in by_provision.items() if a == act
                   and (p == source or p.startswith(source + "(")) for u in group]
        targets = {provision(by_id[t]) for u in sources for t in u["exception_to"]}
        # "15" accepts any unit of Article 15; "5(1)" any unit of Article 5(1).
        missing = [r for r in required if not any(t == r or t.startswith(r + "(") for t in targets)]
        if not sources or missing:
            failures.append(f"{act} {source} should be linked to {required}; missing {missing}")
    for (_act, uid), required in REQUIRED_EXCEPTIONS.items():
        listed = (by_id.get(uid) or {}).get("exceptions") or []
        if any(r not in listed for r in required):
            failures.append(f"{uid} should list exceptions {required}; lists {listed}")

    # Exemptions quoted apart from their duties (regrag.carveouts). DORA 16(1) must stay
    # separable; any other provision listed here should be read before relying on it.
    separable = {(u["act"], provision(u)): parts for u in units
                 if u["exception_to"] and u.get("article") is not None and (parts := split_carve_out(u["text"]))}
    notice("exception links: separable exemptions", "\n".join(
        f"{act} {name}: {parts['scope']} || {parts['duty']}"
        for (act, name), parts in separable.items()) or "none")
    # Derive the expected set independently of the import. A missing point
    # cannot appear in a loop that iterates only over successfully parsed units.
    scopes = set()
    for point in "abcdefgh":
        name = f"16(1)({point})"
        group = by_provision["DORA", name]
        parts = separable.get(("DORA", name))
        if len(group) != 1 or not parts or parts["point"] != point:
            failures.append(f"DORA {name} must be a single linked point with a separable exemption")
            continue
        scopes.add(parts["scope"])
        if "DORA-art-6-par-1" not in group[0]["exception_to"]:
            failures.append(f"DORA {name} must be linked to DORA 6(1)")
    if len(scopes) > 1:
        failures.append("DORA 16(1) points must share one exemption")

    lines = []
    for unit in units:
        if unit["exception_to"] and unit.get("article") is not None:
            targets = sorted({provision(by_id[t]) for t in unit["exception_to"]}, key=_natural)
            shown = ", ".join(targets[:12]) + (f" ... (+{len(targets) - 12})" if len(targets) > 12 else "")
            lines.append(f"{unit['act']} {provision(unit)} -> {shown}")
    notice("exception links: all", "\n".join(lines) or "none")

    notice("exception links: unresolved", "\n".join(
        f"{item['unit_id']} [{item['kind']}]: {item['sentence'][:300]}" for item in report["unresolved"]) or "none")

    shown = []
    for act, source in SHOW:
        for unit in by_provision.get((act, source), []):
            targets = [provision(by_id[t]) for t in unit["exception_to"]]
            shown.append(f"{unit['id']} -> {targets[:20]}\n{unit['text'][:500]}")
    notice("exception links: known provisions", "\n\n".join(shown) or "none")

    pdf_lines = []
    for key in PDF_SOURCES:
        for unit in (u for u in units if u["act"] == key):
            text = " ".join(unit["text"].split())
            for match in SCOPE_TERMS.finditer(text):
                pdf_lines.append(f"{unit['id']}: ...{text[max(0, match.start() - 220):match.end() + 220]}...")
                break
    notice("exception links: PDF scope candidates", "\n".join(pdf_lines) or "none")

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(f"## Exception links\n\n{stats}\n\n```\n" + "\n".join(lines) + "\n```\n")
    for failure in failures:
        print(f"::error title=exception links::{failure}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
