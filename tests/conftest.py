"""Offline test doubles for the Publications Office, Azure OpenAI and Azure AI Search."""
import json
from types import SimpleNamespace

import pytest

from regrag.sources import ACTS, CELLAR_HOST, Act

XHTML = "application/xhtml+xml;charset=UTF-8"
BODY = "Financial entities shall maintain sound documentation of their ICT systems. "


def point_table(rows: list[tuple[str, str]], nested: dict | None = None) -> str:
    cells = []
    for marker, text in rows:
        inner = point_table(nested[marker]) if nested and marker in nested else ""
        cells.append(f"<tr><td valign='top'><p class='oj-normal'>({marker})</p></td>"
                     f"<td valign='top'><p class='oj-normal'>{text}</p>{inner}</td></tr>")
    return "<table width='100%'><col width='4%'/><col width='96%'/><tbody>" + "".join(cells) + "</tbody></table>"


def article_html(number: int, body: str | None = None, title: str | None = None) -> str:
    title = title or f"Title of article {number}"
    body = body or f"<div><p class='oj-normal'>1.   {BODY}</p></div><div><p class='oj-normal'>2.   {BODY}</p></div>"
    return (f"<div class='eli-subdivision' id='art_{number}'><p class='oj-ti-art'>Article {number}</p>"
            f"<div class='eli-title'><p class='oj-sti-art'>{title}</p></div>{body}</div>")


def act_document(count: int, overrides: dict[int, str] | None = None, chapters: bool = True) -> str:
    overrides = overrides or {}
    parts = ["<html><body><div id='document1'>",
             "<p class='oj-doc-ti'>REGULATION (EU) 2022/2554 OF THE EUROPEAN PARLIAMENT</p>",
             "<p class='oj-normal'>(1) Recital text mentioning Article 1 of another act.</p>"]
    for number in range(1, count + 1):
        if chapters and number % 10 == 1:
            parts.append(f"<p class='oj-ti-section-1'>CHAPTER {number}</p>"
                         "<p class='oj-ti-section-2'>GENERAL PROVISIONS</p>")
        parts.append(overrides.get(number) or article_html(number))
    parts.append("<p class='oj-normal'>This Regulation shall be binding in its entirety and "
                 "directly applicable in all Member States.</p>"
                 "<p class='oj-normal'>Done at Strasbourg, 14 December 2022.</p>"
                 "<p class='oj-doc-ti'>ANNEX</p><p class='oj-normal'>Annex text.</p></div></body></html>")
    return "".join(parts)


def ai_document():
    from regrag.sources import AI_ARTICLES

    def grid(marker, body):
        return (f'<div class="grid-container grid-list"><div><span>{marker}</span></div>'
                f'<div><p>{body}</p></div></div>')

    parts = ['<html><title>Consolidated TEXT: 32024R1689 — EN — 27.07.2026</title><body>']
    for number in AI_ARTICLES:
        parts.append(f'<div class="eli-subdivision" id="art_{number}">'
                     f'<p class="title-article-norm">Article {number}</p>'
                     f'<div class="eli-title"><p>Title of article {number}</p></div>')
        for n in (["1", "1a", "1b", "1c", "2"] if number == "6" else ["1", "2"]):
            extra = ""
            if number == "5" and n == "1":
                extra = '<p class="modref">▼M1</p>' + grid("(ba)", "New prohibition") + grid("(bb)", "Second")
            parts.append(f'<div class="norm"><span class="no-parag">{n}. </span>'
                         f'<div class="norm inline-element"><p>{BODY}</p>{extra}</div></div>')
        parts.append("</div>")
    parts.append('<div id="anx_III"><p>ANNEX III</p>')
    parts.extend(grid(f"{n}.", f"Use case {n}") for n in range(1, 9))
    return "".join(parts) + "</div></body></html>"


