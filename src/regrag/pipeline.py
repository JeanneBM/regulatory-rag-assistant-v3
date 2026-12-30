"""Question answering pipeline: retrieve -> add linked exceptions -> check scope ->
generate -> verify -> check citations across the linked exception chain."""
import os
import re
from time import perf_counter

from openai import OpenAIError

from regrag import guard, telemetry
from regrag.config import Settings
from regrag.exceptions import exception_coverage
from regrag.generation import GenerationError, Generator, citation, optional_failure
from regrag.passages import claim_passage
from regrag.retrieval import MAX_LINKED_EXCEPTIONS, AzureSearchRetriever, LocalRetriever, with_linked_exceptions
from regrag.sources import AI_CELEX, ANNEX_IDS, all_sources, source_url
from regrag.verification import ModelVerifier, repair_targets, verify_claims

DISCLAIMER = ("Research support only. AI Act consolidated on 27 July 2026 (including Annex III). "
              "DORA as originally published. Check applicability dates. NIST AI RMF is voluntary guidance, not EU law. "
              "Answers are not legal advice or a compliance assessment.")
# Relations are returned only within the evidence (`linked_exceptions`, `modifies`):
# the full link lists can name a hundred units (DORA Article 16(1)).
EVIDENCE_FIELDS = ["id", "act", "article", "article_title", "paragraph", "point", "label",
                   "text", "url", "score", "reranker_score", "source_type", "version",
                   "retrieval", "linked_exceptions", "modifies"]

UNAVAILABLE_VERSION_RE = re.compile(
    r"\b(?:consolidated\s+(?:(?:legal|statutory)\s+)?(?:text|version|wording|act|law|DORA|(?:EU\s+)?AI\s+Act)"
    r"|(?:skonsolidowan\w*|ujednolicon\w*)\s+(?:treść|brzmienie|wersj\w*|tekst\w*|akt\w*|DORA|AI\s+Act)"
    r"|(?:tekst\w*|treść|brzmienie|wersj\w*)\s+(?:skonsolidowan\w*|ujednolicon\w*)"
    r"|as\s+of\s+today|currently\s+(?:applicable|in[ -]force)|in[ -]force\s+today"
    r"|current\s+legal\s+text"
    r"|current\s+version\s+(?:of\s+)?(?:(?:the|original|published)\s+)?"
    r"(?:DORA|(?:EU\s+)?AI\s+Act|regulation|directive|act|law|Article\s+\d+)"
    r"|obowiązując\w*\s+(?:dzisiaj|dziś|obecnie)"
    r"|aktualn\w*\s+(?:treść|brzmienie|wersj\w*)\s+"
    r"(?:rozporządzeni\w*|dyrektyw\w*|ustaw\w*|praw\w*|art\.?\s*\d+|DORA|AI\s+Act))\b",
    re.IGNORECASE)
NEGATED_CONSOLIDATION_RE = re.compile(
    r"\b(?:not|rather\s+than|instead\s+of|nie)\s+(?:(?:the|a)\s+)?"
    r"(?:consolidat\w*|skonsolidowan\w*|ujednolicon\w*)\b", re.IGNORECASE)


# The one consolidation in the corpus. Any other date, a second act or a question about
# current validity still falls outside it.
CONSOLIDATED_WORD_RE = re.compile(r"consolidated|skonsolidowan|ujednolicon", re.IGNORECASE)
AI_ACT_RE = re.compile(r"\bAI\s+Act\b|2024/1689", re.IGNORECASE)
OTHER_SCOPE_RE = re.compile(r"\bDORA\b|2022/2554|\b(?:today|current\w*|now|latest|in[ -]force)\b"
                            r"|\b(?:dziś|dzisiaj|obecnie|teraz|najnowsz\w*|aktualn\w*|obowiązuj\w*)\b", re.IGNORECASE)
PINNED_DATE_RE = re.compile(r"\b(?:27\s+(?:July|lipca)\s+2026|2026-07-27|27\.0?7\.2026|202[46]/\d{4})\b", re.IGNORECASE)


def _asks_for_pinned_ai_act(question: str) -> bool:
    rest = PINNED_DATE_RE.sub("", question)
    return bool(CONSOLIDATED_WORD_RE.search(question) and AI_ACT_RE.search(question)
                and not OTHER_SCOPE_RE.search(rest) and not re.search(r"\b(?:19|20)\d\d\b", rest))


