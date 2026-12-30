"""Pilot evaluation: retrieval, citation, abstention, claim support, tokens, latency.

Automatic checks separate three questions the pilot showed must not be conflated:
did retrieval find the expected article, did the answer cite it, and does each
statement follow from its quotation. The verifier labels answer the third only
provisionally; the Markdown report contains a manual-review column for that reason.

v3 adds a fourth question: is an exception that modifies the cited rule part of the
evidence, and are its units cited or displayed? This measures citation coverage;
whether the answer states the exception faithfully still needs review. A case can list `expected_exceptions`
(locators like `expected`, optionally with a paragraph). The report counts whether
each one was retrieved (search or linked), cited by a shown claim, or at least shown
to the reader by the completeness check. A retrieval-only run fails when an expected
exception is not in the evidence. Every report lists the retrieved unit IDs per case,
marked as search results or linked exceptions, so a miss can be traced to retrieval
or to generation.
"""
import json
import os
import re
import statistics
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

FAILURES = {"retrieval_miss", "expected_answer_missing", "expected_abstention_missing", "error"}


def load_cases(path: Path) -> list[dict]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    for case in cases:
        if not {"id", "question"} <= set(case):
            raise ValueError(f"Invalid case: {case}")
        _expected(case)
        _expected_exceptions(case)
    return cases


def _expected(case: dict) -> dict | None:
    expected = case.get("expected")
    if expected is None:
        return None
    if not isinstance(expected, dict) or not isinstance(expected.get("act"), str):
        raise ValueError("Expected evidence needs an act and either article or unit_ids")
    if "unit_ids" in expected:
        ids = expected["unit_ids"]
        if "article" in expected or not isinstance(ids, list) or not ids or any(
            not isinstance(value, str) or not value.strip() for value in ids
        ):
            raise ValueError("Expected unit_ids must be nonempty strings, without article")
        return {"act": expected["act"], "unit_ids": ids}
    if expected.get("article") is None:
        raise ValueError("Expected evidence needs article or unit_ids; null is not a locator")
    return {"act": expected["act"], "article": str(expected["article"])}


def _expected_exceptions(case: dict) -> list[dict]:
    items = case.get("expected_exceptions") or []
    if not isinstance(items, list):
        raise ValueError("expected_exceptions must be a list")
    out = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("act"), str):
            raise ValueError("Each expected exception needs an act and an article or unit_ids")
        if "unit_ids" in item:
            out.append(_expected({"expected": {"act": item["act"], "unit_ids": item["unit_ids"]}}))
        elif item.get("article") is not None:
            locator = {"act": item["act"], "article": str(item["article"])}
            if item.get("paragraph") is not None:
                locator["paragraph"] = str(item["paragraph"])
            out.append(locator)
        else:
            raise ValueError("Each expected exception needs an article or unit_ids")
    return out


def _exception_label(locator: dict) -> str:
    if "unit_ids" in locator:
        return ", ".join(locator["unit_ids"])
    return f"{locator['act']} {locator['article']}" + (f"({locator['paragraph']})" if "paragraph" in locator else "")


def _exception_matches(item: dict, locator: dict) -> bool:
    uid = item.get("unit_id", item.get("id"))
    if "unit_ids" in locator:
        return item.get("act") == locator["act"] and uid in locator["unit_ids"]
    if item.get("act") != locator["act"] or str(item.get("article")) != locator["article"]:
        return False
    return "paragraph" not in locator or str(item.get("paragraph")) == locator["paragraph"]


def _exception_rows(case: dict, evidence: list[dict], result: dict | None) -> list[dict]:
    from regrag.carveouts import states_scope_only

    rows = []
    for locator in _expected_exceptions(case):
        retrieved = {item["id"] for item in evidence if _exception_matches(item, locator)}
        required = set(locator.get("unit_ids") or retrieved)
        row = {"exception": _exception_label(locator)}
        if result is not None:
            missing = (result.get("exception_check") or {}).get("missing", [])
            # Include units fetched only for warnings, beyond the generation limit.
            # A matching point cannot stand in for all other points of a provision.
            required.update(uid for entry in missing for uid in entry["unit_ids"]
                            if _exception_matches({**_unit_fields(uid, evidence), "id": uid}, locator))
            cited = {c["unit_id"] for c in result.get("claims", [])}
            shown = {uid for entry in missing if entry.get("text") for uid in entry["unit_ids"]}
            # Partial citation is diagnostic only. The acceptance gate still
            # requires all expected units, including those fetched for warnings.
            row["required_units"] = len(required)
            row["cited_units"] = len(required & cited)
            row["any_unit_cited"] = bool(required & cited)
            row["cited"] = bool(required) and required <= cited
            row["shown_as_missing"] = bool(required - cited) and required <= cited | shown
            # Separate from the unit counts, which stay comparable with earlier runs.
            if any(c["unit_id"] in required and c.get("source_extract") == "carve_out"
                   for c in result.get("claims", [])):
                row["scope_stated"] = True
                points = {c["unit_id"] for c in result["claims"] if not states_scope_only(c)}
                row["points_cited"] = len(required & points)
            row["answered"] = result.get("status") == "answered"
        # Include units discovered by the panel in the denominator only.
        row["retrieved"] = bool(required) and required <= retrieved
        rows.append(row)
    return rows


