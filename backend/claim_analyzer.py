import re
import unicodedata
from dataclasses import dataclass, field
from typing import List


# ============================================================
# CLAIM ANALYSIS RESULT
# ============================================================

@dataclass
class ClaimAnalysis:

    claim: str

    subject: str = ""

    relation: str = ""

    object: str = ""

    claim_type: str = "GENERAL"

    entities: List[str] = field(default_factory=list)

    numbers: List[str] = field(default_factory=list)

    important_words: List[str] = field(default_factory=list)

    targeted_queries: List[str] = field(default_factory=list)


# ============================================================
# STOP WORDS
# ============================================================

STOP_WORDS = {
    "the",
    "a",
    "an",
    "is",
    "was",
    "were",
    "are",
    "be",
    "been",
    "being",
    "for",
    "of",
    "to",
    "in",
    "on",
    "at",
    "and",
    "or",
    "with",
    "by",
    "from",
    "as",
    "who",
    "what",
    "when",
    "where",
    "how",
    "did",
    "does",
    "do",
    "has",
    "have",
    "had",
    "that",
    "this",
    "these",
    "those",
    "it",
    "its",
    "he",
    "she",
    "they",
    "his",
    "her",
    "their",
    "during",
    "into",
    "through",
    "about",
    "after",
    "before",
    "than",
    "which",
    "would",
    "could",
    "should",
}


# ============================================================
# TOKENIZATION
# ============================================================

def tokenize(text: str) -> List[str]:

    return re.findall(
        r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",
        text
    )


def important_words(text: str) -> List[str]:

    words = tokenize(text)

    result = []

    for word in words:

        if word.lower() in STOP_WORDS:
            continue

        if len(word) <= 1:
            continue

        result.append(word)

    return result


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_text(text: str) -> str:

    text = text.strip()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text


def ascii_compatibility_fold(text: str) -> str:
    """
    Return ``text`` with every character that has a pure-ASCII compatibility
    spelling rewritten to that spelling (``"H\u2082O"`` -> ``"H2O"``).

    Every tokenizer and extraction pattern in this module matches with
    ASCII-only character classes, so a subscript silently breaks a formula into
    pieces: ``"Carbon dioxide is CO\u2082."`` yielded no object at all while the
    identical sentence written ``CO2`` yielded the object ``CO2``. An empty
    object caps a claim at CONTEXT, so a chemically correct answer was reported
    as UNCERTAIN.

    Only characters whose decomposition is entirely ASCII are touched. Accented
    letters (``"\u00e9"`` decomposes to ``"e"`` plus a combining mark), ``"\u00b0"`` and
    ``"\u00bd"`` keep their exact original spelling, so behavior for text that does
    not contain ASCII-foldable characters is unchanged.
    """

    if not text or text.isascii():

        return text

    folded = []

    for character in text:

        replacement = unicodedata.normalize(
            "NFKD",
            character
        )

        if replacement != character and replacement.isascii():

            folded.append(replacement)

        else:

            folded.append(character)

    return "".join(folded)


def remove_terminal_punctuation(text: str) -> str:

    return re.sub(
        r"[.!?,;:]+$",
        "",
        text.strip()
    )


def remove_leading_article(text: str) -> str:

    return re.sub(
        r"^(the|a|an)\s+",
        "",
        text.strip(),
        flags=re.IGNORECASE
    ).strip()


# ============================================================
# ENTITY EXTRACTION
# ============================================================

def extract_entities(claim: str) -> List[str]:

    entities = []

    # Find multi-word proper names in their ORIGINAL order.
    patterns = re.findall(
        r"\b[A-Z][A-Za-z0-9-]*(?:\s+[A-Z][A-Za-z0-9-]*)+",
        claim
    )

    for entity in patterns:

        entity = remove_terminal_punctuation(
            entity.strip()
        )

        if len(entity) < 2:
            continue

        if entity not in entities:
            entities.append(entity)

    # Single capitalized words
    single_words = re.findall(
        r"\b[A-Z][A-Za-z0-9-]*\b",
        claim
    )

    for word in single_words:

        if word in {
            "The",
            "A",
            "An",
            "In",
            "On",
            "For",
            "During",
            "After",
            "Before",
        }:
            continue

        # Don't add a word that already belongs to
        # a multi-word entity.
        belongs_to_entity = False

        for entity in entities:

            if re.search(
                r"\b" + re.escape(word) + r"\b",
                entity
            ):
                belongs_to_entity = True
                break

        if not belongs_to_entity and word not in entities:
            entities.append(word)

    return entities


# ============================================================
# NUMBER EXTRACTION
# ============================================================