def unavailable_version_requested(question: str) -> bool:
    """Pinned editions cannot establish current validity or arbitrary consolidations.

    This conservative English/Polish scope check is independent of model compliance.
    Ordinary questions about the published wording continue through the pipeline.
    """
    if _asks_for_pinned_ai_act(question):
        return False
    return bool(UNAVAILABLE_VERSION_RE.search(NEGATED_CONSOLIDATION_RE.sub("", question)))


def _add_usage(total: dict, usage: dict) -> None:
    for key, value in (usage or {}).items():
        total[key] = total.get(key, 0) + value


class Assistant:
    def __init__(self, retriever, generator: Generator | None = None,
                 verifier: ModelVerifier | None = None, policy: str = "strict",
                 manifest: dict | None = None, log_questions: bool = False,
                 max_linked_exceptions: int = MAX_LINKED_EXCEPTIONS, exception_auditor=None,
                 claim_repair: bool = False):
        self.retriever = retriever
        self.claim_repair = claim_repair and generator is not None and verifier is not None
        self.max_linked_exceptions = max_linked_exceptions
        self.generator = generator
        self.verifier = verifier
        self.exception_auditor = exception_auditor
        self.policy = policy
        self.manifest = manifest
        self.log_questions = log_questions

    def info(self) -> dict:
        manifest = self.manifest or {}
        return {
            "application_commit": os.getenv("REGRAG_APPLICATION_COMMIT") or None,
            "backend": self.retriever.name,
            "models": {"chat": getattr(self.generator, "deployment", None),
                       "verifier": getattr(self.verifier, "deployment", None)},
            "runtime": getattr(self, "runtime_info", {}),
            "generation": self.generator is not None,
            "verification": "model" if self.verifier else "rules",
            "claim_policy": self.policy,
            "exception_audit_enabled": self.exception_auditor is not None,
            "claim_repair_enabled": self.claim_repair,
            "max_linked_exceptions": self.max_linked_exceptions,
            "acts": {key: {"celex": act.celex, "title": act.title, "url": source_url(act),
                           "source_type": act.source_type, "version": act.version}
                     for key, act in all_sources().items()},
            "corpus": {key: manifest.get(key) for key in ("corpus_sha256", "fetched_at", "units",
                                                          "parser_version", "linker_version")},
            "disclaimer": DISCLAIMER,
        }

    def _repair(self, question: str, accepted: list[dict], rejected: list[dict], evidence: list[dict],
                usage: dict, result: dict) -> tuple[list[dict], list[dict]]:
        """One rewrite call and one verification call for rejected exception claims.

        A repaired statement is shown only if it passes the same rules and verifier
        as any claim. A failed repair keeps the original rejection and records the
        attempt; it never fails the answer.
        """
        targets = repair_targets(rejected, evidence)
        if not targets:
            return accepted, rejected
        info = result["claim_repair"] = {"attempted": len(targets), "accepted": 0}
        try:
            candidates, repair_usage = self.generator.repair_rejected(question, targets)
            _add_usage(usage, repair_usage)
            passed, failed, check_usage = (verify_claims(candidates, self.verifier, repair_pass=True)
                                           if candidates else ([], [], {}))
            _add_usage(usage, check_usage)
        except (GenerationError, ValueError, OpenAIError, TimeoutError, ConnectionError) as exc:
            _add_usage(usage, getattr(exc, "usage", None) or {})
            info["failed"] = optional_failure(exc)
            return accepted, rejected
        fixed = set()
        for claim in passed:
            fixed.add(claim.pop("_repair_index"))
        for claim in failed:
            target = targets[claim.pop("_repair_index")]
            target["repair_attempt"] = {"statement": claim["statement"], "support": claim["support"],
                                        "note": claim["support_note"], "method": claim["support_method"]}
        info["accepted"] = len(passed)
        kept = [claim for claim in rejected if not any(claim is targets[i] for i in fixed)]
        return accepted + passed, kept

    def _fetch(self, ids: list[str]) -> list[dict]:
        fetch = getattr(self.retriever, "fetch", None)
        return fetch(ids) if fetch else []

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        """Search results plus the exceptions linked to them (regrag.exceptions)."""
        evidence = self.retriever.retrieve(question, act)
        items = with_linked_exceptions(evidence, self._fetch, self.max_linked_exceptions)
        # A classification list is evidence for the rule, not an exception.
        if any(u.get("celex") == AI_CELEX and u["id"] == "AI_ACT-art-6-par-2" for u in items):
            present = {u["id"] for u in items}
            wanted = [uid for uid in ANNEX_IDS if uid not in present]
            if wanted:
                items.extend(dict(u, retrieval="linked_annex", linked_exceptions=[], modifies=[])
                             for u in self._fetch(wanted) if u["id"] in wanted)
        return items

    def ask(self, question: str, act: str | None = None) -> dict:
        question = question.strip()
        timings, usage = {}, {}
        with telemetry.span("regrag.ask", backend=self.retriever.name, act=act,
                            question=question if self.log_questions else None,
                            question_chars=len(question)) as root:
            start = perf_counter()
            with telemetry.span("regrag.retrieve") as current:
                evidence = self.retrieve(question, act)
                current.set_attribute("regrag.evidence_count", len(evidence))
                current.set_attribute("regrag.linked_exceptions",
                                      sum(unit["retrieval"] == "linked_exception" for unit in evidence))
            # Retrieved text is untrusted: drop excerpts that carry injection payloads
            # before they reach the model, and report them instead of hiding them.
            needs_annex = any(u.get("celex") == AI_CELEX and u["id"] == "AI_ACT-art-6-par-2" for u in evidence)
            evidence, quarantined = guard.partition(evidence)
            root.set_attribute("regrag.evidence_quarantined", len(quarantined))
            timings["retrieve_ms"] = round((perf_counter() - start) * 1000)
            result = {
                "question": question, "act_filter": act, "backend": self.retriever.name,
                "evidence": [{**{k: unit.get(k) for k in EVIDENCE_FIELDS}, "citation": citation(unit)}
                             for unit in evidence],
                "claims": [], "rejected_claims": [], "abstention_reason": "", "exception_check": None,
                "quarantined_evidence": quarantined,
                "exception_audit": {"status": "not_run" if self.exception_auditor else "disabled"},
                "usage": usage, "timings_ms": timings, "disclaimer": DISCLAIMER,
                "corpus_sha256": (self.manifest or {}).get("corpus_sha256"),
            }
            if needs_annex and set(ANNEX_IDS).difference(u["id"] for u in evidence):
                result.update(status="insufficient_evidence", scope_rejection="incomplete_annex",
                              abstention_reason="The complete Annex III list could not be verified.")
            elif unavailable_version_requested(question):
                result.update(status="insufficient_evidence", scope_rejection="unavailable_version",
                              abstention_reason=(
                                  "Available editions: AI Act consolidated on 27 July 2026, DORA as originally "
                                  "published and pinned guidance. Current applicability is unverified."))
            elif not evidence:
                result.update(status="insufficient_evidence", abstention_reason=(
                    "All retrieved excerpts were quarantined as suspected prompt injection."
                    if quarantined else "No evidence passed the retrieval threshold."))
            elif self.generator is None:
                result.update(status="retrieval_only")
            else:
                start = perf_counter()
                with telemetry.span("regrag.generate"):
                    generated = self.generator.generate(question, evidence)
                timings["generate_ms"] = round((perf_counter() - start) * 1000)
                _add_usage(usage, generated["usage"])
                result["claims_dropped"] = generated.get("claims_dropped", 0)
                result["generation_stats"] = generated.get("generation_stats", {})
                if not generated["claims"]:
                    result.update(status="insufficient_evidence", abstention_reason=(
                        generated["abstention_reason"] or "The model found the evidence insufficient."))
                else:
                    start = perf_counter()
                    with telemetry.span("regrag.verify", policy=self.policy):
                        accepted, rejected, verify_usage = verify_claims(
                            generated["claims"], self.verifier, self.policy)
                    timings["verify_ms"] = round((perf_counter() - start) * 1000)
                    _add_usage(usage, verify_usage)
                    # A rejected source extract must not be rewritten from the wider PDF page.
                    if self.claim_repair and not result["generation_stats"].get("recital_scope"):
                        start = perf_counter()
                        with telemetry.span("regrag.claim_repair") as current:
                            accepted, rejected = self._repair(question, accepted, rejected, evidence, usage, result)
                            current.set_attribute("regrag.claims_repaired",
                                                  (result.get("claim_repair") or {}).get("accepted", 0))
                        timings["claim_repair_ms"] = round((perf_counter() - start) * 1000)
                    result.update(claims=accepted, rejected_claims=rejected)
                    if accepted:
                        result["status"] = "answered"
                        # The answer may be right about the rule and still leave out an
                        # exception in another unit; report uncited units across
                        # the exception chain without claiming semantic completeness.
                        result["exception_check"] = exception_coverage(accepted, evidence, self._fetch, rejected)
                    else:
                        result.update(status="insufficient_evidence", abstention_reason=(
                            "No generated claim passed support verification."))
            if result["status"] == "answered" and self.exception_auditor is not None:
                start = perf_counter()
                with telemetry.span("regrag.exception_audit"):
                    audit = self.exception_auditor.review(question, result["claims"], evidence, self.retriever, act)
                timings["exception_audit_ms"] = round((perf_counter() - start) * 1000)
                _add_usage(usage, audit["usage"])
                result["exception_audit"] = audit
                root.set_attribute("regrag.exception_audit", audit["status"])
                if audit["status"] != "no_omission_found":
                    # Withholding a draft is not the same as rejecting its individual claims.
                    result["withheld_claims"] = result["claims"]
                    result["withheld_exception_check"] = result["exception_check"]
                    result.update(status="review_required", claims=[], exception_check=None,
                                  abstention_reason=(
                                      "The additional review found a possible missing exception or could not "
                                      "establish its scope. The draft answer has been withheld for review."))
            for claim in result["claims"] + result["rejected_claims"] + result.get("withheld_claims", []):
                claim["passage"] = claim_passage(claim["statement"], claim["quote"])
            timings["total_ms"] = sum(timings.values())
            root.set_attribute("regrag.status", result["status"])
            root.set_attribute("regrag.claims_accepted", len(result["claims"]))
            root.set_attribute("regrag.claims_rejected", len(result["rejected_claims"]))
            root.set_attribute("regrag.claims_dropped", result.get("claims_dropped", 0))
            if result["exception_check"]:
                root.set_attribute("regrag.exception_check", result["exception_check"]["status"])
            for key, value in usage.items():
                root.set_attribute(f"regrag.tokens.{key}", value)
        return result


