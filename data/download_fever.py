import os
import requests


# ============================================================
# CONFIGURATION
# ============================================================

OUTPUT_DIR = os.path.join(
    "data",
    "raw"
)

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# ============================================================
# FEVER DATASET URLs
# ============================================================

FILES = {
    "fever_train.jsonl":
        "https://fever.ai/download/fever/train.jsonl",

    "fever_dev.jsonl":
        "https://fever.ai/download/fever/shared_task_dev.jsonl"
}


# ============================================================
# DOWNLOAD FUNCTION
# ============================================================

def download_file(
    filename,
    url
):

    output_path = os.path.join(
        OUTPUT_DIR,
        filename
    )

    print()
    print("=" * 60)
    print(f"Downloading: {filename}")
    print("=" * 60)

    try:

        response = requests.get(
            url,
            stream=True,
            timeout=60
        )

        response.raise_for_status()

        total_size = int(
            response.headers.get(
                "content-length",
                0
            )
        )

        downloaded = 0

        with open(
            output_path,
            "wb"
        ) as file:

            for chunk in response.iter_content(
                chunk_size=1024 * 1024
            ):

                if not chunk:
                    continue

                file.write(chunk)

                downloaded += len(chunk)

                if total_size:

                    percentage = (
                        downloaded /
                        total_size
                    ) * 100

                    print(
                        f"\rProgress: "
                        f"{percentage:.1f}%",
                        end=""
                    )

        print()

        print(
            f"Saved to: {output_path}"
        )

    except Exception as error:

        print(
            f"\nDownload failed for "
            f"{filename}"
        )

        print(
            f"Error: {error}"
        )


# ============================================================
# DOWNLOAD DATASET
# ============================================================

print(
    "Starting FEVER dataset download..."
)

for filename, url in FILES.items():

    download_file(
        filename,
        url
    )


print()
print("=" * 60)
print("FEVER download process completed.")
print("=" * 60)