def extract_numbers(claim: str) -> List[str]:

    numbers = re.findall(
        r"\b\d{2,4}\b",
        claim
    )

    # Preserve order and remove duplicates
    result = []

    for number in numbers:

        if number not in result:
            result.append(number)

    return result


# ============================================================
# SUBJECT EXTRACTION
# ============================================================

# ============================================================
# SUBJECT EXTRACTION
# ============================================================

# Words that end a leading common-noun subject phrase ("the war ended
# with...", "the conflict officially ended...") so the subject resolves to
# "war"/"conflict" rather than the following verb phrase.
_SUBJECT_STOP_WORDS = {
    "is", "are", "was", "were", "has", "have", "had", "be", "been", "being",
    "became", "become", "remains", "remained", "named", "called",
    "serves", "served", "ended", "ends", "end", "concluded", "concludes",
    "began", "begin", "begun", "start", "started", "starts", "founded",
    "established", "created", "born", "invented", "built", "constructed",
    "opened", "closed", "released", "declared", "signed", "surrendered",
    "invaded", "attacked", "joined", "worked", "associated", "occurred",
    "marked", "celebrated", "announced", "made", "developed", "produced",
    "launched", "ran", "held", "took", "flowed", "flows", "flow",
    "erupted", "of", "in", "on", "to", "with", "from", "for", "by", "at",
    "as", "into", "over", "under", "through", "officially", "formally",
    "finally", "ultimately",
}

# Closed-class adverbs that end a subject noun phrase and open its predicate
# ("the Moon never produces...", "the Moon simply reflects..."). They are
# open-form adverbs that can never be a noun head, so cutting the subject at
# them is a grammatical boundary rather than a growing vocabulary of verbs.
_PREDICATE_ADVERBS = {
    "never", "not", "simply", "merely", "always", "often", "usually",
    "sometimes", "also", "still", "ever", "already", "now", "again",
    "commonly", "generally", "fully", "completely",
}


def _inflected_verb_base(token):
    """Return the base verb form of an inflected token, if it is a verb.

    "produces" -> "produce", "reflects" -> "reflect", "orbits" -> "orbit",
    "ended" -> "end", "has" -> "has". Non-verbs ("phases", "years") return
    None because their bases are not in ``_VERB_TAGS``.
    """
    low = re.sub(r"[^a-z']", "", (token or "").lower())

    if low in _VERB_TAGS:
        return low

    candidates = set()

    if low.endswith("ies") and len(low) > 4:
        candidates.add(low[:-3] + "y")

    if low.endswith("es") and len(low) > 3:
        candidates.add(low[:-2])
        candidates.add(low[:-1])

    if low.endswith("s") and len(low) > 3:
        candidates.add(low[:-1])

    if low.endswith("ing") and len(low) > 5:
        candidates.add(low[:-3])
        candidates.add(low[:-3] + "e")

    if low.endswith("ed") and len(low) > 4:
        candidates.add(low[:-2])
        candidates.add(low[:-1])

    for candidate in candidates:

        if candidate in _VERB_TAGS:
            return candidate

    return None

def extract_subject(
    claim: str,
    entities: List[str]
) -> str:

    # Anaphoric-subject preference: when the claim opens with an article
    # followed by a lowercase common-noun phrase ("the war ended...",
    # "thus, the conflict officially ended..."), that noun phrase IS the
    # subject. Falling back to entities[0] would pick an incidental proper
    # noun ("V-E Day", "Japan Day") that is actually the object.
    anaphor = re.match(
        r"^(?:(?:thus|so|therefore|overall|meanwhile|then|finally|indeed|"
        r"as\s+a\s+result|in\s+short|in\s+sum)\s*,?\s+)?"
        r"(?:the|a|an)\s+"
        r"[a-z][\w'&-]+(?:\s+[a-z][\w'&-]+){0,2}\b",
        claim,
        flags=re.IGNORECASE,
    )

    if anaphor:

        matched = re.sub(
            r"^(?:(?:thus|so|therefore|overall|meanwhile|then|finally|"
            r"indeed|as\s+a\s+result|in\s+short|in\s+sum)\s*,?\s+)?"
            r"(?:the|a|an)\s+",
            "",
            anaphor.group(0),
            flags=re.IGNORECASE,
        ).strip()

        tokens = matched.split()

        # Cut the noun phrase short at the first verb, adverb, or preposition
        # so "the war ended with..." resolves to "war", "the Moon never
        # produces..." resolves to "moon", and "the Moon simply reflects..."
        # resolves to "moon".
        stop = next(
            (
                index
                for index, token in enumerate(tokens)
                if token.lower() in _SUBJECT_STOP_WORDS
                or token.lower() in _PREDICATE_ADVERBS
                or _inflected_verb_base(token) is not None
            ),
            None,
        )

        if stop is not None:

            tokens = tokens[:stop]

        if tokens:

            return " ".join(tokens).strip()

    # --------------------------------------------------------
    # Multi-word proper-noun subject: prefer the full leading capitalized
    # phrase ("Victory in Europe Day", "World War II", "Nikolaj
    # Coster-Waldau") over a later incidental entity ("Europe Day" must not
    # become the subject of a "Victory in Europe Day" claim). The phrase ends
    # at the first lowercase predicate word, so "ended"/"was celebrated" is
    # never absorbed. Parenthetical glosses are dropped.
    # --------------------------------------------------------

    leading = re.match(
        r"^[A-Z][A-Za-z0-9'&.\-]*"
        r"(?:"
        r"\s+(?:of|in|on|at|for|and|or|the|a|an|by|to|with|from|"
        r"de|del|di|von|van|da|du|la|le|'s)\s*[A-Z][A-Za-z0-9'&.\-]*"
        r"|"
        r"\s+[A-Z][A-Za-z0-9'&.\-]*"
        r"|"
        r"\s*\([^)]*\)"
        r")*",
        claim,
    )

    if leading:

        phrase = re.sub(
            r"\s*\([^)]*\)\s*$",
            "",
            leading.group(0),
        ).strip()

        # Only a true multi-word name is preferred over the entity fallback;
        # a lone capitalized adjective/determiner ("Over", "During") is never
        # treated as a subject.
        if phrase and len(phrase.split()) > 1:

            return remove_terminal_punctuation(phrase)

    if not entities:
        return ""

    subject = entities[0]

    subject = remove_terminal_punctuation(
        subject
    )

    subject = remove_leading_article(
        subject
    )

    return subject


