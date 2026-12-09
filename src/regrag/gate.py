"""Retrieval quality gate: metrics, regression check against a baseline, PR report.

Retrieval is measured without any model call, so the gate is deterministic, free and
fast enough to run on every pull request. It answers one question: did this change
make the right source harder to find? Generation quality and claim support need model
calls and manual review; they stay in `regrag eval` and are not gated here.

Metrics are computed over the answerable cases of one or more case files:

* recall@k: share of cases whose expected locator appears in the top k results
* mrr: mean reciprocal rank of the first expected result (0 when it is missing)
* control_clean_rate: share of control cases (no expected source) for which the
  retriever returns nothing, i.e. its threshold rejects the unrelated question

A baseline file holds floors. A metric below its floor fails the gate; metrics that
have no floor are reported but not enforced. `--update-baseline` records the measured
values as the new floors, which is a deliberate, reviewable change to the file.
"""
import json
from pathlib import Path

from regrag.evaluation import _expected, _matches, load_cases
from regrag.guard import partition

CUTOFFS = (1, 3, 5, 8)
METRICS = [f"recall_at_{k}" for k in CUTOFFS] + ["mrr", "control_clean_rate"]
EPSILON = 1e-9


def load_all(paths: list[Path]) -> list[dict]:
    cases, seen = [], set()
    for path in paths:
        for case in load_cases(path):
            if case["id"] in seen:
                raise ValueError(f"Duplicate case id across case files: {case['id']}")
            seen.add(case["id"])
            cases.append(case)
    return cases


def _rank(evidence: list[dict], expected: dict) -> int | None:
    return next((rank for rank, item in enumerate(evidence, 1) if _matches(item, expected)), None)


def measure(retriever, cases: list[dict], enforce_controls: bool = True) -> dict:
    """Measure usable evidence after the same guard as Assistant.ask()."""
    ranks, controls_clean, controls, quarantined = {}, 0, 0, {}
    for case in cases:
        expected = _expected(case)
        evidence = retriever.retrieve(case["question"], case.get("act"))
        evidence, removed = partition(evidence)
        if removed:
            quarantined[case["id"]] = removed
        if expected is None:
            controls += 1
            controls_clean += not evidence
        else:
            ranks[case["id"]] = _rank(evidence, expected)
    answerable = len(ranks)
    metrics = {f"recall_at_{k}": (sum(r is not None and r <= k for r in ranks.values()) / answerable
                                  if answerable else None) for k in CUTOFFS}
    metrics["mrr"] = sum(1 / r for r in ranks.values() if r) / answerable if answerable else None
    # Scores of different retrievers are not comparable, so a control threshold is only
    # meaningful for retrievers that implement one.
    metrics["control_clean_rate"] = controls_clean / controls if controls and enforce_controls else None
    return {"retriever": retriever.name, "evidence_stage": "post_guard",
            "quarantined_evidence": quarantined, "answerable": answerable, "controls": controls,
            "metrics": {k: None if v is None else round(v, 4) for k, v in metrics.items()},
            "misses": sorted(cid for cid, rank in ranks.items() if rank is None),
            "ranks": ranks}


def load_baseline(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    floors = data.get("floors")
    if not isinstance(floors, dict) or not floors:
        raise ValueError("Baseline needs a non-empty 'floors' object")
    unknown = set(floors) - set(METRICS)
    if unknown:
        raise ValueError(f"Unknown baseline metrics: {sorted(unknown)}")
    return data


def check(result: dict, baseline: dict) -> list[dict]:
    """One row per floor: metric, floor, value, passed. A missing value fails closed."""
    rows = []
    for metric, floor in baseline["floors"].items():
        value = result["metrics"].get(metric)
        rows.append({"metric": metric, "floor": floor, "value": value,
                     "passed": value is not None and value + EPSILON >= floor})
    return rows


def updated_baseline(result: dict, previous: dict | None = None, source: str = "") -> dict:
    floors = {m: v for m, v in result["metrics"].items() if v is not None}
    base = dict(previous or {})
    base.update(floors=floors, note=source or base.get("note", ""),
                measured_on={"retriever": result["retriever"], "answerable": result["answerable"],
                             "controls": result["controls"], "evidence_stage": result["evidence_stage"]})
    return base


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def markdown(result: dict, rows: list[dict] | None = None, comparison: list[dict] | None = None) -> str:
    lines = ["## RAG retrieval gate", "",
             f"Retriever `{result['retriever']}` over {result['answerable']} answerable and "
             f"{result['controls']} control cases.", "",
             "Metrics use usable evidence after the production prompt-injection guard.", "",
             f"Quarantined excerpts: {sum(len(items) for items in result['quarantined_evidence'].values())}", ""]
    if rows is not None:
        lines += ["| Metric | Floor | Current | Status |", "| --- | --- | --- | --- |"]
        for row in rows:
            lines.append(f"| {row['metric']} | {_fmt(row['floor'])} | {_fmt(row['value'])} | "
                         f"{'pass' if row['passed'] else '**FAIL**'} |")
        lines.append("")
    else:
        lines += ["| Metric | Current |", "| --- | --- |"]
        lines += [f"| {m} | {_fmt(result['metrics'][m])} |" for m in METRICS]
        lines.append("")
    if result["misses"]:
        lines += ["Expected source not retrieved: " + ", ".join(result["misses"]), ""]
    if comparison:
        lines += ["### Retrieval strategies (same cases, lexical, offline)", "",
                  "| Strategy | " + " | ".join(m for m in METRICS if m != "control_clean_rate") + " |",
                  "| --- |" + " --- |" * (len(METRICS) - 1)]
        for entry in comparison:
            lines.append(f"| `{entry['retriever']}` | " + " | ".join(
                _fmt(entry["metrics"][m]) for m in METRICS if m != "control_clean_rate") + " |")
        lines += ["", "Offline strategies are lexical only. They do not rank the Azure semantic reranker or "
                      "vector search; compare those with `regrag eval --retrieval-only` against Azure.", ""]
    return "\n".join(lines)


def compare_strategies(units: list[dict], cases: list[dict], top_k: int = 8) -> list[dict]:
    from regrag.retrieval import LocalBM25Retriever, LocalRetriever, RRFRetriever
    tfidf = LocalRetriever(units, min_score=0.0, top_k=top_k)
    bm25 = LocalBM25Retriever(units, top_k=top_k)
    hybrid = RRFRetriever([LocalRetriever(units, min_score=0.0, top_k=50), LocalBM25Retriever(units, top_k=50)],
                          top_k=top_k)
    return [measure(r, cases, enforce_controls=False) for r in (tfidf, bm25, hybrid)]
