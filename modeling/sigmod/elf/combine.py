#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from pathlib import Path


# -----------------------------
# Helper: robust CSV reader
# -----------------------------
def smart_read(path: Path) -> pd.DataFrame:
    """
    Try to read a CSV with automatic delimiter detection,
    fallback to comma if detection fails.
    """
    try:
        return pd.read_csv(path, sep=None, engine="python")
    except Exception:
        return pd.read_csv(path)


# -----------------------------
# File paths (update as needed)
# -----------------------------
elf_file = Path("/home/jamalids/Documents/Sep 6/elf/elf_32.csv")
fc_file = Path("/home/jamalids/Documents/Sep 6/elf/result_64_fc.csv")
alp_file = Path("/home/jamalids/Documents/Sep 6/elf/result_alp.csv")

# -----------------------------
# Read all three files
# -----------------------------
elf_df = smart_read(elf_file)
fc_df = smart_read(fc_file)
alp_df = smart_read(alp_file)

# -----------------------------
# Merge them into one DataFrame
# -----------------------------
merged_df = pd.concat([elf_df, fc_df, alp_df], ignore_index=True)

# -----------------------------
# Filter out unwanted compressors
# -----------------------------
# Create a lowercase normalized column for matching
merged_df["CompressorNameNorm"] = merged_df["CompressorName"].str.lower().str.strip()

# Define blacklist
# Define blacklist (all lowercase to match .str.lower())
to_remove = {
    "zstd", "lz4", "snappy",
    "zstd32", "lz432", "snappy32",
    "xz32", "xz",
    "brotli", "brotli32",
    "fpc", "fpc32"
}


# Keep only rows not in blacklist
filtered_df = merged_df[~merged_df["CompressorNameNorm"].isin(to_remove)].copy()

# Drop helper column
filtered_df.drop(columns=["CompressorNameNorm"], inplace=True)

# -----------------------------
# Save output
# -----------------------------
out_path = Path("/home/jamalids/Documents/Sep 6/elf/elf_all.csv")
filtered_df.to_csv(out_path, index=False)

print(f"Merged and filtered CSV saved to: {out_path.resolve()}")
print(f"Total rows after filtering: {len(filtered_df)}")
print("Columns:", ", ".join(filtered_df.columns))