# ============================================================
# PATENT ANALYSIS
# ============================================================

def analyze_patent(
    claim: str,
    subject: str
):

    text = claim.lower()

    relation = ""

    object_text = ""

    # Preserve the identifying details needed for evidence matching. The
    # former generic fallback parsed "U.S. Patent 174,465" as object "U",
    # which made a direct patent-number comparison impossible downstream.
    match = re.search(
        r"\b(?:was|were)\s+granted\s+(?:the\s+)?(?:u\.?s\.?\s+)?patent\s+(?:no\.?\s+)?"
        r"([\d,]+)\s+for\s+(?:the\s+)?(.+?)(?:\s+on\s+(.+?))?[.!?]*$",
        claim,
        flags=re.IGNORECASE,
    )
    if match:
        relation = "granted a patent"
        patent_number = match.group(1).replace(",", "")
        invention = remove_terminal_punctuation(match.group(2).strip())
        date = remove_terminal_punctuation((match.group(3) or "").strip())
        object_text = " ".join(value for value in (patent_number, invention, date) if value)
        return relation, object_text

    # --------------------------------------------------------
    # "was granted a patent for the telephone"
    # --------------------------------------------------------

    match = re.search(
        r"\b(?:was|were)\s+granted\s+(?:a|the)\s+patent\s+for\s+(?:the\s+)?(.+?)(?:\s+in\s+\d{2,4})?[.!?]*$",
        claim,
        flags=re.IGNORECASE
    )

    if match:

        relation = "granted a patent"

        object_text = match.group(1).strip()

        object_text = re.sub(
            r"\s+in\s+\d{2,4}$",
            "",
            object_text,
            flags=re.IGNORECASE
        )

        object_text = remove_terminal_punctuation(
            object_text
        )

        return relation, object_text

    # --------------------------------------------------------
    # "was granted the telephone patent in 1900"
    # --------------------------------------------------------

    match = re.search(
        r"\b(?:was|were)\s+granted\s+(?:the\s+)?(.+?)\s+patent(?:\s+in\s+\d{2,4})?[.!?]*$",
        claim,
        flags=re.IGNORECASE
    )

    if match:

        relation = "granted a patent"

        object_text = match.group(1).strip()

        object_text = re.sub(
            r"\s+patent$",
            "",
            object_text,
            flags=re.IGNORECASE
        )

        object_text = remove_terminal_punctuation(
            object_text
        )

        return relation, object_text

    # --------------------------------------------------------
    # Generic patent claim
    # --------------------------------------------------------

    if "patent" in text:

        relation = "granted a patent"

        # Try to identify object after "for"
        match = re.search(
            r"\bpatent\s+for\s+(?:the\s+)?(.+?)(?:\s+in\s+\d{2,4})?[.!?]*$",
            claim,
            flags=re.IGNORECASE
        )

        if match:

            object_text = match.group(1).strip()

            object_text = re.sub(
                r"\s+in\s+\d{2,4}$",
                "",
                object_text,
                flags=re.IGNORECASE
            )

            object_text = remove_terminal_punctuation(
                object_text
            )

    return relation, object_text


