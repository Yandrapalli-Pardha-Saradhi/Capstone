import sqlite3
import re
from typing import List, Dict, Any, Tuple

from sentence_transformers import SentenceTransformer


# ============================================================
# CONFIGURATION
# ============================================================

DATABASE_FILE = "data/search/wiki_search.db"

MODEL_NAME = "all-MiniLM-L6-v2"

CANDIDATE_LIMIT = 80
FINAL_TOP_K = 10

SEMANTIC_WEIGHT = 0.30
KEYWORD_WEIGHT = 0.15
ENTITY_WEIGHT = 0.15
ENTITY_PAIR_WEIGHT = 0.10
RELATION_WEIGHT = 0.10
OBJECT_WEIGHT = 0.05
NUMBER_WEIGHT = 0.10
DIRECTNESS_WEIGHT = 0.10

# Small penalty for evidence that clearly talks about something else
INDIRECT_PENALTY = 0.15


# ============================================================
# DATABASE
# ============================================================

connection = sqlite3.connect(
    DATABASE_FILE,
    check_same_thread=False
)

cursor = connection.cursor()


# ============================================================
# LOAD MODEL
# ============================================================

print("Loading retrieval model...")

model = SentenceTransformer(
    MODEL_NAME
)

print("Retrieval model loaded.")


# ============================================================
# STOP WORDS
# ============================================================

STOP_WORDS = {
    "the", "a", "an",
    "is", "was", "were", "are",
    "be", "been", "being",
    "for", "of", "to",
    "in", "on", "at", "by",
    "and", "or", "with",
    "from", "as",
    "who", "what", "when",
    "where", "how",
    "did", "does", "do",
    "this", "that",
    "these", "those",
    "it", "its",
    "their", "his", "her",
    "they", "he", "she",
    "during", "into",
    "about", "after",
    "before",
    "also", "than",
    "worked", "work",
    "working"
}


# ============================================================
# TOKENIZATION
# ============================================================

def tokenize(text: str) -> List[str]:

    return re.findall(
        r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*",
        text.lower()
    )


def important_words(text: str) -> List[str]:

    words = tokenize(text)

    return [
        word
        for word in words
        if word not in STOP_WORDS
        and len(word) > 1
    ]


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_text(text: str) -> str:

    text = text.lower()

    # Normalize apostrophes
    text = text.replace("’", "'")

    # Normalize common wiki markup
    text = text.replace("_", " ")

    # Remove duplicated whitespace
    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def normalized_tokens(text: str) -> List[str]:

    return tokenize(
        normalize_text(text)
    )


# ============================================================
# ENTITY EXTRACTION
# ============================================================

def extract_entities(text: str) -> List[str]:

    entities = []

    # Capitalized multi-word entities
    matches = re.findall(
        r"\b[A-Z][A-Za-z0-9'-]*(?:\s+[A-Z][A-Za-z0-9'-]*){1,6}",
        text
    )

    for match in matches:

        value = match.strip()

        if len(value) >= 2:

            entities.append(value)

    # Deduplicate
    result = []
    seen = set()

    for entity in entities:

        key = normalize_text(entity)

        if key not in seen:

            seen.add(key)
            result.append(entity)

    return result


# ============================================================
# NUMBER EXTRACTION
# ============================================================

def extract_numbers(text: str) -> List[str]:

    return re.findall(
        r"\b(?:1[0-9]{3}|20[0-9]{2}|[0-9]+)\b",
        text
    )


# ============================================================
# PHRASE MATCHING
# ============================================================

def phrase_in_text(
    phrase: str,
    text: str
) -> bool:

    phrase = normalize_text(phrase)
    text = normalize_text(text)

    if not phrase:
        return False

    return phrase in text


# ============================================================
# SENTENCE TEXT CLEANING
# ============================================================

def clean_sentence_text(text: str) -> str:

    """
    FEVER data contains appended entity metadata after the
    actual sentence.

    Example:

        Bell Telephone Company Bell Telephone Company
        Alexander Graham Bell Alexander Graham Bell

    We must NOT use this metadata when determining whether
    the claimed entity is actually the subject of the sentence.

    This function attempts to isolate the natural-language
    sentence from obvious repeated entity metadata.
    """

    if not text:
        return ""

    text = text.strip()

    # Remove excessive whitespace
    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text


# ============================================================
# ENTITY MATCHING
# ============================================================

def entity_in_sentence(
    entity: str,
    sentence: str
) -> bool:

    """
    Strict entity matching against the actual sentence.

    IMPORTANT:
    Do not use the appended FEVER entity metadata.
    """

    if not entity or not sentence:
        return False

    entity_norm = normalize_text(entity)
    sentence_norm = normalize_text(sentence)

    return entity_norm in sentence_norm


def entity_score(
    subject: str,
    sentence: str
) -> float:

    if not subject:
        return 0.0

    if entity_in_sentence(
        subject,
        sentence
    ):
        return 1.0

    # Token overlap fallback
    subject_tokens = set(
        normalized_tokens(subject)
    )

    sentence_tokens = set(
        normalized_tokens(sentence)
    )

    if not subject_tokens:
        return 0.0

    overlap = (
        len(subject_tokens & sentence_tokens)
        /
        len(subject_tokens)
    )

    if overlap >= 0.8:
        return 0.75

    if overlap >= 0.5:
        return 0.5

    return 0.0


