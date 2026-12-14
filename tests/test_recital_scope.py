"""One cited Code subpoint can include a governing lead-in several lines above it."""
import json
from pathlib import Path

import pytest

from conftest import FakeOpenAI, completion
from regrag.generation import MAX_STATEMENT_CHARS, GenerationError, Generator
from regrag.pipeline import Assistant
from regrag.recitals import recital_scope
from regrag.verification import ModelVerifier
from test_claim_repair import verdicts
from test_exception_answers import FixedRetriever

CASES = json.loads((Path(__file__).parents[1] / "eval/optimality/cases.json").read_text())["cases"]
CASE = next(case for case in CASES if case["id"] == "E07")
QUESTION = CASE["question"]
PAGE = dict(CASE["references"][0], article=None, paragraph=None, point=None, source_type="voluntary_code",
            article_title="General-Purpose AI Code of Practice: Copyright", ordinal=2)
OTHER = dict(PAGE, id="GPAI_COPYRIGHT-page-5-part-1", ordinal=4, label="PDF page 5, part 1",
             text="Measure 1.3. Signatories commit to employ web-crawlers that follow the Robot Exclusion Protocol.")


def ask(*replies):
    client = FakeOpenAI(list(replies))
    retriever = FixedRetriever([OTHER, PAGE], [OTHER["id"], PAGE["id"]])
    bot = Assistant(retriever, Generator(client, "chat"), ModelVerifier(client, "judge"), claim_repair=True)
    return bot.ask(QUESTION), client.requests


def test_nested_recital_preserves_attribution_and_both_conditions_without_other_measures():
    result, calls = ask(completion({"answers_question": True}), verdicts("supported"))
    assert [r["response_format"]["json_schema"]["name"] for r in calls] == ["recital_relevance", "claim_verdicts"]
    assert result["generation_stats"]["recital_scope"] == "recital (c)(iii)"
    [claim] = result["claims"]
    assert claim["unit_id"] == PAGE["id"] and claim["quote"] == PAGE["text"]
    assert claim["support"] == "supported"
    passage = claim["statement"]
    assert passage.startswith("The Signatories hereby acknowledge that Union law")
    assert "conditions of lawful access" in passage
    assert "has not been expressly reserved by their rightsholders in an appropriate manner" in passage
    assert passage.endswith("Article 4(3) of Directive (EU) 2019/790.")
    assert "web-crawlers" not in passage and "protocol" not in passage.lower()
    assert "exclusive rights that are preventive" not in passage
    relevance, verification = [json.loads(c["messages"][1]["content"]) for c in calls]
    assert relevance["passage"] == verification["items"][0]["statement"] == passage
    assert PAGE["text"] in verification["items"][0]["evidence"]
    assert result["usage"]["total_tokens"] == 240


def test_irrelevant_passage_abstains_without_wider_generation():
    result, calls = ask(completion({"answers_question": False}))
    assert len(calls) == 1 and not result["claims"] and not result["generation_stats"]["recital_relevant"]
    assert result["status"] == "insufficient_evidence"


@pytest.mark.parametrize("reply", [{}, {"answers_question": "yes"}, {"answers_question": 1}, []])
def test_bad_relevance_response_never_approves_the_extract(reply):
    client = FakeOpenAI([completion(reply)])
    with pytest.raises(GenerationError, match="relevance") as exc:
        Generator(client, "chat").generate(QUESTION, [PAGE])
    assert exc.value.usage["total_tokens"] == 120


def test_scope_rejection_does_not_allow_a_rewrite_from_another_measure():
    result, calls = ask(completion({"answers_question": True}), verdicts("partial", failed="actor"))
    assert len(calls) == 2 and not result["claims"] and "claim_repair" not in result
    assert result["rejected_claims"][0]["failed_checks"] == ["actor"]
    assert result["status"] == "insufficient_evidence"


@pytest.mark.parametrize("question", [
    QUESTION.replace("(iii)", "(ii)"), QUESTION.replace("(c)", "(b)"), QUESTION.replace("2025", "2024"),
    QUESTION.replace("Copyright", "Transparency"), QUESTION.replace("(c)(iii)", "(c)"),
    QUESTION + " Also describe Measure 1.3.", QUESTION.replace("exception?", "exception and recital (d)?"),
    "What conditions does the GPAI Copyright Chapter set for the exception under Measure 1.3?",
])
def test_other_questions_do_not_select_the_subpoint(question):
    assert recital_scope(question, {"E1": PAGE}, MAX_STATEMENT_CHARS) is None


def test_no_guessing_on_truncated_ambiguous_or_externally_qualified_material():
    for changes in ({"text": PAGE["text"].split("(d) The commitments")[0]},
                    {"text": PAGE["text"].replace("(c) The Signatories", "(c) Providers")},
                    {"text": PAGE["text"].replace("(ii) provides", "(iii) provides")},
                    {"text": PAGE["text"].replace("Recitals", "Measures")},
                    {"version": "another edition"}, {"source_sha256": "changed"}, {"exceptions": ["another"]}):
        assert recital_scope(QUESTION, {"E1": dict(PAGE, **changes)}, MAX_STATEMENT_CHARS) is None
    assert recital_scope(QUESTION, {"E1": PAGE, "E2": PAGE}, MAX_STATEMENT_CHARS) is None
    assert recital_scope(QUESTION, {"E1": PAGE}, 100) is None


def test_locator_uses_the_retrieved_markers_not_a_page_number_or_case_id():
    text = PAGE["text"].replace("(c) The Signatories", "(g) The Signatories").replace("(iii)", "(iv)")
    unit = dict(PAGE, text=text, id="another-page")
    unit.pop("source_sha256")  # Azure Search does not return this field
    q = "What conditions apply to the exception under recital (g) (iv) of the GPAI Copyright Chapter?"
    eid, locator, statement = recital_scope(q, {"E7": unit}, MAX_STATEMENT_CHARS)
    assert (eid, locator) == ("E7", "recital (g)(iv)")
    assert "lawful access" in statement


def test_ordinary_code_question_keeps_full_generation():
    client = FakeOpenAI([completion({"claims": [{"excerpt_id": "E1", "statement": "A web-crawler statement."}]})])
    result = Generator(client, "chat").generate("What does Measure 1.3 cover?", [OTHER, PAGE])
    assert result["claims"][0]["unit_id"] == OTHER["id"]
    assert client.requests[0]["response_format"]["json_schema"]["name"] == "grounded_answer"