# ============================================================
# BIRTH DATE ANALYSIS
# ============================================================

_BIRTH_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
)

# Full birth-date expressions such as "born on 4 March 1847" or
# "born on March 4, 1847". The optional day-first form keeps the day distinct
# from the 4-digit year so "born 3 March 1847" is not misread.
BIRTH_DATE_FULL_RE = re.compile(
    rf"\bborn\s+(?:on\s+)?(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?"
    rf"{_BIRTH_MONTH}(?:\.)?\s+(?:\d{{1,2}}(?:st|nd|rd|th)?\s*,?\s*)?\d{{4}}\b",
    flags=re.IGNORECASE,
)

# Year-only birth expressions such as "born in 1847". A 4-digit number right
# after "born in" is a date, never a birthplace.
BIRTH_DATE_YEAR_RE = re.compile(
    rf"\bborn\s+(?:in|on)\s+(?:the\s+)?\d{{4}}\b",
    flags=re.IGNORECASE,
)

_BIRTHDATE_WORK_RE = re.compile(
    r"\bwas\s+born\s+(?:on|in)\s+(.+?)[.!?]*$",
    flags=re.IGNORECASE,
)

_BIRTHDATE_SHORT_RE = re.compile(
    r"\bborn\s+(?:on|in)\s+(.+?)[.!?]*$",
    flags=re.IGNORECASE,
)


def analyze_birthdate(
    claim: str
):

    match = _BIRTHDATE_WORK_RE.search(claim)

    if not match:

        match = _BIRTHDATE_SHORT_RE.search(claim)

    if match:

        object_text = re.sub(
            r"\s+in\s+\d{2,4}$",
            "",
            match.group(1),
            flags=re.IGNORECASE
        )

        object_text = remove_terminal_punctuation(
            object_text
        )

        return "born", object_text

    return "born", ""


# ============================================================
# BIRTHPLACE ANALYSIS
# ============================================================

def analyze_birthplace(
    claim: str
):

    # --------------------------------------------------------
    # "was born in India"
    # --------------------------------------------------------

    match = re.search(
        r"\bwas\s+born\s+in\s+(.+?)[.!?]*$",
        claim,
        flags=re.IGNORECASE
    )

    if match:

        relation = "born"

        object_text = remove_terminal_punctuation(
            match.group(1)
        )

        return relation, object_text

    # --------------------------------------------------------
    # "born in India"
    # --------------------------------------------------------

    match = re.search(
        r"\bborn\s+in\s+(.+?)[.!?]*$",
        claim,
        flags=re.IGNORECASE
    )

    if match:

        relation = "born"

        object_text = remove_terminal_punctuation(
            match.group(1)
        )

        return relation, object_text

    return "", ""


# ============================================================
# ASSOCIATION ANALYSIS
# ============================================================

def analyze_association(
    claim: str,
    subject: str,
    entities: List[str]
):

    text = claim.lower()

    association_patterns = [
        r"\bworked\s+with\b",
        r"\bworked\s+for\b",
        r"\bworked\s+at\b",
        r"\bassociated\s+with\b",
        r"\bjoined\b",
        r"\bserved\s+at\b",
        r"\bserved\s+with\b",
        r"\bserved\s+for\b",
        r"\bemployee\s+of\b",
        r"\bmember\s+of\b",
    ]

    relation = ""

    for pattern in association_patterns:

        match = re.search(
            pattern,
            text
        )

        if match:

            relation = (
                claim[
                    match.start():
                    match.end()
                ]
            )

            break

    object_text = ""

    # --------------------------------------------------------
    # If there is a second entity, it is usually the object.
    # --------------------------------------------------------

    for entity in entities:

        if entity.lower() == subject.lower():
            continue

        object_text = entity
        break

    # --------------------------------------------------------
    # If no second entity was detected, extract after relation.
    # --------------------------------------------------------

    if not object_text and relation:

        pattern = re.escape(
            relation
        ) + r"\s+(.+?)[.!?]*$"

        match = re.search(
            pattern,
            claim,
            flags=re.IGNORECASE
        )

        if match:

            object_text = remove_terminal_punctuation(
                match.group(1)
            )

            object_text = remove_leading_article(
                object_text
            )

    return relation.strip(), object_text.strip()