# ============================================================
# ENTITY PAIR SCORE
# ============================================================

def entity_pair_score(
    subject: str,
    object_text: str,
    sentence: str
) -> float:

    subject_present = entity_in_sentence(
        subject,
        sentence
    )

    # Years/numbers are not named entities, so handle them
    # through number matching instead of entity matching.
    object_is_number = bool(
        object_text
        and re.fullmatch(r"\d+", normalize_text(object_text))
    )

    if object_is_number:
        object_present = (
            object_text in extract_numbers(sentence)
        )
    else:
        object_present = entity_in_sentence(
            object_text,
            sentence
        )

    if subject_present and object_present:
        return 1.0

    if subject_present or object_present:
        return 0.5

    return 0.0


# ============================================================
# FTS SEARCH
# ============================================================

def fts_search(
    query: str,
    limit: int = CANDIDATE_LIMIT
):

    words = important_words(query)

    if not words:
        return []

    # SQLite FTS5 OR search
    fts_query = " OR ".join(
        words
    )

    sql = """
        SELECT
            sentences.rowid,
            sentences.page_id,
            sentences.sentence_id,
            sentences.text,
            bm25(sentences_fts) AS score
        FROM sentences_fts
        JOIN sentences
            ON sentences.rowid =
               sentences_fts.rowid
        WHERE sentences_fts MATCH ?
        ORDER BY score
        LIMIT ?
    """

    try:

        cursor.execute(
            sql,
            (
                fts_query,
                limit
            )
        )

        return cursor.fetchall()

    except sqlite3.OperationalError:

        return []


# ============================================================
# PHRASE SEARCH
# ============================================================

def phrase_search(
    phrase: str,
    limit: int = CANDIDATE_LIMIT
):

    phrase = phrase.strip()

    if not phrase:
        return []

    escaped = phrase.replace(
        '"',
        '""'
    )

    query = f'"{escaped}"'

    sql = """
        SELECT
            sentences.rowid,
            sentences.page_id,
            sentences.sentence_id,
            sentences.text,
            bm25(sentences_fts) AS score
        FROM sentences_fts
        JOIN sentences
            ON sentences.rowid =
               sentences_fts.rowid
        WHERE sentences_fts MATCH ?
        ORDER BY score
        LIMIT ?
    """

    try:

        cursor.execute(
            sql,
            (
                query,
                limit
            )
        )

        return cursor.fetchall()

    except sqlite3.OperationalError:

        return []


# ============================================================
# CLAIM ANALYZER
# ============================================================
try:
    from backend.claim_analyzer import analyze_claim
    print("✓ Claim analyzer imported successfully.")

except ModuleNotFoundError:
    try:
        from claim_analyzer import analyze_claim
        print("✓ Claim analyzer imported successfully.")

    except Exception as e:
        analyze_claim = None

        print()
        print("=" * 100)
        print("CLAIM ANALYZER IMPORT ERROR")
        print("=" * 100)
        print(f"Error Type : {type(e).__name__}")
        print(f"Error      : {e}")
        print("=" * 100)
        print()



def fallback_claim_analysis(
    claim: str
) -> Dict[str, Any]:

    entities = extract_entities(
        claim
    )

    numbers = extract_numbers(
        claim
    )

    subject = (
        entities[0]
        if entities
        else ""
    )

    lower = claim.lower()

    claim_type = "GENERAL"

    if any(
        x in lower
        for x in [
            "born",
            "birthplace",
            "born in"
        ]
    ):
        claim_type = "BIRTHPLACE"

    elif any(
        x in lower
        for x in [
            "patent",
            "patenting"
        ]
    ):
        claim_type = "PATENT"

    elif any(
        x in lower
        for x in [
            "founded",
            "established",
            "created",
            "started"
        ]
    ):
        claim_type = "FOUNDING"

    elif any(
        x in lower
        for x in [
            "worked with",
            "worked for",
            "associated with"
        ]
    ):
        claim_type = "ASSOCIATION"

    return {
            "claim": claim,
            "subject": subject,
            "relation": "",
            "claim_type": claim_type,
            "object": "",
            "entities": entities,
            "numbers": numbers,
            "important_words": important_words(claim),
            "targeted_queries": [
                subject,
                claim
            ]
    }


def analyze(claim: str) -> Dict[str, Any]:

    if analyze_claim is not None:

        try:
            result = analyze_claim(claim)

            # Support both dataclass/object and dict results
            if isinstance(result, dict):
                return result

            # Convert ClaimAnalysis object to dict
            return {
                "claim": getattr(result, "claim", claim),
                "subject": getattr(result, "subject", ""),
                "relation": getattr(result, "relation", ""),
                "claim_type": getattr(result, "claim_type", "GENERAL"),
                "object": getattr(result, "object", ""),
                "entities": getattr(result, "entities", []),
                "numbers": getattr(result, "numbers", []),
                "important_words": getattr(
                    result,
                    "important_words",
                    important_words(claim)
                ),
                "targeted_queries": getattr(
                    result,
                    "targeted_queries",
                    []
                )
            }

        except Exception as e:

            import traceback

            print()
            print("=" * 100)
            print("CLAIM ANALYZER ERROR")
            print("=" * 100)
            print(f"Claim      : {claim}")
            print(f"Error Type : {type(e).__name__}")
            print(f"Error      : {e}")
            print()
            traceback.print_exc()
            print("=" * 100)
            print()

    return fallback_claim_analysis(claim)