class FakeCellar:
    """303 from the CELEX resource to a plain-HTTP manifestation, then the XHTML."""

    def __init__(self, documents: dict[str, str] | None = None, status=200, location=None,
                 content_type=XHTML):
        self.documents = documents or {key: ai_document() if key == "AI_ACT" else act_document(act.articles)
                                       for key, act in ACTS.items()}
        self.status, self.location, self.content_type = status, location, content_type
        self.calls = []

    @staticmethod
    def item(celex: str) -> str:
        return f"https://{CELLAR_HOST}/resource/cellar/{celex}.0006.03/DOC_1"

    def __call__(self, url, headers=None, **kwargs):
        self.calls.append(url)
        assert headers["Accept"] == "application/xhtml+xml"
        assert headers["Accept-Language"] == "eng"
        for key, html in self.documents.items():
            act = ACTS.get(key) or EXTRA_ACTS[key]
            if url == act.cellar_url:
                target = self.location or self.item(act.celex).replace("https://", "http://")
                return SimpleNamespace(status_code=303, headers={"Location": target}, text="")
            if url == self.item(act.celex):
                return SimpleNamespace(status_code=self.status, text=html,
                                       headers={"Content-Type": self.content_type})
        raise AssertionError(f"unexpected request {url}")


EXTRA_ACTS = {"NIS2": Act("NIS2", "32022L2555", 46, "NIS2", "Directive (EU) 2022/2555")}


@pytest.fixture
def cellar(monkeypatch):
    from regrag.cellar import SourceDocument
    from regrag.sources import NIST_RMF, NIST_RMF_URL
    nist_unit = {**unit(), "id": "NIST_AI_RMF-page-1-part-1", "act": NIST_RMF.key,
                 "article": None, "label": "PDF page 1, part 1", "text": "The Framework is voluntary.",
                 "source_type": NIST_RMF.source_type, "version": NIST_RMF.version, "url": NIST_RMF_URL}
    monkeypatch.setattr("regrag.ingest.fetch_framework", lambda: (
        SourceDocument(NIST_RMF, b"%PDF-fake", NIST_RMF_URL, "a" * 64), [nist_unit]))
    def fake_pdf(spec):
        item = {**nist_unit, "id": spec.source.key + "-page-1-part-1", "act": spec.source.key,
                "source_type": spec.source.source_type, "version": spec.source.version, "url": spec.url}
        return SourceDocument(spec.source, b"%PDF-fake", spec.url, "b" * 64), [item]

    monkeypatch.setattr("regrag.ingest.fetch_pdf_source", fake_pdf)
    fake = FakeCellar()
    monkeypatch.setattr("regrag.cellar.requests.get", fake)
    return fake


def unit(uid="DORA-art-6-par-1", act="DORA", article="6", text=None, label=None, title="ICT risk management framework"):
    return {"id": uid, "act": act, "celex": ACTS[act].celex, "article": article,
            "article_title": title, "paragraph": "1", "point": None,
            "label": label or f"Article {article}(1)",
            "text": text or "1. Financial entities shall have a sound, comprehensive and well-documented "
                            "ICT risk management framework as part of their overall risk management system.",
            "url": ACTS[act].eurlex_url, "ordinal": 0}


def claim_verdict(index, note=""):
    """Match the five required checks in the model verdict schema."""
    from regrag.verification import CHECKS

    checks = dict.fromkeys(CHECKS, "ok")
    if note:
        checks["conditions"] = "problem"
    return {"claim": index, "support": "partial" if note else "supported", "note": note,
            "checks": checks, "omitted_quote": ""}


def completion(content, finish_reason="stop", refusal=None, usage=(100, 20)):
    message = SimpleNamespace(content=content if isinstance(content, str) or content is None
                              else json.dumps(content), refusal=refusal)
    return SimpleNamespace(
        choices=[SimpleNamespace(finish_reason=finish_reason, message=message)],
        usage=SimpleNamespace(prompt_tokens=usage[0], completion_tokens=usage[1],
                              total_tokens=usage[0] + usage[1]))


class FakeOpenAI:
    """Replays queued chat completions and returns deterministic embeddings."""

    def __init__(self, replies=None, dimensions=4):
        self.replies = list(replies or [])
        self.requests = []
        self.embedding_requests = []
        self.dimensions = dimensions
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.embeddings = SimpleNamespace(create=self._embed)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        if not self.replies:
            raise AssertionError("unexpected chat completion")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def _embed(self, model, input, dimensions=None):
        self.embedding_requests.append(list(input))
        data = [SimpleNamespace(index=i, embedding=[float(len(text) % 7), 1.0, 0.0, 0.5][:self.dimensions])
                for i, text in enumerate(input)]
        return SimpleNamespace(data=list(reversed(data)),
                               usage=SimpleNamespace(total_tokens=10 * len(input)))