# ============================================================
# FOUNDING ANALYSIS
# ============================================================
def analyze_founding(
    claim: str,
    subject: str,
    numbers: List[str]
):

    text = claim.lower()

    founding_patterns = [
        r"\bwas\s+established\b",
        r"\bwere\s+established\b",
        r"\bestablished\b",

        r"\bwas\s+founded\b",
        r"\bwere\s+founded\b",
        r"\bfounded\b",

        r"\bwas\s+created\b",
        r"\bwere\s+created\b",
        r"\bcreated\b",

        r"\bwas\s+formed\b",
        r"\bwere\s+formed\b",
        r"\bformed\b",

        r"\bwas\s+started\b",
        r"\bwere\s+started\b",
        r"\bstarted\b",

        r"\bbegan\b",
    ]

    relation = ""

    for pattern in founding_patterns:

        match = re.search(
            pattern,
            text
        )

        if match:

            relation = claim[
                match.start():
                match.end()
            ].strip()

            break

    # --------------------------------------------------------
    # Normalize equivalent founding relations.
    #
    # Keep the actual semantic relation instead of blindly
    # converting everything to "established".
    # --------------------------------------------------------

    relation_lower = relation.lower()

    if "founded" in relation_lower:
        relation = "founded"

    elif "established" in relation_lower:
        relation = "established"

    elif "created" in relation_lower:
        relation = "created"

    elif "formed" in relation_lower:
        relation = "formed"

    elif "started" in relation_lower:
        relation = "started"

    elif "began" in relation_lower:
        relation = "began"

    # --------------------------------------------------------
    # Founding claims normally use the year as the object.
    # --------------------------------------------------------

    object_text = ""

    if numbers:
        object_text = numbers[0]

    return relation, object_text


# ============================================================
# GENERAL RELATION ANALYSIS
# ============================================================

# A date or bare year used as the value of a general factual claim
# ("ended in 1945", "ended on September 2, 1945", "started in 1901").
_GENERAL_DATE_RE = re.compile(
    r"(?P<date>"
    r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\.?\s*,?\s+\d{4}\b|"
    r"[A-Za-z]+\.?\s+\d{1,2}(?:st|nd|rd|th)?\s*,?\s+\d{4}\b|"
    r"\d{4}\b"
    r")",
    re.IGNORECASE,
)

_VERB_TAGS = {
    "is", "are", "was", "were", "has", "have", "had", "be", "been", "being",
    "do", "does", "did",
    "became", "become", "remains", "remained", "named", "called",
    "serves", "served", "ended", "ends", "end", "concluded", "concludes",
    "began", "begin", "begun", "starts", "start", "started", "founded",
    "established", "created", "born", "invented", "built", "constructed",
    "opened", "closed", "released", "declared", "signed", "surrendered",
    "invaded", "attacked", "joined", "worked", "associated", "occurred",
    "marked", "celebrated", "announced", "made", "developed", "produced",
    "launched", "ran", "held", "took", "done", "going", "erupted",
    # Bare stems of common finite verbs so third-person agreement forms
    # ("produces", "reflects", "orbits") can be recovered generically by
    # stripping the -s/-es suffix. These are true verbs, never noun heads.
    "produce", "reflect", "orbit", "rotate", "revolve", "occur",
    "contain", "boil",
}


