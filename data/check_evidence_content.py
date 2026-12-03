import json


EVIDENCE_FILE = "data/embeddings/evidence.jsonl"


SEARCH_TERMS = [
    "Alexander Graham Bell",
    "Alexander_Graham_Bell",
    "174,465",
    "174465",
    "telephone patent",
    "telephone",
]


print("=" * 80)
print("CHECKING LOCAL EVIDENCE CORPUS")
print("=" * 80)


matches = {
    term: []
    for term in SEARCH_TERMS
}


with open(
    EVIDENCE_FILE,
    "r",
    encoding="utf-8"
) as file:

    for line in file:

        if not line.strip():
            continue

        item = json.loads(line)

        text = item.get(
            "text",
            ""
        )

        text_lower = text.lower()

        for term in SEARCH_TERMS:

            if term.lower() in text_lower:

                matches[term].append(
                    text
                )


# ============================================================
# DISPLAY RESULTS
# ============================================================

for term in SEARCH_TERMS:

    results = matches[term]

    print()
    print("-" * 80)
    print(
        f"SEARCH: {term}"
    )
    print(
        f"MATCHES: {len(results)}"
    )
    print("-" * 80)

    for text in results[:5]:

        print()
        print(text)


print()
print("=" * 80)
print("CHECK COMPLETE")
print("=" * 80)