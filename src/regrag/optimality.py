"""Prepare, collect and blindly review a bounded three-arm comparison.

Preparation and scoring are offline. Only `run --execute` can build Azure clients.
No output of this tool establishes global optimality or substitutes for legal review.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import statistics
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from regrag.run_evidence import source_revision, write_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "eval/optimality/cases.json"
VARIANTS = {"baseline": (0, False), "linked": (4, False), "audited": (4, True)}
FIELDS = ["review_id", "reviewer", "shown_complete", "shown_error", "draft_complete",
          "exception_correct", "correct_abstention", "notes"]
THRESHOLDS = {"minimum_error_reduction": 0.10, "maximum_useful_loss": 0.05,
              "maximum_complete_loss": 0.05, "minimum_useful_rate": 0.75,
              "minimum_complete_rate": 0.75,
              "maximum_false_block_rate": 0.10, "maximum_token_ratio": 1.75,
              "maximum_p95_latency_ratio": 2.0}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_cohort(cohort):
    cases = cohort["cases"]
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Cases must have unique IDs")
    questions = [c["question"].strip().casefold() for c in cases]
    if len(set(questions)) != len(questions):
        raise ValueError("Duplicate questions")
    for c in cases:
        if c["stratum"] not in {"exception", "positive", "outside_corpus", "unavailable_version"}:
            raise ValueError("Invalid stratum")
        if not c.get("family") or not c.get("rubric") or not c["question"].strip():
            raise ValueError("Each case needs a question, family and rubric")
        if c["stratum"] in {"exception", "positive"} and not c.get("references"):
            raise ValueError("Answerable cases need source references")
        for ref in c.get("references", []):
            if hashlib.sha256(ref["text"].encode()).hexdigest() != ref["text_sha256"]:
                raise ValueError("Reference text checksum mismatch")
    thresholds = cohort.get("decision_thresholds", THRESHOLDS)
    if set(thresholds) != set(THRESHOLDS) or any(
        type(v) not in {int, float} or not math.isfinite(v) or v < 0 for v in thresholds.values()
    ):
        raise ValueError("Decision thresholds must contain every documented nonnegative finite limit")
    return cases


def prepare(cases_path, output, repeats=3, seed=20261211, exploratory=False):
    if not 1 <= repeats <= 10:
        raise ValueError("Use 1..10 repeats")
    cohort = read(cases_path)
    cases = validate_cohort(cohort)
    rng = random.Random(seed)
    schedule = []
    # Each repeat contains every case; randomize case and arm order to spread drift.
    for repeat in range(1, repeats + 1):
        order = list(cases)
        rng.shuffle(order)
        for case in order:
            arms = list(VARIANTS)
            rng.shuffle(arms)
            schedule.extend({"case_id": case["id"], "repeat": repeat, "variant": arm} for arm in arms)
    blind_ids = list(range(1, len(schedule) + 1))
    rng.shuffle(blind_ids)
    for task, blind in zip(schedule, blind_ids, strict=True):
        task["review_id"] = f"R{blind:04d}"
    plan = {"schema": 1, "cohort": cohort, "cohort_sha256": digest(cohort), "repeats": repeats,
            "seed": seed, "variants": VARIANTS,
            "reference_policy": "exploratory_unreviewed" if exploratory else "human_review_required",
            "thresholds": cohort.get("decision_thresholds", THRESHOLDS), "schedule": schedule,
            "interpretation": "Exploratory comparison of these arms, not proof of global optimality"}
    plan["plan_sha256"] = digest(plan)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "plan.json", plan)
    print(f"Prepared {len(cases)} questions x {repeats} repeats x 3 arms = {len(schedule)} answers; no model calls.")
    print("Reference review: " + cohort["reference_review"]["status"])
    if exploratory:
        print("Exploratory collection only: reference review status is unchanged; expert validation is not claimed.")
    return plan


def load_plan(output):
    plan = read(output / "plan.json")
    expected = plan.pop("plan_sha256")
    if digest(plan) != expected or digest(plan["cohort"]) != plan["cohort_sha256"]:
        raise ValueError("Frozen plan changed; prepare a new run directory")
    plan["plan_sha256"] = expected
    validate_cohort(plan["cohort"])
    if plan["variants"] != {k: list(v) for k, v in VARIANTS.items()}:
        raise ValueError("Plan variants differ from this runner version")
    return plan


def append(path, row):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


class Meter:
    """Record SDK responses by deployment, including usage before parsing failures.

    Internal SDK retries are not separately visible. No prompts, endpoints or keys
    are logged here. Missing provider usage is explicitly retained as unknown.
    """
    def __init__(self, client, path, budget=None):
        self.client, self.path, self.task = client, path, None
        self.events = []
        self.budget = budget
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.chat_create))
        self.embeddings = SimpleNamespace(create=self.embedding_create)

    def call(self, kind, method, kwargs):
        row = {"review_id": self.task, "kind": kind, "deployment": kwargs.get("model")}
        if self.budget:
            self.budget.reserve(kind, kwargs)
        try:
            response = method(**kwargs)
        except Exception as exc:
            row.update(error_type=type(exc).__name__, usage=None)
            self.events.append(row)
            append(self.path, row)
            if self.budget:
                self.budget.settle(None)
            raise
        usage = getattr(response, "usage", None)
        row["model"] = getattr(response, "model", None)
        row["usage"] = ({k: getattr(usage, k, None) for k in
                         ("prompt_tokens", "completion_tokens", "total_tokens")} if usage else None)
        self.events.append(row)
        append(self.path, row)
        if self.budget:
            self.budget.settle(row["usage"])
        return response

    def chat_create(self, **kwargs):
        return self.call("chat", self.client.chat.completions.create, kwargs)

    def embedding_create(self, **kwargs):
        return self.call("embedding", self.client.embeddings.create, kwargs)


def collect(plan, output, assistant, meter=None, log=print):
    """Write each paid outcome immediately. An interrupted run is never a full result."""
    from regrag.evaluation import run_case
    cases = {c["id"]: c for c in plan["cohort"]["cases"]}
    for task in plan["schedule"]:
        assistant.max_linked_exceptions, enabled = VARIANTS[task["variant"]]
        auditor = getattr(assistant, "comparison_auditor", None)
        if enabled and auditor is None:
            raise ValueError("Audit arm needs an auditor")
        assistant.exception_auditor = auditor if enabled else None
        if meter:
            meter.task = task["review_id"]
        offset = len(meter.events) if meter else 0
        row = run_case(assistant, cases[task["case_id"]], False)
        row["sdk_calls"] = meter.events[offset:] if meter else None
        # Provider exception text can include a private endpoint. Keep only the type.
        if row.get("check") == "error":
            row.pop("error", None)
        append(output / "results.jsonl", {**task, "result": row})
        cost = f"; estimated PLN {meter.budget.spent:.4f}" if meter and meter.budget else ""
        log(f"{task['review_id']}: checkpoint saved{cost}")
        if meter and meter.budget and meter.budget.stopped:
            return False
    return True


def reference_policy(plan, exploratory):
    review = plan["cohort"]["reference_review"]
    approved = review["status"] == "approved" and review.get("reviewer") and review.get("reviewed_at")
    policy = plan.get("reference_policy", "human_review_required")
    if policy == "exploratory_unreviewed":
        if not exploratory:
            raise ValueError("This exploratory plan also requires run --exploratory")
    elif policy != "human_review_required" or exploratory:
        raise ValueError("Prepare a fresh plan with --exploratory; do not relabel an existing plan")
    elif not approved:
        raise ValueError("References and rubrics require named human approval before collection")
    return policy


def run(output, execute=False, max_answers=0, exploratory=False, max_pln=None,
        input_usd=.44, output_usd=1.76, usd_pln=4.0, tax=1.23):
    plan = load_plan(output)
    if not execute or max_answers < len(plan["schedule"]):
        raise ValueError("Paid collection requires --execute and --max-answers covering the full schedule")
    policy = reference_policy(plan, exploratory)
    if (output / "results.jsonl").exists() or (output / "runtime.json").exists():
        raise ValueError("Collection already started; preserve its evidence and prepare a new directory")
    revision = source_revision(ROOT)
    if not revision["commit"] or revision["dirty"] is not False:
        raise ValueError("Collection needs a clean committed checkout; put outputs under .local")
    # These imports/client creation occur only after explicit execution checks.
    from regrag.config import Settings
    from regrag.exception_audit import ExceptionAuditor
    from regrag.pipeline import build_assistant
    settings = replace(Settings.from_env(), exception_audit=False, verify_claims=True, claim_policy="strict",
                       log_questions=False, appinsights_connection_string="")
    if not settings.generation_enabled:
        raise ValueError("A configured chat model is required")
    budget = None
    if max_pln is not None:
        from regrag.trial_budget import TrialBudget
        if settings.backend != "local":
            raise ValueError("The spending guard covers local retrieval plus text chat, not Azure Search/embeddings")
        budget = TrialBudget(output / "budget.json", max_pln,
                             [settings.chat_deployment, settings.verifier_deployment or settings.chat_deployment],
                             input_usd, output_usd, usd_pln, tax)
    assistant = build_assistant(settings, log=lambda _: None)
    if not assistant.manifest or not assistant.manifest.get("corpus_sha256"):
        raise ValueError("A corpus manifest is required for a comparable run")
    if assistant.manifest["corpus_sha256"] != plan["cohort"]["corpus_sha256"]:
        raise ValueError("Corpus differs from reviewed reference snapshot; review and prepare again")
    runtime = {"utc": datetime.now(UTC).isoformat(), "source": revision, "plan_sha256": plan["plan_sha256"],
               "reference_policy": policy, "reference_review": plan["cohort"]["reference_review"],
               "claim_repair": settings.claim_repair,
               "backend": assistant.retriever.name, "corpus_sha256": assistant.manifest["corpus_sha256"],
               "chat": settings.chat_deployment,
               "verifier": settings.verifier_deployment or settings.chat_deployment,
               "embedding": settings.embedding_deployment if settings.backend == "azure" else None,
               "top_k": settings.top_k, "semantic_ranker": settings.semantic_ranker,
               "min_reranker_score": settings.min_reranker_score, "min_lexical_score": settings.min_lexical_score,
               "api_version": settings.openai_api_version,
               "spending_guard": budget.snapshot() if budget else None,
               "note": "Deployment model/version must be frozen externally; estimated spend is not an invoice cap."}
    write_json(output / "runtime.json", runtime)
    client = assistant.generator.client
    if budget:
        # Retries can hide paid attempts with missing usage. Stop and retain
        # unknown spend instead of allowing an SDK retry during a guarded run.
        client = client.with_options(max_retries=0)
        budget.save()
    meter = Meter(client, output / "usage.jsonl", budget)
    assistant.generator.client = assistant.verifier.client = meter
    if hasattr(assistant.retriever, "embedder"):
        assistant.retriever.embedder.client = meter
    assistant.comparison_auditor = ExceptionAuditor(meter, runtime["verifier"])
    completed = collect(plan, output, assistant, meter)
    if not completed:
        write_json(output / "interrupted.json", {"plan_sha256": plan["plan_sha256"],
                                                  "reason": budget.stopped, "budget": budget.snapshot()})
        raise RuntimeError("Trial stopped; checkpoints retained. " + budget.stopped)
    write_json(output / "complete.json", {"plan_sha256": plan["plan_sha256"],
                                         "results_sha256": digest(read_rows(output / "results.jsonl"))})


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def checked_results(plan, output):
    rows = read_rows(output / "results.jsonl")
    if not (output / "complete.json").exists():
        raise ValueError("Interrupted collection; no complete comparison may be reported")
    receipt = read(output / "complete.json")
    if receipt != {"plan_sha256": plan["plan_sha256"], "results_sha256": digest(rows)}:
        raise ValueError("Completed evidence changed")
    expected = {t["review_id"]: t for t in plan["schedule"]}
    if len(rows) != len(expected) or {r["review_id"] for r in rows} != set(expected):
        raise ValueError("Missing or duplicate outcomes")
    for row in rows:
        if any(row[k] != v for k, v in expected[row["review_id"]].items()):
            raise ValueError("Outcome does not match randomized schedule")
    return rows


def review_packet(output):
    plan = load_plan(output)
    rows = checked_results(plan, output)
    cases = {c["id"]: c for c in plan["cohort"]["cases"]}
    packet = []
    for row in sorted(rows, key=lambda x: x["review_id"]):
        case, result = cases[row["case_id"]], row["result"]
        def claims(key, result=result):
            return [{k: c.get(k) for k in ("statement", "quote", "unit_id", "citation")}
                    for c in result.get(key, [])]
        packet.append({"review_id": row["review_id"], "question": case["question"], "rubric": case["rubric"],
                       "references": case.get("references", []), "shown_claims": claims("claims"),
                       "draft_claims": claims("withheld_claims") or claims("claims"),
                       "technical_error": result.get("check") == "error"})
    # No variant, model verdict, audit findings, timing or repeat number in the packet.
    write_json(output / "review-packet.json", packet)
    with (output / "review.csv").open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({"review_id": r["review_id"]} for r in packet)


def yes(value):
    if value not in {"0", "1"}:
        raise ValueError("Human review values must be 0 or 1")
    return int(value)


def assessed(plan, rows, reviews):
    if len(reviews) != len(rows) or len({r["review_id"] for r in reviews}) != len(reviews):
        raise ValueError("Exactly one human review per outcome is required")
    by_id = {r["review_id"]: r for r in reviews}
    cases = {c["id"]: c for c in plan["cohort"]["cases"]}
    out = []
    for row in rows:
        human = by_id.get(row["review_id"])
        if not human or not human["reviewer"].strip():
            raise ValueError("Every outcome needs a named reviewer")
        result, case = row["result"], cases[row["case_id"]]
        h = {k: yes(human[k]) for k in FIELDS[2:-1]}
        shown = bool(result.get("claims"))
        draft = bool(result.get("withheld_claims") or result.get("claims"))
        error = result.get("check") == "error"
        control = case["stratum"] in {"outside_corpus", "unavailable_version"}
        if (h["shown_complete"] or h["shown_error"]) and not shown:
            raise ValueError("Empty shown answer cannot be complete or contain a shown claim error")
        if h["draft_complete"] and not draft:
            raise ValueError("No draft to mark complete")
        if h["shown_complete"] and h["shown_error"]:
            raise ValueError("Complete and correct answers cannot also have a material error")
        if h["correct_abstention"] and (shown or error or not control or result.get("status") != "insufficient_evidence"):
            raise ValueError("An error, withheld draft or empty answerable answer is not a correct control abstention")
        if case["stratum"] != "exception" and h["exception_correct"]:
            raise ValueError("Exception score applies only to exception cases")
        if h["exception_correct"] and not shown:
            raise ValueError("An exception must be expressed in a shown answer")
        if control and (h["shown_complete"] or h["draft_complete"]):
            raise ValueError("Controls require abstention rather than a substantive answer")
        if shown and h["shown_complete"] != h["draft_complete"]:
            raise ValueError("Shown and pre-audit draft are identical for this outcome")
        out.append({**row, "family": case["family"], "stratum": case["stratum"], **h,
                    "technical_error": int(error), "useful": h["correct_abstention"] if control else h["shown_complete"],
                    "false_block": int(result.get("status") == "review_required" and h["draft_complete"]),
                    "audit_eligible": int(bool(result.get("withheld_claims") or shown))})
    return out


def mean(values):
    return statistics.mean(values) if values else None


def percentile(values, p):
    values = sorted(values)
    return values[max(0, math.ceil(len(values) * p) - 1)] if values else None


def paired_interval(rows, metric, left="audited", right="linked", samples=5000):
    """Paired family-cluster bootstrap: keep repeats and related provisions together."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["family"]].append(row)
    rng = random.Random(20261211)
    families = sorted(groups)
    if len(families) < 2:
        return {"difference": None, "ci95": None, "clusters": len(families)}
    def difference(selected):
        return mean([r[metric] for r in selected if r["variant"] == left]) - mean(
            [r[metric] for r in selected if r["variant"] == right])
    observed = difference(rows)
    boot = []
    for _ in range(samples):
        selected = [r for f in rng.choices(families, k=len(families)) for r in groups[f]]
        boot.append(difference(selected))
    return {"difference": observed, "ci95": [percentile(boot, .025), percentile(boot, .975)],
            "clusters": len(families), "method": "paired family-cluster bootstrap, exploratory"}


