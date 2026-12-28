"""Short passages for display, taken from quotations that stay complete underneath.

A claim is verified against its whole citable unit, and for a PDF that is a full page:
in the 11 December run a 280-character statement was shown with 3,288 characters of
quotation. Here the reader first gets the sentences the statement draws on. `quote` and
`text` are never changed, so verification, evaluation and replay see what they always
saw, and the interface offers the full text one click away.

Shortening must not hide an exception, which is the failure this project is about.
So every sentence of the unit with exception wording is kept, gaps are marked, and
when the relevant sentences cannot be identified the full text is shown as before.
"""
import re

from regrag.carveouts import split_carve_out
from regrag.text import normalize, squash

FULL_TEXT_CHARS = 700  # shorter quotations are shown whole
MAX_SHARE = 0.7  # a passage close to the full length is not worth the gap marks
MAX_MATCHED = 3
MIN_COVERED = 0.5  # share of the statement's words the chosen sentences must contain
GAP = " […] "

_BREAK = re.compile(r"(?<=[.;])\s+(?=[A-Z(‘“])|\n\s*(?=(?:Measure|Commitment|LEGAL TEXT|Recitals)\b)")
_EXCEPTION = re.compile(
    r"\b(?:except\w*|exempt\w*|unless|derogat\w*|exclud\w*|exclusion|other\s+than|notwithstanding"
    r"|without\s+prejudice|save\s+(?:for|where)|only\s+(?:if|where|when)"
    r"|not\s+(?:apply|have\s+to|(?:be\s+)?(?:covered|required|applicable|obliged|subject\s+to))"
    r"|(?:must|shall|need|may)\s+not|no\s+longer|no\s+obligation)\b", re.I)
_STOP = frozenset("a an the of to by in on for with and or as at be is are was were will shall must may its their that "
                  "which this these those such any from into under it they not no".split())


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", normalize(text).casefold())) - _STOP


def claim_passage(statement: str, quote: str) -> str | None:
    """The sentences of a long quotation behind a statement, or None to show it whole."""
    full = squash(quote)
    if _is_source_text(statement, quote):
        return ""  # the statement already is the source text; do not print it twice
    if len(full) <= FULL_TEXT_CHARS:
        return None
    sentences = [s for s in (squash(part) for part in _BREAK.split(quote)) if s]
    wanted = _words(statement)
    words = [_words(s) for s in sentences]
    chosen, covered = set(), set()
    while len(chosen) < MAX_MATCHED:
        # Prefer new words; on a tie the shorter sentence says it more directly.
        gain, _, best = max((len((words[i] & wanted) - covered), -len(sentences[i]), i)
                            for i in range(len(sentences)))
        if gain < (1 if not chosen else 3):
            break
        chosen.add(best)
        covered |= words[best] & wanted
    if not wanted or len(covered) / len(wanted) < MIN_COVERED:
        return None  # another language, a table or a loose paraphrase
    chosen |= {i for i, sentence in enumerate(sentences) if _EXCEPTION.search(sentence)}
    passage, previous = "", -1
    for i in sorted(chosen):
        passage += (GAP if i > previous + 1 else " ") + sentences[i]
        previous = i
    if previous < len(sentences) - 1:
        passage += GAP
    passage = passage.strip()
    return passage if len(passage) <= MAX_SHARE * len(full) else None


def _is_source_text(statement: str, quote: str) -> bool:
    """The statement is the whole unit, or a separable exemption with or without its duty.

    A verbatim fragment does not count: the words left out may hold a condition.
    """
    text = squash(statement)
    parts = split_carve_out(quote)
    if parts and text in (parts["scope"], f"{parts['scope']} {parts['duty']}"):
        return True
    return bool(text) and text == re.sub(r"^\d+[a-z]?\.\s+", "", squash(quote))


def provision_passage(units: list[dict]) -> str | None:
    """The exemption of a provision whose points are separate duties, else None.

    Points that are conditions of the exception itself, as in AI Act Article 6(3),
    are not separable and stay visible in full.
    """
    split = [split_carve_out(unit.get("text") or "") for unit in units]
    if len(split) > 1 and all(split) and len({parts["scope"] for parts in split}) == 1:
        return split[0]["scope"]
    return None
