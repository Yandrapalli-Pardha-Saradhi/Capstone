import json


FILES = [
    "data/processed/train_evidence.jsonl",
    "data/processed/dev_evidence.jsonl"
]


for filepath in FILES:

    print("\n" + "=" * 70)
    print(filepath)
    print("=" * 70)

    total = 0
    with_evidence = 0
    without_evidence = 0

    labels = {}

    with open(
        filepath,
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:

            if not line.strip():
                continue

            item = json.loads(line)

            total += 1

            label = item.get(
                "label",
                "UNKNOWN"
            )

            labels[label] = (
                labels.get(label, 0) + 1
            )

            evidence = item.get(
                "evidence",
                []
            )

            if evidence:

                with_evidence += 1

            else:

                without_evidence += 1

    print(
        f"Total records: {total}"
    )

    print(
        f"With evidence: {with_evidence}"
    )

    print(
        f"Without evidence: {without_evidence}"
    )

    print("\nLabels:")

    for label, count in labels.items():

        print(
            f"  {label}: {count}"
        )