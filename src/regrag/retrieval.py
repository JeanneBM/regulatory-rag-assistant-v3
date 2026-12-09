"""Retrieval backends.

* AzureSearchRetriever: hybrid BM25 + vector query (reciprocal rank fusion) in Azure
  AI Search, re-ranked by the semantic ranker. Abstains when no result reaches the
  reranker threshold.
* LocalRetriever: TF-IDF over the local corpus for offline development and CI.

Both return evidence dictionaries with the unit fields plus scores. Scores are
ranking signals, not confidence; thresholds are provisional until calibrated.
"""
import re

from regrag.sources import all_sources

LEGAL_REFERENCE_RE = re.compile(
    r"\b(?:article|art\.?|artykuł|artykul)\s*(\d+)"
    r"(?:\s*(?:\(\s*(\d+)\s*\)|(?:ust\.?|paragraph|para\.?|par\.?)\s*(\d+)))?"
    r"(?:\s*(?:\(\s*([a-z])\s*\)|,?\s*(?:points?\b|pkt\.?|lit\.?)\s*\(?([a-z])\)?))?",
    re.IGNORECASE,
)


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
    return source, article, par_en or par_pl, tuple(points)


def _check_act(act: str | None) -> None:
    # The act key is interpolated into an OData filter, so only known keys pass.
    if act is not None and act not in all_sources():
        raise ValueError(f"Unknown act filter: {act}")


class LocalRetriever:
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
        ranked = sorted(((score, i) for i, score in enumerate(scores)
                         if act is None or self.units[i]["act"] == act), reverse=True)
        return [dict(self.units[i], score=float(score), reranker_score=None)
                for score, i in ranked[:self.top_k] if score >= self.min_score]


class LocalBM25Retriever:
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

    def retrieve(self, question: str, act: str | None = None) -> list[dict]:
        fused: dict[str, float] = {}
        by_id: dict[str, dict] = {}
        for retriever in self.retrievers:
            for rank, unit in enumerate(retriever.retrieve(question, act), 1):
                fused[unit["id"]] = fused.get(unit["id"], 0.0) + 1.0 / (self.k + rank)
                by_id.setdefault(unit["id"], unit)
        ranked = sorted(fused, key=lambda uid: (-fused[uid], uid))[:self.top_k]
        return [dict(by_id[uid], score=fused[uid], reranker_score=None) for uid in ranked]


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
        hits = []
        for result in self.client.search(**options):
            reranker = result.get("@search.reranker_score")
            if self.semantic and (reranker is None or reranker < self.min_reranker_score):
                continue
            hits.append({**{key: result.get(key) for key in RETRIEVABLE},
                         "score": result.get("@search.score"), "reranker_score": reranker})
        return hits
