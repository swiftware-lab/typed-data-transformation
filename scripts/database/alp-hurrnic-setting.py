#!/usr/bin/env python3
import csv
from pathlib import Path
import argparse

def main():
    ap = argparse.ArgumentParser(
        description="Create ALP CSV from *.bin.f32 files in a folder"
    )
    ap.add_argument("--root", required=True,
                    help="Folder containing .bin.f32 files")
    ap.add_argument("--out", required=True,
                    help="Output CSV path")
    ap.add_argument("--recursive", action="store_true",
                    help="Recurse into subfolders")
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    outp = Path(args.out).expanduser().resolve()

    # Find files
    if args.recursive:
        files = sorted(root.rglob("*.bin.f32"))
    else:
        files = sorted(root.glob("*.bin.f32"))

    rows = []
    for i, p in enumerate(files):
        if not p.is_file():
            continue
        rows.append([
            i,                # id
            p.name,           # column_name
            "float",          # data_type
            str(p.resolve()), # absolute path
            "binary"          # file_type
        ])

    # Write CSV
    outp.parent.mkdir(parents=True, exist_ok=True)
    with outp.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "column_name", "data_type", "path", "file_type"])
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {outp}")

if __name__ == "__main__":
    main()
