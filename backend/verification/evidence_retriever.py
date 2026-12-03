import time
import requests

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity


class EvidenceRetriever:

    def __init__(self):

        print("Loading evidence retrieval model...")

        self.encoder = SentenceTransformer(
            "all-MiniLM-L6-v2"
        )

        self.search_url = (
            "https://en.wikipedia.org/w/rest.php/v1/search/page"
        )

        self.extract_url = (
            "https://en.wikipedia.org/w/api.php"
        )

        self.headers = {
            "User-Agent": (
                "AI-Response-Verifier/1.0 "
                "(academic research project)"
            )
        }

        # Cache downloaded Wikipedia pages
        self.page_cache = {}

        # Cache search results
        self.search_cache = {}

        # Store the currently collected evidence
        self.evidence_cache = []

        # Prevent excessive API requests
        self.request_delay = 1.0

        self.last_request_time = 0

    # =========================================================
    # RATE LIMIT CONTROL
    # =========================================================

    def _wait_before_request(self):

        elapsed = (
            time.time() -
            self.last_request_time
        )

        if elapsed < self.request_delay:

            time.sleep(
                self.request_delay - elapsed
            )

        self.last_request_time = time.time()

    # =========================================================
    # WIKIPEDIA SEARCH
    # =========================================================

    def search_wikipedia(
        self,
        query,
        limit=3
    ):

        # Return cached result
        if query in self.search_cache:
            return self.search_cache[query]

        self._wait_before_request()

        params = {
            "q": query,
            "limit": limit
        }

        try:

            response = requests.get(
                self.search_url,
                params=params,
                headers=self.headers,
                timeout=15
            )

            if response.status_code == 429:

                print(
                    "Wikipedia rate limit reached. "
                    "Skipping this search."
                )

                return []

            response.raise_for_status()

            data = response.json()

            pages = data.get(
                "pages",
                []
            )

            # Cache results
            self.search_cache[query] = pages

            return pages

        except Exception as error:

            print(
                f"Wikipedia search error: {error}"
            )

            return []

    # =========================================================
    # GET WIKIPEDIA PAGE
    # =========================================================

    def get_page_extract(
        self,
        title
    ):

        # Return cached page
        if title in self.page_cache:
            return self.page_cache[title]

        self._wait_before_request()

        params = {
            "action": "query",
            "prop": "extracts",
            "explaintext": True,
            "exintro": False,
            "titles": title,
            "format": "json",
            "formatversion": "2"
        }

        try:

            response = requests.get(
                self.extract_url,
                params=params,
                headers=self.headers,
                timeout=15
            )

            if response.status_code == 429:

                print(
                    f"Wikipedia rate limit while "
                    f"retrieving '{title}'."
                )

                return ""

            response.raise_for_status()

            data = response.json()

            pages = (
                data
                .get("query", {})
                .get("pages", [])
            )

            if not pages:
                return ""

            text = pages[0].get(
                "extract",
                ""
            )

            # Cache page
            self.page_cache[title] = text

            return text

        except Exception as error:

            print(
                f"Could not retrieve {title}: "
                f"{error}"
            )

            return ""

    # =========================================================
    # SPLIT TEXT
    # =========================================================

    def split_into_passages(
        self,
        text,
        max_words=100
    ):

        words = text.split()

        passages = []

        for i in range(
            0,
            len(words),
            max_words
        ):

            passage = " ".join(
                words[
                    i:i + max_words
                ]
            )

            if passage.strip():

                passages.append(
                    passage
                )

        return passages

    # =========================================================
    # COLLECT EVIDENCE
    # =========================================================

    def collect_evidence(
        self,
        claims,
        pages_per_claim=2
    ):

        print(
            f"Collecting evidence for "
            f"{len(claims)} claims..."
        )

        documents = {}

        # -----------------------------------------------------
        # Search only a small number of pages
        # -----------------------------------------------------

        for claim in claims:

            pages = self.search_wikipedia(
                claim,
                limit=pages_per_claim
            )

            for page in pages:

                title = page.get(
                    "title"
                )

                if title:
                    documents[title] = True

        print(
            f"Unique evidence pages found: "
            f"{len(documents)}"
        )

        # -----------------------------------------------------
        # Download each page ONLY ONCE
        # -----------------------------------------------------

        passages = []

        for title in documents:

            text = self.get_page_extract(
                title
            )

            if not text:
                continue

            page_passages = (
                self.split_into_passages(
                    text
                )
            )

            for passage in page_passages:

                passages.append({
                    "text": passage,
                    "title": title,
                    "source": (
                        "https://en.wikipedia.org/wiki/"
                        + title.replace(
                            " ",
                            "_"
                        )
                    )
                })

        print(
            f"Total evidence passages: "
            f"{len(passages)}"
        )

        # -----------------------------------------------------
        # Create embeddings ONCE
        # -----------------------------------------------------

        if not passages:

            self.evidence_cache = []

            return []

        texts = [
            item["text"]
            for item in passages
        ]

        print(
            "Creating evidence embeddings..."
        )

        embeddings = self.encoder.encode(
            texts,
            show_progress_bar=False
        )

        self.evidence_cache = []

        for item, embedding in zip(
            passages,
            embeddings
        ):

            self.evidence_cache.append({
                **item,
                "embedding": embedding
            })

        print(
            "Evidence collection complete."
        )

        return self.evidence_cache

    # =========================================================
    # RETRIEVE TOP EVIDENCE FOR CLAIM
    # =========================================================

    def retrieve_from_cache(
        self,
        claim,
        top_k=3
    ):

        if not self.evidence_cache:

            return []

        claim_embedding = self.encoder.encode(
            [claim]
        )

        evidence_embeddings = [
            item["embedding"]
            for item in self.evidence_cache
        ]

        similarities = cosine_similarity(
            claim_embedding,
            evidence_embeddings
        )[0]

        results = []

        for item, score in zip(
            self.evidence_cache,
            similarities
        ):

            results.append({
                "text": item["text"],
                "title": item["title"],
                "source": item["source"],
                "similarity_score": round(
                    float(score),
                    4
                )
            })

        results.sort(
            key=lambda x:
                x["similarity_score"],
            reverse=True
        )

        return results[:top_k]

    # =========================================================
    # MAIN RETRIEVAL FUNCTION
    # =========================================================

    def retrieve_for_claims(
        self,
        claims,
        top_k=3
    ):

        if not claims:

            return []

        # Collect evidence ONCE
        self.collect_evidence(
            claims
        )

        results = []

        # Search locally for every claim
        for claim in claims:

            evidence = (
                self.retrieve_from_cache(
                    claim,
                    top_k=top_k
                )
            )

            results.append({
                "claim": claim,
                "evidence": evidence
            })

        return results