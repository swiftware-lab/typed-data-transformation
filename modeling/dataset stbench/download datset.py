#!/usr/bin/env python3

import subprocess
from pathlib import Path

ROOT = Path.home() / "Downloads" / "sdr-bench"

DATASETS = {
    # D32 BROWN
    "D32_BROWN": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/brown_synth/SDRBENCH-BROWN-33554433.tar.gz",
    ],

    # D34 EXAALT
    "D34_EXAALT": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAALT/SDRBENCH-EXAALT-2869440.tar.gz",
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAALT/SDRBENCH-exaalt-copper.tar.gz",
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAALT/SDRBENCH-exaalt-helium.tar.gz",
    ],

    # D35 Hurricane-ISABEL
    "D35_Hurricane_ISABEL": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/Hurricane-ISABEL/SDRBENCH-Hurricane-ISABEL-100x500x500.tar.gz",
    ],

    # D36 Miranda
    "D36_Miranda": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/Miranda/SDRBENCH-Miranda-256x384x384.tar.gz",
    ],

    # D37 QMCPack
    "D37_QMCPack": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/QMCPack/SDRBENCH-QMCPack.tar.gz",
    ],

    # D38 EXAFEL
    "D38_EXAFEL": [
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAFEL/SDRBENCH-EXAFEL-10x32x185x388.tar.gz",
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAFEL/SDRBENCH-EXAFEL-986x32x185x388.tar.gz",
        "https://g-8d6b0.fd635.8443.data.globus.org/ds131.2/Data-Reduction-Repo/raw-data/EXAFEL/SDRBENCH-EXAFEL-130x1480x1552.tar.gz",
    ],
}


def run(cmd, cwd=None):
    print("\nRunning:")
    print(" ".join(str(x) for x in cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def download_file(url, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)

    filename = url.split("/")[-1]
    out_path = out_dir / filename

    run([
        "wget",
        "-c",                 # resume partial download
        "--tries=3",           # retry failed download
        "--waitretry=10",      # wait before retry
        "--timeout=60",        # avoid hanging forever
        url,
        "-O",
        str(out_path),
    ])

    return out_path


def extract_tar_gz(archive_path, out_dir):
    marker = out_dir / f".extracted_{archive_path.name}"

    if marker.exists():
        print(f"Already extracted: {archive_path.name}")
        return

    run(["tar", "-xzf", str(archive_path), "-C", str(out_dir)])
    marker.touch()


def main():
    ROOT.mkdir(parents=True, exist_ok=True)

    failed = []

    for dataset_name, urls in DATASETS.items():
        dataset_dir = ROOT / dataset_name
        dataset_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n==============================")
        print(f"Dataset: {dataset_name}")
        print(f"==============================")

        for url in urls:
            try:
                archive_path = download_file(url, dataset_dir)
                extract_tar_gz(archive_path, dataset_dir)

            except subprocess.CalledProcessError as e:
                print(f"\nFAILED: {dataset_name}")
                print(f"URL: {url}")
                print(f"Error code: {e.returncode}")
                failed.append((dataset_name, url))
                continue

            except Exception as e:
                print(f"\nFAILED: {dataset_name}")
                print(f"URL: {url}")
                print(f"Error: {e}")
                failed.append((dataset_name, url))
                continue

    print("\nDownload process finished.")
    print(f"Output directory: {ROOT}")

    if failed:
        print("\nSome files failed:")
        for dataset_name, url in failed:
            print(f"- {dataset_name}: {url}")

        failed_file = ROOT / "failed_downloads.txt"
        with open(failed_file, "w") as f:
            for dataset_name, url in failed:
                f.write(f"{dataset_name}\t{url}\n")

        print(f"\nFailed list saved to: {failed_file}")
    else:
        print("\nAll files downloaded and extracted successfully.")


if __name__ == "__main__":
    main()