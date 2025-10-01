#!/usr/bin/env python3
from pathlib import Path
from collections import Counter
import argparse
import math
import pandas as pd

def entropy_from_counts(counter: Counter) -> float:
    total = sum(counter.values())
    if total == 0:
        return float('nan')
    h = 0.0
    for c in counter.values():
        p = c / total
        h -= p * math.log2(p)
    return h

def process_file(path: Path, col_index: int = 1, rounding=None,
                 chunksize: int = 200_000, sep: str = "\t", has_header: bool = False):
    counts = Counter()
    n_values = 0

    # If file has a header row, skip it while keeping positional indexing
    read_kwargs = dict(
        sep=sep,
        header=None,              # keep positional index
        usecols=[col_index],      # select 2nd column (0-based index)
        chunksize=chunksize,
        on_bad_lines="skip",
        engine="python"
    )
    if has_header:
        read_kwargs["skiprows"] = 1  # skip the first line

    for chunk in pd.read_csv(path, **read_kwargs):
        s = pd.to_numeric(chunk.iloc[:, 0], errors="coerce").dropna()
        if rounding is not None:
            s = s.round(rounding)

        vc = s.value_counts(dropna=False)
        n_values += int(vc.sum())
        counts.update(vc.to_dict())

    return n_values, entropy_from_counts(counts)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=str, required=True, help="Folder with .tsv files")
    ap.add_argument("--round", type=int, default=None, help="Round values to N decimals (optional)")
    ap.add_argument("--pattern", type=str, default="*.tsv", help="Glob (e.g., '*.tsv*' to include .tsv.gz)")
    ap.add_argument("--col", type=int, default=2, help="1-based column index (default: 2)")
    ap.add_argument("--has-header", action="store_true", help="Skip the first row in each file")
    args = ap.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        raise SystemExit(f"Not a directory: {folder}")

    files = sorted(folder.glob(args.pattern))
    if not files:
        print("No files matched.")
        return

    col_index = args.col - 1  # convert to 0-based
    print("file,n_values,entropy_bits,rounding")
    for f in files:
        try:
            n, h = process_file(
                f,
                col_index=col_index,
                rounding=args.round,
                has_header=args.has_header,
            )
            print(f"{f.name},{n},{h:.6f},{args.round if args.round is not None else 'None'}")
        except Exception as e:
            print(f"{f.name},ERROR,{e},-")

if __name__ == "__main__":
    main()