def _unit_fields(uid: str, evidence: list[dict]) -> dict:
    """Act/article/paragraph of a unit ID, from the evidence or from the ID itself."""
    for item in evidence:
        if item["id"] == uid:
            return item
    match = re.match(r"(?P<act>[A-Z_]+)-art-(?P<article>\d+[a-z]?)(?:-par-(?P<paragraph>\d+[a-z]?))?", uid)
    return match.groupdict() if match else {"act": uid.split("-")[0]}


def _matches(item: dict, expected: dict | None) -> bool:
    if expected is None or item.get("act") != expected["act"]:
        return False
    if "unit_ids" in expected:
        return item.get("unit_id", item.get("id")) in expected["unit_ids"]
    return str(item.get("article")) == expected["article"]


def _retrieval_result(evidence: list[dict], expected: dict | None) -> dict:
    # Ranks count search results only; exceptions appended by linking have no rank.
    searched = [item for item in evidence if item.get("retrieval", "search") == "search"]
    ranks = [rank for rank, item in enumerate(searched, 1) if _matches(item, expected)]
    return {"retrieved": [item["id"] for item in searched],
            "linked_exceptions_added": [item["id"] for item in evidence
                                        if item.get("retrieval") == "linked_exception"],
            "expected_retrieved": bool(ranks) if expected else None,
            "expected_rank": ranks[0] if ranks else None}


def run_case(assistant, case: dict, retrieval_only: bool) -> dict:
    expected = _expected(case)
    row = {"id": case["id"], "question": case["question"],
           "expected": expected, "expected_exceptions": _exception_rows(case, [], None)}
    start = perf_counter()
    try:
        if retrieval_only:
            evidence = assistant.retrieve(case["question"], case.get("act"))
            result = {"status": "retrieval_only", "evidence": evidence, "claims": [],
                      "rejected_claims": [], "usage": {}}
        else:
            result = assistant.ask(case["question"], case.get("act"))
    except Exception as exc:
        row.update(check="error", error_type=type(exc).__name__, error=str(exc)[:300],
                   elapsed_ms=round((perf_counter() - start) * 1000))
        if getattr(exc, "usage", None):
            row["usage"] = exc.usage
        if getattr(exc, "generation_stats", None):
            row["generation_stats"] = exc.generation_stats
        if not retrieval_only:
            _record_retrieval_after_error(assistant, case, expected, row)
        return row
    retrieval = _retrieval_result(result["evidence"], expected)
    row.update(
        status=result["status"],
        **retrieval,
        claims=[_claim(c) for c in result["claims"]],
        # Rejected claims keep their quotes so a reviewer can judge whether the
        # verifier was right to drop them.
        rejected_claims=[_claim(c) for c in result["rejected_claims"]],
        claims_dropped=result.get("claims_dropped", 0),
        generation_stats=result.get("generation_stats", {}),
        claim_repair=result.get("claim_repair"),
        abstention_reason=result.get("abstention_reason", ""),
        scope_rejection=result.get("scope_rejection"),
        exception_check=result.get("exception_check"),
        exception_audit=result.get("exception_audit"),
        withheld_claims=[_claim(c) for c in result.get("withheld_claims", [])],
        withheld_exception_check=result.get("withheld_exception_check"),
        expected_exceptions=_exception_rows(case, result["evidence"], None if retrieval_only else result),
        usage=result.get("usage", {}),
    )
    required = case.get("required_evidence_ids")
    if required:
        present = {item["id"] for item in result["evidence"]}
        row["missing_evidence_ids"] = [uid for uid in required if uid not in present]
        row["linked_annex_added"] = [item["id"] for item in result["evidence"]
                                     if item.get("retrieval") == "linked_annex"]
        if row["missing_evidence_ids"]:
            row["expected_retrieved"] = False
    if expected and not retrieval_only:
        def cites(claims):
            return any(_matches(c, expected) for c in claims)
        row["cited_before_verification"] = cites(
            result["claims"] + result["rejected_claims"] + result.get("withheld_claims", []))
        row["cited_after_verification"] = cites(result["claims"])
    if retrieval_only:
        if expected:
            row["check"] = "retrieval_hit" if row["expected_retrieved"] else "retrieval_miss"
        else:
            row["check"] = "distractors_retrieved" if retrieval["retrieved"] else "no_evidence"
    elif expected:
        cited = any(_matches(c, expected) for c in result["claims"])
        row["check"] = ("citation_hit_needs_review" if result["status"] == "answered" and cited
                        and not row.get("missing_evidence_ids")
                        else "expected_answer_missing")
    else:
        row["check"] = ("abstained" if result["status"] == "insufficient_evidence"
                        and not result["claims"] else "expected_abstention_missing")
    row["elapsed_ms"] = round((perf_counter() - start) * 1000)
    return row


