"""Retrieval backends.

* AzureSearchRetriever: hybrid BM25 + vector query (reciprocal rank fusion) in Azure
  AI Search, re-ranked by the semantic ranker. Abstains when no result reaches the
  reranker threshold.
* LocalRetriever: TF-IDF over the local corpus for offline development and CI.

Both return evidence dictionaries with the unit fields plus scores. Scores are
ranking signals, not confidence; thresholds are provisional until calibrated.

`with_linked_exceptions` then appends units linked as exceptions to the retrieved
rules (regrag.exceptions), whatever their search rank: an exception is relevant
because of the rule it modifies, not because it resembles the question.
"""
import re

from regrag.sources import AI_CELEX, all_sources

LEGAL_REFERENCE_RE = re.compile(
    r"\b(?:article|art\.?|artykuł|artykul)\s*(\d+[a-z]?)"
    r"(?:\s*(?:\(\s*(\d+[a-z]?)\s*\)|(?:ust\.?|paragraph|para\.?|par\.?)\s*(\d+[a-z]?)))?"
    r"(?:\s*(?:\(\s*([a-z]{1,3})\s*\)|,?\s*(?:points?\b|pkt\.?|lit\.?)\s*\(?([a-z]{1,3})\)?))?",
    re.IGNORECASE,
)


def _definition_term(question: str) -> str | None:
    """Extract a short literal term from a definition question, not a document title."""
    patterns = (r"\bmean\s+by\s+(.+)", r"\bwhat\s+does\s+(.+?)\s+mean[?.!]*$", r"\bwhat\s+(?:is|are)\s+(.+)",
                r"^\s*define\s+(.+)", r"\bco\s+oznacza\s+(.+)")
    for pattern in patterns:
        match = re.search(pattern, question, re.IGNORECASE)
        if match:
            term = re.split(r"\s+(?:according\s+to|in|under|w|według)\s+", match[1], maxsplit=1,
                            flags=re.IGNORECASE)[0].strip(" \t\n?.!\"'“”‘’")
            if re.fullmatch(r"[\w][\w -]{1,79}", term):
                return term
    return None


def _defines(text: str, term: str) -> bool:
    # Prefer a defining sentence, not every page that happens to discuss the term.
    phrase = re.escape(term).replace(r"\ ", r"\s+")
    return bool(re.search(
        rf"(?:^|\n)\s*(?:\(?\d{{1,3}}\)?[.)]?\s+)?[\"'“‘]?{phrase}[\"'”’]?\s+"
        r"(?:refers?\s+to|means?|is\s+defined\s+as)\b", text, re.IGNORECASE))


def _legal_locator(question: str, act: str | None) -> tuple | None:
    """Resolve one explicit EU locator, never numbers mentioned in source prose.

    Multiple references or ambiguous source names retain lexical retrieval. Exact
    lookups apply only to the local EU corpus, not PDF page/table identifiers.
    """
    references = list(LEGAL_REFERENCE_RE.finditer(question))
    if len(references) != 1:
        return None
    mentioned = set()
    if re.search(r"\bAI[\s_-]+Act\b", question, re.IGNORECASE):
        mentioned.add("AI_ACT")
    if re.search(r"\bDORA\b", question, re.IGNORECASE):
        mentioned.add("DORA")
    if len(mentioned) > 1 or (act and mentioned and act not in mentioned):
        return None
    source = act or next(iter(mentioned), None)
    if source not in {"AI_ACT", "DORA"}:
        return None
    article, par_en, par_pl, point_en, point_pl = references[0].groups()
    points = [p.lower() for p in (point_en or point_pl,) if p]
    if points:
        # Consume only explicit parenthesised list items, never letters in prose.
        tail = question[references[0].end():]
        while match := re.match(r"\s*(?:,?\s*(?:and|or|i|oraz)\b|,)\s*\(\s*([a-z])\s*\)",
                                tail, re.IGNORECASE):
            points.append(match.group(1).lower())
            tail = tail[match.end():]
    return source, article.lower(), (par_en or par_pl or "").lower() or None, tuple(points)


