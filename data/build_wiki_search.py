import json
import glob
import os
import re


# ============================================================
# CONFIGURATION
# ============================================================

WIKI_DIR = "data/raw/wiki-pages"

OUTPUT_DIR = "data/processed"

OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "wiki_sentences.jsonl"
)


# ============================================================
# CREATE OUTPUT DIRECTORY
# ============================================================

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# CLEAN FEVER TEXT
# ============================================================

def clean_text(text):

    if not text:
        return ""

    text = text.replace(
        "-LRB-",
        "("
    )

    text = text.replace(
        "-RRB-",
        ")"
    )

    text = text.replace(
        "-LSB-",
        "["
    )

    text = text.replace(
        "-RSB-",
        "]"
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ============================================================
# FIND WIKIPEDIA FILES
# ============================================================

wiki_files = glob.glob(
    os.path.join(
        WIKI_DIR,
        "**",
        "wiki-*.jsonl"
    ),
    recursive=True
)

wiki_files = sorted(
    set(wiki_files)
)


print(
    f"Found {len(wiki_files)} Wikipedia files."
)


# ============================================================
# PROCESS
# ============================================================

total_articles = 0
total_sentences = 0


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as output:

    for file_number, filepath in enumerate(
        wiki_files,
        start=1
    ):

        print(
            f"[{file_number}/{len(wiki_files)}] "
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

                    article = json.loads(
                        line
                    )

                except json.JSONDecodeError:

                    continue

                page_id = article.get(
                    "id",
                    ""
                )

                lines = article.get(
                    "lines",
                    ""
                )

                if not page_id or not lines:
                    continue

                total_articles += 1

                # ------------------------------------------------
                # Each line:
                #
                # sentence_number<TAB>sentence
                # ------------------------------------------------

                for wiki_line in lines.split(
                    "\n"
                ):

                    parts = wiki_line.split(
                        "\t",
                        1
                    )

                    if len(parts) != 2:
                        continue

                    sentence_number = parts[0]

                    sentence_text = clean_text(
                        parts[1]
                    )

                    if not sentence_text:
                        continue

                    record = {
                        "page_id": page_id,
                        "sentence_id": sentence_number,
                        "text": sentence_text
                    }

                    output.write(
                        json.dumps(
                            record,
                            ensure_ascii=False
                        )
                        + "\n"
                    )

                    total_sentences += 1


# ============================================================
# SUMMARY
# ============================================================

print()
print("=" * 70)
print("WIKIPEDIA SEARCH CORPUS CREATED")
print("=" * 70)

print(
    f"Articles processed: "
    f"{total_articles}"
)

print(
    f"Sentences extracted: "
    f"{total_sentences}"
)

print(
    f"Output: {OUTPUT_FILE}"
)