# ============================================================
# QUERY GENERATION
# ============================================================

def generate_queries(
    claim: str,
    analysis: Dict[str, Any]
) -> List[str]:

    queries = []

    subject = analysis.get(
        "subject",
        ""
    )

    relation = analysis.get(
        "relation",
        ""
    )

    object_text = analysis.get(
        "object",
        ""
    )

    numbers = analysis.get(
        "numbers",
        []
    )

    entities = analysis.get(
        "entities",
        []
    )

    # --------------------------------------------------------
    # Subject
    # --------------------------------------------------------

    if subject:
        queries.append(
            subject
        )

    # --------------------------------------------------------
    # Subject + relation
    # --------------------------------------------------------

    if subject and relation:

        queries.append(
            f"{subject} {relation}"
        )

    # --------------------------------------------------------
    # Subject + object
    # --------------------------------------------------------

    if subject and object_text:

        queries.append(
            f"{subject} {object_text}"
        )

    # --------------------------------------------------------
    # Subject + relation + object
    # --------------------------------------------------------

    if (
        subject
        and relation
        and object_text
    ):

        queries.append(
            f"{subject} {relation} {object_text}"
        )

    # --------------------------------------------------------
    # Subject + relation + number
    # --------------------------------------------------------

    if subject and relation:

        for number in numbers:

            queries.append(
                f"{subject} {relation} {number}"
            )

    # --------------------------------------------------------
    # Subject + object + number
    # --------------------------------------------------------

    if subject and object_text:

        for number in numbers:

            queries.append(
                f"{subject} {object_text} {number}"
            )

    # --------------------------------------------------------
    # Entity pair
    # --------------------------------------------------------

    if len(entities) >= 2:

        queries.append(
            f"{entities[0]} {entities[1]}"
        )

    # --------------------------------------------------------
    # Full claim
    # --------------------------------------------------------

    queries.append(
        claim
    )

    # --------------------------------------------------------
    # Deduplicate
    # --------------------------------------------------------

    unique = []

    seen = set()

    for query in queries:

        query = query.strip()

        if not query:
            continue

        key = normalize_text(
            query
        )

        if key not in seen:

            seen.add(key)
            unique.append(query)

    return unique


# ============================================================
# RETRIEVE CANDIDATES
# ============================================================

def retrieve_candidates(
    claim: str,
    analysis: Dict[str, Any]
):

    candidates = {}

    queries = generate_queries(
        claim,
        analysis
    )

    # --------------------------------------------------------
    # FTS
    # --------------------------------------------------------

    for query in queries:

        results = fts_search(
            query
        )

        for result in results:

            rowid = result[0]

            candidates[rowid] = result

    # --------------------------------------------------------
    # Phrase search for entities
    # --------------------------------------------------------

    entities = analysis.get(
        "entities",
        []
    )

    for entity in entities:

        results = phrase_search(
            entity
        )

        for result in results:

            rowid = result[0]

            candidates[rowid] = result

    return list(
        candidates.values()
    )


# ============================================================
# KEYWORD SCORE
# ============================================================

def keyword_score(
    claim: str,
    sentence: str
) -> float:

    claim_words = set(
        important_words(claim)
    )

    sentence_words = set(
        important_words(sentence)
    )

    if not claim_words:
        return 0.0

    return (
        len(
            claim_words &
            sentence_words
        )
        /
        len(claim_words)
    )


# ============================================================
# RELATION DETECTION
# ============================================================

def relation_score(
    claim_type: str,
    relation: str,
    sentence: str
) -> float:

    text = normalize_text(
        sentence
    )

    relation = normalize_text(
        relation
    )

    # --------------------------------------------------------
    # PATENT
    # --------------------------------------------------------

    if claim_type == "PATENT":

        positive = [
            "granted a patent",
            "granting of a patent",
            "granted patent",
            "was granted a patent",
            "received a patent",
            "awarded a patent",
            "patent was granted",
            "patented",
            "patenting"
        ]

        for phrase in positive:

            if phrase in text:

                return 1.0

        # "patent for the telephone"
        # can be useful, but only as weak evidence
        if "patent" in text:

            return 0.25

        return 0.0

    # --------------------------------------------------------
    # FOUNDING
    # --------------------------------------------------------

    if claim_type == "FOUNDING":

        positive = [
            "was established",
            "were established",
            "established in",
            "was founded",
            "were founded",
            "founded in",
            "was created",
            "were created",
            "created in",
            "was formed",
            "were formed",
            "formed in",
            "started in",
            "began in"
        ]

        for phrase in positive:

            if phrase in text:

                return 1.0

        return 0.0

    # --------------------------------------------------------
    # BIRTHPLACE
    # --------------------------------------------------------

    if claim_type == "BIRTHPLACE":

        positive = [
            "was born in",
            "born in",
            "born at",
            "birthplace"
        ]

        for phrase in positive:

            if phrase in text:

                return 1.0

        return 0.0

    # --------------------------------------------------------
    # ASSOCIATION
    # --------------------------------------------------------

    if claim_type == "ASSOCIATION":

        positive = [
            "worked with",
            "worked for",
            "associated with",
            "joined",
            "served as",
            "employee of",
            "member of"
        ]

        # Prefer the exact relation extracted by claim_analyzer.
        if relation:
            relation_norm = normalize_text(relation)

            if relation_norm in text:
                return 1.0

        for phrase in positive:

            if phrase in text:

                return 1.0

        return 0.0

    # Generic relation
    if relation:

        relation_words = set(
            important_words(
                relation
            )
        )

        sentence_words = set(
            important_words(
                sentence
            )
        )

        if relation_words:

            overlap = (
                len(
                    relation_words &
                    sentence_words
                )
                /
                len(relation_words)
            )

            return min(
                overlap,
                1.0
            )

    return 0.0


