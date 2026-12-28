"""Separate an exception's scope from the duties that replace the disapplied rules.

DORA Article 16(1) is one paragraph with two parts. The first subparagraph says which
entities Articles 5 to 15 do not apply to. The second gives those entities eight duties
of their own, points (a) to (h). Every point unit repeats the first part, so a model
citing the exemption has to compress a 479-character list of entities and conditions
while also describing one point. The recorded X07 answers lost that way: conditions
were shortened, or one paraphrase was accepted in one trial and rejected in the next.

For a scope-only summary, use the complete source sentence. When the draft also
closely matches the cited duty, submit that duty in the source's words alongside
the scope for joint verification (`verification.answer_level_groups`). If we cannot
tell what the extra wording means, submit the original claim unchanged. Every
candidate still passes through the usual rules and model verifier.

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
_COMMON = frozenset("a an the of to by in on for with and or as at be is are its their that which this these those "
                    "such any from into under shall must not apply regulation article articles provision".split())
# DORA 16(1) enumerates five categories. Names may share a noun. A country,
# condition or bare Directive reference does not identify another category.
_ENTITY = re.compile(
    r"\b(?:certain )?(?:"
    r"(?P<investment>(?:small (?:and non-interconnected )?)?investment firms?)"
    r"|(?P<payment>(?:exempt(?:ed)? )?payment(?: institutions?(?: exempted (?:pursuant to|under) "
    r"Directive (?:\(EU\) )?2015/2366)?|(?= and electronic money institutions?\b)))"
    r"|(?P<directive>(?:institutions? exempted|exempted institutions?) (?:pursuant to|under) Directive 2013/36/EU"
    r"(?: (?:where Member States opted out|in respect of which Member States have decided not to apply "
    r"the option referred to in Article 2\(4\)(?: of this Regulation)?))?)"
    r"|(?P<electronic>(?:exempt(?:ed)? )?electronic money institutions?"
    r"(?: exempted (?:pursuant to|under) Directive 2009/110/EC)?)"
    r"|(?P<retirement>(?:small )?institutions? for occupational retirement provision))\b", re.I)
_LIST_SEPARATOR = re.compile(r"(?:[,;] (?:and )?| and )", re.I)
MIN_ENTITIES = 2
# Only a separate, affirmative duty of the same entities can be expanded.
# Do not split at the exemption's own "shall not apply".
_DUTY_START = re.compile(
    r"[,;.]\s+(?:however,\s+)?(?:(?:but|which|they|these entities)\s+)?(?:instead\s+)?"
    r"(?:must|shall(?!\s+not apply\b))\s+(?:(?:still|instead)\s+)?", re.I)
DUTY_SHARE = 0.5
# Parse the whole predicate. "not" belongs to "not subject to" or "do not
# apply to", but it reverses "exempt from". A bag of words cannot decide this.
_RULES = r"Articles 5 to 15(?: of (?:this Regulation|DORA))?"
_RULE_FIRST = re.compile(
    rf"(?:{_RULES}(?:, including the above requirements,)? (?:shall|do)"
    r"|(?:the )?simplified ICT risk management framework obligations do) not apply to (?P<entities>.+)", re.I)
_ENTITIES_FIRST = re.compile(
    rf"(?P<entities>.+) (?:are|shall be) (?:not subject to|exempt(?:ed)? from) {_RULES}", re.I)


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


def _clear_scope(scope: str, summary: str) -> bool:
    """Require a single exemption with a fully recognised list of entities.

    Any unconsumed words could change the subject, scope or polarity. A Member
    State condition is only allowed on the category it qualifies.
    """
    summary = summary.removesuffix(".")
    match = _RULE_FIRST.fullmatch(summary) or _ENTITIES_FIRST.fullmatch(summary)
    if not match:
        return False
    entities = match["entities"]
    pos = 0
    while entry := _ENTITY.match(entities, pos):
        if entry.end() == len(entities):
            return entities_named(scope, entities) >= MIN_ENTITIES
        separator = _LIST_SEPARATOR.match(entities, entry.end())
        if not separator:
            break
        pos = separator.end()
    return False


def entities_named(scope: str, statement: str) -> int:
    """Count each named category once, and only if present in the source."""
    def categories(text: str) -> set:
        return {match.lastgroup for match in _ENTITY.finditer(normalize(text))}

    return len(categories(scope) & categories(statement))


def _matches_duty(body: str, clause: str) -> bool:
    """Require a close, ordered match to the point after the affirmative modal.

    Allow omissions, inflections and two ways to name ICT risk management.
    Keep negation and extra words visible even when _words would discard them.
    """
    if _share(body, clause) < DUTY_SHARE:
        return False

    def tokens(text: str) -> list[str]:
        forms = {"detailing": "details", "including": "include"}
        text = normalize(text).casefold().replace("management of ict risk", "ict risk management")
        return [forms.get(w, w) for w in re.findall(r"\w+", text)
                if w not in {"a", "an", "the", "of", "for"}]

    # Consume the source in order so repeated words need distinct matches.
    source = iter(tokens(body))
    return all(word in source for word in tokens(clause))


def separate_scope(question: str, claims: list[dict], by_id: dict[str, dict], max_chars: int) -> list[dict]:
    """Replace the first drafted paraphrase of each separable exemption."""
    from regrag.exceptions import provision_key

    if not _ENGLISH_QUESTION.match(question.strip()):
        return claims
    result, done = [], set()
    for claim in claims:
        unit = by_id.get(claim["unit_id"]) or {}
        parts = (split_carve_out(claim["quote"])
                 if unit.get("modifies") and claim.get("source_type") == "eu_regulation"
                 and provision_key(unit) == ("DORA", "16", "1") else None)
        statement = claim["statement"]
        if parts is None or provision_key(unit) in done or len(parts["scope"]) > max_chars:
            result.append(claim)
            continue
        draft = normalize(statement)
        modal = _DUTY_START.search(draft)
        summary = draft[:modal.start()] if modal else draft
        if (not _clear_scope(parts["scope"], summary)
                or (modal and (len(parts["duty"]) > max_chars
                               or not _matches_duty(parts["body"], draft[modal.end():])))):
            # Neither discard a possible paraphrase nor substitute the wrong point.
            result.append(claim)
            continue
        done.add(provision_key(unit))
        # One drafted claim in two parts, so the claim limit is not exceeded in the answer.
        result.append({**claim, "statement": parts["scope"], "source_extract": SCOPE, "drafted_as": statement})
        if modal:
            result.append({**claim, "statement": parts["duty"], "source_extract": DUTY})
    return result


def states_scope_only(claim: dict) -> bool:
    """The claim gives the exemption but not the duty in the point it is cited to."""
    return claim.get("source_extract") == SCOPE and not claim.get("merged_from")
