"""Read-only deployment checks before spending tokens on the Azure acceptance run."""
import json
import os
import subprocess
import time

import requests

from regrag.run_evidence import executable, write_json

# Container Apps job execution states that will not turn into Succeeded.
FAILED_STATES = {"Failed", "Stopped", "Canceled", "Cancelled", "Degraded"}


def wait_for_ingest(seconds: int, output, run=subprocess.run, clock=time.monotonic, sleep=time.sleep) -> dict:
    group, job = os.getenv("AZURE_RESOURCE_GROUP"), os.getenv("INGEST_JOB_NAME")
    if not group or not job:
        raise ValueError("Waiting for ingest needs AZURE_RESOURCE_GROUP and INGEST_JOB_NAME from azd")
    deadline, selected = clock() + seconds, None
    while True:
        response = run([executable("az"), "containerapp", "job", "execution", "list", "--name", job,
                        "--resource-group", group, "--output", "json", "--only-show-errors"],
                       check=True, capture_output=True, text=True, timeout=60)
        executions = json.loads(response.stdout)
        if selected is None and executions:
            selected = max(executions, key=lambda e: e.get("properties", {}).get("startTime", ""))["name"]
        execution = next((e for e in executions if e["name"] == selected), None)
        state = (execution or {}).get("properties", {}).get("status", "NotStarted")
        # Save only non-secret fields, not the execution template/environment.
        snapshot = {"resource_group": group, "job": job, "execution": selected, "status": state}
        properties = (execution or {}).get("properties", {})
        snapshot["start_time"] = properties.get("startTime")
        snapshot["images"] = [container.get("image") for container in
                              properties.get("template", {}).get("containers", [])]
        write_json(output / "ingest-execution.json", snapshot)
        if state == "Succeeded":
            return snapshot
        if state in FAILED_STATES:
            raise RuntimeError(f"Ingest {selected} ended with {state}; no chat calls made")
        remaining = deadline - clock()
        if remaining <= 0:
            raise RuntimeError(f"Ingest {selected or job} did not succeed within {seconds}s")
        sleep(min(15, remaining))


def deployment_checks(settings, url, revision, output, wait_seconds=0, get=None) -> list[dict]:
    """The web image must identify the same clean commit as the CLI checkout."""
    checks = []
    get = get or requests.get

    def check(name, passed, detail):
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    check("Azure backend selected", settings.backend == "azure", settings.backend)
    check("Model verification with strict policy", settings.verify_claims and settings.claim_policy == "strict",
          f"verify={settings.verify_claims}, policy={settings.claim_policy}")
    check("Clean source checkout with recorded commit", revision["commit"] and revision["dirty"] is False, revision)
    check("Deployed web endpoint configured", bool(url), url)
    if not all(row["passed"] for row in checks):
        return checks
    if wait_seconds:
        wait_for_ingest(wait_seconds, output)
    response = get(url.rstrip("/") + "/api/info", timeout=60)
    response.raise_for_status()
    info = response.json()
    # /api/info contains public corpus and runtime metadata, no credentials.
    write_json(output / "deployed-info.json", info)
    check("Deployed image matches CLI commit", info.get("application_commit") == revision["commit"],
          info.get("application_commit"))
    check("Web uses Azure Search, model verification and strict policy",
          info.get("backend") == "azure-ai-search-hybrid" and info.get("verification") == "model"
          and info.get("claim_policy") == "strict" and info.get("generation") is True, info.get("backend"))
    check("Web and CLI exception audit settings match",
          info.get("exception_audit_enabled", False) == settings.exception_audit,
          info.get("exception_audit_enabled", False))
    check("Web and CLI claim repair settings match",
          info.get("claim_repair_enabled") is settings.claim_repair, info.get("claim_repair_enabled"))
    models = info.get("models", {})
    check("Web and CLI model deployments match", models.get("chat") == settings.chat_deployment
          and models.get("verifier") == (settings.verifier_deployment or settings.chat_deployment), models)
    runtime = info.get("runtime", {})
    expected = {"search_endpoint": settings.search_endpoint, "search_alias": settings.search_alias,
                "openai_endpoint": settings.openai_endpoint, "embedding": settings.embedding_deployment,
                "embedding_dimensions": settings.embedding_dimensions, "top_k": settings.top_k,
                "semantic_ranker": settings.semantic_ranker, "min_reranker_score": settings.min_reranker_score}
    check("Web and CLI retrieval settings match", runtime == expected, runtime)
    check("Web and CLI exception limits match", info.get("max_linked_exceptions") == settings.max_linked_exceptions > 0,
          info.get("max_linked_exceptions"))
    return checks
