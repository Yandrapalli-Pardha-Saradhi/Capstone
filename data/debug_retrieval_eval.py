import json

from backend.retrieval import search


DEV_FILE = "data/processed/dev_evidence.jsonl"


# ============================================================
# LOAD FIRST RECORDS WITH GOLD EVIDENCE
# ============================================================

records = []

with open(
    DEV_FILE,
    "r",
    encoding="utf-8"
) as file:

    for line in file:

        if not line.strip():
            continue

        record = json.loads(line)

        # We only want records that actually
        # contain a Wikipedia page reference.

        has_page = False

        for group in record.get("evidence", []):

            for item in group:

                if (
                    len(item) >= 3
                    and item[2]
                ):
                    has_page = True
                    break

            if has_page:
                break

        if has_page:

            records.append(record)

        if len(records) >= 10:
            break


# ============================================================
# DEBUG
# ============================================================

print()
print("=" * 80)
print("RETRIEVAL ID DEBUG")
print("=" * 80)


for index, record in enumerate(
    records,
    start=1
):

    claim = record["claim"]

    # --------------------------------------------------------
    # GOLD PAGES
    # --------------------------------------------------------

    gold_pages = set()

    print()
    print("=" * 80)
    print(f"CLAIM {index}")
    print("=" * 80)

    print()
    print("CLAIM:")
    print(claim)

    print()
    print("GOLD EVIDENCE:")

    for group in record.get(
        "evidence",
        []
    ):

        for item in group:

            if len(item) < 3:
                continue

            page = item[2]

            if page:

                gold_pages.add(
                    page
                )

                print(
                    f"  Page: {page}"
                )

                print(
                    f"  Line: "
                    f"{item[3] if len(item) > 3 else None}"
                )

    # --------------------------------------------------------
    # RETRIEVAL
    # --------------------------------------------------------

    print()
    print("RETRIEVED:")

    try:

        results = search(
            claim
        )

    except Exception as error:

        print(
            "RETRIEVAL ERROR:",
            error
        )

        continue

    for result in results:

        print(
            f"  Page: "
            f"{result['page_id']}"
        )

        print(
            f"  Sentence: "
            f"{result['sentence_id']}"
        )

        print(
            f"  Semantic: "
            f"{result['semantic_score']:.4f}"
        )

        print(
            f"  Text: "
            f"{result['text'][:250]}"
        )

    # --------------------------------------------------------
    # DIRECT COMPARISON
    # --------------------------------------------------------

    retrieved_pages = {
        str(result["page_id"])
        for result in results
    }

    gold_pages_normalized = {
        str(page)
        for page in gold_pages
    }

    intersection = (
        gold_pages_normalized
        &
        retrieved_pages
    )

    print()
    print("ID COMPARISON:")

    print(
        "  Gold pages:",
        gold_pages_normalized
    )

    print(
        "  Retrieved pages:",
        retrieved_pages
    )

    print(
        "  MATCH:",
        intersection
    )

    if intersection:

        print(
            "  >>> MATCH FOUND"
        )

    else:

        print(
            "  >>> NO MATCH"
        )


print()
print("=" * 80)
print("DEBUG COMPLETE")
print("=" * 80)