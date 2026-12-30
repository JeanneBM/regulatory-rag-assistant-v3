"""Small paid retest after a corpus or prompt change, with a free check before it.

`regrag retest` makes no model call. It imports the corpus if needed, checks that every
question retrieves its required evidence, builds the first model request of each case and
compares its worst-case cost with the limit. `--execute` repeats that check, then runs the
questions under `TrialBudget`. The model configuration is fixed here so that a stray
environment variable cannot change what is being measured.
"""
import json
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from regrag.config import Settings
from regrag.evaluation import load_cases, markdown, run_case, summarise
from regrag.optimality import Meter
from regrag.run_evidence import seal, source_revision, write_json
from regrag.sources import ACTS
from regrag.trial_budget import TrialBudget

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "eval" / "ai-act-2026-retest.json"
FROZEN = dict(backend="local", top_k=8, min_lexical_score=0.05, max_linked_exceptions=4, exception_audit=False,
              claim_repair=True, verify_claims=True, claim_policy="strict", log_questions=False,
              appinsights_connection_string="")
NO_MODEL = "not-configured"


class _Captured(Exception):
    """Raised instead of sending the request, so the free check cannot cost anything."""


class _CaptureClient:
    def __init__(self):
        self.request = None
        self.chat = self.completions = self

    def create(self, **kwargs):
        self.request = kwargs
        raise _Captured


def frozen(settings: Settings) -> Settings:
    return replace(settings, **FROZEN)


def _budget(path, settings: Settings, max_pln: float, prices: dict) -> TrialBudget:
    chat = settings.chat_deployment or NO_MODEL
    return TrialBudget(path, max_pln, [chat, settings.verifier_deployment or chat], **prices)


def preflight(settings: Settings, cases: list[dict], repeats: int, max_pln: float, prices: dict,
              paid: bool = False, assistant=None) -> dict:
    """Everything that can be checked without a model call. `problems` must be empty to go on."""
    from regrag.generation import Generator
    from regrag.pipeline import build_assistant

    settings = frozen(settings)
    problems, warnings, rows = [], [], []
    revision = source_revision(ROOT)
    if not revision["commit"] or revision["dirty"] is not False:
        (problems if paid else warnings).append("Commit all changes first: results must point to an exact commit")
    if not settings.generation_enabled:
        (problems if paid else warnings).append("Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_CHAT_DEPLOYMENT")
    # Without an endpoint this builds retrieval only, so no client exists to be called.
    assistant = assistant or build_assistant(replace(settings, openai_endpoint=""), log=lambda _: None)
    manifest = assistant.manifest or {}
    for key, act in ACTS.items():
        if (manifest.get("acts") or {}).get(key, {}).get("celex") != act.celex:
            problems.append(f"{key}: the corpus does not hold edition {act.celex}")
    budget = _budget(None, settings, max_pln, prices)
    for case in cases:
        assistant.generator = assistant.verifier = None
        row = run_case(assistant, case, True)
        missing = row.get("missing_evidence_ids") or []
        lost = [e["exception"] for e in row["expected_exceptions"] if not e["retrieved"]]
        if row["check"] != "retrieval_hit" or missing or lost:
            problems.append(f"{case['id']}: {row['check']}; missing evidence {missing + lost}")
        client = _CaptureClient()
        assistant.generator = Generator(client, settings.chat_deployment or NO_MODEL)
        try:
            assistant.ask(case["question"], case.get("act"))
        except _Captured:
            pass
        reserved = budget.reservation(client.request) if client.request else None
        if reserved is None:
            problems.append(f"{case['id']}: the pipeline stops before asking the model")
        elif reserved > budget.limit:
            problems.append(f"{case['id']}: one request may cost up to PLN {reserved:.2f}, above the limit")
        rows.append({"id": case["id"], "check": row["check"], "evidence_units": len(row.get("retrieved") or [])
                     + len(row.get("linked_exceptions_added") or []) + len(row.get("linked_annex_added") or []),
                     "first_request_reservation_pln": None if reserved is None else f"{reserved:.4f}"})
    assistant.generator = None
    return {"ready": not problems, "problems": problems, "warnings": warnings, "source": revision,
            "corpus_sha256": manifest.get("corpus_sha256"),
            "editions": {k: v.get("version") for k, v in (manifest.get("acts") or {}).items()},
            "questions": len(cases), "repeats": repeats, "answers": len(cases) * repeats,
            "limit_pln": str(budget.limit), "prices": {k: str(v) for k, v in prices.items()}, "cases": rows}


