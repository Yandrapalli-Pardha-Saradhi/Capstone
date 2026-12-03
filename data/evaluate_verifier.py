import json
import sys
from pathlib import Path

from backend.fact_verifier import verify_fact


# ============================================================
# CONFIGURATION
# ============================================================

DEV_FILE = Path(
    "data/processed/dev_evidence.jsonl"
)

# Start small.
# We don't want to run all 19,998 claims immediately.
NUM_TESTS = 100


# ============================================================
# LABEL NORMALIZATION
# ============================================================

def normalize_label(label):

    label = label.upper().strip()

    if label in {
        "SUPPORTS",
        "SUPPORT"
    }:
        return "SUPPORTS"

    if label in {
        "REFUTES",
        "REFUTE"
    }:
        return "REFUTES"

    return "NOT ENOUGH INFO"


# ============================================================
# LOAD FEVER RECORDS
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

            records.append(
                json.loads(line)
            )

            if len(records) >= NUM_TESTS:
                break

    return records


# ============================================================
# EVALUATION
# ============================================================

def evaluate():

    records = load_records()

    total = len(records)

    correct = 0

    confusion = {
        "SUPPORTS": {
            "SUPPORTS": 0,
            "REFUTES": 0,
            "NOT ENOUGH INFO": 0
        },

        "REFUTES": {
            "SUPPORTS": 0,
            "REFUTES": 0,
            "NOT ENOUGH INFO": 0
        },

        "NOT ENOUGH INFO": {
            "SUPPORTS": 0,
            "REFUTES": 0,
            "NOT ENOUGH INFO": 0
        }
    }

    print()
    print("=" * 80)
    print("FEVER VERIFIER EVALUATION")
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

        expected = normalize_label(
            record["label"]
        )

        try:

            result = verify_fact(
                claim
            )

            predicted = normalize_label(
                result["verdict"]
            )

        except Exception as error:

            print()
            print(
                f"[{index}] ERROR:"
            )
            print(error)

            predicted = (
                "NOT ENOUGH INFO"
            )

        confusion[
            expected
        ][
            predicted
        ] += 1

        if predicted == expected:
            correct += 1

        print(
            f"\rProgress: "
            f"{index}/{total}",
            end=""
        )

    print()
    print()

    # ========================================================
    # RESULTS
    # ========================================================

    accuracy = (
        correct / total
        if total
        else 0
    )

    print("=" * 80)
    print("RESULTS")
    print("=" * 80)

    print()
    print(
        f"Correct:   {correct}/{total}"
    )

    print(
        f"Accuracy:  {accuracy * 100:.2f}%"
    )

    # ========================================================
    # CONFUSION MATRIX
    # ========================================================

    print()
    print("=" * 80)
    print("CONFUSION MATRIX")
    print("=" * 80)

    print()
    print(
        f"{'Expected':<20}"
        f"{'SUPPORTS':<15}"
        f"{'REFUTES':<15}"
        f"{'NEI':<15}"
    )

    print("-" * 65)

    for expected in [
        "SUPPORTS",
        "REFUTES",
        "NOT ENOUGH INFO"
    ]:

        print(
            f"{expected:<20}"
            f"{confusion[expected]['SUPPORTS']:<15}"
            f"{confusion[expected]['REFUTES']:<15}"
            f"{confusion[expected]['NOT ENOUGH INFO']:<15}"
        )

    # ========================================================
    # PER-CLASS ACCURACY
    # ========================================================

    print()
    print("=" * 80)
    print("PER-CLASS ACCURACY")
    print("=" * 80)

    for label in [
        "SUPPORTS",
        "REFUTES",
        "NOT ENOUGH INFO"
    ]:

        total_class = sum(
            confusion[label].values()
        )

        correct_class = (
            confusion[label][label]
        )

        class_accuracy = (
            correct_class /
            total_class
            if total_class
            else 0
        )

        print(
            f"{label:<20}"
            f"{class_accuracy * 100:.2f}%"
        )

    print()
    print("=" * 80)
    print("EVALUATION COMPLETE")
    print("=" * 80)


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    evaluate()