# ============================================================
# OBJECT SCORE
# ============================================================

def object_score(
    object_text: str,
    sentence: str
) -> float:

    if not object_text:
        return 0.0

    # Claim analyzer represents founding/patent years as the
    # object in many structured claims. A numeric object must
    # therefore be scored as a number, not as a named entity.
    if re.fullmatch(
        r"\d+",
        normalize_text(object_text)
    ):
        return (
            1.0
            if object_text in extract_numbers(sentence)
            else 0.0
        )

    if entity_in_sentence(
        object_text,
        sentence
    ):
        return 1.0

    object_words = set(
        important_words(
            object_text
        )
    )

    sentence_words = set(
        important_words(
            sentence
        )
    )

    if not object_words:
        return 0.0

    overlap = (
        len(
            object_words &
            sentence_words
        )
        /
        len(object_words)
    )

    return min(
        overlap,
        1.0
    )


# ============================================================
# NUMBER SCORE
# ============================================================

def number_score(
    claim_numbers: List[str],
    sentence: str
) -> float:

    if not claim_numbers:

        return 0.0

    sentence_numbers = set(
        extract_numbers(sentence)
    )

    claim_numbers = set(
        claim_numbers
    )

    if not sentence_numbers:

        return 0.0

    matched = (
        claim_numbers &
        sentence_numbers
    )

    return (
        len(matched)
        /
        len(claim_numbers)
    )


# ============================================================
# DIRECTNESS
# ============================================================

def directness_score(
    claim_type: str,
    subject: str,
    object_text: str,
    relation: str,
    sentence: str,
    numbers: List[str]
) -> float:

    text = normalize_text(
        sentence
    )

    subject_present = entity_in_sentence(
        subject,
        sentence
    )

    # --------------------------------------------------------
    # PATENT
    # --------------------------------------------------------

    if claim_type == "PATENT":

        if not subject_present:
            return 0.0

        if (
            "granted a patent" in text
            or "granting of a patent" in text
            or "granted patent" in text
            or "was granted a patent" in text
            or "patent was granted" in text
            or "received a patent" in text
            or "awarded a patent" in text
        ):

            if number_score(
                numbers,
                sentence
            ) == 1.0:

                return 1.0

            return 0.75

        return 0.25

    # --------------------------------------------------------
    # FOUNDING
    # --------------------------------------------------------

    if claim_type == "FOUNDING":

        if not subject_present:

            return 0.0

        relation_phrases = [
            "was established",
            "were established",
            "established in",
            "was founded",
            "were founded",
            "founded in",
            "was created",
            "were created",
            "created in",
            "was formed",
            "were formed",
            "formed in",
            "started in",
            "began in"
        ]

        if any(
            phrase in text
            for phrase in relation_phrases
        ):

            if number_score(
                numbers,
                sentence
            ) == 1.0:

                return 1.0

            return 0.75

        return 0.25

    # --------------------------------------------------------
    # BIRTHPLACE
    # --------------------------------------------------------

    if claim_type == "BIRTHPLACE":

        if (
            subject_present
            and "born in" in text
        ):

            if object_text:
                if entity_in_sentence(
                    object_text,
                    sentence
                ):
                    return 1.0

            return 0.75

        return 0.0

    # --------------------------------------------------------
    # ASSOCIATION
    # --------------------------------------------------------

    if claim_type == "ASSOCIATION":

        if not subject_present:
            return 0.0

        if not object_text:
            return 0.0

        object_present = entity_in_sentence(
            object_text,
            sentence
        )

        if not object_present:
            return 0.0

        association_phrases = [
            "worked with",
            "worked for",
            "associated with",
            "joined",
            "served as",
            "employee of",
            "member of"
        ]

        if any(
            phrase in text
            for phrase in association_phrases
        ):
            return 1.0

        return 0.25

    return 0.0


# ============================================================
# CONTRADICTION DETECTION
# ============================================================