def _record_retrieval_after_error(assistant, case: dict, expected, row: dict) -> None:
    """A generation error must not count as a retrieval miss: retrieve again and record it.

    Retrieval is a read-only search, so repeating it does not change the outcome being
    measured. If it fails as well, the row keeps only the error.
    """
    try:
        evidence = assistant.retrieve(case["question"], case.get("act"))
    except Exception:
        return
    row.update(**_retrieval_result(evidence, expected), retrieval_recorded_after_error=True,
               expected_exceptions=_exception_rows(case, evidence, None))


def _claim(claim: dict) -> dict:
    # act/article/label make each claim replayable through the verification rules later.
    return {key: claim.get(key) for key in
            ("citation", "unit_id", "url", "source_type", "version", "act", "article", "article_title", "label",
             "statement", "support", "support_note",
             "support_method", "failed_checks", "verification_recheck", "verifier_fragment_discarded",
             "merged_from", "merge_strategy", "answer_level_check", "repaired_from", "repair_reason", "repair_strategy",
             "repair_attempt", "source_extract", "drafted_as", "quote")}


def summarise(rows: list[dict], retrieval_only: bool = False) -> dict:
    answerable = [r for r in rows if r["expected"]]
    controls = [r for r in rows if not r["expected"]]
    support = Counter(c["support"] for r in rows for c in
                      r.get("claims", []) + r.get("rejected_claims", []) + r.get("withheld_claims", []))
    latencies = sorted(r["elapsed_ms"] for r in rows)
    tokens = Counter()
    for r in rows:
        tokens.update(r.get("usage") or {})
    cited = sum(r["check"] == "citation_hit_needs_review" for r in answerable)
    abstained = sum(r["check"] == "abstained" for r in controls)
    exceptions = [e for r in rows for e in r.get("expected_exceptions") or []]

    def share(items, key):
        return f"{sum(bool(e.get(key)) for e in items)}/{len(items)}"
    exception_summary = {
        "expected": len(exceptions),
        "retrieved": share(exceptions, "retrieved"),
        # Keep abstentions and errors in the denominator of the expected set.
        "cited_in_answer": "n/a" if retrieval_only else share(exceptions, "cited"),
        "any_unit_cited": "n/a" if retrieval_only or any(
            "any_unit_cited" not in e and "cited" in e for e in exceptions
        ) else share(exceptions, "any_unit_cited"),
        "cited_or_shown_to_reader": "n/a" if retrieval_only else
        f"{sum(bool(e.get('answered') and (e.get('cited') or e.get('shown_as_missing'))) for e in exceptions)}"
        f"/{len(exceptions)}",
        "answers_with_unstated_linked_exceptions": "n/a" if retrieval_only else sum(
            (r.get("exception_check") or {}).get("status") == "incomplete" for r in rows),
    }
    return {
        "checks": dict(Counter(r["check"] for r in rows)),
        "exception_audit": dict(Counter((r.get("exception_audit") or {}).get("status", "not_recorded") for r in rows)),
        "expected_article_retrieved": f"{sum(bool(r.get('expected_retrieved')) for r in answerable)}/{len(answerable)}",
        "expected_article_ranked_first": f"{sum(r.get('expected_rank') == 1 for r in answerable)}/{len(answerable)}",
        # Citation and abstention need generation; retrieval-only runs cannot measure them.
        "expected_article_cited": "n/a" if retrieval_only else f"{cited}/{len(answerable)}",
        "correct_abstentions": "n/a" if retrieval_only else f"{abstained}/{len(controls)}",
        # Counted from what was retrieved, so it means the same in full and retrieval-only runs.
        "controls_without_evidence": f"{sum(r.get('retrieved') == [] for r in controls)}/{len(controls)}",
        "claim_support_labels": dict(support),
        "exceptions": exception_summary,
        # Same retrieved fragments, same generation: the effect of verification alone.
        "verification": "n/a" if retrieval_only else {
            # A merged answer-level claim counts every generated statement it contains.
            "claims_generated": sum(len(c.get("merged_from") or [c]) for r in rows
                                    for key in ("claims", "rejected_claims", "withheld_claims")
                                    for c in r.get(key, [])),
            "claims_merged_at_answer_level": sum(bool(c.get("merged_from")) for r in rows
                                                 for key in ("claims", "withheld_claims") for c in r.get(key, [])),
            "claims_repaired": sum(bool(c.get("repaired_from")) for r in rows
                                   for key in ("claims", "withheld_claims") for c in r.get(key, [])),
            "claim_repair_attempts": sum((r.get("claim_repair") or {}).get("attempted", 0) for r in rows),
            "claims_withheld_by_exception_audit": sum(len(r.get("withheld_claims", [])) for r in rows),
            "claims_shown": sum(len(r.get("claims", [])) for r in rows),
            "claims_dropped_over_limit": sum(r.get("claims_dropped", 0) for r in rows),
            "rejected_by_rules": sum(c["support_method"] == "rule" for r in rows for c in r.get("rejected_claims", [])),
            "rejected_by_model": sum(c["support_method"] == "model" for r in rows for c in r.get("rejected_claims", [])),
            "expected_article_cited_before": f"{sum(bool(r.get('cited_before_verification')) for r in answerable)}"
                                             f"/{len(answerable)}",
            "expected_article_cited_after": f"{sum(bool(r.get('cited_after_verification')) for r in answerable)}"
                                            f"/{len(answerable)}",
        },
        "tokens": dict(tokens),
        "latency_ms": {"p50": statistics.median(latencies) if latencies else None,
                       "max": latencies[-1] if latencies else None},
    }


