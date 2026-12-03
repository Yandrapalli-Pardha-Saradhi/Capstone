import sqlite3
import json
import os
import re
import time


# ============================================================
# CONFIGURATION
# ============================================================

INPUT_FILE = "data/processed/wiki_sentences.jsonl"

OUTPUT_DIR = "data/search"

DATABASE_FILE = os.path.join(
    OUTPUT_DIR,
    "wiki_search.db"
)


# ============================================================
# CREATE DIRECTORY
# ============================================================

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# CLEAN SEARCH TEXT
# ============================================================

def clean_for_search(text):

    if not text:
        return ""

    text = text.lower()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ============================================================
# CONNECT DATABASE
# ============================================================

print("Creating SQLite database...")

connection = sqlite3.connect(
    DATABASE_FILE
)

cursor = connection.cursor()


# ============================================================
# PERFORMANCE SETTINGS
# ============================================================

cursor.execute(
    "PRAGMA journal_mode=WAL;"
)

cursor.execute(
    "PRAGMA synchronous=NORMAL;"
)

cursor.execute(
    "PRAGMA temp_store=MEMORY;"
)


# ============================================================
# CREATE MAIN TABLE
# ============================================================

cursor.execute("""
CREATE TABLE IF NOT EXISTS sentences (
    rowid INTEGER PRIMARY KEY,
    page_id TEXT NOT NULL,
    sentence_id TEXT NOT NULL,
    text TEXT NOT NULL
)
""")


# ============================================================
# CREATE FTS5 TABLE
# ============================================================

cursor.execute("""
CREATE VIRTUAL TABLE IF NOT EXISTS sentences_fts
USING fts5(
    text,
    content='sentences',
    content_rowid='rowid'
)
""")


connection.commit()


# ============================================================
# CHECK WHETHER DATABASE ALREADY HAS DATA
# ============================================================

cursor.execute(
    "SELECT COUNT(*) FROM sentences"
)

existing_count = cursor.fetchone()[0]

if existing_count > 0:

    print(
        f"Database already contains "
        f"{existing_count:,} sentences."
    )

    print(
        "Delete data/search/wiki_search.db "
        "if you want to rebuild it."
    )

    connection.close()

    exit()


# ============================================================
# INSERT DATA
# ============================================================

print()
print(
    "Building SQLite search database..."
)

print(
    "This may take some time because "
    "there are 25+ million sentences."
)

start_time = time.time()

batch = []

BATCH_SIZE = 10000

total = 0


with open(
    INPUT_FILE,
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

        page_id = item.get(
            "page_id"
        )

        sentence_id = item.get(
            "sentence_id"
        )

        text = item.get(
            "text"
        )

        if not page_id or not text:
            continue

        batch.append(
            (
                page_id,
                sentence_id,
                text
            )
        )

        if len(batch) >= BATCH_SIZE:

            cursor.executemany(
                """
                INSERT INTO sentences
                (page_id, sentence_id, text)
                VALUES (?, ?, ?)
                """,
                batch
            )

            connection.commit()

            total += len(batch)

            batch.clear()

            if total % 100000 == 0:

                elapsed = (
                    time.time()
                    -
                    start_time
                )

                print(
                    f"Inserted "
                    f"{total:,} sentences "
                    f"({elapsed:.1f}s)"
                )


# ============================================================
# INSERT REMAINING RECORDS
# ============================================================

if batch:

    cursor.executemany(
        """
        INSERT INTO sentences
        (page_id, sentence_id, text)
        VALUES (?, ?, ?)
        """,
        batch
    )

    connection.commit()

    total += len(batch)

    batch.clear()


print()
print(
    f"Total sentences inserted: "
    f"{total:,}"
)


# ============================================================
# BUILD FTS INDEX
# ============================================================

print()
print(
    "Building FTS5 index..."
)

cursor.execute("""
INSERT INTO sentences_fts(
    rowid,
    text
)
SELECT
    rowid,
    text
FROM sentences
""")


connection.commit()


# ============================================================
# OPTIMIZE
# ============================================================

print(
    "Optimizing FTS index..."
)

cursor.execute(
    "INSERT INTO sentences_fts(sentences_fts) VALUES('optimize')"
)

connection.commit()


# ============================================================
# FINAL STATISTICS
# ============================================================

cursor.execute(
    "SELECT COUNT(*) FROM sentences"
)

sentence_count = cursor.fetchone()[0]


print()
print("=" * 70)
print("WIKIPEDIA FTS DATABASE CREATED")
print("=" * 70)

print(
    f"Sentences: {sentence_count:,}"
)

print(
    f"Database: {DATABASE_FILE}"
)

elapsed = (
    time.time()
    -
    start_time
)

print(
    f"Total time: {elapsed / 60:.2f} minutes"
)


connection.close()