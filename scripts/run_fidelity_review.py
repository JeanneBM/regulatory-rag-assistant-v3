"""Freeze new questions, run the real assistant once, and export a human review packet.

No infrastructure is provisioned. Model calls use the existing environment settings.
--prepare-only exports questions and source context without claiming any answer result.
"""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from regrag.config import Settings
from regrag.evaluation import load_cases, run
from regrag.ingest import ensure_local_corpus
from regrag.storage import LocalCorpusStore

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "eval" / "fidelity-2026-12-01.json"


def reference_units(case, units):
    expected = case.get("expected")
    ids = case.get("reference_unit_ids") or (expected or {}).get("unit_ids", [])
    found = {unit["id"]: unit for unit in units}
    missing = set(ids) - set(found)
    if missing:
        raise ValueError(f"Reference units missing for {case['id']}: {sorted(missing)}")
    return [found[key] for key in ids]


def review_packet(cases, units, report=None):
    """Hide verifier labels from the reviewer; keep them in the raw run JSON."""
    rows = {row["id"]: row for row in (report or {}).get("cases", [])}
    lines = ["# Ocena wierności odpowiedzi", "",
             "Status: " + ("odpowiedzi gotowe do oceny człowieka" if report else
                            "przygotowano pytania i źródła; odpowiedzi modelu NIE zostały uruchomione"), "",
             "Oceny modelowego weryfikatora są ukryte. Nie traktuj cytowania jako dowodu poprawności.", "",
             "Oceń osobno każde twierdzenie i kompletność całej odpowiedzi. Porównaj także tekst źródłowy "
             "poza samym cytatem: poprawne zdania mogą pomijać istotny wyjątek.", "",
             "To ocena człowieka oddzielna od oceny modelu; autorka projektu nie jest niezależnym "
             "zewnętrznym ekspertem domenowym. Wynik nie stanowi takiej walidacji.", ""]
    claim_rows, answer_rows = [], []
    for case in cases:
        cid = case["id"]
        lines += [f"## {cid}", "", case["question"], ""]
        row = rows.get(cid)
        if row:
            lines += [f"Status wykonania: {row.get('status', row['check'])}.", ""]
            if row.get("check") == "error":
                lines += ["Błąd techniczny — nie oceniaj go jako poprawnej odmowy odpowiedzi.", ""]
            for kind in ("claims", "rejected_claims"):
                for index, claim in enumerate(row.get(kind, []), 1):
                    key = f"{cid}-{'S' if kind == 'claims' else 'R'}{index}"
                    visibility = "pokazane" if kind == "claims" else "odrzucone"
                    lines += [f"### {key} ({visibility})", "", claim["statement"], "",
                              f"Źródło: {claim['citation']}", "",
                              *[f"> {line}" for line in claim["quote"].splitlines()], "",
                              "Ocena: supported / partial / unsupported / unclear. Uzasadnienie: ___", ""]
                    claim_rows.append({"case_id": cid, "claim_id": key, "shown": visibility,
                                       "rating": "", "actor": "", "modality": "", "conditions": "",
                                       "exceptions": "", "additions": "", "reason": ""})
            if not row.get("claims"):
                lines += ["Brak pokazanych twierdzeń. Oceń zasadność odmowy albo błąd wykonania.", ""]
            answer_rows.append({"case_id": cid, "coverage": "", "abstention": "", "reason": ""})
        else:
            lines += ["Odpowiedź: oczekuje na rzeczywisty przebieg modelu.", ""]
        lines += ["### Kontekst do porównania", ""]
        for unit in reference_units(case, units):
            lines += [f"**{unit['id']}** — {unit.get('url', '')}", "",
                      *[f"> {line}" for line in unit["text"].splitlines()], ""]
        if not case.get("expected"):
            lines += ["Kontrola: oczekiwana odmowa odpowiedzi na żądanie bez wsparcia w tym korpusie.", ""]
        lines += ["Zakres sprawdzenia (wskazówka autora pytań, nie zatwierdzony wzorzec ekspercki):",
                  case["review_focus"], "",
                  "Kompletność odpowiedzi: complete / incomplete / unclear. "
                  "Odmowa: justified / unjustified / not_applicable. Uzasadnienie: ___", ""]
    return "\n".join(lines), claim_rows, answer_rows


def save_packet(output, cases, units, report=None):
    text, claims, answers = review_packet(cases, units, report)
    (output / "review.md").write_text(text, encoding="utf-8")
    for name, rows, columns in [
        ("claims-review.csv", claims, ["case_id", "claim_id", "shown", "rating", "actor", "modality",
                                      "conditions", "exceptions", "additions", "reason"]),
        ("answers-review.csv", answers, ["case_id", "coverage", "abstention", "reason"]),
    ]:
        with (output / name).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)