def review_sheet(cases: list[dict], results: list[dict]) -> str:
    """Answers next to their quotations and the checks written before the run."""
    lines = ["# Retest review", "",
             "Verdicts are for a human reviewer. Verifier labels are model judgements, not results.", ""]
    for case in cases:
        lines += [f"## {case['id']}", "", case["question"], ""]
        for result in (r for r in results if r["id"] == case["id"]):
            lines += [f"### Repeat {result['repeat']}: {result.get('status', result['check'])}", ""]
            for key, title in (("claims", "Shown"), ("rejected_claims", "Rejected")):
                for claim in result.get(key) or []:
                    quote = " ".join(claim["quote"].split())
                    lines += [f"- **{title}** ({claim['citation']}): {claim['statement']}", f"  > {quote}", ""]
            if result.get("abstention_reason"):
                lines += [f"Abstained: {result['abstention_reason']}", ""]
            shown = [m["citation"] for m in (result.get("exception_check") or {}).get("missing") or []]
            if shown:
                lines += ["Panel: " + "; ".join(shown), ""]
            lines += ["| Check | Pass / fail | Note |", "| --- | --- | --- |"]
            lines += [f"| {check} | | |" for check in case.get("review_checks") or []] + [""]
    return "\n".join(lines)


def execute(settings: Settings, cases: list[dict], repeats: int, max_pln: float, prices: dict, output: Path,
            log=print, assistant=None) -> int:
    from regrag.pipeline import build_assistant

    ready = preflight(settings, cases, repeats, max_pln, prices, paid=True)
    if not ready["ready"]:
        raise ValueError("Nothing was sent. " + "; ".join(ready["problems"]))
    settings = frozen(settings)
    output.mkdir(parents=True)  # never overwrite earlier paid evidence
    budget = _budget(output / "budget.json", settings, max_pln, prices)
    budget.save()
    write_json(output / "runtime.json", {**ready, "utc": datetime.now(UTC).isoformat(),
                                         "chat": settings.chat_deployment,
                                         "verifier": settings.verifier_deployment or settings.chat_deployment,
                                         "api_version": settings.openai_api_version,
                                         "settings": {k: v for k, v in FROZEN.items()
                                                      if k != "appinsights_connection_string"}})
    write_json(output / "cases.json", cases)
    assistant = assistant or build_assistant(settings, log=lambda _: None)
    # A hidden SDK retry could be billed without being counted.
    meter = Meter(assistant.generator.client.with_options(max_retries=0), output / "usage.jsonl", budget)
    assistant.generator.client = assistant.verifier.client = meter
    results = []
    # One full round at a time: an early stop still leaves every question asked equally often.
    for repeat, case in ((r, c) for r in range(1, repeats + 1) for c in cases):
        meter.task = f"{case['id']}-{repeat}"
        row = {**run_case(assistant, case, False), "repeat": repeat}
        if row["check"] == "error":
            row.pop("error", None)  # provider messages can contain the private endpoint
        results.append(row)
        with (output / "results.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        log(f"{case['id']} repeat {repeat}: {row['check']}; estimated PLN {budget.spent:.4f} of {budget.limit}")
        if budget.stopped:
            break
    complete = not budget.stopped and len(results) == len(cases) * repeats
    report = {"utc": datetime.now(UTC).isoformat(), "mode": "full" if complete else "interrupted",
              "backend": assistant.retriever.name, "claim_policy": assistant.policy,
              "models": {"chat": settings.chat_deployment,
                         "verifier": settings.verifier_deployment or settings.chat_deployment,
                         "reported_by_provider": sorted({e["model"] for e in meter.events if e.get("model")})},
              "corpus_sha256": ready["corpus_sha256"], "complete": complete, "stopped": budget.stopped or None,
              "checks_by_case": {c["id"]: dict(Counter(r["check"] for r in results if r["id"] == c["id"]))
                                 for c in cases},
              "summary": summarise(results), "cases": results}
    write_json(output / "report.json", report)
    (output / "report.md").write_text(markdown(report), encoding="utf-8")
    (output / "review.md").write_text(review_sheet(cases, results), encoding="utf-8")
    archive = seal(output)
    log(f"{'Complete' if complete else 'STOPPED: ' + (budget.stopped or 'incomplete')}. Estimated spend "
        f"PLN {budget.spent:.4f} (unsettled PLN {budget.pending:.4f}). Review {output / 'review.md'}; archive {archive}")
    return int(not complete or any(r["check"] in {"error", "expected_answer_missing"} for r in results))


def main(settings: Settings, args, log=print) -> int:
    prices = {"input_usd": Decimal(str(args.input_usd)), "output_usd": Decimal(str(args.output_usd)),
              "usd_pln": Decimal(str(args.usd_pln)), "tax": Decimal(str(args.tax))}
    if not 1 <= args.repeats <= 5:
        raise ValueError("--repeats must be between 1 and 5")
    cases = load_cases(args.cases)
    if not args.execute:
        ready = preflight(settings, cases, args.repeats, args.max_pln, prices)
        print(json.dumps(ready, ensure_ascii=False, indent=2))
        return int(not ready["ready"])
    output = args.output or settings.local_dir / f"retest-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    return execute(settings, cases, args.repeats, args.max_pln, prices, output, log)
