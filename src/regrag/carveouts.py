"""Separate an exception's scope from the duties that replace the disapplied rules.

DORA Article 16(1) is one paragraph with two parts. The first subparagraph says which
entities Articles 5 to 15 do not apply to. The second gives those entities eight duties
of their own, points (a) to (h). Every point unit repeats the first part, so a model
citing the exemption has to compress a 479-character list of entities and conditions
while also describing one point. The recorded X07 answers lost that way: conditions
were shortened, or one paraphrase was accepted in one trial and rejected in the next.

When a draft already states such an exemption, this module replaces the paraphrase
with the complete source sentence. If the draft also described the cited point, that
duty becomes a second claim in the source's words; verification then judges both
together (`verification.answer_level_groups`). Nothing is approved here: the extract
passes the same rules and the same model verifier as any other claim.

The choice to mention the exemption stays with the model. A draft that omits it, or
that states it for one listed entity only, is left alone. The layout must match exactly;
other wording keeps the usual pipeline. English questions only: the text is English.
"""
import re

from regrag.text import normalize, squash

SCOPE = "carve_out"
DUTY = "carve_out_duty"

# "Articles 5 to 15 of this Regulation shall not apply to <entities>."
_SCOPE_LINE = re.compile(r"^(?:\d+[a-z]?\.\s+)?(?P<scope>(?:Articles?|Paragraphs?)\s+\d[^.]*?"
                         r"\bshall not apply to\b[^.]+\.)$")
_DUTY_LEAD = re.compile(r"^(?P<lead>(?:Without prejudice to the first subparagraph, )?the \w+ listed in "
                        r"the first subparagraph shall):$", re.I)
_POINT = re.compile(r"^\((?P<point>[a-z]{1,3})\)\s+(?P<body>.+?)[;.]?$")
_ENGLISH_QUESTION = re.compile(r"^(?:what|which|how|when|who|must|do|does|is|are|can|under|to)\b", re.I)
_EXEMPTS = re.compile(r"\bnot\s+(?:apply|applicable|(?:be\s+)?subject\s+to)\b|\bexempt(?:s|ed)?\b.*\bfrom\b", re.I)
_COMMON = frozenset("a an the of to by in on for with and or as at be is are its their that which this these those "
                    "such any from into under shall must not apply regulation article articles provision".split())
# Naming two listed entities means the draft summarises the list; naming one can be a
# complete answer to a narrow question. Word overlap cannot tell these apart: a recorded
# summary that lost a whole category and a correct answer about one category both
# contain 44% of the source's words.
MIN_ENTITIES = 2
# A draft describes the duty in the cited point if it shares half of its content words
# (recorded drafts: 0.18 without the duty, 0.77 or more with it) or if it says that
# something is still required. A duty paraphrased in other words must not disappear.
DUTY_SHARE = 0.5
_REQUIRES = re.compile(r"\b(?:must|shall(?!\s+not\s+apply)|required?|requires|ha(?:s|ve)\s+to|needs?\s+to|obliged"
                       r"|instead|however|but|still|remain)\b", re.I)


def split_carve_out(text: str) -> dict | None:
    """The scope sentence, the duty lead-in and the point of one unit, or None."""
    lines = [squash(line) for line in text.splitlines() if line.strip()]
    if len(lines) != 3:  # sub-points or extra subparagraphs would need their own reading
        return None
    scope, lead, point = _SCOPE_LINE.match(lines[0]), _DUTY_LEAD.match(lines[1]), _POINT.match(lines[2])
    if not (scope and lead and point):
        return None
    lead_in = lead["lead"]
    return {"scope": scope["scope"], "point": point["point"], "body": point["body"],
            "duty": f"{lead_in[0].upper()}{lead_in[1:]} {point['body']}."}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", normalize(text).casefold())) - _COMMON


def _share(source: str, statement: str) -> float:
    words = _words(source)
    return len(words & _words(statement)) / len(words) if words else 0.0


def entities_named(scope: str, statement: str) -> int:
    """How many entries of the exempted list the statement names, by words unique to each."""
    listed = [_words(item) for item in re.split(r"[,;]", scope.split("shall not apply to", 1)[1])]
    present = _words(statement)
    return sum(bool((words - set().union(*listed[:i], *listed[i + 1:])) & present)
               for i, words in enumerate(listed))


def separate_scope(question: str, claims: list[dict], by_id: dict[str, dict], max_chars: int) -> list[dict]:
    """Replace the first drafted paraphrase of each separable exemption."""
    from regrag.exceptions import provision_key

    if not _ENGLISH_QUESTION.match(question.strip()):
        return claims
    result, done = [], set()
    for claim in claims:
        unit = by_id.get(claim["unit_id"]) or {}
        parts = (split_carve_out(claim["quote"])
                 if unit.get("modifies") and claim.get("source_type") == "eu_regulation" else None)
        statement = claim["statement"]
        if (parts is None or provision_key(unit) in done or len(parts["scope"]) > max_chars
                or not _EXEMPTS.search(statement) or entities_named(parts["scope"], statement) < MIN_ENTITIES):
            result.append(claim)
            continue
        done.add(provision_key(unit))
        # One drafted claim in two parts, so the claim limit is not exceeded in the answer.
        result.append({**claim, "statement": parts["scope"], "source_extract": SCOPE, "drafted_as": statement})
        if len(parts["duty"]) <= max_chars and (
                _share(parts["body"], statement) >= DUTY_SHARE or _REQUIRES.search(statement)):
            result.append({**claim, "statement": parts["duty"], "source_extract": DUTY})
    return result


def states_scope_only(claim: dict) -> bool:
    """The claim gives the exemption but not the duty in the point it is cited to."""
    return claim.get("source_extract") == SCOPE and not claim.get("merged_from")