def analyze_general(
    claim: str,
    subject: str,
    entities: List[str]
):

    relation = ""
    object_text = ""

    # Remove subject from beginning
    remaining = claim

    remaining = re.sub(
        r"^(?:thus|so|therefore|overall|meanwhile|then|finally|indeed|"
        r"as\s+a\s+result|in\s+short|in\s+sum)\s*,?\s+",
        "",
        remaining,
        flags=re.IGNORECASE
    )

    remaining = re.sub(
        r"^(?:the|a|an)\s+",
        "",
        remaining,
        flags=re.IGNORECASE
    )

    if subject:

        remaining = re.sub(
            r"^" + re.escape(subject),
            "",
            remaining,
            flags=re.IGNORECASE
        ).strip()

    remaining = remove_terminal_punctuation(
        remaining
    )

    # --------------------------------------------------------
    # Copular complement: "<subject> is/was <complement>"
    # --------------------------------------------------------

    copular = re.match(
        r"^(?:is|are|was|were|remains|remained|became|become|is\s+generally\s+considered|"
        r"is\s+considered|serves\s+as|served\s+as|named|called)\s+(.+)$",
        remaining,
        flags=re.IGNORECASE,
    )

    if copular:

        verb = re.match(
            r"^(?:is|are|was|were|remains|remained|became|become|"
            r"is\s+generally\s+considered|is\s+considered|serves\s+as|"
            r"served\s+as|named|called)",
            remaining,
            flags=re.IGNORECASE,
        ).group(0)

        complement = copular.group(1).strip()

        # Preserve polarity on the relation: "are not caused by X" keeps the
        # negation with the verb ("are not") and the object is stripped of the
        # negator, so a negated claim is not confused with its positive form.
        negated = re.match(
            r"^(?:not|never)\s+",
            complement,
            flags=re.IGNORECASE,
        )

        if negated:

            return (
                verb.lower() + " " + negated.group(0).strip().lower(),
                complement[negated.end():].strip(),
            )

        return verb.lower(), complement

    # --------------------------------------------------------
    # Date-valued event: "<subject> <predicate> <value>" where the
    # value is a date or a bare year ("ended in 1945", "ended on
    # September 2, 1945", "was created in 1901"). The predicate is
    # the text that precedes the date.
    # --------------------------------------------------------

    date_match = re.search(
        _GENERAL_DATE_RE,
        remaining,
    )

    if date_match:

        predicate = remaining[:date_match.start()].strip().rstrip(" ,;:-")
        predicate = re.sub(r"\([^)]*\)", " ", predicate).strip()
        relation = predicate or "occurred"
        return relation, remove_terminal_punctuation(date_match.group("date").strip())

    # --------------------------------------------------------
    # Negated action predicate: "<subject> does not <verb> <object>"
    # ("The Moon does not produce its own light.")
    # --------------------------------------------------------

    negated_action = re.match(
        r"^(?P<aux>does|do|did)\s+not\s+(?P<verb>[A-Za-z]+)\b\s*(?P<obj>.+)$",
        remaining,
        flags=re.IGNORECASE,
    )

    if negated_action and _inflected_verb_base(negated_action.group("verb")):

        relation = "{} not {}".format(
            negated_action.group("aux").lower(),
            negated_action.group("verb"),
        )

        return relation, negated_action.group("obj").strip()

    # --------------------------------------------------------
    # Ordinary action predicate: "<subject> <verb> <object>" with an optional
    # leading adverb ("the Moon has phases", "the Moon never produces its own
    # light", "the Moon simply reflects sunlight"). The adverb stays with the
    # relation so polarity and register are not lost.
    # --------------------------------------------------------

    adverb_pattern = r"(?:" + "|".join(
        re.escape(adverb)
        for adverb in sorted(_PREDICATE_ADVERBS, key=len, reverse=True)
    ) + r")"

    adverb_match = re.match(
        r"^(?:(?:{adv})\s+)+".format(adv=adverb_pattern),
        remaining,
        flags=re.IGNORECASE,
    )

    pred_rest = remaining[adverb_match.end():].strip() if adverb_match else remaining

    verb_object = re.match(
        r"^(?P<verb>[A-Za-z]+)\s+(?P<obj>.+)$",
        pred_rest,
        flags=re.IGNORECASE,
    )

    if verb_object and _inflected_verb_base(verb_object.group("verb")):

        relation = verb_object.group("verb").lower()

        if adverb_match:

            relation = adverb_match.group(0).strip().lower() + " " + relation

        return relation, verb_object.group("obj").strip()

    object_text = ""

    if len(entities) > 1:

        for entity in entities:

            if entity.lower() != subject.lower():

                object_text = entity
                break

    return relation.strip(), object_text.strip()


def analyze_capital(
    claim: str
):
    """Extract the country/city pair from a capital-city claim.

    Both natural phrasings are normalized to the same representation so the
    classifier can compare them against evidence stated in either order:
      "The capital of France is Paris."  -> country="France", city="Paris"
      "Paris is the capital of France."  -> country="France", city="Paris"
    """

    text = claim

    country = ""
    city = ""

    match = re.search(
        r"\bthe\s+capital(?:\s+city)?\s+of\s+(.+?)\s+(?:is|was)\s+(?:not\s+)?(.+?)[.!?]*$",
        text,
        flags=re.IGNORECASE,
    )

    if match:

        country = match.group(1).strip()
        city = match.group(2).strip()

    else:

        match = re.search(
            r"\b(.+?)\s+(?:is|was)\s+(?:not\s+)?the\s+capital(?:\s+city)?\s+of\s+(.+?)[.!?]*$",
            text,
            flags=re.IGNORECASE,
        )

        if match:

            city = match.group(1).strip()
            country = match.group(2).strip()

    # A trailing country qualifier ("Paris, France") should not leak into the
    # city value.
    if city:

        city = city.split(",")[0].strip()

    # A trailing clause ("...the capital of France and a major hub") must not
    # become part of the country. Compound country names such as "Trinidad and
    # Tobago" are kept because they are short.
    if country and len(re.findall(r"\S+", country)) > 3:

        country = re.split(r"\s+and\s+", country)[0].strip()

    return country, "capital of", remove_terminal_punctuation(city)


# ============================================================
# CLAIM TYPE DETECTION
# ============================================================