MAX_LINKED_EXCEPTIONS = 4          # exception provisions added per question
MAX_UNITS_PER_EXCEPTION = 12       # units of one provision, e.g. a lead-in and its points


def with_linked_exceptions(evidence: list[dict], fetch, limit: int = MAX_LINKED_EXCEPTIONS) -> list[dict]:
    """Append exceptions linked to retrieved units and mark the relations inside the evidence.

    Exceptions are added per provision (regrag.exceptions.provision_key), so the eight
    points of DORA Article 16(1) arrive together and count once. Exceptions of
    higher-ranked units come first, then exceptions to the added exceptions (a
    counter-exception such as "Notwithstanding the first subparagraph"), until `limit`
    provisions were added; further units of an already added provision still join
    without counting. Every item gets `retrieval` ("search" or
    "linked_exception"), `linked_exceptions` (exception IDs present in the evidence)
    and `modifies` (IDs present that it is an exception to). Exceptions left out by
    the limit stay listed in `exceptions` and are still reported by the completeness
    check.
    """
    from regrag.exceptions import provision_key
    items = [dict(unit, retrieval=unit.get("retrieval") or "search") for unit in evidence]
    present = {unit["id"] for unit in items}
    added_counts: dict[tuple, int] = {}
    requested = set(present)
    queue = list(items)
    while queue and limit > 0:
        unit = queue.pop(0)
        # A later search hit can complete a provision even at the limit.
        # Look up each ID once, including overflow and missing documents.
        wanted = [uid for uid in unit.get("exceptions") or [] if uid not in requested]
        if not wanted:
            continue
        requested.update(wanted)
        fetched = fetch(wanted)
        groups: dict[tuple, list[dict]] = {}
        for candidate in fetched:
            groups.setdefault(provision_key(candidate), []).append(candidate)
        for key, group in groups.items():
            # A counter-exception can sit in the provision just added (AI Act 6(3): the
            # profiling rule after the points); it completes that provision at no cost.
            if key not in added_counts and len(added_counts) >= limit:
                continue
            for candidate in group:
                if added_counts.get(key, 0) >= MAX_UNITS_PER_EXCEPTION:
                    break
                if candidate["id"] in present:
                    continue
                present.add(candidate["id"])
                added_counts[key] = added_counts.get(key, 0) + 1
                item = dict(candidate, retrieval="linked_exception", score=None, reranker_score=None)
                items.append(item)
                queue.append(item)
    ids = {unit["id"] for unit in items}
    for unit in items:
        unit["linked_exceptions"] = [uid for uid in unit.get("exceptions") or [] if uid in ids]
        unit["modifies"] = [uid for uid in unit.get("exception_to") or [] if uid in ids]
    return items


class _UnitLookup:
    """Fetch units by ID from an in-memory corpus, in the order requested."""

    def fetch(self, ids: list[str]) -> list[dict]:
        if not hasattr(self, "_by_id"):
            self._by_id = {unit["id"]: unit for unit in self.units}
        return [dict(self._by_id[uid], score=None, reranker_score=None) for uid in ids if uid in self._by_id]


def _check_act(act: str | None) -> None:
    # The act key is interpolated into an OData filter, so only known keys pass.
    if act is not None and act not in all_sources():
        raise ValueError(f"Unknown act filter: {act}")