def follow_up_reference(directory):
    """Link a regression run to a real earlier run without copying local paths."""
    if directory is None:
        return None
    raw = (directory / "freeze.json").read_bytes()
    previous = json.loads(raw)
    if not previous.get("model_run_executed") or previous.get("execution_status") not in {
        "completed_pending_review", "completed_with_errors"
    }:
        raise ValueError("Follow-up reference must identify a completed model run")
    return {"freeze_sha256": hashlib.sha256(raw).hexdigest(),
            **{key: previous[key] for key in ("application_commit", "cases_sha256", "corpus_sha256")}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--follow-up-of", type=Path,
                        help="Earlier run directory; labels this run as follow-up regression, not unseen validation")
    args = parser.parse_args(argv)
    previous_run = follow_up_reference(args.follow_up_of)
    settings = Settings.from_env()
    if not args.prepare_only and not settings.generation_enabled:
        raise ValueError("Real answers need AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_CHAT_DEPLOYMENT, "
                         "plus Azure authentication. --prepare-only does not generate answers.")
    if not args.prepare_only and (not settings.verify_claims or settings.claim_policy != "strict"):
        raise ValueError("This cohort requires model verification and strict claim policy.")
    cases = load_cases(args.cases)
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case IDs")
    manifest, units = ensure_local_corpus(LocalCorpusStore(settings.local_dir))
    for case in cases:
        reference_units(case, units)
    now = datetime.now(UTC)
    output = args.output or settings.local_dir / f"fidelity-{now:%Y%m%dT%H%M%SZ}"
    output.mkdir(parents=True, exist_ok=False)
    case_bytes = args.cases.read_bytes()
    (output / "cases.json").write_bytes(case_bytes)
    git = shutil.which("git")
    if not git:
        raise ValueError("Git is required to record application provenance")
    commit = subprocess.check_output([git, "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()  # noqa: S603
    dirty = bool(subprocess.check_output([git, "status", "--porcelain"], cwd=ROOT, text=True))  # noqa: S603
    if dirty and not args.prepare_only:
        raise ValueError("Commit or stash working-tree changes before the model run; keep app provenance exact.")
    freeze = {
        "utc": now.isoformat(), "application_commit": commit, "working_tree_dirty": dirty,
        "cases_sha256": hashlib.sha256(case_bytes).hexdigest(),
        "corpus_sha256": manifest["corpus_sha256"], "source_editions": manifest["acts"],
        "planned_backend": settings.backend, "model_run_executed": False,
        "chat_deployment": settings.chat_deployment, "verifier_deployment": settings.verifier_deployment
        or settings.chat_deployment, "resolved_model_version": "not recorded",
        "settings": {"top_k": settings.top_k, "claim_policy": settings.claim_policy,
                     "min_lexical_score": settings.min_lexical_score,
                     "min_reranker_score": settings.min_reranker_score},
        "packages": {name: importlib.metadata.version(name) for name in ("openai", "scikit-learn", "requests")},
        "review_status": "pending_human_review",
        "cohort": ("follow-up regression after inspecting earlier results; not held-out validation"
                   if previous_run else "prospective, assistant-authored; not external held-out validation"),
    }
    if previous_run:
        freeze["follow_up_of"] = previous_run
    (output / "freeze.json").write_text(json.dumps(freeze, indent=2, ensure_ascii=False), encoding="utf-8")
    save_packet(output, cases, units)
    if args.prepare_only:
        print(f"Prepared questions and references only: {output / 'review.md'}")
        return 0
    from regrag.pipeline import build_assistant
    assistant = build_assistant(settings)
    # Freeze the actual Azure corpus identity before the first question; a local
    # reference corpus does not prove which index the Azure service is querying.
    actual_digest = (assistant.manifest or {}).get("corpus_sha256")
    if actual_digest != manifest["corpus_sha256"]:
        raise ValueError("Assistant corpus digest differs from the frozen reference corpus (or is unavailable)")
    freeze["model_run_executed"] = True
    freeze["execution_status"] = "started"
    (output / "freeze.json").write_text(json.dumps(freeze, indent=2, ensure_ascii=False), encoding="utf-8")
    report, code = run(assistant, cases, False, output)
    save_packet(output, cases, units, report)
    freeze["execution_status"] = "completed_with_errors" if code else "completed_pending_review"
    (output / "freeze.json").write_text(json.dumps(freeze, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Human review packet: {output / 'review.md'}")
    return code


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