def detect_claim_type(
    claim: str
) -> str:

    text = claim.lower()

    # Patent
    if "patent" in text:

        return "PATENT"

    # Invention attribution. This remains separate from PATENT because a
    # patent may be contextual evidence but is not, on its own, proof of the
    # exact invention attribution being claimed.
    if re.search(r"\b(?:invent(?:ed|or|ing)?|credited\s+with\s+inventing)\b", text):
        return "INVENTION"

    # Birth date. This must precede the BIRTHPLACE check because "born on
    # 4 March 1847" or "born in 1847" would otherwise be read as a location.
    if (
        BIRTH_DATE_FULL_RE.search(text)
        or BIRTH_DATE_YEAR_RE.search(text)
    ):

        return "BIRTHDATE"

    # Birthplace
    if (
        "born in" in text
        or "birthplace" in text
        or "born at" in text
    ):

        return "BIRTHPLACE"

    # Founding
    founding_words = [
        "was established",
        "were established",
        "was founded",
        "were founded",
        "was created",
        "were created",
        "was formed",
        "were formed",
        "was started",
        "were started",
        "founded in",
        "established in",
        "created in",
        "formed in",
        "started in",
    ]

    if any(
        phrase in text
        for phrase in founding_words
    ):

        return "FOUNDING"

    # Association
    association_words = [
        "worked with",
        "worked for",
        "worked at",
        "associated with",
        "joined",
        "served at",
        "served with",
        "served for",
        "employee of",
        "member of",
    ]

    if any(
        phrase in text
        for phrase in association_words
    ):

        return "ASSOCIATION"

    # Capital-city relationship. Must precede the GENERAL fallback: the
    # generic analyzer drops the "capital of" predicate, so the classifier
    # would have no relation to pair the country and the city.
    if re.search(
        r"\bthe\s+capital(?:\s+city)?\s+of\b",
        text,
    ):

        return "CAPITAL"

    return "GENERAL"


# ============================================================
# TARGETED QUERY GENERATION
# ============================================================

def generate_targeted_queries(
    claim: str,
    subject: str,
    relation: str,
    object_text: str,
    claim_type: str,
    numbers: List[str]
) -> List[str]:

    queries = []

    def add(query):

        query = normalize_text(
            query
        )

        query = remove_terminal_punctuation(
            query
        )

        if not query:
            return

        if query not in queries:
            queries.append(query)

    # --------------------------------------------------------
    # Subject
    # --------------------------------------------------------

    if subject:
        add(subject)

    # --------------------------------------------------------
    # Structured query
    # --------------------------------------------------------

    if subject and relation:

        add(
            f"{subject} {relation}"
        )

    # --------------------------------------------------------
    # PATENT
    # --------------------------------------------------------

    if claim_type == "PATENT":

        add(
            f"{subject} patent"
        )

        if object_text:

            add(
                f"{subject} patent {object_text}"
            )

            add(
                f"{subject} {object_text} patent"
            )

        if numbers:

            for number in numbers:

                add(
                    f"{subject} patent {number}"
                )

                if object_text:

                    add(
                        f"{subject} patent "
                        f"{object_text} {number}"
                    )

                    add(
                        f"{subject} {object_text} "
                        f"{number}"
                    )

    # --------------------------------------------------------
    # BIRTHDATE
    # --------------------------------------------------------

    elif claim_type == "BIRTHDATE":

        add(
            f"{subject} born"
        )

        add(
            f"{subject} birth date"
        )

        if object_text:

            add(
                f"{subject} born {object_text}"
            )

            add(
                f"{subject} {object_text}"
            )

    # --------------------------------------------------------
    # BIRTHPLACE
    # --------------------------------------------------------

    elif claim_type == "BIRTHPLACE":

        add(
            f"{subject} born"
        )

        add(
            f"{subject} birthplace"
        )

        if object_text:

            add(
                f"{subject} {object_text}"
            )

            add(
                f"{subject} born {object_text}"
            )

    # --------------------------------------------------------
    # ASSOCIATION
    # --------------------------------------------------------

    elif claim_type == "ASSOCIATION":

        if object_text:

            add(
                f"{subject} {object_text}"
            )

            if relation:

                add(
                    f"{subject} {relation} "
                    f"{object_text}"
                )

    # --------------------------------------------------------
    # FOUNDING
    # --------------------------------------------------------

    elif claim_type == "FOUNDING":

        add(
            f"{subject} established"
        )

        add(
            f"{subject} founded"
        )

        if numbers:

            for number in numbers:

                add(
                    f"{subject} established {number}"
                )

                add(
                    f"{subject} founded {number}"
                )

    # --------------------------------------------------------
    # Full claim last
    # --------------------------------------------------------

    add(claim)

    return queries


# ============================================================
# MAIN CLAIM ANALYZER
# ============================================================

