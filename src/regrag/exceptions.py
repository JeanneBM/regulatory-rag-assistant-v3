"""Links between rules and the exceptions that modify them.

An answer can quote a rule correctly and still mislead by leaving out an exception
that sits in another citable unit. AI Act Article 53(2) exempts qualifying open-source
models from Article 53(1), points (a) and (b). In the v2 pilot (case A04) retrieval
never returned Article 53(2) next to 53(1), so neither the model nor the per-claim
verifier could see it (evidence/eval-20261113T115349Z-review.md).

At import time this module finds such exceptions in the EU acts and records on every
unit which units it is an exception to (`exception_to`) and which units are exceptions
to it (`exceptions`). Retrieval then adds linked exceptions to the evidence and the
pipeline reports exceptions that the answer does not cite.

Detected forms (English Official Journal wording):

* "By way of derogation from <reference>" and "By derogation from <reference>";
* "<reference> shall not apply" / "does not apply": the reference closest to the verb
  in the sentence's subject;
* "exempt(ed) from <reference>";
* "Notwithstanding <reference>": an override is not a carve-out, but an answer about
  the overridden rule is incomplete without it.

References: "Article N", "Articles N to M", "Article N(p)", "Article N(p), point (x)",
"paragraph(s) N", "point(s) (x) and (y)", "point (x) of paragraph N", "this Article"
(the whole article) and "the first subparagraph" (the other units of the same
paragraph).
Not linked: references to other acts ("of Regulation (EU) 2016/679", "of Directive"),
act-wide exclusions ("This Regulation does not apply to ..."), exceptions within the
same unit (verification already checks those) and references that resolve to no unit.
Unresolved detections are returned for review instead of being dropped silently.

PDF guidance is cut into pages, not provisions, so it has no machine-readable
references. A registered PDF can instead declare scope links (`PdfSource.scope_links`):
a page whose text (checked at import) says that an exception elsewhere governs the
whole document, and the units holding that exception. The GPAI Code Transparency
chapter states on page 4 that it applies "without prejudice to the exception laid down
in Article 53(2) AI Act", so every page of it is linked to AI Act Article 53(2).
"""
import re
from collections import defaultdict

LINKER_VERSION = "3"
LINK_FIELDS = ("exceptions", "exception_to")

DEROGATION_RE = re.compile(r"\bby\s+(?:way\s+of\s+)?derogation\s+from\b", re.IGNORECASE)
NOT_APPLY_RE = re.compile(
    r"\b(?:shall|does|do)\s+not\s+apply\b|\bshall\s+not\s+be\s+applicable\b", re.IGNORECASE)
EXEMPT_RE = re.compile(r"\bexempt(?:ed)?\s+from\b", re.IGNORECASE)
# Match only a negation attached to this predicate. An earlier clause can
# deny one exemption and still grant a different one in the same sentence.
_NEGATED_EXEMPT = re.compile(
    r"(?:\b(?:not|never|cannot|no longer|no)|n['’]t)\s+(?:(?:be|been|automatically|generally|expressly)\s+)*$",
    re.IGNORECASE)
NOTWITHSTANDING_RE = re.compile(r"\bnotwithstanding\b", re.IGNORECASE)
SENTENCE_END_RE = re.compile(r"(?<=[.;:])\s+|\n")

TOKEN_RE = re.compile(
    r"(?P<this>\bthis\s+(?:Article|Regulation|paragraph|subparagraph)\b)"
    r"|(?P<article>\bArticles?\b)"
    r"|(?P<paragraph>\bparagraphs?\b)"
    r"|(?P<point>\bpoints?\b)"
    r"|(?P<subparagraph>\b(?:(?:first|second|third|fourth|fifth|sixth|last)\s+)?subparagraphs?\b)"
    r"|(?P<num>\b\d{1,3}[a-z]?\b)"
    r"|(?P<paren>\(\s*(?:\d{1,3}[a-z]?|[a-z]{1,3})\s*\))"
    r"|(?P<conj>\band\b|\bor\b|\bto\b|,)"
    r"|(?P<of>\bof\b)"
    r"|(?P<filler>\bthe\b)"
    r"|(?P<other_act>\b(?:Regulation|Directive|Decision)\b)"
    r"|(?P<word>[^\s,]+)",
    re.IGNORECASE)
REFERENCE_KINDS = {"this", "article", "paragraph", "point", "subparagraph", "num", "paren", "conj", "of", "filler"}
KEYWORDS = {"article", "paragraph", "point", "this", "subparagraph"}
LEVELS = ("article", "paragraph", "point")

# Closest reference must sit this near the trigger phrase (characters).
SUBJECT_WINDOW = 120
OBJECT_WINDOW = 100