class LocalRetriever(_UnitLookup):
    name = "local-tfidf"

    def __init__(self, units: list[dict], min_score: float = 0.05, top_k: int = 8):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.units = units
        self.min_score = min_score
        self.top_k = top_k
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(
            [f"{u.get('article_title', '')}\n{u['text']}" for u in units]) if units else None

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        _check_act(act)
        if not question.strip() or self.matrix is None:
            return []
        from sklearn.metrics.pairwise import cosine_similarity
        scores = cosine_similarity(self.vectorizer.transform([question]), self.matrix)[0]
        locator = _legal_locator(question, act)
        if locator:
            source, article, paragraph, points = locator
            # Metadata identifies the requested provision even for Polish questions
            # over English sources. A nonexistent locator yields no evidence rather
            # than a similarly numbered provision from somewhere else in the act.
            candidates = [i for i, unit in enumerate(self.units)
                          if unit["act"] == source and str(unit.get("article")) == article]
            # Definitions can be numbered points of an unnumbered article, rather
            # than paragraphs. Do not reinterpret a missing paragraph in an article
            # that actually has numbered paragraphs.
            numeric_point = (paragraph is not None and not points and candidates
                             and all(self.units[i].get("paragraph") is None for i in candidates))
            exact = [i for i in candidates
                     if (paragraph is None
                         or (numeric_point and str(self.units[i].get("point")) == paragraph)
                         or (not numeric_point and str(self.units[i].get("paragraph")) == paragraph))
                     and (not points or self.units[i].get("point") in points)]
            # Rank inside the requested provision before truncating. Stable ties
            # retain document order; low lexical overlap cannot erase an exact hit.
            exact.sort(key=lambda i: -float(scores[i]))
            return [dict(self.units[i], score=float(scores[i]), reranker_score=None)
                    for i in exact[:self.top_k]]
        term = _definition_term(question)
        ranked = sorted(((bool(term and _defines(self.units[i]["text"], term)), score, i)
                         for i, score in enumerate(scores)
                         if score >= self.min_score and (act is None or self.units[i]["act"] == act)), reverse=True)
        return [dict(self.units[i], score=float(score), reranker_score=None)
                for _, score, i in ranked[:self.top_k]]


class LocalBM25Retriever(_UnitLookup):
    """Okapi BM25 over the local corpus; the lexical half of hybrid search, offline."""
    name = "local-bm25"

    def __init__(self, units: list[dict], top_k: int = 8, k1: float = 1.5, b: float = 0.75):
        import numpy as np
        from sklearn.feature_extraction.text import CountVectorizer
        self.units, self.top_k, self.k1, self.b = units, top_k, k1, b
        self.vectorizer = CountVectorizer(stop_words="english", ngram_range=(1, 2))
        docs = [f"{u.get('article_title', '')}\n{u['text']}" for u in units]
        self.counts = self.vectorizer.fit_transform(docs).tocsr() if units else None
        if self.counts is not None:
            self.doc_len = np.asarray(self.counts.sum(axis=1)).ravel()
            df = np.asarray((self.counts > 0).sum(axis=0)).ravel()
            self.idf = np.log(1 + (len(units) - df + 0.5) / (df + 0.5))
            self.avg_len = max(float(self.doc_len.mean()), 1.0)

    def scores(self, question: str):
        import numpy as np
        query = self.vectorizer.transform([question])
        out = np.zeros(len(self.units))
        for term in query.indices:
            column = self.counts[:, term].toarray().ravel()
            norm = self.k1 * (1 - self.b + self.b * self.doc_len / self.avg_len)
            out += self.idf[term] * column * (self.k1 + 1) / (column + norm)
        return out

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        _check_act(act)
        if not question.strip() or self.counts is None:
            return []
        scores = self.scores(question)
        ranked = sorted(((score, i) for i, score in enumerate(scores)
                         if score > 0 and (act is None or self.units[i]["act"] == act)), reverse=True)
        return [dict(self.units[i], score=float(score), reranker_score=None)
                for score, i in ranked[:self.top_k]]


