#!/usr/bin/env python3
"""
Compute compression ratio and throughput (GB/s) and KEEP all other columns.

New columns appended:
  - compression_ratio_x
  - comp_GBps
  - decomp_GBps

Assumes decimal gigabytes: 1 GB = 1e9 bytes.
"""

import sys
from pathlib import Path
import pandas as pd
import numpy as np

def find_col(df, candidates):
    """Return the first column from candidates (case-insensitive)."""
    cmap = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand in df.columns:
            return cand
        lc = cand.lower()
        if lc in cmap:
            return cmap[lc]
    return None

def to_numeric(series):
    """Parse numbers like '1,234,567' → 1234567, preserve NaN."""
    return pd.to_numeric(series.astype(str).str.replace(',', '', regex=False), errors='coerce')

def main(inp: Path, out: Path | None = None):
    df = pd.read_csv(inp)

    # Detect column names (flexible)
    orig_candidates  = [
        "orig_size_bytes", "original_size_bytes", "input_size_bytes",
        "size_bytes", "bytes", "size in bytes", "size_in_bytes"
    ]
    comp_candidates  = ["compressed_size_bytes", "compressed_bytes", "output_size_bytes", "compressed_size"]
    ctime_candidates = ["compression_time_s", "comp_time_s", "compression_time", "comp_seconds"]
    dtime_candidates = ["decompression_time_s", "decomp_time_s", "decompression_time", "decomp_seconds"]

    orig_col  = find_col(df, orig_candidates)
    comp_col  = find_col(df, comp_candidates)
    ctime_col = find_col(df, ctime_candidates)
    dtime_col = find_col(df, dtime_candidates)

    # Make numeric where needed
    if orig_col:  df[orig_col]  = to_numeric(df[orig_col])
    if comp_col:  df[comp_col]  = to_numeric(df[comp_col])
    if ctime_col: df[ctime_col] = to_numeric(df[ctime_col])
    if dtime_col: df[dtime_col] = to_numeric(df[dtime_col])

    # Add metrics (no columns dropped)
    df["compression_ratio_x"] = np.where(
        (orig_col is not None) & (comp_col is not None),
        df[orig_col] / df[comp_col],
        np.nan
    )

    # Avoid division by zero or NaN
    def safe_div(num, den):
        return np.where((den > 0) & np.isfinite(den), num / den, np.nan)

    df["comp_GBps"] = np.nan
    if orig_col and ctime_col:
        df["comp_GBps"] = safe_div(df[orig_col], df[ctime_col]) / 1e9

    df["decomp_GBps"] = np.nan
    if orig_col and dtime_col:
        df["decomp_GBps"] = safe_div(df[orig_col], df[dtime_col]) / 1e9

    # Write output (keep all original cols + new ones at the end)
    if out is None:
        out = inp.with_name(inp.stem + "_with_metrics.csv")
    df.to_csv(out, index=False)

    print(f"Wrote: {out}")
    print("Detected columns:")
    print(f"  orig_size_bytes       -> {orig_col}")
    print(f"  compressed_size_bytes -> {comp_col}")
    print(f"  compression_time_s    -> {ctime_col}")
    print(f"  decompression_time_s  -> {dtime_col}")
    print("\nPreview of new metrics:")
    print(df[["compression_ratio_x", "comp_GBps", "decomp_GBps"]].head())

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python compute_metrics.py <input.csv> [output.csv]")
        sys.exit(1)
    inp = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    main(inp, out)