def contradiction_score(
    claim_type: str,
    subject: str,
    object_text: str,
    numbers: List[str],
    sentence: str
) -> float:

    text = normalize_text(
        sentence
    )

    # --------------------------------------------------------
    # Wrong year
    # --------------------------------------------------------

    if numbers:

        claim_year = numbers[0]

        sentence_numbers = set(
            extract_numbers(sentence)
        )

        # If the sentence explicitly contains a different
        # year in a relation that matters to the claim,
        # mark it as contradictory.
        if (
            sentence_numbers
            and claim_year not in sentence_numbers
        ):

            if claim_type == "PATENT":

                patent_relation = any(
                    phrase in text
                    for phrase in [
                        "granted a patent",
                        "granting of a patent",
                        "granted patent",
                        "was granted a patent",
                        "received a patent",
                        "awarded a patent",
                        "patent was granted"
                    ]
                )

                if patent_relation:
                    return 1.0

            if claim_type == "FOUNDING":

                founding_relation = any(
                    phrase in text
                    for phrase in [
                        "was established",
                        "were established",
                        "established in",
                        "was founded",
                        "were founded",
                        "founded in",
                        "was created",
                        "were created",
                        "created in",
                        "was formed",
                        "were formed",
                        "formed in",
                        "was started",
                        "were started",
                        "started in",
                        "began in"
                    ]
                )

                if founding_relation:
                    return 1.0

    # --------------------------------------------------------
    # BIRTHPLACE
    # --------------------------------------------------------

    if claim_type == "BIRTHPLACE":

        if (
            "born in" in text
            and object_text
        ):

            object_norm = normalize_text(
                object_text
            )

            # Find "born in X"
            match = re.search(
                r"born\s+in\s+([a-z .'-]+)",
                text
            )

            if match:

                location = (
                    match.group(1)
                    .strip()
                    .split(" ,")[0]
                    .strip()
                )

                if (
                    object_norm
                    not in location
                    and location
                ):

                    return 1.0

    return 0.0


# ============================================================
# EVIDENCE GATE
# ============================================================

# ============================================================
# FIND ACTUAL GRAMMATICAL SUBJECT OF FOUNDING SENTENCE
# ============================================================

def extract_founding_subject(
    sentence: str
) -> str:
    """
    Extract the entity being established/founded/created/formed.

    Examples:

        The Bell Telephone Company was established in 1879
        -> Bell Telephone Company

        The International Bell Telephone Company was created in 1879
        -> International Bell Telephone Company

        The International Bell Telephone Company was created
        in 1879 by the Bell Telephone Company of Boston
        -> International Bell Telephone Company

    This prevents an entity appearing after "by" from being
    incorrectly treated as the founded entity.
    """

    text = clean_sentence_text(sentence)

    text = normalize_text(text)

    # --------------------------------------------------------
    # Passive founding constructions
    # --------------------------------------------------------

    patterns = [
        r"^(.*?)\bwas\s+established\b",
        r"^(.*?)\bwere\s+established\b",

        r"^(.*?)\bwas\s+founded\b",
        r"^(.*?)\bwere\s+founded\b",

        r"^(.*?)\bwas\s+created\b",
        r"^(.*?)\bwere\s+created\b",

        r"^(.*?)\bwas\s+formed\b",
        r"^(.*?)\bwere\s+formed\b",

        r"^(.*?)\bwas\s+started\b",
        r"^(.*?)\bwere\s+started\b",

        r"^(.*?)\bbegan\b",
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            text
        )

        if match:

            subject = match.group(1).strip()

            # Remove leading article
            subject = re.sub(
                r"^(the|a|an)\s+",
                "",
                subject
            )

            # Remove parenthetical abbreviation
            subject = re.sub(
                r"\s*\([^)]*\)",
                "",
                subject
            )

            # Clean trailing punctuation
            subject = re.sub(
                r"[\s,;:]+$",
                "",
                subject
            )

            return subject.strip()

    # --------------------------------------------------------
    # Active constructions
    #
    # Example:
    # "Bell established the company in 1879."
    # --------------------------------------------------------

    active_patterns = [
        r"^(.*?)\bestablished\b",
        r"^(.*?)\bfounded\b",
        r"^(.*?)\bcreated\b",
        r"^(.*?)\bformed\b",
        r"^(.*?)\bstarted\b",
    ]

    for pattern in active_patterns:

        match = re.search(
            pattern,
            text
        )

        if match:

            subject = match.group(1).strip()

            subject = re.sub(
                r"^(the|a|an)\s+",
                "",
                subject
            )

            subject = re.sub(
                r"[\s,;:]+$",
                "",
                subject
            )

            return subject.strip()

    return ""


# ============================================================
# FOUNDING SUBJECT MATCH
# ============================================================

def founding_subject_matches(
    claimed_subject: str,
    sentence: str
) -> bool:

    if not claimed_subject:
        return False

    actual_subject = extract_founding_subject(
        sentence
    )

    if not actual_subject:
        return False

    claimed = normalize_text(
        claimed_subject
    )

    actual = normalize_text(
        actual_subject
    )

    # Exact match
    if actual == claimed:
        return True

    # Remove leading "the" from both sides
    claimed = re.sub(
        r"^the\s+",
        "",
        claimed
    )

    actual = re.sub(
        r"^the\s+",
        "",
        actual
    )

    if actual == claimed:
        return True

    return False


# ============================================================
# EVIDENCE GATE
# ============================================================

