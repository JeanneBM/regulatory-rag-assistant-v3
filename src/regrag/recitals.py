"""Narrow answers to a named, nested recital in a retrieved GPAI Code chapter."""
import re

from regrag.sources import PDF_SOURCES
from regrag.text import squash

_LOCATOR = re.compile(r"\brecital\s*\(([a-z])\)\s*\(([ivxl]+)\)", re.I)
_MARKER = re.compile(r"^[ \t]*\(([a-z]+)\)[ \t]+", re.M)
_MULTIPLE = re.compile(r"\b(?:compare|measures?|protocols?|commitments?)\b|[;?]", re.I)


def _condition_sentence(text: str, parent: str, child: str) -> str | None:
    """Join the governing lead-in to exactly one complete subpoint on the same page."""
    sections = re.split(r"^Recitals\s+Whereas:", text, flags=re.M)
    if len(sections) != 2:
        return None
    text = sections[1]
    markers = list(_MARKER.finditer(text))
    labels = [m[1] for m in markers]
    if labels.count(parent) != 1 or labels.count(child) != 1:
        return None
    i, j = labels.index(parent), labels.index(child)
    if i >= j or j + 1 == len(markers):
        return None  # no closing marker to establish the end of the subpoint
    if not all(re.fullmatch(r"[ivxl]+", label) for label in labels[i + 1:j + 1]):
        return None
    lead = squash(text[markers[i].end():markers[i + 1].start()])
    body = squash(text[markers[j].end():markers[j + 1].start()])
    if not re.fullmatch(r"The Signatories (?:hereby )?acknowledge that [^.:;]+:", lead):
        return None
    if not re.fullmatch(r"provides for an exception\b[^.;]+\bconditions?\b[^.;]+\.", body):
        return None
    return lead[:-1] + " " + body


def recital_scope(question: str, excerpts: dict[str, dict], limit: int) -> tuple[str, str, str] | None:
    """Identify a single English question about conditions, without guessing a chapter or point.

    Only use a self-contained enumeration from a pinned Code edition. Broader
    questions and pages with external exception links retain the usual pipeline.
    """
    query = squash(question).rstrip("?")
    locators = _LOCATOR.findall(query.lower())
    if (len(locators) != 1 or not re.match(r"^(?:which|what|under what) conditions?\b", query, re.I)
            or not re.search(r"\bGPAI\b", query, re.I) or not re.search(r"\bexception\b", query, re.I)
            or _MULTIPLE.search(query) or query.lower().count("recital") != 1):
        return None
    chapters = [spec for spec in PDF_SOURCES.values() if spec.source.source_type == "voluntary_code"
                and spec.markers[0].casefold() in query.casefold()]
    if len(chapters) != 1:
        return None
    spec, = chapters
    if spec.scope_links or any(year not in spec.source.version for year in re.findall(r"\b\d{4}\b", query)):
        return None
    matches = []
    for eid, unit in excerpts.items():
        if (unit["act"] != spec.source.key or unit.get("version") != spec.source.version
                or unit.get("source_type") != "voluntary_code" or unit.get("exceptions")
                or unit.get("linked_exceptions") or unit.get("modifies")
                or unit.get("source_sha256", spec.sha256) != spec.sha256):
            continue
        statement = _condition_sentence(unit["text"], *locators[0])
        if statement and len(statement) <= limit:
            parent, child = locators[0]
            matches.append((eid, f"recital ({parent})({child})", statement))
    return matches[0] if len(matches) == 1 else None
