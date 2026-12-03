import json
import os


FILES = [
    "data/raw/fever_train.jsonl",
    "data/raw/fever_dev.jsonl"
]


for filepath in FILES:

    print("\n" + "=" * 70)
    print(f"FILE: {filepath}")
    print("=" * 70)

    if not os.path.exists(filepath):
        print("File not found.")
        continue

    total = 0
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

            # Show first 2 records
            if total <= 2:

                print("\nSample record:")
                print(
                    json.dumps(
                        item,
                        indent=2,
                        ensure_ascii=False
                    )
                )

    print("\nTotal records:", total)

    print("\nLabels:")

    for label, count in labels.items():

        print(
            f"  {label}: {count}"
        )