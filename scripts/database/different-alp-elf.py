#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import re
from pathlib import Path
import pandas as pd
import numpy as np


def smart_read(path: Path) -> pd.DataFrame:
    """Try tab, then comma; fallback to pandas default."""
    for sep in ("\t", ","):
        try:
            df = pd.read_csv(path, sep=sep, engine="python")
        except Exception:
            continue
        if df.shape[1] == 1:
            head_vals = df.iloc[: min(5, len(df)), 0].astype(str)
            if head_vals.str.contains("\t").any() or head_vals.str.contains(",").any():
                continue
        return df
    return pd.read_csv(path, engine="python")


def _base_norm(fname: str) -> str | None:
    """Common: basename, drop ext, lowercase, non-alnum -> _ , collapse _."""
    if pd.isna(fname):
        return None
    s = str(fname).strip().replace("\\", "/").rsplit("/", 1)[-1]
    s = re.sub(r"\.(csv|tsv|bin|npy|txt)$", "", s, flags=re.IGNORECASE)
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def normalize_origin_filename(fname: str) -> str | None:
    """Origin: plain normalization only."""
    return _base_norm(fname)


def normalize_alp_filename(fname: str) -> str | None:
    """
    ALP: match ALP repo naming back to 'original' names.
    - drop trailing: _f, _t, _tw, _f_tw
    - drop leading: neon_
    - fix a few known renames used by ALP’s datasets
    """
    s = _base_norm(fname)
    if s is None:
        return None

    # drop trailing ALP suffixes
    s = re.sub(r"_(?:f_tw|f|t|tw)$", "", s)

    # drop NEON prefix used in a few datasets
    s = re.sub(r"^neon_", "", s)

    # specific aliases back to original dataset names
    aliases = {
        "bitcoin": "bitcoin_price",
        "bitcoin_transactions": "blockchain_tr",
        "city_temperature": "city_temp",
        "dew_point_temp": "dewpoint_temp",
        "bio_temp": "ir_bio_temp",
        "basel_wind_t": "basel_wind",
        "food_prices": "food_price",
    }
    s = aliases.get(s, s)
    return s


def main():
    ap = argparse.ArgumentParser(
        description="Inner join ALP and Origin by normalized filename + compressor; "
                    "EPS=0.00 ratio comparison; writes full join, *_diff.csv, and *_diff_focus.csv."
    )
    ap.add_argument("--alp", required=True, type=Path, help="ALP results file (CSV/TSV)")
    ap.add_argument("--origin", required=True, type=Path, help="Origin results file (CSV/TSV)")
    ap.add_argument("--out", required=True, type=Path, help="Output CSV (inner join)")
    ap.add_argument("--diff-out", type=Path, default=None,
                    help="Optional: path for CSV with differing rows (EPS=0.00). Default: OUT with '_diff' suffix")
    args = ap.parse_args()

    df_alp = smart_read(args.alp)
    df_org = smart_read(args.origin)

    # Assume: first column = filename, second = compressor (as per your files)
    df_alp["__key__"] = df_alp.iloc[:, 0].map(normalize_alp_filename)
    df_org["__key__"] = df_org.iloc[:, 0].map(normalize_origin_filename)
    df_alp["__cmp__"] = df_alp.iloc[:, 1]
    df_org["__cmp__"] = df_org.iloc[:, 1]

    merged = pd.merge(
        df_org, df_alp,
        on=["__key__", "__cmp__"],
        how="inner",
        suffixes=("_origin", "_alp"),
        validate="m:m"
    )

    # Keep a copy with helper keys for diff filtering;
    # drop keys only in the final saved outputs.
    merged_for_diff = merged.copy()

    # --- EPS = 0.00 comparison on compression ratio columns ---
    EPS = 0.00
    cols = [c for c in merged_for_diff.columns if isinstance(c, str)]
    org_ratio_col = next((c for c in cols if c.lower().endswith("_origin") and "ratio" in c.lower()), None)
    alp_ratio_col = next((c for c in cols if c.lower().endswith("_alp") and "ratio" in c.lower()), None)

    if org_ratio_col and alp_ratio_col:
        org_vals = pd.to_numeric(merged_for_diff[org_ratio_col], errors="coerce")
        alp_vals = pd.to_numeric(merged_for_diff[alp_ratio_col], errors="coerce")
        absdiff = (alp_vals - org_vals).abs()
        merged_for_diff["AbsDiff"] = absdiff

        diff_mask = absdiff > EPS
        diffs_only = merged_for_diff.loc[diff_mask].copy()
    else:
        print("WARNING: Could not detect ratio columns (expected '*Ratio_origin' and '*Ratio_alp').")
        diffs_only = merged_for_diff.iloc[0:0].copy()  # empty

    # --- Write outputs ---
    # 1) Full inner join with all original columns (no helper keys)
    merged.drop(columns=["__key__", "__cmp__"], errors="ignore").to_csv(args.out, index=False)
    print("Wrote joined file:", args.out)

    # 2) Differences-only CSV (default path if not specified)
    diff_out = args.diff_out or args.out.with_name(args.out.stem + "_diff.csv")
    cols_to_save = [c for c in diffs_only.columns if c not in {"__key__", "__cmp__"}]
    diffs_only[cols_to_save].to_csv(diff_out, index=False)
    print("Wrote differences-only file (EPS=0.00):", diff_out)

    # 3) Differences-only, filtered to the requested compressors, deduplicated
    ALLOWED = {
        "ElfOnChimpNCompressor",
        "ChimpNCompressor",
        "GorillaCompressorOS",
        "ElfCompressor",
    }
    if "__cmp__" in merged_for_diff.columns:
        focus = diffs_only.loc[diffs_only["__cmp__"].astype(str).isin(ALLOWED)].copy()
        # Deduplicate by dataset+compressor (keep first)
        if "__key__" in focus.columns:
            focus = (focus
                     .sort_values(["__key__", "__cmp__"])
                     .drop_duplicates(subset=["__key__", "__cmp__"], keep="first"))
        focus_out = args.out.with_name(args.out.stem + "_diff_focus.csv")
        focus_cols_to_save = [c for c in focus.columns if c not in {"__key__", "__cmp__"}]
        focus[focus_cols_to_save].to_csv(focus_out, index=False)
        print("Wrote differences-only (filtered, no duplicates):", focus_out)
    else:
        print("WARNING: '__cmp__' not found; cannot filter by compressor names.")

if __name__ == "__main__":
    main()
