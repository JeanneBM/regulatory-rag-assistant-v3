"""Displayed passages are shorter than the verified quotation but never hide an exception."""
import json
from pathlib import Path

from regrag.passages import _EXCEPTION, FULL_TEXT_CHARS, GAP, claim_passage, provision_passage
from regrag.text import squash
from test_exceptions import eu

RUNS = Path(__file__).resolve().parents[1] / "evidence/model-runs"
CLAIMS = {(c["statement"], c["unit_id"]): c for path in sorted(RUNS.rglob("eval-*.json"))
          for case in json.loads(path.read_text())["cases"]
          for c in case.get("claims", []) + case.get("rejected_claims", []) if c.get("quote")}


def test_recorded_quotations_shrink_without_inventing_or_reordering_text():
    before = after = shortened = 0
    for claim in CLAIMS.values():
        full = squash(claim["quote"])
        passage = claim_passage(claim["statement"], claim["quote"])
        if len(full) <= FULL_TEXT_CHARS:
            assert not passage
            continue
        before += len(full)
        after += len(full if passage is None else passage)
        if passage:
            shortened += 1
            position = 0
            for part in filter(None, (p.strip() for p in passage.split(GAP.strip()))):
                position = full.index(part, position) + len(part)
            # Exception wording of the page is all still there.
            assert len(_EXCEPTION.findall(passage)) == len(_EXCEPTION.findall(full))
    assert shortened > 50 and after < before / 2


def test_page_with_an_exclusion_above_the_cited_measure_keeps_the_exclusion():
    claim = next(c for c in CLAIMS.values() if c["unit_id"] == "GPAI_TRANSPARENCY-page-5-part-1"
                 and "10 years" in c["statement"])
    passage = claim_passage(claim["statement"], claim["quote"])
    assert "these Measures do not apply to providers of general-purpose AI models released under a free" in passage
    assert "unless the model is a general-purpose AI model with systemic risk" in passage
    assert "Measure 1.1" in passage and len(passage) < len(claim["quote"]) / 3


def test_uncertain_matches_and_verbatim_fragments_show_the_full_text():
    claim = next(c for c in CLAIMS.values() if c["unit_id"] == "GPAI_TRANSPARENCY-page-5-part-1")
    assert claim_passage("Sygnatariusze prowadzą i aktualizują dokumentację modelu.", claim["quote"]) is None
    short = "1. Providers shall keep records, where the system is high-risk."
    assert claim_passage("Providers shall keep records", short) is None  # the condition was cut off
    assert claim_passage("Providers shall keep records, where the system is high-risk.", short) == ""


def test_conditions_of_an_exception_are_never_folded_away():
    lead = "3. By derogation from paragraph 2, a system shall not be high-risk where:"
    points = [eu(f"AI_ACT-art-6-par-3-pt-{p}", 6, "3", p, f"{lead}\n({p}) condition {p};") for p in "abcd"]
    assert provision_passage(points) is None


def test_shortening_retains_negative_and_qualified_clauses():
    statement = "Providers shall keep records."
    for qualifier in ("shall not be subject to", "shall not be applicable to", "need not follow",
                      "do not have to meet", "are not obliged to meet", "must not implement"):
        restriction = f"Small providers {qualifier} this requirement."
        full = statement + " Other unrelated information." * 35 + " " + restriction
        passage = claim_passage(statement, full)
        assert passage and statement in passage and restriction in passage
