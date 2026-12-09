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
* "exempt(ed) from <reference>".

References: "Article N", "Articles N to M", "Article N(p)", "Article N(p), point (x)",
"paragraph(s) N", "point(s) (x) and (y)", "point (x) of paragraph N", "of this Article".
Not linked: references to other acts ("of Regulation (EU) 2016/679", "of Directive"),
act-wide exclusions ("This Regulation does not apply to ..."), exceptions within the
same unit (verification already checks those) and references that resolve to no unit.
Unresolved detections are returned for review instead of being dropped silently.

PDF guidance is cut into pages, not provisions, so it has no machine-readable
references. A registered PDF can instead name the pages that set the scope and
exemptions of the whole document (`PdfSource.scope_pages`); those pages are linked to
every other page of that document. Their markers are checked at import.
"""
import re
from collections import defaultdict

LINKER_VERSION = "1"
LINK_FIELDS = ("exceptions", "exception_to")

DEROGATION_RE = re.compile(r"\bby\s+(?:way\s+of\s+)?derogation\s+from\b", re.IGNORECASE)
NOT_APPLY_RE = re.compile(
    r"\b(?:shall|does|do)\s+not\s+apply\b|\bshall\s+not\s+be\s+applicable\b", re.IGNORECASE)
EXEMPT_RE = re.compile(r"\bexempt(?:ed)?\s+from\b", re.IGNORECASE)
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
KEYWORDS = {"article", "paragraph", "point"}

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
            foreign = run[-1][0] == "of" and next_token is not None and next_token[0] == "other_act"
            groups.append({"tokens": list(run), "start": run[0][2], "end": run[-1][3], "foreign": foreign})
        run.clear()

    for index, token in enumerate(tokens):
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


def _letter_range(start: str, end: str) -> list[str]:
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
        if any(current.get(level) for level in ("article", "paragraph", "point")):
            targets.append(current)
        current = {}

    for kind, value, *_ in tokens:
        if kind in KEYWORDS:
            if current.get(kind):
                finish()
            current[kind] = []
            mode, ranged = kind, False
        elif kind == "num" and mode in {"article", "paragraph"}:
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
        elif kind == "this" and value.lower().endswith("article"):
            current["this_article"] = True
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
        for match in EXEMPT_RE.finditer(sentence):
            after = [g for g in groups if match.end() <= g["start"] <= match.end() + OBJECT_WINDOW]
            if after:
                found.append({"kind": "exemption", "group": after[0], "sentence": sentence})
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


def link_exceptions(units: list[dict], pdf_scope: dict[str, tuple[int, ...]] | None = None) -> dict:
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
                unresolved.append({"unit_id": unit["id"], "kind": item["kind"], "sentence": item["sentence"][:400]})
                continue
            for target in targets:
                if target["id"] not in unit["exception_to"]:
                    unit["exception_to"].append(target["id"])
                if unit["id"] not in target["exceptions"]:
                    target["exceptions"].append(unit["id"])
    for key, pages in (pdf_scope or {}).items():
        source_units = [u for u in units if u["act"] == key]
        scope = [u for u in source_units if _page(u) in pages]
        scope_ids = {u["id"] for u in scope}
        for unit in source_units:
            if unit["id"] in scope_ids:
                continue
            for scope_unit in scope:
                unit["exceptions"].append(scope_unit["id"])
                scope_unit["exception_to"].append(unit["id"])
    order = {unit["id"]: unit.get("ordinal", 0) for unit in units}
    for unit in units:
        for field in LINK_FIELDS:
            unit[field] = sorted(set(unit[field]), key=lambda uid: (by_id[uid]["act"] != unit["act"], order[uid], uid))
    return {
        "detections": detections,
        "exception_units": sum(bool(u["exception_to"]) for u in units),
        "rule_units": sum(bool(u["exceptions"]) for u in units),
        "links": sum(len(u["exception_to"]) for u in units),
        "unresolved": unresolved,
    }


def _page(unit: dict) -> int | None:
    match = re.search(r"-page-(\d+)-", unit["id"])
    return int(match.group(1)) if match else None