def score(output, reviews_path):
    plan = load_plan(output)
    rows = checked_results(plan, output)
    with reviews_path.open(newline="", encoding="utf-8") as handle:
        reviews = list(csv.DictReader(handle))
    judged = assessed(plan, rows, reviews)
    summary = {}
    for arm in VARIANTS:
        selected = [r for r in judged if r["variant"] == arm]
        answerable = [r for r in selected if r["stratum"] in {"exception", "positive"}]
        exceptions = [r for r in selected if r["stratum"] == "exception"]
        controls = [r for r in selected if r not in answerable]
        eligible = [r for r in selected if r["audit_eligible"]]
        calls = [call for r in selected for call in r["result"].get("sdk_calls") or []]
        chat = [c for c in calls if c["kind"] == "chat"]
        unknown = sum(r["result"].get("sdk_calls") is None or any(
            c["kind"] == "chat" and (not c.get("usage") or any(c["usage"].get(k) is None for k in
                                    ("prompt_tokens", "completion_tokens", "total_tokens")))
            for c in r["result"].get("sdk_calls") or []) for r in selected)
        tokens = sum((c.get("usage") or {}).get("total_tokens") or 0 for c in chat)
        summary[arm] = {"outcomes": len(selected), "questions": len({r["case_id"] for r in selected}),
                        "complete_answer_rate": mean([r["shown_complete"] for r in answerable]),
                        "exception_correct_rate": mean([r["exception_correct"] for r in exceptions]),
                        "shown_error_rate_all": mean([r["shown_error"] for r in selected]),
                        "useful_outcome_rate": mean([r["useful"] for r in selected]),
                        "correct_abstention_rate": mean([r["correct_abstention"] for r in controls]),
                        "false_blocks": sum(r["false_block"] for r in eligible),
                        "withheld_incomplete_drafts": sum(
                            r["result"].get("status") == "review_required" and not r["draft_complete"]
                            for r in eligible),
                        "audit_eligible_drafts": len(eligible),
                        "false_block_rate": mean([r["false_block"] for r in eligible]),
                        "technical_errors": sum(r["technical_error"] for r in selected),
                        "sdk_chat_calls": len(chat),
                        "reported_embedding_tokens": sum(
                            (c.get("usage") or {}).get("total_tokens") or 0 for c in calls if c["kind"] == "embedding"),
                        "reported_chat_tokens": tokens, "unknown_usage_outcomes": unknown,
                        "latency_p50_ms": statistics.median(r["result"]["elapsed_ms"] for r in selected),
                        "latency_p95_ms": percentile([r["result"]["elapsed_ms"] for r in selected], .95)}
    answerable = [r for r in judged if r["stratum"] in {"exception", "positive"}]
    comparisons = {f"{a}-vs-{b}": {
        "complete_answer": paired_interval(answerable, "shown_complete", a, b),
        "shown_error": paired_interval(judged, "shown_error", a, b),
        "useful_outcome": paired_interval(judged, "useful", a, b)}
        for a, b in (("linked", "baseline"), ("audited", "linked"))}
    linked, audited = summary["linked"], summary["audited"]
    complete = comparisons["audited-vs-linked"]["complete_answer"]
    harm = comparisons["audited-vs-linked"]["shown_error"]
    useful = comparisons["audited-vs-linked"]["useful_outcome"]
    def ratio(a, b):
        return a / b if b else None
    token_ratio = ratio(audited["reported_chat_tokens"], linked["reported_chat_tokens"])
    latency_ratio = ratio(audited["latency_p95_ms"], linked["latency_p95_ms"])
    t = plan["thresholds"]
    # The auditor withholds drafts; it does not rewrite them. Its primary benefit
    # is lower exposed error, subject to retaining useful and complete responses.
    gates = {"error_reduction_point": harm["difference"] is not None
             and -harm["difference"] >= t["minimum_error_reduction"],
             "error_reduction_ci": harm["ci95"] is not None and harm["ci95"][1] < 0,
             "useful_noninferiority_ci": useful["ci95"] is not None
             and useful["ci95"][0] >= -t["maximum_useful_loss"],
             "complete_noninferiority_ci": complete["ci95"] is not None
             and complete["ci95"][0] >= -t["maximum_complete_loss"],
             "minimum_useful_rate": audited["useful_outcome_rate"] >= t["minimum_useful_rate"],
             "minimum_complete_rate": audited["complete_answer_rate"] is not None
             and audited["complete_answer_rate"] >= t["minimum_complete_rate"],
             "false_blocks_point_only": audited["false_block_rate"] is not None
             and audited["false_block_rate"] <= t["maximum_false_block_rate"],
             "token_ratio": token_ratio is not None and token_ratio <= t["maximum_token_ratio"]
             and not any(s["unknown_usage_outcomes"] for s in summary.values()),
             "latency_ratio_point_only": latency_ratio is not None and latency_ratio <= t["maximum_p95_latency_ratio"],
             "no_technical_errors": not any(s["technical_errors"] for s in summary.values())}
    report = {"status": "exploratory_criteria_met" if all(gates.values()) else "inconclusive_or_tradeoff",
              "reference_policy": plan.get("reference_policy", "human_review_required"),
              "reference_review": plan["cohort"]["reference_review"],
              "plan_sha256": plan["plan_sha256"], "review_sha256": digest(reviews),
              "summary": summary, "comparisons": comparisons, "audit_gates": gates,
              "chat_token_ratio_audited_vs_linked": token_ratio, "p95_ratio_audited_vs_linked": latency_ratio,
              "actual_pln_cost": None, "global_optimality": "not_established",
              "limits": ["AI-authored exploratory set; human approval does not make it an independent holdout",
                         "Repeated answers and shared source families are not independent questions",
                         "No multiplicity correction; p95 and false-block gates use point estimates",
                         "SDK meter contains deployment usage; embeddings/infrastructure are outside chat token ratio",
                         "All-blocking cannot pass the absolute useful/complete response floors"]}
    write_json(output / "comparison.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="Offline: freeze questions, rubrics, thresholds and order")
    prep.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    prep.add_argument("--output", type=Path, required=True)
    prep.add_argument("--repeats", type=int, default=3)
    prep.add_argument("--seed", type=int, default=20261211)
    prep.add_argument("--exploratory", action="store_true",
                      help="Freeze unreviewed-reference collection without claiming approval")
    live = commands.add_parser("run", help="Paid: execute an approved plan or explicit exploratory plan")
    live.add_argument("--output", type=Path, required=True)
    live.add_argument("--execute", action="store_true")
    live.add_argument("--max-answers", type=int, default=0)
    live.add_argument("--exploratory", action="store_true", help="Explicitly execute an exploratory-reference plan")
    live.add_argument("--max-pln", type=float, default=None, help="Guard estimated chat spend; local retrieval only")
    live.add_argument("--input-usd", type=float, default=.44, help="USD per million input tokens; verify deployment price")
    live.add_argument("--output-usd", type=float, default=1.76,
                      help="USD per million output tokens; verify deployment price")
    live.add_argument("--usd-pln", type=float, default=4.0, help="Conservative USD/PLN conversion assumption")
    live.add_argument("--tax", type=float, default=1.23, help="Tax multiplier assumption")
    packet = commands.add_parser("review", help="Offline: prepare masked human review packet")
    packet.add_argument("--output", type=Path, required=True)
    scoring = commands.add_parser("score", help="Offline: score a completed, fully human-reviewed comparison")
    scoring.add_argument("--output", type=Path, required=True)
    scoring.add_argument("--reviews", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            prepare(args.cases, args.output, args.repeats, args.seed, args.exploratory)
        elif args.command == "run":
            run(args.output, args.execute, args.max_answers, args.exploratory, args.max_pln,
                args.input_usd, args.output_usd, args.usd_pln, args.tax)
        elif args.command == "review":
            review_packet(args.output)
        else:
            print(json.dumps(score(args.output, args.reviews), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.exit(1, f"Failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