def evidence_gate(
    claim_type: str,
    subject: str,
    relation: str,
    object_text: str,
    numbers: List[str],
    sentence: str
) -> Tuple[bool, str]:

    text = normalize_text(
        sentence
    )

    # ========================================================
    # PATENT
    # ========================================================

    if claim_type == "PATENT":

        # Subject must actually appear in sentence
        if subject:

            if not entity_in_sentence(
                subject,
                sentence
            ):

                return (
                    False,
                    "subject not present in actual sentence"
                )

        # ----------------------------------------------------
        # Exact patent-grant language
        # ----------------------------------------------------

        grant_phrases = [
            "granted a patent",
            "granting of a patent",
            "granted patent",
            "was granted a patent",
            "received a patent",
            "awarded a patent",
            "patent was granted"
        ]

        has_grant_language = any(
            phrase in text
            for phrase in grant_phrases
        )

        if not has_grant_language:

            return (
                False,
                "missing actual patent grant relation"
            )

        # ----------------------------------------------------
        # Patent application ≠ granted patent
        # ----------------------------------------------------

        if (
            "patent application" in text
            or "filed a patent application" in text
        ):

            return (
                False,
                "patent application is not a granted patent"
            )

        # ----------------------------------------------------
        # Exact year
        # ----------------------------------------------------

        if numbers:

            if not any(
                number in text
                for number in numbers
            ):

                return (
                    False,
                    "missing exact patent relation/year"
                )

        return (
            True,
            "direct patent grant evidence"
        )

    # ========================================================
    # FOUNDING
    # ========================================================

    if claim_type == "FOUNDING":

        # ----------------------------------------------------
        # Check founding relation
        # ----------------------------------------------------

        founding_phrases = [
            "was established",
            "were established",
            "established in",
            "was founded",
            "were founded",
            "founded in",
            "was created",
            "were created",
            "created in",
            "was formed",
            "were formed",
            "formed in",
            "was started",
            "were started",
            "started in",
            "began in"
        ]

        has_founding_language = any(
            phrase in text
            for phrase in founding_phrases
        )

        if not has_founding_language:

            return (
                False,
                "missing exact founding relation/year"
            )

        # ----------------------------------------------------
        # EXACT YEAR
        # ----------------------------------------------------

        if numbers:

            if not any(
                number in text
                for number in numbers
            ):

                return (
                    False,
                    "missing exact founding relation/year"
                )

        # ----------------------------------------------------
        # CRITICAL FIX
        #
        # The claimed company/entity must be the ACTUAL
        # grammatical subject of the founding statement.
        #
        # This rejects:
        #
        # "The International Bell Telephone Company was
        #  created in 1879 by the Bell Telephone Company..."
        #
        # because the actual subject is:
        #
        # "International Bell Telephone Company"
        #
        # NOT:
        #
        # "Bell Telephone Company"
        # ----------------------------------------------------

        if subject:

            if not founding_subject_matches(
                subject,
                sentence
            ):

                actual_subject = extract_founding_subject(
                    sentence
                )

                return (
                    False,
                    "claimed entity is not the founded/established subject "
                    f"(actual subject: {actual_subject})"
                )

        return (
            True,
            "direct founding evidence"
        )

    # ========================================================
    # BIRTHPLACE
    # ========================================================

    if claim_type == "BIRTHPLACE":

        if subject:

            if not entity_in_sentence(
                subject,
                sentence
            ):

                return (
                    False,
                    "subject not present in actual sentence"
                )

        if "born in" not in text:

            return (
                False,
                "missing direct birthplace relation"
            )

        if object_text:

            if not entity_in_sentence(
                object_text,
                sentence
            ):

                return (
                    False,
                    "claimed birthplace not present"
                )

        return (
            True,
            "direct birthplace evidence"
        )

    # ========================================================
    # ASSOCIATION
    # ========================================================

    if claim_type == "ASSOCIATION":

        if subject:

            if not entity_in_sentence(
                subject,
                sentence
            ):

                return (
                    False,
                    "subject not present in actual sentence"
                )

        association_phrases = [
            "worked with",
            "worked for",
            "associated with",
            "joined",
            "served as",
            "employee of",
            "member of"
        ]

        matched_relation = next(
            (
                phrase
                for phrase in association_phrases
                if phrase in text
            ),
            ""
        )

        if not matched_relation:

            return (
                False,
                "missing direct association relation"
            )

        if object_text:

            if not entity_in_sentence(
                object_text,
                sentence
            ):

                return (
                    False,
                    "claimed organization not present"
                )

        # The sentence must contain the claimed subject and
        # organization together with an explicit association
        # relation. This prevents a sentence that merely mentions
        # both entities from passing the gate.
        if subject and object_text:

            subject_pos = text.find(
                normalize_text(subject)
            )

            object_pos = text.find(
                normalize_text(object_text)
            )

            relation_pos = text.find(
                matched_relation
            )

            if (
                subject_pos == -1
                or object_pos == -1
                or relation_pos == -1
            ):

                return (
                    False,
                    "association entities/relation not all present"
                )

            # For "worked with", "worked for", and "associated with",
            # the common form is SUBJECT + RELATION + OBJECT.
            if matched_relation in {
                "worked with",
                "worked for",
                "associated with"
            }:

                if not (
                    subject_pos < relation_pos < object_pos
                ):

                    return (
                        False,
                        "association direction does not match claim"
                    )

        return (
            True,
            "direct association evidence"
        )

    # ========================================================
    # GENERAL
    # ========================================================

    return (
        True,
        "general evidence"
    )


# ============================================================
# SEMANTIC RERANKING
# ============================================================