def _tokens(text: str) -> list[tuple[str, str, int, int]]:
    return [(m.lastgroup, m.group(0), m.start(), m.end()) for m in TOKEN_RE.finditer(text)]


def _groups(text: str) -> list[dict]:
    """Contiguous runs of reference tokens, e.g. 'paragraph 1, points (a) and (b),'."""
    tokens = _tokens(text)
    groups, run = [], []

    def close(next_token):
        if run and any(kind in KEYWORDS for kind, *_ in run):
            # "Article 10 of Regulation (EU) No 1025/2012" points into another act.
            tail = run[:-1] if run[-1][0] == "filler" else run
            foreign = tail[-1][0] == "of" and next_token is not None and next_token[0] == "other_act"
            groups.append({"tokens": list(run), "start": run[0][2], "end": run[-1][3], "foreign": foreign})
        run.clear()

    for token in tokens:
        if token[0] in REFERENCE_KINDS:
            run.append(token)
        else:
            close(token)
    close(None)
    for group in groups:
        # Trailing connectors are not part of the reference.
        while group["tokens"] and group["tokens"][-1][0] in {"conj", "of", "filler"}:
            group["tokens"].pop()
        group["end"] = group["tokens"][-1][3]
        group["targets"] = _interpret(group["tokens"])
    return [g for g in groups if g["targets"]]


ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv"]


def _letter_range(start: str, end: str) -> list[str]:
    """'(a) to (d)' or '(i) to (iv)'; two Roman numerals are read as Roman. Otherwise keep the ends."""
    if start in ROMAN and end in ROMAN and ROMAN.index(start) < ROMAN.index(end):
        return ROMAN[ROMAN.index(start):ROMAN.index(end) + 1]
    if len(start) == len(end) == 1 and start <= end:
        return [chr(c) for c in range(ord(start), ord(end) + 1)]
    return [start, end]


def _add(values: list[str], value: str, ranged: bool) -> None:
    if ranged and values:
        previous = values[-1]
        if previous.isdigit() and value.isdigit() and int(previous) < int(value) <= int(previous) + 60:
            values.extend(str(n) for n in range(int(previous) + 1, int(value) + 1))
            return
        if previous.isalpha() and value.isalpha():
            values.extend(_letter_range(previous, value)[1:])
            return
    values.append(value)


def _interpret(tokens: list[tuple]) -> list[dict]:
    """Turn one reference run into targets {article, paragraph, point} (lists of strings)."""
    targets, current = [], {}
    mode, ranged = None, False

    def finish():
        nonlocal current
        if any(current.get(level) for level in LEVELS):
            targets.append({level: current[level] for level in LEVELS if current.get(level)})
        elif current.get("this_article"):
            targets.append({"whole_article": True})
        elif current.get("subparagraph"):
            targets.append({"same_paragraph": True})
        current = {}

    for i, (kind, value, *_) in enumerate(tokens):
        if kind == "this":
            if value.lower().endswith("article"):
                current["this_article"] = True
            continue
        if kind == "subparagraph":
            current["subparagraph"] = True
            continue
        if kind in KEYWORDS:
            if current.get(kind):
                finish()
            current[kind] = []
            mode, ranged = kind, False
        elif kind == "num" and mode in {"article", "paragraph"}:
            # "Articles 6(1) and 7(2)" gives two pairs. Carrying the lists
            # forward together would also link 6(2) and 7(1).
            qualified = i + 1 < len(tokens) and tokens[i + 1][0] == "paren"
            if mode == "article" and current[mode] and not ranged and (current.get("paragraph") or qualified):
                finish()
                current[mode] = []
            _add(current[mode], value.lower(), ranged)
            ranged = False
        elif kind == "paren":
            inner = value.strip("() ").lower()
            if mode == "point":
                _add(current["point"], inner, ranged)
            elif mode in {"article", "paragraph"} and current.get(mode):
                # "Article 53(1)": a number in brackets is a paragraph, a letter a point.
                level = "paragraph" if inner[0].isdigit() and mode == "article" else "point"
                _add(current.setdefault(level, []), inner, ranged)
            ranged = False
        elif kind == "conj":
            ranged = value.lower() == "to"
    finish()
    return targets


def _sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_END_RE.split(text) if s.strip()]


