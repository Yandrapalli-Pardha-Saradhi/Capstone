import json
from pathlib import Path

from backend.retrieval import search


# ============================================================
# CONFIGURATION
# ============================================================

DEV_FILE = Path(
    "data/raw/fever_dev.jsonl"
)

NUM_TESTS = 100


# ============================================================
# LOAD FEVER
# ============================================================

def load_records():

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

            records.append(record)

            if len(records) >= NUM_TESTS:
                break

    return records


# ============================================================
# EXTRACT GOLD WIKIPEDIA PAGES
# ============================================================

def get_gold_pages(record):

    pages = set()

    evidence = record.get(
        "evidence",
        []
    )

    for evidence_group in evidence:

        if not isinstance(
            evidence_group,
            list
        ):
            continue

        for evidence_item in evidence_group:

            if not isinstance(
                evidence_item,
                list
            ):
                continue

            # FEVER format:
            #
            # [annotation_id,
            #  document_id,
            #  page_title,
            #  sentence_id]

            if len(evidence_item) < 4:
                continue

            page_title = evidence_item[2]

            if page_title is None:
                continue

            if not isinstance(
                page_title,
                str
            ):
                continue

            page_title = page_title.strip()

            if page_title:
                pages.add(page_title)

    return pages


# ============================================================
# EXTRACT RETRIEVED PAGE
# ============================================================

def get_result_page(result):

    # Our retrieval results normally use page_id.
    # Keep this isolated so we can easily adapt
    # if the retrieval module changes later.

    page = result.get(
        "page_id"
    )

    if page is None:

        page = result.get(
            "page"
        )

    if page is None:
        return None

    return str(page).strip()


# ============================================================
# EVALUATE
# ============================================================

def evaluate():

    records = load_records()

    total = len(records)

    evaluable = 0

    skipped_nei = 0

    top1 = 0
    top3 = 0
    top5 = 0
    top10 = 0

    print()
    print("=" * 80)
    print("FEVER RETRIEVAL EVALUATION")
    print("=" * 80)

    print()
    print(
        f"Evaluating {total} claims..."
    )

    for index, record in enumerate(
        records,
        start=1
    ):

        claim = record["claim"]

        gold_pages = get_gold_pages(
            record
        )

        # ----------------------------------------------------
        # NOT ENOUGH INFO
        # ----------------------------------------------------

        if not gold_pages:

            skipped_nei += 1

            print(
                f"\rProgress: {index}/{total}",
                end=""
            )

            continue

        evaluable += 1

        try:

            results = search(
                claim
            )

        except Exception as error:

            print()
            print(
                f"\nRetrieval error "
                f"for claim {index}:"
            )

            print(error)

            continue

        retrieved_pages = []

        for result in results:

            page = get_result_page(
                result
            )

            if page is not None:

                retrieved_pages.append(
                    page
                )

        # ----------------------------------------------------
        # REMOVE DUPLICATES WHILE
        # PRESERVING RANK
        # ----------------------------------------------------

        unique_pages = []

        seen = set()

        for page in retrieved_pages:

            if page not in seen:

                seen.add(page)

                unique_pages.append(
                    page
                )

        # ----------------------------------------------------
        # TOP 1
        # ----------------------------------------------------

        if any(
            page in gold_pages
            for page in unique_pages[:1]
        ):

            top1 += 1

        # ----------------------------------------------------
        # TOP 3
        # ----------------------------------------------------

        if any(
            page in gold_pages
            for page in unique_pages[:3]
        ):

            top3 += 1

        # ----------------------------------------------------
        # TOP 5
        # ----------------------------------------------------

        if any(
            page in gold_pages
            for page in unique_pages[:5]
        ):

            top5 += 1

        # ----------------------------------------------------
        # TOP 10
        # ----------------------------------------------------

        if any(
            page in gold_pages
            for page in unique_pages[:10]
        ):

            top10 += 1

        print(
            f"\rProgress: {index}/{total}",
            end=""
        )

    print()
    print()

    # ========================================================
    # RESULTS
    # ========================================================

    print("=" * 80)
    print("RETRIEVAL RESULTS")
    print("=" * 80)

    print()

    print(
        f"Total claims:       {total}"
    )

    print(
        f"NEI/no evidence:    {skipped_nei}"
    )

    print(
        f"Evaluable claims:   {evaluable}"
    )

    if evaluable > 0:

        print()

        print(
            f"Top-1 Recall:       "
            f"{top1 / evaluable * 100:.2f}%"
        )

        print(
            f"Top-3 Recall:       "
            f"{top3 / evaluable * 100:.2f}%"
        )

        print(
            f"Top-5 Recall:       "
            f"{top5 / evaluable * 100:.2f}%"
        )

        print(
            f"Top-10 Recall:      "
            f"{top10 / evaluable * 100:.2f}%"
        )

    print()
    print("=" * 80)
    print("RETRIEVAL EVALUATION COMPLETE")
    print("=" * 80)


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    evaluate()