def build_assistant(settings: Settings, log=print) -> Assistant:
    """Wire the configured backend. Azure calls use Entra ID, never keys."""
    from regrag import azure_clients
    client = azure_clients.openai_client(settings) if settings.openai_endpoint else None
    manifest = None
    if settings.backend == "azure":
        from regrag.embeddings import AzureEmbedder
        embedder = AzureEmbedder(client, settings.embedding_deployment, settings.embedding_dimensions)
        retriever = AzureSearchRetriever(
            azure_clients.search_client(settings), embedder, top_k=settings.top_k,
            semantic=settings.semantic_ranker, min_reranker_score=settings.min_reranker_score)
        if settings.storage_account_url:
            from regrag.storage import BlobCorpusStore
            try:
                active = BlobCorpusStore(azure_clients.blob_container(settings)).active()
                manifest = active[0] if active else None
            except Exception as exc:  # metadata only; search keeps working
                log(f"Corpus manifest unavailable: {type(exc).__name__}")
    else:
        from regrag.ingest import ensure_local_corpus
        from regrag.storage import LocalCorpusStore
        manifest, units = ensure_local_corpus(LocalCorpusStore(settings.local_dir), log=log)
        retriever = LocalRetriever(units, min_score=settings.min_lexical_score, top_k=settings.top_k)
    generator = verifier = None
    if settings.generation_enabled:
        generator = Generator(client, settings.chat_deployment)
        if settings.verify_claims:
            verifier = ModelVerifier(client, settings.verifier_deployment or settings.chat_deployment)
    auditor = None
    if settings.exception_audit and settings.generation_enabled:
        from regrag.exception_audit import ExceptionAuditor
        auditor = ExceptionAuditor(client, settings.verifier_deployment or settings.chat_deployment)
    assistant = Assistant(retriever, generator, verifier, settings.claim_policy, manifest,
                          settings.log_questions, settings.max_linked_exceptions, auditor,
                          claim_repair=settings.claim_repair)
    assistant.runtime_info = {"search_endpoint": settings.search_endpoint, "search_alias": settings.search_alias,
                              "openai_endpoint": settings.openai_endpoint,
                              "embedding": settings.embedding_deployment,
                              "embedding_dimensions": settings.embedding_dimensions,
                              "top_k": settings.top_k, "semantic_ranker": settings.semantic_ranker,
                              "min_reranker_score": settings.min_reranker_score}
    return assistant