def detect(text: str) -> list[dict]:
    """Exception phrases in one unit and the reference each one carves out."""
    found = []
    for sentence in _sentences(text):
        groups = _groups(sentence)
        if not groups:
            continue
        for match in DEROGATION_RE.finditer(sentence):
            after = [g for g in groups if match.end() <= g["start"] <= match.end() + OBJECT_WINDOW]
            if after:
                found.append({"kind": "derogation", "group": after[0], "sentence": sentence})
        for kind, pattern in (("exemption", EXEMPT_RE), ("override", NOTWITHSTANDING_RE)):
            for match in pattern.finditer(sentence):
                if kind == "exemption" and _NEGATED_EXEMPT.search(sentence[:match.start()]):
                    continue
                after = [g for g in groups if match.end() <= g["start"] <= match.end() + OBJECT_WINDOW]
                if after:
                    found.append({"kind": kind, "group": after[0], "sentence": sentence})
        for match in NOT_APPLY_RE.finditer(sentence):
            before = [g for g in groups if g["end"] <= match.start()
                      and match.start() - g["end"] <= SUBJECT_WINDOW
                      # The subject starts after any earlier sentence-internal trigger.
                      and not NOT_APPLY_RE.search(sentence, g["end"], match.start())]
            if before:
                found.append({"kind": "not_apply", "group": before[-1], "sentence": sentence})
            else:
                found.append({"kind": "not_apply", "group": None, "sentence": sentence})
    return found


class _Index:
    def __init__(self, units: list[dict]):
        self.by_article = defaultdict(list)
        for unit in units:
            if unit.get("article") is not None:
                self.by_article[(unit["act"], str(unit["article"]))].append(unit)

    def resolve(self, source: dict, target: dict) -> list[dict]:
        if target.get("same_paragraph"):
            return [u for u in self.by_article.get((source["act"], str(source["article"])), [])
                    if u.get("paragraph") == source.get("paragraph")]
        articles = target.get("article") or [str(source["article"])]
        paragraphs, points = target.get("paragraph"), target.get("point")
        matched = []
        for article in articles:
            candidates = self.by_article.get((source["act"], article), [])
            if paragraphs:
                candidates = [u for u in candidates if str(u.get("paragraph")) in paragraphs]
                if points:
                    candidates = [u for u in candidates if u.get("point") in points]
            elif points:
                pool = candidates
                if article == str(source["article"]) and source.get("paragraph"):
                    same = [u for u in pool if u.get("paragraph") == source["paragraph"] and u.get("point") in points]
                    if same:
                        matched.extend(same)
                        continue
                candidates = [u for u in pool if u.get("paragraph") is None and u.get("point") in points]
            matched.extend(candidates)
        return matched


def _provision(unit: dict) -> tuple:
    return unit["act"], str(unit.get("article")), unit.get("paragraph"), unit.get("point")


def link_exceptions(units: list[dict], scope_links: dict[str, tuple] | None = None) -> dict:
    """Annotate units in place with `exceptions` and `exception_to`; return a report.

    Deterministic and idempotent: existing links are recomputed from the text.
    """
    for unit in units:
        for field in LINK_FIELDS:
            unit[field] = []
    index = _Index(units)
    by_id = {unit["id"]: unit for unit in units}
    unresolved, detections = [], 0
    for unit in units:
        if unit.get("article") is None or unit.get("source_type", "eu_regulation") != "eu_regulation":
            continue
        for item in detect(unit["text"]):
            detections += 1
            group = item["group"]
            if group is None:
                continue  # act-wide or same-unit exclusion: nothing to link
            if group["foreign"]:
                continue
            targets = []
            for target in group["targets"]:
                targets.extend(u for u in index.resolve(unit, target) if _provision(u) != _provision(unit))
            if not targets:
                # "the first subparagraph" of a paragraph that is a single unit is an
                # exception inside the unit, which verification already checks.
                if not all(t.get("same_paragraph") for t in group["targets"]):
                    unresolved.append({"unit_id": unit["id"], "kind": item["kind"],
                                       "sentence": item["sentence"][:400]})
                continue
            for target in targets:
                if target["id"] not in unit["exception_to"]:
                    unit["exception_to"].append(target["id"])
                if unit["id"] not in target["exceptions"]:
                    target["exceptions"].append(unit["id"])
    for key, links in (scope_links or {}).items():
        source_units = [u for u in units if u["act"] == key]
        for link in links:
            holders = [by_id[uid] for uid in link.unit_ids if uid in by_id]
            if len(holders) != len(link.unit_ids) or not source_units:
                unresolved.append({"unit_id": f"{key}-page-{link.page}", "kind": "scope_link",
                                   "sentence": f"{link.marker} -> {', '.join(link.unit_ids)}"})
                continue
            for unit in source_units:
                for holder in holders:
                    unit["exceptions"].append(holder["id"])
                    holder["exception_to"].append(unit["id"])
    order = {unit["id"]: unit.get("ordinal", 0) for unit in units}
    for unit in units:
        for field in LINK_FIELDS:
            unit[field] = sorted(set(unit[field]),
                                 key=lambda uid: (by_id[uid]["act"] != unit["act"], order[uid], uid))
    return {
        "detections": detections,
        "exception_units": sum(bool(u["exception_to"]) for u in units),
        "rule_units": sum(bool(u["exceptions"]) for u in units),
        "links": sum(len(u["exception_to"]) for u in units),
        "unresolved": unresolved,
    }


