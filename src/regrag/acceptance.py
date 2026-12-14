"""v3 acceptance run against real models: one command, evidence written to one folder.

`regrag acceptance` checks that the deployed corpus carries exception links, then
runs, with Azure OpenAI generation and verification:

* eval/exceptions.json with linking on and off (v3 ablation), same questions;
* eval/pilot.json and eval/ai-guidance.json, to compare citations and abstentions
  with v2;
* optionally one question through the deployed web API.

It works with either backend: Azure AI Search (`REGRAG_BACKEND=azure`) or the local
corpus with an existing Azure OpenAI deployment. Every run writes the usual JSON and
Markdown reports (with the manual-review column) plus `acceptance-summary.md` and
`acceptance-summary.json`. The exit code is 1 when a required criterion fails; the
model's answers still need the manual review the reports are built for.
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from regrag.run_evidence import executable, seal, source_revision, write_json

EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"
LINK_PROBES = {
    # unit -> units that must be in its exception_to (AI Act Article 53(2))
    "AI_ACT-art-53-par-2": ["AI_ACT-art-53-par-1-pt-a", "AI_ACT-art-53-par-1-pt-b"],
}
SCOPE_PROBES = {
    # unit -> units that must be in its exceptions (declared GPAI scope link)
    "GPAI_TRANSPARENCY-page-5-part-1": ["AI_ACT-art-53-par-2"],
}
SMOKE_QUESTION = ("Under the AI Act, what technical documentation must providers of general-purpose AI models "
                  "prepare for the AI Office and for downstream providers?")
# v2 reference (evidence/azure-full-evaluation-2026-11-25.md): 18/18 cited, 4/4 abstentions.
V2_REFERENCE = {"pilot": {"cited": "8/8", "abstained": "2/2"}, "guidance": {"cited": "10/10", "abstained": "2/2"}}


DEPLOYED_PREFIXES = ("REGRAG_", "AZURE_SEARCH_", "AZURE_OPENAI_", "AZURE_STORAGE_")
DEPLOYED_KEYS = {"WEB_URL", "INGEST_JOB_NAME", "AZURE_RESOURCE_GROUP"}
# Local-only settings that the CLI keeps from the terminal in live mode.
LOCAL_ONLY_KEYS = {"REGRAG_LOCAL_DIR"}


def _deployed_setting(key: str) -> bool:
    return key.startswith(DEPLOYED_PREFIXES) or key in DEPLOYED_KEYS


def load_azd_env(run=subprocess.run, prefer_azd: bool = False, log=None) -> dict[str, str]:
    """Load azd values; live validation prefers deployed application settings over stale exports.

    With `prefer_azd`, the CLI must mirror the deployed web app: azd values replace
    terminal exports, and application settings that azd does not provide are removed
    from this process (for example `AZURE_OPENAI_API_KEY` or `REGRAG_TOP_K` left over
    from a local run). The lab template accepts Entra ID only, so a stale key would
    make every model call fail. Only the names of removed variables are reported.
    """
    output = run([executable("azd"), "env", "get-values"], capture_output=True, text=True, check=True).stdout
    values = {}
    for line in output.splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, raw = line.split("=", 1)
        parts = shlex.split(raw) if raw.strip() else [""]
        values[key.strip()] = parts[0] if parts else ""
    for key, value in values.items():
        if prefer_azd and _deployed_setting(key):
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)
    if prefer_azd:
        stale = sorted(key for key in os.environ
                       if _deployed_setting(key) and key not in values and key not in LOCAL_ONLY_KEYS)
        for key in stale:
            del os.environ[key]
        if stale and log:
            log("Ignoring terminal settings not used by the deployed app: " + ", ".join(stale))
    return values


def preflight(assistant) -> list[dict]:
    """Check v3 links before chat calls. Azure retrieval uses a query embedding."""
    checks = []
    fetch = getattr(assistant.retriever, "fetch", None)
    if fetch is None:
        return [{"name": "exception links in the index", "passed": False,
                 "detail": "the retriever cannot look units up by ID"}]
    for probes, field, name in ((LINK_PROBES, "exception_to", "AI Act 53(2) linked to 53(1)(a), (b)"),
                                (SCOPE_PROBES, "exceptions", "GPAI Transparency linked to AI Act 53(2)")):
        for uid, required in probes.items():
            try:
                found = fetch([uid])
            except Exception as exc:  # a pre-v3 index rejects the new fields
                checks.append({"name": name, "passed": False,
                               "detail": f"lookup failed ({type(exc).__name__}): the index behind the alias "
                                         "probably predates schema v3; run the ingest job first"})
                continue
            links = (found[0].get(field) or []) if found else None
            passed = links is not None and all(r in links for r in required)
            checks.append({"name": name, "passed": passed,
                           "detail": "unit not found" if links is None else f"{field}: {links[:4]}"})
    if not all(c["passed"] for c in checks):
        checks.append({"name": "retrieval brings AI Act 53(2) for the 53(1) question", "passed": False,
                       "detail": "skipped: exception-link checks failed; no query embedding requested"})
        return checks
    evidence = assistant.retrieve(SMOKE_QUESTION)
    added = [u["id"] for u in evidence if u.get("retrieval") == "linked_exception"]
    retrieved = any(u["id"] == "AI_ACT-art-53-par-2" for u in evidence)
    checks.append({"name": "retrieval brings AI Act 53(2) for the 53(1) question", "passed": retrieved,
                   "detail": f"search {len(evidence) - len(added)}, linked {added}"})
    return checks


def _share(value: str) -> tuple[int, int]:
    """'6/8' -> (6, 8); 'n/a' or anything else -> (0, 0)."""
    match = re.fullmatch(r"(\d+)/(\d+)", value) if isinstance(value, str) else None
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


def run_suite(assistant, output: Path, log=print) -> dict:
    from regrag.evaluation import load_cases, run
    runs = {}
    plan = [("exceptions-linking-on", "exceptions.json", None),
            ("exceptions-linking-off", "exceptions.json", 0),
            ("pilot", "pilot.json", None),
            ("guidance", "ai-guidance.json", None)]
    for name, cases_file, linked in plan:
        previous = assistant.max_linked_exceptions
        if linked is not None:
            assistant.max_linked_exceptions = linked
        try:
            log(f"== {name} ({cases_file})")
            report, _ = run(assistant, load_cases(EVAL_DIR / cases_file), False, output / name, log=log,
                            fail_on="none")
        finally:
            assistant.max_linked_exceptions = previous
        runs[name] = {"summary": report["summary"], "files": report["files"],
                      "case_ids": [case["id"] for case in report["cases"]]}
        write_json(output / "suite-progress.json", runs)
    return runs


def web_smoke(url: str, post=None, output: Path | None = None, require_audit: bool = False) -> dict:
    import requests
    post = post or requests.post
    try:
        response = post(url.rstrip("/") + "/api/ask", json={"question": SMOKE_QUESTION}, timeout=120)
        body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        if output is not None:
            write_json(output / "web-response.json", body)
    except Exception as exc:
        return {"passed": False, "detail": f"{type(exc).__name__}: {exc}"[:300]}
    check = body.get("exception_check") or {}
    has_exception = any(e.get("id") == "AI_ACT-art-53-par-2" and e.get("text") for e in body.get("evidence", []))
    passed = (response.status_code == 200 and body.get("status") == "answered" and bool(body.get("claims"))
              and has_exception and check.get("status") in {"complete", "incomplete"}
              and (not require_audit or (body.get("exception_audit") or {}).get("status") == "no_omission_found"))
    return {"passed": passed, "status_code": response.status_code, "status": body.get("status"),
            "exception_check": check.get("status"),
            "missing": [m.get("citation") for m in check.get("missing", [])],
            "linked_in_evidence": [e["id"] for e in body.get("evidence", []) if e.get("retrieval") == "linked_exception"]}


def criteria(checks: list[dict], runs: dict, web: dict | None) -> list[dict]:
    rows = [{"criterion": f"Preflight: {c['name']}", "required": True, "passed": c["passed"], "detail": c["detail"]}
            for c in checks]
    errors = {name: r["summary"]["checks"].get("error", 0) for name, r in runs.items()}
    rows.append({"criterion": "No technical errors in any run", "required": True,
                 "passed": not any(errors.values()), "detail": str(errors)})
    for name, filename in (("exceptions-linking-on", "exceptions.json"), ("exceptions-linking-off", "exceptions.json"),
                           ("pilot", "pilot.json"), ("guidance", "ai-guidance.json")):
        expected_ids = [case["id"] for case in json.loads((EVAL_DIR / filename).read_text(encoding="utf-8"))]
        actual = runs.get(name, {}).get("case_ids", [])
        rows.append({"criterion": f"{name}: complete case cohort", "required": True,
                     "passed": sorted(actual) == sorted(expected_ids),
                     "detail": f"{len(actual)}/{len(expected_ids)} cases"})
    on_summary = runs.get("exceptions-linking-on", {}).get("summary", {})
    on = on_summary.get("exceptions", {})
    done, total = _share(on.get("retrieved"))
    expected = on.get("expected", total)
    rows.append({"criterion": "Linking on: every expected exception reaches the model", "required": True,
                 "passed": total > 0 and done == total == expected, "detail": on.get("retrieved")})
    done, total = _share(on.get("cited_or_shown_to_reader"))
    rows.append({"criterion": "Linking on: every expected exception is cited or shown to the reader",
                 "required": True, "passed": total > 0 and done == total == expected,
                 "detail": f"{on.get('cited_or_shown_to_reader')} (all units cited: {on.get('cited_in_answer')})"})
    done, total = _share(on_summary.get("expected_article_cited"))
    rows.append({"criterion": "Linking on: every answerable exception case has an answer citing its expected source",
                 "required": True,
                 "passed": total > 0 and done == total
                           and not on_summary.get("checks", {}).get("expected_answer_missing", 0),
                 "detail": on_summary.get("expected_article_cited")})
    off = runs.get("exceptions-linking-off", {}).get("summary", {}).get("exceptions", {})
    rows.append({"criterion": "Comparison: linking off (v3 ablation) on the same questions", "required": False,
                 "passed": None, "detail": f"retrieved {off.get('retrieved')}, fully cited {off.get('cited_in_answer')}, "
                                           f"cited or shown {off.get('cited_or_shown_to_reader')}"})
    for name in ("pilot", "guidance"):
        summary = runs.get(name, {}).get("summary", {})
        cited, abstained = summary.get("expected_article_cited"), summary.get("correct_abstentions")
        reference = V2_REFERENCE[name]
        no_worse = (cited == reference["cited"] and abstained == reference["abstained"]
                    and not summary.get("checks", {}).get("expected_answer_missing", 0))
        rows.append({"criterion": f"{name}: citations and abstentions no worse than v2", "required": True,
                     "passed": no_worse, "detail": f"cited {cited} (v2 {reference['cited']}), "
                                                   f"abstained {abstained} (v2 {reference['abstained']})"})
    if web is not None:
        rows.append({"criterion": "Web API answers and returns exception_check", "required": True,
                     "passed": web["passed"], "detail": json.dumps({k: v for k, v in web.items() if k != "passed"})})
    return rows


def markdown(settings_info: dict, rows: list[dict], runs: dict) -> str:
    lines = [f"# v3 acceptance run {settings_info['utc'][:16]} UTC", "",
             f"Backend: {settings_info['backend']}; chat: {settings_info['chat']}; verifier: {settings_info['verifier']}; "
             f"linked exceptions per question: {settings_info['max_linked_exceptions']}; "
             f"corpus: {settings_info['corpus'] or '-'}.", "",
             "| Criterion | Required | Result | Detail |", "| --- | --- | --- | --- |"]
    for row in rows:
        result = "info" if row["passed"] is None else ("pass" if row["passed"] else "FAIL")
        detail = str(row["detail"]).replace("|", "\\|")
        lines.append(f"| {row['criterion']} | {'yes' if row['required'] else 'no'} | {result} | {detail} |")
    lines += ["", "| Run | Expected source cited | Abstentions | Exceptions retrieved | "
              "Any unit cited | All units cited | Cited or shown | "
              "Answers with incomplete linked citations | Claims shown | Tokens |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, run in runs.items():
        s = run["summary"]
        e = s.get("exceptions", {})
        v = s.get("verification") if isinstance(s.get("verification"), dict) else {}
        lines.append(f"| {name} | {s.get('expected_article_cited')} | {s.get('correct_abstentions')} | "
                     f"{e.get('retrieved')} | {e.get('any_unit_cited', 'n/a')} | "
                     f"{e.get('cited_in_answer')} | {e.get('cited_or_shown_to_reader')} | "
                     f"{e.get('answers_with_unstated_linked_exceptions')} | {v.get('claims_shown', '-')} | "
                     f"{s.get('tokens', {}).get('total_tokens', '-')} |")
    lines += ["", "Reports with every claim, its quotation and a manual-review column:", ""]
    for name, run in runs.items():
        lines += [f"- {name}: " + ", ".join(Path(f).name for f in run["files"])]
    lines += ["", "Model labels are not a fidelity review: fill in the manual column before quoting results."]
    return "\n".join(lines) + "\n"


def main(settings, output: Path | None = None, web_url: str | None = None, log=print,
         azure_live: bool = False, wait_ingest: int = 0) -> int:
    from regrag.pipeline import build_assistant
    if not settings.generation_enabled:
        raise ValueError("The acceptance run needs AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_CHAT_DEPLOYMENT")
    now = datetime.now(UTC)
    output = output or settings.local_dir / f"acceptance-{now:%Y%m%dT%H%M%S%fZ}"
    if (output.exists() and any(output.iterdir())) or output.with_name(output.name + ".zip").exists():
        raise ValueError(f"Evidence already exists at {output}; choose a new output directory")
    output.mkdir(parents=True, exist_ok=True)
    revision = source_revision(EVAL_DIR.parent)
    info = {"utc": now.isoformat(), "backend": settings.backend, "chat": settings.chat_deployment,
            "verifier": settings.verifier_deployment or settings.chat_deployment,
            "max_linked_exceptions": settings.max_linked_exceptions, "corpus": None,
            "source": revision, "azure_live": azure_live,
            "settings": {"search_endpoint": settings.search_endpoint, "search_alias": settings.search_alias,
                         "openai_endpoint": settings.openai_endpoint, "embedding": settings.embedding_deployment,
                         "embedding_dimensions": settings.embedding_dimensions, "top_k": settings.top_k,
                         "semantic_ranker": settings.semantic_ranker, "min_reranker_score": settings.min_reranker_score,
                         "min_lexical_score": settings.min_lexical_score, "claim_policy": settings.claim_policy,
                         "verify_claims": settings.verify_claims, "exception_audit": settings.exception_audit,
                         "claim_repair": settings.claim_repair},
            "case_files": {name: hashlib.sha256((EVAL_DIR / name).read_bytes()).hexdigest()
                           for name in ("exceptions.json", "pilot.json", "ai-guidance.json")},
            "state": "started"}
    write_json(output / "run-metadata.json", info)
    (output / "application-commit.txt").write_text((revision["commit"] or "unknown") + "\n", encoding="utf-8")
    checks, runs, web = [], {}, None
    try:
        checks.append({"name": "Strict model verification enabled", "passed": settings.verify_claims
                       and settings.claim_policy == "strict", "detail": settings.claim_policy})
        if azure_live:
            from regrag.azure_acceptance import deployment_checks
            checks.extend(deployment_checks(settings, web_url, revision, output, wait_ingest))
        if all(c["passed"] for c in checks):
            assistant = build_assistant(settings, log=log)
            info.update(backend=assistant.retriever.name, corpus=(assistant.manifest or {}).get("corpus_sha256"))
            if azure_live:
                checks.append({"name": "CLI retriever is Azure Search", "passed": assistant.retriever.name
                               == "azure-ai-search-hybrid", "detail": assistant.retriever.name})
                deployed = json.loads((output / "deployed-info.json").read_text(encoding="utf-8"))
                checks.append({"name": "Web and CLI corpus snapshots match", "passed": bool(info["corpus"])
                               and deployed.get("corpus", {}).get("corpus_sha256") == info["corpus"],
                               "detail": info["corpus"]})
            if all(c["passed"] for c in checks):
                checks.extend(preflight(assistant))
        for check in checks:
            log(f"preflight: {'ok  ' if check['passed'] else 'FAIL'} {check['name']}: {check['detail']}")
        if not all(c["passed"] for c in checks):
            info["state"] = "preflight_failed"
            log("Preflight failed; no generation or verification calls were made.")
            return 1
        log(f"Backend {info['backend']}, chat {info['chat']}, verifier {info['verifier']}; writing to {output}")
        runs = run_suite(assistant, output, log)
        web = web_smoke(web_url, output=output, require_audit=settings.exception_audit) if web_url else None
        rows = criteria(checks, runs, web)
        failed = [r["criterion"] for r in rows if r["required"] and not r["passed"]]
        info["state"] = "failed" if failed else "passed"
        log("Required criteria failed: " + "; ".join(failed) if failed else "All required criteria passed.")
        return int(bool(failed))
    except Exception as exc:
        info.update(state="error", error=type(exc).__name__)
        checks.append({"name": "Acceptance execution completed", "passed": False, "detail": type(exc).__name__})
        log(f"Acceptance stopped: {type(exc).__name__}: {exc}")
        return 1
    finally:
        if info["state"] == "started":
            info["state"] = "interrupted"
            checks.append({"name": "Acceptance execution completed", "passed": False, "detail": "interrupted"})
        progress = output / "suite-progress.json"
        if not runs and progress.exists():
            runs = json.loads(progress.read_text(encoding="utf-8"))
        rows = criteria(checks, runs, web)
        write_json(output / "acceptance-summary.json", {"info": info, "criteria": rows, "runs": runs, "web": web})
        (output / "acceptance-summary.md").write_text(markdown(info, rows, runs), encoding="utf-8")
        write_json(output / "run-metadata.json", info)
        log(f"Evidence archive: {seal(output)}")