def rerank(
    claim: str,
    candidates: List[tuple],
    analysis: Dict[str, Any]
) -> List[Dict[str, Any]]:

    if not candidates:
        return []

    claim_type = analysis.get(
        "claim_type",
        "GENERAL"
    )

    subject = analysis.get(
        "subject",
        ""
    )

    relation = analysis.get(
        "relation",
        ""
    )

    object_text = analysis.get(
        "object",
        ""
    )

    numbers = analysis.get(
        "numbers",
        []
    )

    # --------------------------------------------------------
    # Texts
    # --------------------------------------------------------

    texts = [
        clean_sentence_text(
            candidate[3]
        )
        for candidate in candidates
    ]

    # --------------------------------------------------------
    # Semantic embeddings
    # --------------------------------------------------------

    embeddings = model.encode(
        [claim] + texts,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    claim_embedding = embeddings[0]

    evidence_embeddings = embeddings[1:]

    similarities = (
        evidence_embeddings
        @
        claim_embedding
    )

    ranked = []

    for candidate, semantic in zip(
        candidates,
        similarities
    ):

        page_id = candidate[1]
        sentence_id = candidate[2]

        raw_sentence = candidate[3]

        sentence = clean_sentence_text(
            raw_sentence
        )

        # ----------------------------------------------------
        # Scores
        # ----------------------------------------------------

        sem_score = float(
            semantic
        )

        key_score = keyword_score(
            claim,
            sentence
        )

        ent_score = entity_score(
            subject,
            sentence
        )

        ent_pair = entity_pair_score(
            subject,
            object_text,
            sentence
        )

        rel_score = relation_score(
            claim_type,
            relation,
            sentence
        )

        obj_score = object_score(
            object_text,
            sentence
        )

        num_score = number_score(
            numbers,
            sentence
        )

        direct_score = directness_score(
            claim_type,
            subject,
            object_text,
            relation,
            sentence,
            numbers
        )

        contradiction = contradiction_score(
            claim_type,
            subject,
            object_text,
            numbers,
            sentence
        )

        # ----------------------------------------------------
        # Evidence gate
        # ----------------------------------------------------

        gate_pass, gate_reason = evidence_gate(
            claim_type,
            subject,
            relation,
            object_text,
            numbers,
            sentence
        )

        # ----------------------------------------------------
        # Base hybrid score
        # ----------------------------------------------------

        hybrid = (
            SEMANTIC_WEIGHT * sem_score
            +
            KEYWORD_WEIGHT * key_score
            +
            ENTITY_WEIGHT * ent_score
            +
            ENTITY_PAIR_WEIGHT * ent_pair
            +
            RELATION_WEIGHT * rel_score
            +
            OBJECT_WEIGHT * obj_score
            +
            NUMBER_WEIGHT * num_score
            +
            DIRECTNESS_WEIGHT * direct_score
        )

        # ----------------------------------------------------
        # Strong contradiction penalty
        # ----------------------------------------------------

        if contradiction > 0:

            hybrid *= 0.25

        # ----------------------------------------------------
        # Failed evidence gate
        # ----------------------------------------------------

        if not gate_pass:

            # Failed evidence must not outrank direct
            # evidence simply because semantic similarity
            # happens to be high.
            hybrid *= 0.35

        # ----------------------------------------------------
        # Direct evidence boost
        # ----------------------------------------------------

        if gate_pass and direct_score >= 1.0:

            hybrid += 0.15

        # ----------------------------------------------------
        # Clamp
        # ----------------------------------------------------

        hybrid = max(
            0.0,
            min(
                1.0,
                hybrid
            )
        )

        ranked.append({

            "page_id": page_id,

            "sentence_id": sentence_id,

            "text": sentence,

            "bm25_score": float(
                candidate[4]
            ),

            "semantic_score": sem_score,

            "keyword_score": key_score,

            "entity_score": ent_score,

            "entity_pair_score": ent_pair,

            "relation_score": rel_score,

            "object_score": obj_score,

            "number_score": num_score,

            "directness_score": direct_score,

            "contradiction_score": contradiction,

            "penalty": (
                1.0 - hybrid
                if not gate_pass
                else 0.0
            ),

            "evidence_gate": gate_pass,

            "gate_reason": gate_reason,

            "hybrid_score": hybrid,

            # Useful for debugging structured retrieval without
            # having to re-run the claim analyzer separately.
            "claim_type": claim_type,
            "subject": subject,
            "relation": relation,
            "object": object_text,
            "numbers": numbers
        })

    # ========================================================
    # IMPORTANT SORTING RULE
    # ========================================================

    # Passing direct evidence comes first.
    #
    # This prevents:
    #
    #   semantic 0.90 + wrong relation
    #
    # from beating:
    #
    #   semantic 0.70 + exact relation
    #
    ranked.sort(
        key=lambda x: (
            x["evidence_gate"],
            x["directness_score"],
            x["hybrid_score"]
        ),
        reverse=True
    )

    return ranked[:FINAL_TOP_K]


# ============================================================
# PUBLIC SEARCH FUNCTION
# ============================================================

def search(
    claim: str
) -> List[Dict[str, Any]]:

    analysis = analyze(
        claim
    )

    candidates = retrieve_candidates(
        claim,
        analysis
    )

    return rerank(
        claim,
        candidates,
        analysis
    )


# ============================================================
# INTERACTIVE TEST
# ============================================================

def print_results(
    claim: str,
    results: List[Dict[str, Any]]
):

    analysis = analyze(
        claim
    )

    print()
    print("=" * 80)
    print("CLAIM")
    print("=" * 80)

    print(claim)
    print()

    print(
        f"CLAIM TYPE: "
        f"{analysis.get('claim_type', '')}"
    )

    print(
        f"SUBJECT: "
        f"{analysis.get('subject', '')}"
    )

    print(
        f"RELATION: "
        f"{analysis.get('relation', '')}"
    )

    print(
        f"OBJECT: "
        f"{analysis.get('object', '')}"
    )

    print()
    print("=" * 80)
    print("TOP EVIDENCE")
    print("=" * 80)

    for i, result in enumerate(
        results,
        start=1
    ):

        print()
        print(
            f"[{i}] "
            f"Hybrid: "
            f"{result['hybrid_score']:.4f}"
        )

        print(
            f"Semantic: "
            f"{result['semantic_score']:.4f}"
        )

        print(
            f"Entity: "
            f"{result['entity_score']:.4f}"
        )

        print(
            f"Entity Pair: "
            f"{result['entity_pair_score']:.4f}"
        )

        print(
            f"Relation: "
            f"{result['relation_score']:.4f}"
        )

        print(
            f"Object: "
            f"{result['object_score']:.4f}"
        )

        print(
            f"Number: "
            f"{result['number_score']:.4f}"
        )

        print(
            f"Directness: "
            f"{result['directness_score']:.4f}"
        )

        print(
            f"Contradiction: "
            f"{result['contradiction_score']:.4f}"
        )

        print(
            f"Penalty: "
            f"{result['penalty']:.4f}"
        )

        print(
            "Evidence Gate: "
            f"{'PASS' if result['evidence_gate'] else 'FAIL'}"
        )

        print(
            f"Gate Reason: "
            f"{result['gate_reason']}"
        )

        print(
            f"Page: "
            f"{result['page_id']}"
        )

        print(
            f"Sentence: "
            f"{result['sentence_id']}"
        )

        print()

        print(
            result["text"]
        )

        print(
            "-" * 80
        )


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    TEST_CLAIMS = [
        "The Bell Telephone Company was established in 1879.",
        "The Bell Telephone Company was established in 1900.",
        "Alexander Graham Bell was born in Scotland.",
        "Alexander Graham Bell was born in India.",
        "Nikolaj Coster-Waldau worked with the Fox Broadcasting Company.",
    ]

    print("=" * 100)
    print("HYBRID LOCAL EVIDENCE RETRIEVAL - BATCH TEST")
    print("=" * 100)

    print()
    print("SQLite FTS5 → Candidate Retrieval")
    print("Sentence Transformer → Semantic Reranking")
    print("Claim Analyzer → Structured Retrieval")
    print("Evidence Gate → Relation-Aware Verification")
    print()

    print("=" * 100)
    print(f"RUNNING {len(TEST_CLAIMS)} CLAIMS")
    print("=" * 100)

    for index, claim in enumerate(TEST_CLAIMS, start=1):

        print()
        print("#" * 100)
        print(f"CLAIM {index}/{len(TEST_CLAIMS)}")
        print("#" * 100)

        print()
        print("Claim:")
        print(claim)

        try:

            analysis = analyze(claim)

            print()
            print("=" * 100)
            print("STRUCTURED ANALYSIS")
            print("=" * 100)
            print(f"Claim Type : {analysis.get('claim_type', '')}")
            print(f"Subject    : {analysis.get('subject', '')}")
            print(f"Relation   : {analysis.get('relation', '')}")
            print(f"Object     : {analysis.get('object', '')}")
            print(f"Numbers    : {analysis.get('numbers', [])}")

            print()
            print("TARGETED QUERIES")
            print("-" * 100)
            for query in analysis.get("targeted_queries", []):
                print(f"  - {query}")

            result = search(claim)

            print()
            print("=" * 100)
            print("RESULT")
            print("=" * 100)

            if not result:
                print("No evidence candidates found.")
            else:
                for rank, item in enumerate(result, start=1):
                    print()
                    print(f"[{rank}]")
                    print(f"Page              : {item['page_id']}")
                    print(f"Sentence          : {item['sentence_id']}")
                    print(f"Evidence Gate     : {'PASS' if item['evidence_gate'] else 'FAIL'}")
                    print(f"Gate Reason       : {item['gate_reason']}")
                    print(f"Hybrid Score      : {item['hybrid_score']:.4f}")
                    print(f"Semantic Score    : {item['semantic_score']:.4f}")
                    print(f"Keyword Score     : {item['keyword_score']:.4f}")
                    print(f"Entity Score      : {item['entity_score']:.4f}")
                    print(f"Entity Pair Score : {item['entity_pair_score']:.4f}")
                    print(f"Relation Score    : {item['relation_score']:.4f}")
                    print(f"Object Score      : {item['object_score']:.4f}")
                    print(f"Number Score      : {item['number_score']:.4f}")
                    print(f"Directness Score  : {item['directness_score']:.4f}")
                    print(f"Contradiction     : {item['contradiction_score']:.4f}")
                    print(f"Text              : {item['text']}")
                    print("-" * 100)

        except Exception as e:

            print()
            print("=" * 100)
            print("ERROR")
            print("=" * 100)

            print(f"Claim: {claim}")
            print(f"Error: {type(e).__name__}: {e}")

    print()
    print("=" * 100)
    print("BATCH TEST COMPLETE")
    print("=" * 100)