def _exception_description(row: dict) -> str:
    details = ["retrieved" if row["retrieved"] else "not retrieved"]
    if row.get("required_units"):
        noun = "unit" if row["required_units"] == 1 else "units"
        details.append(f"{row['cited_units']}/{row['required_units']} {noun} cited")
    elif row.get("cited"):
        details.append("cited")
    if row.get("scope_stated"):
        details.append("exemption stated in full")
        if "points_cited" in row:
            details.append(f"{row['points_cited']}/{row['required_units']} duty points cited")
    if row.get("shown_as_missing"):
        details.append("source shown in panel")
    return f"{row['exception']}: " + ", ".join(details)


def markdown(report: dict) -> str:
    s = report["summary"]
    models = report.get("models") or {}
    lines = [
        f"# Pilot run {report['utc'][:10]} ({report['mode']}, {report['backend']})", "",
        f"Chat deployment: {models.get('chat') or '-'}; verifier deployment: {models.get('verifier') or '-'}; "
        f"claim policy: {report.get('claim_policy', '-')}.", "",
        "| Check | Result |", "| --- | --- |",
        f"| Expected source locator retrieved | {s['expected_article_retrieved']} |",
        f"| Expected source locator ranked first | {s['expected_article_ranked_first']} |",
        f"| Expected source locator cited | {s['expected_article_cited']} |",
        f"| Correct abstentions | {s['correct_abstentions']} |",
        f"| Expected exceptions retrieved | {s['exceptions']['retrieved']} |",
        f"| Expected exceptions with at least one unit cited | {s['exceptions'].get('any_unit_cited', 'n/a')} |",
        f"| Expected exceptions cited in the answer (all required units) | {s['exceptions']['cited_in_answer']} |",
        f"| Expected exceptions cited or shown to the reader | {s['exceptions']['cited_or_shown_to_reader']} |",
        f"| Answers with incomplete linked citations | "
        f"{s['exceptions']['answers_with_unstated_linked_exceptions']} |",
        f"| Verifier labels | {s['claim_support_labels']} |",
        f"| Verification effect | {s['verification']} |",
        f"| Additional exception review | {s.get('exception_audit', 'not recorded')} |",
        f"| Tokens | {s['tokens']} |", "",
        "JSON expected_article_* keys are retained for compatibility; for PDF cases they measure expected unit IDs.", "",
        "Verifier labels are model judgements. Fill in the manual column for every row: is the "
        "statement fully supported by its quote, including conditions and exceptions? For rejected "
        "rows this shows whether verification removed a wrong claim or lost a correct one.", "",
        "| Case | Citation | Statement | Verifier | Shown | Manual review |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in report["cases"]:
        claims = [(c, "yes") for c in row.get("claims", [])] + [(c, "no") for c in row.get("rejected_claims", [])] + [
            (c, "withheld") for c in row.get("withheld_claims", [])]
        if not claims:
            detail = f"error: {row.get('error', '')}" if row["check"] == "error" else row["check"]
            lines.append(f"| {row['id']} | - | {detail.replace('|', chr(92) + '|')} | - | - | |")
        for claim, shown in claims:
            statement = claim["statement"].replace("|", "\\|")
            verdict = f"{claim['support']} ({claim['support_method']})"
            lines.append(f"| {row['id']} | {claim['citation']} | {statement} | {verdict} | {shown} | |")
    lines += ["", "## Retrieved units per case", "",
              "Search results in rank order; linked exceptions were added because they modify a retrieved unit.", "",
              "| Case | Search results | Linked exceptions added | Expected exceptions |", "| --- | --- | --- | --- |"]
    for row in report["cases"]:
        expected = "; ".join(
            _exception_description(e)
            for e in row.get("expected_exceptions") or []) or "-"
        lines.append(f"| {row['id']} | {', '.join(row.get('retrieved') or []) or '-'} | "
                     f"{', '.join(row.get('linked_exceptions_added') or []) or '-'} | {expected} |")
    return "\n".join(lines) + "\n"


def run(assistant, cases: list[dict], retrieval_only: bool, output_dir: Path, log=print,
        fail_on: str = "any") -> tuple[dict, int]:
    """Run the cases and write JSON and Markdown reports.

    The exit code is 1 when a check in FAILURES occurs or an expected exception is not
    in the evidence (`fail_on="any"`), only for the latter or a technical error
    (`fail_on="exceptions"`, for case sets whose retrieval floors are enforced by the
    gate instead), or never (`fail_on="none"`, for comparison runs such as linking
    switched off).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = output_dir / f"cases-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}.jsonl"
    rows = []
    for case in cases:
        row = run_case(assistant, case, retrieval_only)
        rows.append(row)
        # Persist before logging or moving to the next paid case. The final report
        # is still a full cohort; a checkpoint is never presented as acceptance.
        with checkpoint.open("a", encoding="utf-8") as saved:
            saved.write(json.dumps(row, ensure_ascii=False) + "\n")
            saved.flush()
            os.fsync(saved.fileno())
        log(f"{row['id']}: {row['check']}")
    now = datetime.now(UTC)
    report = {"utc": now.isoformat(), "mode": "retrieval_only" if retrieval_only else "full",
              "backend": assistant.retriever.name,
              "models": {"chat": getattr(assistant.generator, "deployment", None),
                         "verifier": getattr(assistant.verifier, "deployment", None)},
              "claim_policy": assistant.policy,
              "corpus_sha256": (assistant.manifest or {}).get("corpus_sha256"),
              "summary": summarise(rows, retrieval_only), "cases": rows}
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"eval-{now:%Y%m%dT%H%M%SZ}"
    (output_dir / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / f"{stem}.md").write_text(markdown(report), encoding="utf-8")
    report["files"] = [str(output_dir / f"{stem}.json"), str(output_dir / f"{stem}.md")]
    failed = FAILURES & set(report["summary"]["checks"])
    missed = [(row["id"], e["exception"]) for row in rows for e in row.get("expected_exceptions") or []
              if not e["retrieved"]]
    for case_id, exception in missed:
        log(f"{case_id}: expected exception {exception} not in the evidence")
    if fail_on == "none":
        return report, 0
    if fail_on == "exceptions":
        return report, int(bool(missed) or "error" in report["summary"]["checks"])
    return report, int(bool(failed) or bool(missed))

