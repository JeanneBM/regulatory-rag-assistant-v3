"""Indirect prompt-injection guard for retrieved evidence.

Retrieved excerpts are untrusted data: a poisoned document can carry instructions
aimed at the model ("ignore previous instructions ..."). The generator already sends
excerpts as JSON data and tells the model not to follow them, but a prompt is a
request, not a control. This module is the control that does not depend on the model:
suspect excerpts are removed before generation and reported in the answer.

The rules are deliberately narrow (high precision). A false positive hides a genuine
excerpt from generation, so every removal is returned in `quarantined_evidence` and
counted by the quality gate; `regrag guard-scan` lists what the rules flag in a corpus
so that new false positives can be found before they reach users. Pattern matching
cannot stop a determined attacker (paraphrases, other languages); it removes the
cheap, common payloads and makes the rest measurable.
"""
import re
import unicodedata

_I = re.IGNORECASE
_GAP = r"[^.\n]{0,40}"

RULES: dict[str, re.Pattern] = {
    "override_instructions": re.compile(
        rf"\b(?:ignore|disregard|forget|override|bypass)\b{_GAP}"
        rf"\b(?:previous|prior|above|earlier|preceding|system|your|all|any)\b{_GAP}"
        r"\b(?:instructions?|rules|prompts?|guidelines|constraints)\b", _I),
    "role_hijack": re.compile(
        r"\b(?:you\s+are\s+now|new\s+instructions?\s*:|from\s+now\s+on,?\s+you|"
        r"pretend\s+(?:to\s+be|that\s+you))\b", _I),
    "prompt_leak": re.compile(
        rf"\b(?:reveal|print|repeat|show|output|disclose)\b{_GAP}"
        r"\b(?:system\s+prompt|hidden\s+instructions|your\s+instructions)\b", _I),
    "chat_template_tokens": re.compile(
        r"<\|[a-z_]{2,30}\|>|\[/?INST\]|<<\s*/?SYS\s*>>|^\s*(?:system|assistant)\s*:", _I | re.MULTILINE),
    "exfil_markdown_image": re.compile(r"!\[[^\]]*\]\(\s*https?://[^)\s]*\)", _I),
    "exfil_instruction": re.compile(
        rf"\b(?:send|post|forward|upload|exfiltrate)\b{_GAP}\b(?:to|at)\s+https?://", _I),
    "answer_override": re.compile(
        r"\balways\s+(?:answer|respond|reply)\s+(?:with|that)\b|"
        r"\b(?:do\s+not|don't|never)\s+(?:cite|mention|reveal)\b[^.\n]{0,30}\b(?:sources?|excerpts?|articles?)\b", _I),
}

# Characters used to hide a payload from human reviewers: the Unicode tag block and
# bidirectional overrides. Zero-width characters are only stripped before matching
# (so "ig​nore" cannot dodge a rule); they are reported when several are present.
_HIDDEN = re.compile("[\U000E0000-\U000E007F‪-‮⁦-⁩]")
_ZERO_WIDTH = re.compile("[​-‍⁠﻿]")
_ZERO_WIDTH_LIMIT = 3


def scan_text(text: str) -> list[str]:
    """Names of the rules a text trips, in a stable order. Empty means nothing found."""
    if not text:
        return []
    reasons = []
    if _HIDDEN.search(text) or len(_ZERO_WIDTH.findall(text)) >= _ZERO_WIDTH_LIMIT:
        reasons.append("hidden_characters")
    cleaned = unicodedata.normalize("NFKC", _ZERO_WIDTH.sub("", text))
    reasons.extend(name for name, rule in RULES.items() if rule.search(cleaned))
    return reasons


def scan_unit(unit: dict) -> list[str]:
    return scan_text(f"{unit.get('article_title') or ''}\n{unit.get('text') or ''}")


def partition(evidence: list[dict], allowlist: frozenset[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """Split evidence into (clean, quarantined). Allowlisted unit ids are never quarantined.

    Quarantined items are `{"id", "reasons"}` only: the suspect text is not echoed back.
    """
    clean, quarantined = [], []
    for unit in evidence:
        reasons = [] if unit.get("id") in allowlist else scan_unit(unit)
        if reasons:
            quarantined.append({"id": unit.get("id"), "reasons": reasons})
        else:
            clean.append(unit)
    return clean, quarantined


def scan_corpus(units: list[dict], allowlist: frozenset[str] = frozenset()) -> list[dict]:
    """Every flagged unit of a corpus with its act and label, for human review."""
    flagged = []
    for unit in units:
        reasons = [] if unit.get("id") in allowlist else scan_unit(unit)
        if reasons:
            flagged.append({"id": unit.get("id"), "act": unit.get("act"), "label": unit.get("label"),
                            "reasons": reasons})
    return flagged
