from pathlib import Path
import numpy as np
import csv

INPUT_DIR = Path(
    "//home/jamalids/Documents/2D/data1/Fcbench/strbrench/SDRBENCH-QMCPack"
)

OUTPUT_FILE = INPUT_DIR / "HACC.tsv"

DTYPES = {
    ".f32": np.dtype("<f4"),
    ".f64": np.dtype("<f8"),
    ".d64": np.dtype("<f8"),
    ".d32": np.dtype("<f4"),
    ".i8":  np.dtype("i1"),
    ".i16": np.dtype("<i2"),
    ".i32": np.dtype("<i4"),
    ".i64": np.dtype("<i8"),
    ".u8":  np.dtype("u1"),
    ".u16": np.dtype("<u2"),
    ".u32": np.dtype("<u4"),
    ".u64": np.dtype("<u8"),
}

if not INPUT_DIR.exists():
    raise FileNotFoundError(f"Directory not found: {INPUT_DIR}")

files = []

for path in INPUT_DIR.iterdir():
    if path.is_file() and path.suffix.lower() in DTYPES:
        files.append((path, DTYPES[path.suffix.lower()]))

files.sort(key=lambda x: x[0].name)

print(f"Found {len(files)} supported files.")

with open(OUTPUT_FILE, "w", newline="") as fout:
    writer = csv.writer(
        fout,
        delimiter="\t",
        lineterminator="\n"
    )

    index = 0

    for file_path, dtype in files:
        print(f"Processing: {file_path.name}")

        data = np.memmap(
            file_path,
            dtype=dtype,
            mode="r"
        )

        print(f"  Values: {len(data):,}")

        for value in data:
            writer.writerow([
                index,
                value.item()
            ])
            index += 1

        del data

print("Done.")
print(f"Output: {OUTPUT_FILE}")