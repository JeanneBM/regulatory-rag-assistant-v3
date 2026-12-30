"""Command line: regrag ingest | ask | serve | eval | gate | guard-scan | stats | acceptance | retest."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import requests

from regrag.config import Settings
from regrag.sources import all_sources

DEFAULT_CASES = Path(__file__).resolve().parents[2] / "eval" / "pilot.json"
EVAL_DIR = DEFAULT_CASES.parent
GATE_CASES = [EVAL_DIR / "pilot.json", EVAL_DIR / "ai-guidance.json"]
GATE_BASELINE = EVAL_DIR / "gate-baseline.json"


def _ingest(settings: Settings, target: str) -> dict:
    from regrag import azure_clients
    from regrag.ingest import run_ingest
    if target == "local":
        from regrag.storage import LocalCorpusStore
        return run_ingest(LocalCorpusStore(settings.local_dir))
    from regrag.embeddings import AzureEmbedder
    from regrag.search_index import SearchPublisher
    from regrag.storage import BlobCorpusStore
    missing = [n for n, v in {"AZURE_STORAGE_ACCOUNT_URL": settings.storage_account_url,
                              "AZURE_SEARCH_ENDPOINT": settings.search_endpoint,
                              "AZURE_OPENAI_ENDPOINT": settings.openai_endpoint,
                              "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": settings.embedding_deployment}.items() if not v]
    if missing:
        raise ValueError("Azure ingest needs " + ", ".join(missing))
    embedder = AzureEmbedder(azure_clients.openai_client(settings), settings.embedding_deployment,
                             settings.embedding_dimensions)
    publisher = SearchPublisher(azure_clients.search_index_client(settings), embedder,
                                alias=settings.search_alias, prefix=settings.search_index_prefix,
                                dimensions=settings.embedding_dimensions,
                                semantic=settings.semantic_ranker)
    return run_ingest(BlobCorpusStore(azure_clients.blob_container(settings)), publisher)


def _local_units(settings: Settings) -> list[dict]:
    from regrag.ingest import ensure_local_corpus
    from regrag.storage import LocalCorpusStore
    return ensure_local_corpus(LocalCorpusStore(settings.local_dir), log=lambda m: print(m, file=sys.stderr))[1]


def _gate_or_scan(settings: Settings, args) -> int:
    # Validate the gate before downloading the corpus or doing any retrieval.
    baseline = None
    if args.command == "gate":
        from regrag import gate
        if not args.baseline.exists() and not args.update_baseline:
            raise ValueError(f"Gate baseline does not exist: {args.baseline}. "
                             "Use --update-baseline only to deliberately create one.")
        if args.baseline.exists():
            baseline = gate.load_baseline(args.baseline)
    units = _local_units(settings)
    if args.command == "guard-scan":
        from regrag.guard import scan_corpus
        flagged = scan_corpus(units)
        print(json.dumps({"scanned": len(units), "flagged": flagged}, ensure_ascii=False, indent=2))
        return 0
    from regrag import gate
    from regrag.retrieval import LocalRetriever
    cases = gate.load_all(args.cases)
    result = gate.measure(LocalRetriever(units, min_score=settings.min_lexical_score, top_k=settings.top_k), cases)
    comparison = gate.compare_strategies(units, cases, settings.top_k) if args.compare else None
    if args.update_baseline:
        baseline = gate.updated_baseline(result, baseline)
        args.baseline.write_text(json.dumps(baseline, indent=2) + "\n",
                                 encoding="utf-8")
        baseline = gate.load_baseline(args.baseline)
        print(f"Baseline updated: {args.baseline}", file=sys.stderr)
    rows = gate.check(result, baseline)
    report = gate.markdown(result, rows, comparison)
    print(report)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    return 1 if rows and not all(row["passed"] for row in rows) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="regrag", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Import the acts from the EU Publications Office")
    ingest.add_argument("--target", choices=["local", "azure"], default="local")
    ask = commands.add_parser("ask", help="Ask one question")
    ask.add_argument("question")
    ask.add_argument("--act", choices=list(all_sources()))
    serve = commands.add_parser("serve", help="Run the web UI and API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    evaluate = commands.add_parser("eval", help="Run the pilot question set")
    evaluate.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    evaluate.add_argument("--retrieval-only", action="store_true", help="Skip all model calls")
    evaluate.add_argument("--output", type=Path, default=None)
    evaluate.add_argument("--fail-on", choices=["any", "exceptions", "none"], default="any",
                          help="Exit 1 on any failed check (default), only on expected exceptions not "
                               "retrieved, or never (comparison runs)")
    gate = commands.add_parser("gate", help="Offline retrieval quality gate against a baseline")
    gate.add_argument("--cases", type=Path, nargs="+", default=GATE_CASES)
    gate.add_argument("--baseline", type=Path, default=GATE_BASELINE)
    gate.add_argument("--compare", action="store_true", help="Also compare TF-IDF, BM25 and RRF fusion")
    gate.add_argument("--update-baseline", action="store_true", help="Record measured values as the new floors")
    gate.add_argument("--report", type=Path, default=None, help="Write the Markdown report here")
    commands.add_parser("guard-scan", help="List corpus units flagged by the prompt-injection rules")
    commands.add_parser("stats", help="Print structural statistics of the local corpus")
    acceptance = commands.add_parser(
        "acceptance", help="v3 acceptance run with real models: exception cases (linking on and off), "
                           "pilot and guidance, optional web smoke; writes acceptance-summary.md")
    acceptance.add_argument("--azd-env", action="store_true",
                            help="Load settings from the current azd environment (`azd env get-values`)")
    acceptance.add_argument("--web-url", default=None,
                            help="Also ask one question through this deployed web app (default with --azd-env: WEB_URL)")
    acceptance.add_argument("--no-web", action="store_true", help="Skip the web API smoke question")
    acceptance.add_argument("--azure-live", action="store_true",
                            help="Require Azure Search, the same deployed commit and a web smoke; azd settings win")
    acceptance.add_argument("--wait-ingest", type=int, default=0, metavar="SECONDS",
                            help="With --azure-live, wait for the latest Azure import before testing")
    acceptance.add_argument("--output", type=Path, default=None)
    retest = commands.add_parser(
        "retest", help="Four-question retest on the current corpus. Free check by default; --execute is paid")
    retest.add_argument("--execute", action="store_true", help="PAID: send the questions to the configured model")
    retest.add_argument("--cases", type=Path, default=EVAL_DIR / "ai-act-2026-retest.json")
    retest.add_argument("--repeats", type=int, default=3)
    retest.add_argument("--max-pln", type=float, default=2.0, help="Stop before the estimated spend exceeds this")
    retest.add_argument("--input-usd", type=float, default=.44, help="USD per million input tokens; verify the price")
    retest.add_argument("--output-usd", type=float, default=1.76, help="USD per million output tokens; verify the price")
    retest.add_argument("--usd-pln", type=float, default=4.0, help="Conservative USD/PLN rate")
    retest.add_argument("--tax", type=float, default=1.23, help="Tax multiplier")
    retest.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        if args.command == "acceptance" and args.azd_env:
            from regrag.acceptance import load_azd_env
            load_azd_env(prefer_azd=args.azure_live, log=lambda m: print(m, file=sys.stderr, flush=True))
        if args.command == "acceptance":
            if args.azure_live and (not args.azd_env or args.no_web):
                raise ValueError("--azure-live requires --azd-env and the web smoke (omit --no-web)")
            if args.wait_ingest < 0 or (args.wait_ingest and not args.azure_live):
                raise ValueError("--wait-ingest needs --azure-live and a nonnegative timeout")
        settings = Settings.from_env()
        if args.command == "ingest":
            from regrag.telemetry import configure
            configure(settings)
            manifest = _ingest(settings, args.target)
            print(json.dumps({k: manifest[k] for k in ("corpus_sha256", "units", "fetched_at")}
                             | {"search": manifest.get("search")}, indent=2))
        elif args.command == "ask":
            from regrag.pipeline import build_assistant
            result = build_assistant(settings, log=lambda m: print(m, file=sys.stderr)).ask(
                args.question, args.act)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "serve":
            import uvicorn

            from regrag.api import create_app
            uvicorn.run(create_app(settings), host=args.host, port=args.port,
                        proxy_headers=False, server_header=False)
        elif args.command == "eval":
            from regrag.evaluation import load_cases, run
            from regrag.pipeline import build_assistant
            assistant = build_assistant(settings)
            if not args.retrieval_only and assistant.generator is None:
                raise ValueError("Full evaluation needs AZURE_OPENAI_ENDPOINT and "
                                 "AZURE_OPENAI_CHAT_DEPLOYMENT (or use --retrieval-only)")
            report, code = run(assistant, load_cases(args.cases), args.retrieval_only,
                               args.output or settings.local_dir / "eval", fail_on=args.fail_on)
            print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
            print("Reports: " + ", ".join(report["files"]))
            return code
        elif args.command in {"gate", "guard-scan"}:
            return _gate_or_scan(settings, args)
        elif args.command == "acceptance":
            from regrag import acceptance as acceptance_run
            web_url = None if args.no_web else (args.web_url or (os.getenv("WEB_URL") if args.azd_env else None))
            return acceptance_run.main(settings, args.output, web_url,
                                       log=lambda m: print(m, file=sys.stderr, flush=True),
                                       azure_live=args.azure_live, wait_ingest=args.wait_ingest)
        elif args.command == "retest":
            from regrag import retest as retest_run
            return retest_run.main(settings, args, log=lambda m: print(m, flush=True))
        elif args.command == "stats":
            from regrag.parser import corpus_stats
            from regrag.storage import LocalCorpusStore
            active = LocalCorpusStore(settings.local_dir).active()
            if not active:
                raise ValueError("No local corpus; run `regrag ingest` first")
            print(json.dumps({"manifest": active[0], "stats": corpus_stats(active[1])}, indent=2))
    except (OSError, ValueError, RuntimeError, requests.RequestException, subprocess.CalledProcessError) as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

