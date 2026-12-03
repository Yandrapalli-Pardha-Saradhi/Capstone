import json
import os
from collections import defaultdict
from turtle import title


# ============================================================
# PATHS
# ============================================================

TRAIN_FILE = "data/raw/fever_train.jsonl"
DEV_FILE = "data/raw/fever_dev.jsonl"

WIKI_DIR = "data/raw/wiki-pages"

OUTPUT_DIR = "data/processed"

TRAIN_OUTPUT = os.path.join(
    OUTPUT_DIR,
    "train_evidence.jsonl"
)

DEV_OUTPUT = os.path.join(
    OUTPUT_DIR,
    "dev_evidence.jsonl"
)


# ============================================================
# CREATE OUTPUT DIRECTORY
# ============================================================

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# LOAD FEVER RECORDS
# ============================================================

def load_fever_records(filepath):

    records = []

    with open(
        filepath,
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:

            if not line.strip():
                continue

            records.append(
                json.loads(line)
            )

    return records


# ============================================================
# EXTRACT REQUIRED WIKIPEDIA REFERENCES
# ============================================================

def collect_required_pages(records):

    required = defaultdict(set)

    for record in records:

        evidence_groups = record.get(
            "evidence",
            []
        )

        for group in evidence_groups:

            for evidence_item in group:

                if len(evidence_item) < 4:
                    continue

                page_id = evidence_item[0]
                sentence_id = evidence_item[1]
                page_title = evidence_item[2]
                sentence_number = evidence_item[3]

                if (
                    page_title is not None
                    and sentence_number is not None
                ):

                    required[
                        page_title
                    ].add(
                        sentence_number
                    )

    return required


# ============================================================
# READ WIKIPEDIA SHARDS
# ============================================================

def find_wiki_files():

    wiki_files = []

    for root, dirs, files in os.walk(
        WIKI_DIR
    ):

        for filename in files:

            if (
                filename.startswith("wiki-")
                and filename.endswith(".jsonl")
            ):

                wiki_files.append(
                    os.path.join(
                        root,
                        filename
                    )
                )

    wiki_files.sort()

    return wiki_files


# ============================================================
# BUILD WIKIPEDIA EVIDENCE LOOKUP
# ============================================================

def build_evidence_lookup(
    required_pages
):

    lookup = {}

    wiki_files = find_wiki_files()

    print(
        f"Found {len(wiki_files)} Wikipedia shards."
    )

    for index, filepath in enumerate(
        wiki_files,
        start=1
    ):

        print(
            f"[{index}/{len(wiki_files)}] "
            f"Processing {filepath}"
        )

        with open(
            filepath,
            "r",
            encoding="utf-8"
        ) as file:

            for line in file:

                if not line.strip():
                    continue

                try:

                    item = json.loads(
                        line
                    )

                except json.JSONDecodeError:

                    continue

                # ------------------------------------------------
                # FEVER Wikipedia records normally contain:
                #
                # id
                # url
                # title
                # text
                # lines
                # ------------------------------------------------

                title = item.get("id")
                if title not in required_pages:
                    continue

                lines = item.get(
                    "lines",
                    ""
                )

                # ------------------------------------------------
                # lines contains:
                #
                # sentence_id<TAB>sentence text
                #
                # We create:
                #
                # sentence_number -> text
                # ------------------------------------------------

                sentence_map = {}

                if isinstance(
                    lines,
                    str
                ):

                    for line_item in lines.split(
                        "\n"
                    ):

                        parts = line_item.split(
                            "\t",
                            1
                        )

                        if len(parts) != 2:
                            continue

                        sentence_id = parts[0]
                        sentence_text = parts[1]

                        try:

                            sentence_number = int(
                                sentence_id
                            )

                        except ValueError:

                            continue

                        sentence_map[
                            sentence_number
                        ] = sentence_text

                # ------------------------------------------------
                # Store only sentences required by FEVER
                # ------------------------------------------------

                required_sentences = (
                    required_pages[title]
                )

                selected = {}

                for sentence_number in (
                    required_sentences
                ):

                    if (
                        sentence_number
                        in sentence_map
                    ):

                        selected[
                            sentence_number
                        ] = sentence_map[
                            sentence_number
                        ]

                if selected:

                    lookup[
                        title
                    ] = selected

    print(
        f"Evidence pages collected: "
        f"{len(lookup)}"
    )

    return lookup


# ============================================================
# CONVERT FEVER RECORD
# ============================================================

def process_records(
    records,
    evidence_lookup
):

    processed = []

    for record in records:

        claim = record.get(
            "claim",
            ""
        )

        label = record.get(
            "label",
            ""
        )

        evidence_groups = record.get(
            "evidence",
            []
        )

        evidence_sentences = []

        # --------------------------------------------------------
        # NOT ENOUGH INFO
        # --------------------------------------------------------

        if label == "NOT ENOUGH INFO":

            processed.append({
                "id": record.get("id"),
                "claim": claim,
                "evidence": [],
                "label": label
            })

            continue

        # --------------------------------------------------------
        # SUPPORTS / REFUTES
        # --------------------------------------------------------

        for group in evidence_groups:

            group_sentences = []

            for evidence_item in group:

                if len(evidence_item) < 4:
                    continue

                page_title = evidence_item[2]
                sentence_number = evidence_item[3]

                if (
                    page_title is None
                    or sentence_number is None
                ):
                    continue

                page_data = (
                    evidence_lookup.get(
                        page_title,
                        {}
                    )
                )

                sentence = page_data.get(
                    sentence_number
                )

                if sentence:

                    group_sentences.append(
                        sentence
                    )

            # FEVER evidence groups represent
            # alternative complete evidence sets.
            if group_sentences:

                evidence_sentences.append(
                    group_sentences
                )

        # --------------------------------------------------------
        # Save record
        # --------------------------------------------------------

        processed.append({
            "id": record.get("id"),
            "claim": claim,
            "evidence": evidence_sentences,
            "label": label
        })

    return processed


# ============================================================
# SAVE JSONL
# ============================================================

def save_jsonl(
    records,
    filepath
):

    with open(
        filepath,
        "w",
        encoding="utf-8"
    ) as file:

        for record in records:

            file.write(
                json.dumps(
                    record,
                    ensure_ascii=False
                )
                + "\n"
            )

    print(
        f"Saved {len(records)} records → "
        f"{filepath}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 70)
    print("FEVER PREPROCESSING")
    print("=" * 70)

    print("\nLoading training data...")

    train_records = load_fever_records(
        TRAIN_FILE
    )

    print(
        f"Training records: "
        f"{len(train_records)}"
    )

    print("\nLoading development data...")

    dev_records = load_fever_records(
        DEV_FILE
    )

    print(
        f"Development records: "
        f"{len(dev_records)}"
    )

    # --------------------------------------------------------
    # Collect all pages needed by BOTH datasets
    # --------------------------------------------------------

    print(
        "\nFinding required Wikipedia pages..."
    )

    train_pages = collect_required_pages(
        train_records
    )

    dev_pages = collect_required_pages(
        dev_records
    )

    required_pages = defaultdict(
        set
    )

    for title, sentences in train_pages.items():

        required_pages[
            title
        ].update(
            sentences
        )

    for title, sentences in dev_pages.items():

        required_pages[
            title
        ].update(
            sentences
        )

    print(
        f"Unique Wikipedia pages required: "
        f"{len(required_pages)}"
    )

    # --------------------------------------------------------
    # Search local Wikipedia shards
    # --------------------------------------------------------

    evidence_lookup = build_evidence_lookup(
        required_pages
    )

    # --------------------------------------------------------
    # Process datasets
    # --------------------------------------------------------

    print(
        "\nProcessing training records..."
    )

    processed_train = process_records(
        train_records,
        evidence_lookup
    )

    print(
        "\nProcessing development records..."
    )

    processed_dev = process_records(
        dev_records,
        evidence_lookup
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    save_jsonl(
        processed_train,
        TRAIN_OUTPUT
    )

    save_jsonl(
        processed_dev,
        DEV_OUTPUT
    )

    print("\n" + "=" * 70)
    print("PREPROCESSING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()