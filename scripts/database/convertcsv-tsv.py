#!/usr/bin/env python3
import pandas as pd
import argparse
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(description="Remove first column from CSV and save as TSV")
    ap.add_argument("--csv", required=True, help="Path to input CSV file")
    ap.add_argument("--tsv-out", help="Path to output TSV file (default: same name with .tsv)")
    args = ap.parse_args()

    src = Path(args.csv)
    if not src.exists():
        raise FileNotFoundError(f"Input not found: {src}")

    # Default output path
    out_path = Path(args.tsv_out) if args.tsv_out else src.with_suffix(".tsv")

    # Read CSV
    df = pd.read_csv(src)

    # Drop first column
    df = df.iloc[:, 1:]

    # Save as TSV (without index)
    df.to_csv(out_path, sep="\t", index=False)

    print(f"Done. Saved -> {out_path}")
    print(f"Rows: {len(df):,}, Columns: {df.shape[1]}")

if __name__ == "__main__":
    main()