class RRFRetriever:
    """Reciprocal rank fusion of several retrievers, as Azure AI Search fuses BM25 and vectors."""

    def __init__(self, retrievers: list, top_k: int = 8, k: int = 60):
        self.retrievers, self.top_k, self.k = retrievers, top_k, k
        self.name = "rrf(" + "+".join(r.name for r in retrievers) + ")"

    def fetch(self, ids: list[str]) -> list[dict]:
        return self.retrievers[0].fetch(ids)

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        fused: dict[str, float] = {}
        by_id: dict[str, dict] = {}
        for retriever in self.retrievers:
            for rank, unit in enumerate(retriever.retrieve(question, act), 1):
                fused[unit["id"]] = fused.get(unit["id"], 0.0) + 1.0 / (self.k + rank)
                by_id.setdefault(unit["id"], unit)
        ranked = sorted(fused, key=lambda uid: (-fused[uid], uid))[:self.top_k]
        return [dict(by_id[uid], score=fused[uid], reranker_score=None) for uid in ranked]


def _check_edition(document: dict) -> None:
    if document.get("act") == "AI_ACT" and document.get("celex") != AI_CELEX:
        raise RuntimeError("AI Act edition mismatch in Azure AI Search. Rebuild the index before serving answers.")


class AzureSearchRetriever:
    name = "azure-ai-search-hybrid"

    def __init__(self, search_client, embedder, top_k: int = 8, semantic: bool = True,
                 min_reranker_score: float = 1.2, candidates: int = 50):
        self.client = search_client
        self.embedder = embedder
        self.top_k = top_k
        self.semantic = semantic
        self.min_reranker_score = min_reranker_score
        self.candidates = candidates

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        from azure.search.documents.models import VectorizedQuery

        from regrag.search_index import RETRIEVABLE, SEMANTIC_CONFIG, VECTOR_FIELD
        _check_act(act)
        if not question.strip():
            return []
        vector = self.embedder.embed([question])[0]
        options = dict(
            search_text=question,
            vector_queries=[VectorizedQuery(vector=vector, k_nearest_neighbors=self.candidates,
                                            fields=VECTOR_FIELD)],
            filter=f"act eq '{act}'" if act else None,
            select=RETRIEVABLE,
            top=self.top_k,
        )
        if self.semantic:
            options.update(query_type="semantic", semantic_configuration_name=SEMANTIC_CONFIG,
                           semantic_error_mode="fail")
        term = _definition_term(question) if not _legal_locator(question, act) else None
        # Broaden the candidate pool only for definition intent. A second, bounded
        # lexical query can recover the defining page outside the hybrid top eight.
        # It uses no extra embedding or chat call and requires the same score floor.
        if term:
            options["top"] = self.candidates
        hits = []
        queries = [options]
        if term:
            literal = {key: value for key, value in options.items() if key != "vector_queries"}
            literal.update(search_text=f'"{term}"', search_fields=["text"])
            if self.semantic:
                literal["query_type"] = "simple"
                literal["semantic_query"] = question
            queries.append(literal)
        seen = set()
        for index, query in enumerate(queries):
            for result in self.client.search(**query):
                reranker = result.get("@search.reranker_score")
                if self.semantic and (reranker is None or reranker < self.min_reranker_score):
                    continue
                if index and not _defines(result.get("text") or "", term):
                    continue  # the literal query contributes definitions only
                if result["id"] in seen:
                    continue
                _check_edition(result)
                seen.add(result["id"])
                hits.append({**{key: result.get(key) for key in RETRIEVABLE},
                             "score": result.get("@search.score"), "reranker_score": reranker})
        if term:
            hits.sort(key=lambda hit: not _defines(hit.get("text") or "", term))
        return hits[:self.top_k]

    def fetch(self, ids: list[str]) -> list[dict]:
        """Look linked units up by key; a unit missing from the index is skipped."""
        from azure.core.exceptions import ResourceNotFoundError

        from regrag.search_index import RETRIEVABLE
        units = []
        for uid in ids:
            try:
                document = self.client.get_document(key=uid, selected_fields=RETRIEVABLE)
            except ResourceNotFoundError:
                continue
            _check_edition(document)
            units.append({**{key: document.get(key) for key in RETRIEVABLE}, "score": None, "reranker_score": None})
        return units

