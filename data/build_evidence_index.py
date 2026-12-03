import json
import os
import hashlib

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer


# ============================================================
# CONFIGURATION
# ============================================================

TRAIN_FILE = "data/processed/train_evidence.jsonl"
DEV_FILE = "data/processed/dev_evidence.jsonl"

OUTPUT_DIR = "data/embeddings"

EVIDENCE_FILE = os.path.join(
    OUTPUT_DIR,
    "evidence.jsonl"
)

INDEX_FILE = os.path.join(
    OUTPUT_DIR,
    "evidence.faiss"
)

MODEL_NAME = "all-MiniLM-L6-v2"


# ============================================================
# CREATE OUTPUT DIRECTORY
# ============================================================

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# NORMALIZE TEXT
# ============================================================

def normalize_text(text):

    return " ".join(
        text.strip().split()
    )


# ============================================================
# CREATE UNIQUE ID
# ============================================================

def create_id(text):

    return hashlib.md5(
        text.encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# EXTRACT EVIDENCE
# ============================================================

def collect_evidence():

    unique_evidence = {}

    files = [
        TRAIN_FILE,
        DEV_FILE
    ]

    for filepath in files:

        print()
        print(
            f"Reading: {filepath}"
        )

        with open(
            filepath,
            "r",
            encoding="utf-8"
        ) as file:

            for line in file:

                if not line.strip():
                    continue

                item = json.loads(
                    line
                )

                evidence_groups = (
                    item.get(
                        "evidence",
                        []
                    )
                )

                # ------------------------------------------------
                # Evidence structure:
                #
                # [
                #   [sentence1, sentence2],
                #   [sentence3]
                # ]
                # ------------------------------------------------

                for group in evidence_groups:

                    for sentence in group:

                        if not isinstance(
                            sentence,
                            str
                        ):
                            continue

                        sentence = normalize_text(
                            sentence
                        )

                        if not sentence:
                            continue

                        evidence_id = create_id(
                            sentence
                        )

                        if evidence_id not in unique_evidence:

                            unique_evidence[
                                evidence_id
                            ] = {
                                "id": evidence_id,
                                "text": sentence
                            }

    return list(
        unique_evidence.values()
    )


# ============================================================
# SAVE EVIDENCE
# ============================================================

def save_evidence(
    evidence
):

    print()
    print(
        f"Saving {len(evidence)} "
        f"unique evidence passages..."
    )

    with open(
        EVIDENCE_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        for item in evidence:

            file.write(
                json.dumps(
                    item,
                    ensure_ascii=False
                )
                + "\n"
            )


# ============================================================
# CREATE EMBEDDINGS
# ============================================================

def create_embeddings(
    evidence
):

    print()
    print(
        "Loading Sentence Transformer..."
    )

    model = SentenceTransformer(
        MODEL_NAME
    )

    texts = [
        item["text"]
        for item in evidence
    ]

    print()
    print(
        f"Creating embeddings for "
        f"{len(texts)} passages..."
    )

    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=True,
        normalize_embeddings=True
    )

    embeddings = np.asarray(
        embeddings,
        dtype="float32"
    )

    return embeddings


# ============================================================
# BUILD FAISS INDEX
# ============================================================

def build_index(
    embeddings
):

    dimension = embeddings.shape[1]

    print()
    print(
        f"Embedding dimension: "
        f"{dimension}"
    )

    # --------------------------------------------------------
    # Inner product on normalized vectors
    # is equivalent to cosine similarity.
    # --------------------------------------------------------

    index = faiss.IndexFlatIP(
        dimension
    )

    index.add(
        embeddings
    )

    print()
    print(
        f"FAISS index contains "
        f"{index.ntotal} vectors."
    )

    faiss.write_index(
        index,
        INDEX_FILE
    )

    print(
        f"Index saved to: "
        f"{INDEX_FILE}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 70)
    print("BUILDING LOCAL EVIDENCE INDEX")
    print("=" * 70)

    # --------------------------------------------------------
    # Collect evidence
    # --------------------------------------------------------

    evidence = collect_evidence()

    print()
    print(
        f"Unique evidence passages: "
        f"{len(evidence)}"
    )

    if not evidence:

        print(
            "ERROR: No evidence found."
        )

        return

    # --------------------------------------------------------
    # Save evidence
    # --------------------------------------------------------

    save_evidence(
        evidence
    )

    # --------------------------------------------------------
    # Create embeddings
    # --------------------------------------------------------

    embeddings = create_embeddings(
        evidence
    )

    # --------------------------------------------------------
    # Build FAISS
    # --------------------------------------------------------

    build_index(
        embeddings
    )

    print()
    print("=" * 70)
    print("EVIDENCE INDEX CREATED SUCCESSFULLY")
    print("=" * 70)

    print()
    print(
        "Files created:"
    )

    print(
        f"  {EVIDENCE_FILE}"
    )

    print(
        f"  {INDEX_FILE}"
    )


if __name__ == "__main__":
    main()