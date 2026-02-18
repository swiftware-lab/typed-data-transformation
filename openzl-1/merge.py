# -*- coding: utf-8 -*-
"""
Merge many *_decomposition_stats.csv files (one per dataset), and ONLY rename
columns that start with:  "decomposed openzl_"  ->  "TDT_"

Nothing else is renamed (all "standard ..." baseline columns stay unchanged).

Output:
- One merged CSV with one row per dataset name (best ratios kept by max).
"""

import os
import glob
import numpy as np
import pandas as pd


def _rename_decomposed_to_tdt(cols: list[str]) -> list[str]:
    out = []
    for c in cols:
        if c.startswith("decomposed openzl_"):
            out.append("TDT_" + c[len("decomposed openzl_"):])
        else:
            out.append(c)
    return out


def load_folder(folder: str, pattern: str = "*_decomposition_stats.csv") -> pd.DataFrame:
    paths = sorted(glob.glob(os.path.join(folder, pattern)))
    if not paths:
        raise FileNotFoundError(f"No files matched {pattern} in: {folder}")

    frames = []
    for p in paths:
        df = pd.read_csv(p)
        df.columns = _rename_decomposed_to_tdt(list(df.columns))
        df["__source_file__"] = os.path.basename(p)
        frames.append(df)

    return pd.concat(frames, ignore_index=True)


def merge_per_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """
    If you have multiple rows per dataset (different decompositions), keep:
    - metadata: first non-null
    - numeric ratio columns: max (best compression ratio)
    """
    if "dataset name" not in df.columns:
        raise KeyError("Expected column: 'dataset name'")

    # Identify numeric vs non-numeric columns
    numeric_cols = []
    non_numeric_cols = []
    for c in df.columns:
        if c == "dataset name":
            continue
        if pd.api.types.is_numeric_dtype(df[c]):
            numeric_cols.append(c)
        else:
            non_numeric_cols.append(c)

    # Aggregation rules
    agg = {}
    for c in numeric_cols:
        agg[c] = "max"
    for c in non_numeric_cols:
        agg[c] = lambda s: s.dropna().iloc[0] if s.dropna().shape[0] else np.nan

    merged = (
        df.groupby("dataset name", as_index=False)
          .agg(agg)
          .sort_values("dataset name")
          .reset_index(drop=True)
    )
    return merged


def main() -> None:
    # Change this to your folder path (where all *_decomposition_stats.csv live)
    folder = "/home/jamalids/Documents/4"

    merged_raw = load_folder(folder)
    merged_one_row = merge_per_dataset(merged_raw)

    out_path = os.path.join(folder, "tdt_merged.csv")
    merged_one_row.to_csv(out_path, index=False)

    print(f"Wrote: {out_path}")
    print("Columns renamed rule: 'decomposed openzl_' -> 'TDT_' only.")
    print("Rows:", len(merged_one_row))
    print(merged_one_row.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