def analyze_claim(
    claim: str
) -> ClaimAnalysis:

    original_claim = normalize_text(
        claim
    )

    # Structural analysis runs against the ASCII compatibility spelling so that
    # "H2O" is understood no matter which spelling the answer used. The verbatim
    # text is still what gets stored in the analysis and quoted in reports.
    claim = ascii_compatibility_fold(
        original_claim
    )

    entities = extract_entities(
        claim
    )

    numbers = extract_numbers(
        claim
    )

    claim_type = detect_claim_type(
        claim
    )

    subject = extract_subject(
        claim,
        entities
    )

    relation = ""

    object_text = ""

    # ========================================================
    # TYPE-SPECIFIC ANALYSIS
    # ========================================================

    if claim_type == "PATENT":

        relation, object_text = analyze_patent(
            claim,
            subject
        )

    elif claim_type == "BIRTHDATE":

        relation, object_text = analyze_birthdate(
            claim
        )

    elif claim_type == "BIRTHPLACE":

        relation, object_text = analyze_birthplace(
            claim
        )

    elif claim_type == "ASSOCIATION":

        relation, object_text = analyze_association(
            claim,
            subject,
            entities
        )

    elif claim_type == "FOUNDING":

        relation, object_text = analyze_founding(
            claim,
            subject,
            numbers
        )

    elif claim_type == "INVENTION":

        relation = "invented"
        match = re.search(
            r"\b(?:invent(?:ed|ing)?|credited\s+with\s+inventing)\s+(?:the\s+)?(.+?)[.!?]*$",
            claim,
            flags=re.IGNORECASE,
        )
        if match:
            object_text = remove_terminal_punctuation(match.group(1))

    elif claim_type == "CAPITAL":

        capital_subject, relation, object_text = analyze_capital(
            claim
        )

        if capital_subject:

            subject = capital_subject

    else:

        relation, object_text = analyze_general(
            claim,
            subject,
            entities
        )

    # ========================================================
    # FALLBACK OBJECT FROM SECOND ENTITY
    # ========================================================

    if not object_text and len(entities) > 1:

        for entity in entities:

            if entity.lower() != subject.lower():

                object_text = entity
                break

    # ========================================================
    # FALLBACK RELATION
    # ========================================================

    if not relation:

        if claim_type == "PATENT":

            relation = "granted a patent"

        elif claim_type == "BIRTHDATE":

            relation = "born"

        elif claim_type == "BIRTHPLACE":

            relation = "born"

        elif claim_type == "FOUNDING":

            relation = "established"

        elif claim_type == "ASSOCIATION":

            relation = "worked with"

    # ========================================================
    # TARGETED QUERIES
    # ========================================================

    queries = generate_targeted_queries(
        claim=claim,
        subject=subject,
        relation=relation,
        object_text=object_text,
        claim_type=claim_type,
        numbers=numbers
    )

    # ========================================================
    # IMPORTANT WORDS
    # ========================================================

    words = important_words(
        claim
    )

    return ClaimAnalysis(

        claim=original_claim,

        subject=subject,

        relation=relation,

        object=object_text,

        claim_type=claim_type,

        entities=entities,

        numbers=numbers,

        important_words=words,

        targeted_queries=queries
    )


# ============================================================
# BACKWARD-COMPATIBLE FUNCTION
# ============================================================

def analyze(
    claim: str
):
    return analyze_claim(
        claim
    )


# ============================================================
# TEST
# ============================================================

if __name__ == "__main__":

    test_claims = [

        "Alexander Graham Bell was granted a patent for the telephone in 1876.",

        "Alexander Graham Bell was granted the telephone patent in 1900.",

        "Alexander Graham Bell was born in India.",

        "Nikolaj Coster-Waldau worked with the Fox Broadcasting Company.",

        "The Bell Telephone Company was established in 1879.",
    ]

    print("=" * 60)
    print("CLAIM ANALYZER TEST")
    print("=" * 60)

    for claim in test_claims:

        result = analyze_claim(
            claim
        )

        print()
        print("=" * 60)
        print("CLAIM ANALYSIS")
        print("=" * 60)

        print(
            f"Claim: {result.claim}"
        )

        print(
            f"Subject: {result.subject}"
        )

        print(
            f"Relation: {result.relation}"
        )

        print(
            f"Claim type: {result.claim_type}"
        )

        print(
            f"Object: {result.object}"
        )

        print(
            f"Entities: {result.entities}"
        )

        print(
            f"Numbers: {result.numbers}"
        )

        print(
            f"Important words: "
            f"{result.important_words}"
        )

        print()
        print("TARGETED QUERIES")
        print("-" * 60)

        for query in result.targeted_queries:

            print(
                f"• {query}"
            )
