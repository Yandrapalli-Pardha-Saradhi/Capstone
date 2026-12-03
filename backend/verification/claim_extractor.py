"""Claim extraction for complete AI responses.

Gemini is used when configured, with a conservative deterministic fallback so
the verifier can still accept a response when the optional extraction provider
is unavailable. The fallback never invents a fact; it only preserves factual
sentences from the supplied response.
"""
from __future__ import annotations

import json
import re
from typing import Any, List, Optional

try:
    from google.genai import types
except ImportError:  # The deterministic path remains usable without Gemini.
    types = None


class ClaimExtractor:
    """Extract deduplicated, independently verifiable factual claims."""

    def __init__(self, gemini_client: Optional[Any] = None, model: Optional[str] = None, max_claims: int = 10):
        self.client = gemini_client
        self.model = model
        self.max_claims = max(1, max_claims)

    @staticmethod
    def _clean_claim_text(claim: str) -> str:
        """Clean whitespace and strip presentational colon artifacts."""
        value = re.sub(r"\s+", " ", claim).strip()
        value = re.sub(r":\s*\.+$", ".", value)
        return value.rstrip(".?!") + "." if value else ""

    @staticmethod
    def _clean_claims(claims: Any) -> List[str]:
        cleaned: List[str] = []
        seen = set()
        for claim in claims or []:
            if not isinstance(claim, str):
                continue
            value = ClaimExtractor._clean_claim_text(claim)
            key = value.casefold()
            if value and key not in seen:
                seen.add(key)
                cleaned.append(value)
        return cleaned

    @staticmethod
    def _normalize_for_traceability(text: str) -> str:
        """Normalize text for traceability comparison."""
        return ClaimExtractor._clean_claim_text(text).casefold()

    def _claim_is_traceable_to_response(
        self,
        claim: str,
        response_text: str,
        deterministic_candidates: List[str],
    ) -> bool:
        """Determine whether a claim is traceable to the original response.

        A claim is traceable ONLY when it asserts a proposition that is
        explicitly stated in the original response, either:

        1. as a direct normalized substring of the response, OR
        2. as an exact normalized match to one of the deterministic fallback
           candidates (the authoritative atomic-decomposition baseline).

        There is deliberately NO value-presence tier: a claim that reuses the
        names, locations, dates, and numbers from the response while changing
        the predicate, relation, subject, or polarity (for example replacing
        "was born" with "died") must be rejected because it asserts a NEW
        proposition the response never stated. Conservative rejection is
        preferred over accepting a potentially hallucinated assertion.
        """
        claim_norm = self._normalize_for_traceability(claim)
        response_norm = self._normalize_for_traceability(response_text)

        # 1. Direct proposition: the claim is literally part of the response
        #    (modulo whitespace/punctuation/case normalization).
        if claim_norm in response_norm:
            return True

        # 2. Authoritative baseline: the claim is a deterministic atomic
        #    decomposition of the response (birth-date/place splitting,
        #    conjunction splitting, pronoun resolution, markdown cleanup).
        #    The deterministic extractor never invents a proposition, so an
        #    exact match here is proof the claim is response-traceable.
        for candidate in deterministic_candidates:
            if claim_norm == self._normalize_for_traceability(candidate):
                return True

        # No value-presence fallback. A claim that only reuses the response's
        # factual values (numbers/dates/locations) while altering the
        # proposition is rejected.
        return False

    @staticmethod
    def _looks_verifiable(sentence: str) -> bool:
        lower = sentence.casefold().strip()
        if len(lower) < 12 or sentence.rstrip().endswith("?"):
            return False
        if re.match(r"^(?:i|we)\s+(?:think|believe|feel|recommend|suggest)\b", lower):
            return False
        if re.search(r"\b(?:maybe|perhaps|in my opinion|i think|i believe)\b", lower):
            return False
        return bool(re.search(
            r"\b(?:is|are|was|were|has|have|had|born|founded|established|"
            r"created|formed|became|worked|boils|orbits|played|contains|measures|"
            r"located|occurred|won|died|started|began|surrendered|signed|"
            r"declared|ended|invaded|attacked|broke|served|raised|invented)\b",
            lower,
        ))

    @staticmethod
    def _is_presentational_header(sentence: str) -> bool:
        """Reject Markdown table rows, conversational lead-in headers, and interrogative headings such as
        'Why the cycle is approximately 29.5 days, not 27.3 days.' that have
        no independently verifiable predicate of their own."""
        stripped = sentence.strip()
        if not stripped:
            return True
        if stripped.startswith("|"):
            return True
        if re.search(r"^(?:(?:here|below)\s+(?:is|are)\b|however\b).*:+$", stripped, flags=re.IGNORECASE):
            return True
        return bool(re.match(
            r"^(?:why|what|which|when|where|how|who)\b[^.!?]+"
            r"\b(?:is|are|was|were|does|do|did|can|could|should|would|has|have)\b",
            stripped,
            flags=re.IGNORECASE,
        ))

    @staticmethod
    def _subject_from_sentence(sentence: str) -> str:
        match = re.search(r"\b([A-Z][\w'-]*(?:\s+[A-Z][\w'&.-]*){1,5})\b", sentence)
        return match.group(1).strip() if match else ""

    @staticmethod
    def _split_sentences(response_text: str) -> List[str]:
        """Split prose without breaking common factual abbreviations."""
        protected = re.sub(
            r"\b(?:[A-Za-z]\.){2,}",
            lambda match: match.group(0).replace(".", "\uFFF0"),
            response_text,
        )
        protected = re.sub(
            r"\b(?:No|Nos|Mr|Mrs|Ms|Dr|Prof|St|vs|Jan|Feb|Mar|Apr|Jun|Jul|"
            r"Aug|Sep|Sept|Oct|Nov|Dec)\.",
            lambda match: match.group(0).replace(".", "\uFFF0"),
            protected,
            flags=re.IGNORECASE,
        )
        return [
            ClaimExtractor._clean_fallback_sentence(item.replace("\uFFF0", "."))
            for item in re.split(r"(?<=[.!?])\s+|\n+", protected)
            if item.strip()
        ]

    @staticmethod
    def _clean_fallback_sentence(sentence: str) -> str:
        """Remove presentational Markdown before deterministic extraction."""
        sentence = re.sub(r"^\s*[-*+]\s+(?:\*\*[^*]+:\*\*|[^:]{1,60}:)\s*", "", sentence)
        sentence = re.sub(r"^\s*(?:[Ii]n|[Bb]y)\s+[\w'&.\-]+(?:\s+[\w'&.\-]+)*\s*:\s*", "", sentence)
        sentence = re.sub(r"^\s*#{1,6}\s*", "", sentence)
        sentence = sentence.replace("**", "").replace("__", "")
        return re.sub(r"\s+", " ", sentence).strip()

    # A full birth date in either written order, month name in front or behind.
    _DATE_FULL = (
        r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\.?\s*,?\s+\d{4}\b|"
        r"[A-Za-z]+\.?\s+\d{1,2}(?:st|nd|rd|th)?\s*,?\s+\d{4}\b"
    )

    @staticmethod
    def _has_clause_marker(text: str) -> bool:
        """Reject a claim part that actually still contains a second clause."""
        return bool(re.search(
            r"\b(?:and|but|who|which|that|where|then)\s+"
            r"(?:was|were|had|has|have|is|are|died|founded|established)\b"
            r"|\b(?:died|founded|established|born)\b",
            text,
            re.I,
        ))

    @staticmethod
    def _split_birth_claim(sentence: str) -> List[str]:
        """Split a birth sentence into atomic birthplace and birthdate claims.

        Handles "X was born in <place> in <year>", "X was born in <place>, on
        <date>", and "X was born on <date> in <place>" so each fact verifies
        independently. Guards reject clause joins such as "... and died ..." so
        unrelated compound facts stay as one claim.

        Also handles a birth sentence with a trailing birth-location detail:
        "X was born in <place> on <date>, in <detail>" splits into birthplace,
        birthdate, and birth-location-detail claims. The date matching here is
        intentionally comma-tolerant (e.g. "March 3 1847" as well as
        "March 3, 1847"), and the place match tolerates a parenthetical
        qualifier such as "(United Kingdom)". The trailing detail must be
        short, must not contain a second date, a clause join, or a later-life
        verb; otherwise the sentence is left whole.
        """
        subject_place_year = re.match(
            r"^(.+?)\s+was born in\s+(.+?)\s+in\s+(\d{4})\.?$", sentence, re.I
        )
        if subject_place_year:
            subject, place, year = subject_place_year.groups()
            return [
                f"{subject} was born in {place}.",
                f"{subject} was born in {year}.",
            ]

        subject_place_date = re.match(
            rf"^(.+?)\s+was born in\s+(.+?),?\s+on\s+({ClaimExtractor._DATE_FULL})(?:\s*\([^)]*\))?\.?$",
            sentence,
            re.I,
        )
        if subject_place_date and not ClaimExtractor._has_clause_marker(subject_place_date.group(2)):
            subject, place, date = subject_place_date.groups()
            return [
                f"{subject} was born in {place}.",
                f"{subject} was born on {date}.",
            ]

        # "X was born in <place> on <date>, in <detail>" (trailing-detail form).
        # The comma may or may not precede "on", and the date itself may or
        # may not contain a comma ("March 3 1847" vs "March 3, 1847").
        subject_place_date_detail = re.match(
            rf"^(.+?)\s+was born in\s+(.+?),?\s+on\s+({ClaimExtractor._DATE_FULL})\s*,\s*in\s+(.+?)\.?$",
            sentence,
            re.I,
        )
        if subject_place_date_detail:
            subject, place, date, detail = subject_place_date_detail.groups()
            if (
                not ClaimExtractor._has_clause_marker(place)
                and not ClaimExtractor._has_clause_marker(detail)
                and not re.search(r"\d{4}", detail)
                and not re.search(
                    r"\b(?:died|death|educated|moved|studied|spent|worked|lived|"
                    r"raised|grew|trained|attended|married)\b",
                    detail,
                    re.I,
                )
                and len(detail.split()) <= 20
            ):
                return [
                    f"{subject} was born in {place}.",
                    f"{subject} was born on {date}.",
                    f"{subject} was born in {detail}.",
                ]

        subject_date_place = re.match(
            rf"^(.+?)\s+was born on\s+({ClaimExtractor._DATE_FULL}),?\s+in\s+(.+?)\.?$",
            sentence,
            re.I,
        )
        if subject_date_place and not ClaimExtractor._has_clause_marker(subject_date_place.group(3)):
            subject, date, place = subject_date_place.groups()
            return [
                f"{subject} was born on {date}.",
                f"{subject} was born in {place}.",
            ]

        return []

    def _fallback_extract(self, response_text: str) -> List[str]:
        """Keep factual sentences and resolve only simple adjacent pronouns."""
        sentences = self._split_sentences(response_text)
        output: List[str] = []
        previous_subject = ""
        previous_organization = ""

        for sentence in sentences:
            resolved = sentence
            if previous_subject:
                resolved = re.sub(r"^(He|She|They)\b", previous_subject, resolved, flags=re.I)
            if previous_organization:
                resolved = re.sub(r"^The company\b", previous_organization, resolved, flags=re.I)

            # A sentence whose subject is an unresolved demonstrative such as
            # "This date..." ("This date is generally considered the official
            # end of World War II.") has no referent of its own and must not
            # become a standalone claim. These carry no independently
            # verifiable predicate.
            if re.match(
                r"^(?:this|that|these|those)\s+(?:date|year|day|period|event|"
                r"fact|figure|number|week|month|moment|result|outcome|decision|"
                r"step|plan|process|situation|approach|idea|claim)\b",
                resolved,
                flags=re.IGNORECASE,
            ):
                continue

            # Update antecedents after resolving this sentence. Otherwise a
            # proper noun later in "He founded the Bell Telephone Company"
            # would incorrectly replace the leading-pronoun antecedent.
            subject = self._subject_from_sentence(resolved)
            if subject:
                previous_subject = subject
                if re.search(r"\b(?:company|corporation|organization|university|foundation)\b", subject, re.I):
                    previous_organization = subject

            if not self._looks_verifiable(resolved):
                continue

            if self._is_presentational_header(resolved):
                continue

            birth = self._split_birth_claim(resolved)
            if birth:
                output.extend(birth)
            else:
                # A conjunction can join two standalone facts with different
                # subjects (for example, "Earth is spherical and water
                # boils..."). Split only when both resulting units still look
                # independently factual; do not guess omitted subjects. A
                # trailing clause that opens with a demonstrative, a pronoun,
                # a relative or subordinating connector, or a deictic head
                # ("the other", "the former", "one side") depends on the first
                # clause and must stay attached ("...and the other is in
                # darkness." stays one claim).
                parts = re.split(
                    r"\s+and\s+(?="
                    r"(?!"
                    r"(?:the\s+(?:other|others|former|latter|rest|same|"
                    r"first|second|third|fourth|fifth|sixth|seventh|eighth|"
                    r"ninth|tenth|remaining|aforementioned)\b)|"
                    r"(?:this|that|these|those|it|its|he|him|his|she|her|hers|"
                    r"they|them|their|theirs|we|us|our|ours|you|your|yours|one|"
                    r"who|whom|whose)\b|"
                    r"(?:which|where|when|why|how|while|because|although|"
                    r"though|since|until)\b"
                    r")"
                    r"[a-z][a-z -]{1,60}\b(?:is|are|was|were|boils|orbits|has|"
                    r"have|contains)\b"
                    r")",
                    resolved,
                    maxsplit=1,
                    flags=re.I,
                )
                if len(parts) == 2 and all(self._looks_verifiable(part) for part in parts):
                    output.extend(parts)
                else:
                    output.append(resolved)

            if len(output) >= self.max_claims:
                break

        return self._clean_claims(output)[:self.max_claims]

    def extract_claims(self, response_text: str) -> List[str]:
        if not isinstance(response_text, str) or not response_text.strip():
            return []

        if self.client is not None and types is not None:
            prompt = f"""Extract ONLY the factual claims that are EXPLICITLY STATED in the AI response below.

STRICT RULES:
- Extract ONLY factual propositions explicitly stated in the input response.
- Do NOT use your own world knowledge.
- Do NOT add background information.
- Do NOT add contextual information.
- Do NOT infer unstated facts.
- Do NOT complete missing information.
- Do NOT introduce names, dates, numbers, locations, relationships, or other factual values that are absent from the response.
- Every extracted claim must be traceable to the response.
- Atomic splitting is allowed, but splitting must preserve the factual content of the original response.

Example:
INPUT: "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
VALID:
  "Alexander Graham Bell was born in Edinburgh, Scotland."
  "Alexander Graham Bell was born on March 3, 1847."
INVALID:
  "Alexander Graham Bell was born at 16 South Charlotte Street."
  "Alexander Graham Bell was born at 22 South Charlotte Street."
  "Bell lived in Edinburgh's Old Town."

Return JSON only.

AI RESPONSE:
{response_text}
"""
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema={
                            "type": "object",
                            "properties": {"claims": {"type": "array", "items": {"type": "string"}}},
                            "required": ["claims"],
                        },
                    ),
                )
                gemini_claims = self._clean_claims(json.loads(response.text).get("claims", []))
                if gemini_claims:
                    # Validate traceability against the original response.
                    # The deterministic fallback is the strongest baseline for
                    # what can be legitimately extracted from the response.
                    deterministic_candidates = self._fallback_extract(response_text)
                    traceable = [
                        claim for claim in gemini_claims
                        if self._claim_is_traceable_to_response(
                            claim, response_text, deterministic_candidates
                        )
                    ]
                    if traceable:
                        return traceable[:self.max_claims]
            except Exception:
                pass

        return self._fallback_extract(response_text)