def provision_key(unit: dict) -> tuple:
    """Units of one EU paragraph form one provision; any other unit stands alone.

    DORA Article 16(1) is a lead-in ("Articles 5 to 15 ... shall not apply to:") with
    eight points. It is one exception, and must be added and reported as one.
    """
    if unit.get("article") is not None:
        return unit["act"], str(unit["article"]), unit.get("paragraph")
    return (unit["id"],)


def provision_citation(units: list[dict]) -> str:
    from regrag.generation import citation
    from regrag.parser import citation_label
    first = units[0]
    if len(units) == 1 or first.get("article") is None:
        return citation(first)
    return citation({**first, "label": citation_label(str(first["article"]), first.get("paragraph"))})


def provision_text(units: list[dict]) -> str:
    """Join the units of a provision, repeating a shared lead-in only once."""
    lines: list[str] = []
    for unit in units:
        lines.extend(line for line in unit.get("text", "").splitlines() if line not in lines)
    return "\n".join(lines)


def exception_coverage(claims: list[dict], evidence: list[dict], fetch=None,
                       rejected_claims: list[dict] | None = None) -> dict:
    """Citation coverage of the exceptions reachable from the cited rules.

    Follow counter-exceptions even when their parent exception was not cited or was
    left out of generation by a retrieval limit. Group by provision for display, but
    require a citation to every linked unit before that provision is covered. Keep
    the full provision text in a partial warning so conditions are not cut off.
    `complete` describes unit citations only; it proves neither semantic completeness
    nor applicability to the question. Missing lookups remain explicit warnings.
    """
    from regrag.carveouts import states_scope_only
    from regrag.generation import citation
    from regrag.passages import provision_passage
    by_id = {unit["id"]: unit for unit in evidence}
    # An exemption quoted on its own does not state the duty in the point it cites.
    cited = {claim["unit_id"] for claim in claims if not states_scope_only(claim)}
    scope_stated = {claim["unit_id"] for claim in claims if claim.get("source_extract") == "carve_out"}
    rejected_units = {claim["unit_id"] for claim in rejected_claims or []}
    lookup = dict(by_id)
    linked: dict[str, list[str]] = {}
    frontier = list(dict.fromkeys(claim["unit_id"] for claim in claims))
    visited = set(frontier)
    while frontier:
        absent = [uid for uid in frontier if uid not in lookup]
        if absent and fetch is not None:
            lookup.update({unit["id"]: unit for unit in fetch(absent)})
        following = []
        for uid in frontier:
            for exception in (lookup.get(uid) or {}).get("exceptions") or []:
                rules = linked.setdefault(exception, [])
                if uid not in rules:
                    rules.append(uid)
                if exception not in visited:
                    visited.add(exception)
                    following.append(exception)
        frontier = following
    provisions: dict[tuple, dict] = {}
    for uid, rules in linked.items():
        unit = lookup.get(uid) or {"id": uid, "act": uid.split("-")[0], "label": uid, "text": None}
        entry = provisions.setdefault(provision_key(unit), {"units": [], "rules": []})
        entry["units"].append(unit)
        entry["rules"].extend(rule for rule in rules if rule not in entry["rules"])
    covered, covered_details, missing = [], [], []
    for entry in provisions.values():
        units = entry["units"]
        unit_ids = [unit["id"] for unit in units]
        label = provision_citation(units) if all(unit.get("act") in _sources() for unit in units) else unit_ids[0]
        uncited = [uid for uid in unit_ids if uid not in cited]
        if not uncited and all(unit.get("text") for unit in units):
            covered.append(label)
            covered_details.append({"citation": label, "unit_ids": unit_ids, "uncited_unit_ids": []})
            continue
        missing.append({
            "citation": label,
            "unit_ids": unit_ids,
            "uncited_unit_ids": uncited,
            "url": units[0].get("url"),
            "text": provision_text(units) if all(unit.get("text") for unit in units) else None,
            "passage": provision_passage(units),  # display only; `text` stays complete
            "exception_to": list(dict.fromkeys(citation(lookup[rule]) for rule in entry["rules"] if rule in lookup)),
            "in_evidence": all(uid in by_id for uid in unit_ids),
            "claim_rejected": bool(rejected_units & set(unit_ids)),
            "scope_stated": bool(scope_stated & set(unit_ids)),
        })
    status = "none" if not provisions else ("complete" if not missing else "incomplete")
    return {"status": status, "linked": len(provisions), "covered": covered,
            "covered_details": covered_details, "missing": missing}


def _sources() -> dict:
    from regrag.sources import all_sources
    return all_sources()

