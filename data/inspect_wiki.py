import json
import glob


files = glob.glob(
    "data/raw/wiki-pages/**/*.jsonl",
    recursive=True
)

files = [
    f for f in files
    if "wiki-" in f
]

print(
    f"Found {len(files)} Wikipedia files."
)


if not files:
    print("No Wikipedia files found.")
    exit()


found = False


for filepath in files:

    print(
        f"\nChecking: {filepath}"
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
                item = json.loads(line)

            except json.JSONDecodeError:
                continue

            page_id = item.get(
                "id",
                ""
            )

            text = item.get(
                "text",
                ""
            )

            lines = item.get(
                "lines",
                ""
            )

            # Skip metadata / empty records
            if not page_id:
                continue

            if not text and not lines:
                continue

            print()
            print("=" * 70)
            print("FIRST REAL WIKIPEDIA RECORD")
            print("=" * 70)

            print()
            print("ID:")
            print(page_id)

            print()
            print("TEXT:")
            print(
                text[:2000]
            )

            print()
            print("LINES:")
            print(
                lines[:3000]
            )

            found = True
            break

    if found:
        break


if not found:

    print(
        "\nNo non-empty Wikipedia record found."
    )