#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import re
from pathlib import Path
import pandas as pd
import numpy as np


# ---------------- Helpers ----------------

def smart_read(path: Path) -> pd.DataFrame:
    """Try tab, then comma; fallback to pandas default."""
    for sep in ("\t", ","):
        try:
            df = pd.read_csv(path, sep=sep, engine="python")
        except Exception:
            continue
        if df.shape[1] == 1:
            # if it still contains another delimiter, try the other option
            head_vals = df.iloc[: min(5, len(df)), 0].astype(str)
            if head_vals.str.contains("\t").any() or head_vals.str.contains(",").any():
                continue
        return df
    return pd.read_csv(path, engine="python")


def _base_norm(fname: str) -> str | None:
    """basename → lowercase, drop extension, non-alnum→'_', collapse, strip."""
    if pd.isna(fname):
        return None
    s = str(fname).strip().replace("\\", "/").rsplit("/", 1)[-1]
    s = re.sub(r"\.(csv|tsv|bin|npy|txt)$", "", s, flags=re.IGNORECASE)
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def normalize_filename_canonical(fname: str) -> str | None:
    """
    Canonicalize dataset names across files:
      - base normalization
      - drop ALP-style suffixes: _f, _t, _tw, _f_tw
      - drop 'neon_' prefix
      - map a few well-known aliases to origin-style names
    """
    s = _base_norm(fname)
    if s is None:
        return None
    s = re.sub(r"_(?:f_tw|f|t|tw)$", "", s)
    s = re.sub(r"^neon_", "", s)
    aliases = {
        "bitcoin": "bitcoin_price",
        "bitcoin_transactions": "blockchain_tr",
        "city_temperature": "city_temp",
        "dew_point_temp": "dewpoint_temp",
        "bio_temp": "ir_bio_temp",
        "basel_wind_t": "basel_wind",
        "food_prices": "food_price",
    }
    return aliases.get(s, s)


def find_col(df: pd.DataFrame, intent: str) -> str | None:
    """Heuristic pickers for dataset / compressor / ratio columns."""
    cols = [c for c in df.columns if isinstance(c, str)]
    if intent == "dataset":
        for c in cols:
            cl = c.lower()
            if cl in {"datasetname", "dataset", "column", "filename"} or any(
                k in cl for k in ["dataset", "name", "file", "path"]
            ):
                return c
        return cols[0] if cols else None
    if intent == "compressor":
        for c in cols:
            cl = c.lower()
            if cl in {"compressorname", "compressor"} or "compressor" in cl or "codec" in cl or "algo" in cl:
                return c
        return None
    if intent == "ratio":
        for c in cols:
            cl = c.lower()
            if cl in {"compressorratio", "compression_ratio", "ratio", "cr"} or (
                "ratio" in cl and "comp" in cl
            ):
                return c
        return None
    if intent == "runtype":
        for c in cols:
            if c.lower() == "runtype":
                return c
        return None
    return None


# ---------------- Builders (one Series per column we need) ----------------

def build_alp_series(df_alp: pd.DataFrame) -> pd.Series:
    """Return Series: index=dataset, value=alp CR."""
    if df_alp.empty:
        return pd.Series(dtype=float)

    ds_col = find_col(df_alp, "dataset")
    df_alp["__ds__"] = df_alp[ds_col].map(normalize_filename_canonical)

    # Prefer computing CR from sizes if present
    if {"orig_size_bytes", "compressed_size_bytes"} <= set(df_alp.columns):
        cr = pd.to_numeric(df_alp["orig_size_bytes"], errors="coerce") / \
             pd.to_numeric(df_alp["compressed_size_bytes"], errors="coerce")
    else:
        rcol = find_col(df_alp, "ratio")
        cr = pd.to_numeric(df_alp[rcol], errors="coerce") if rcol else pd.Series(index=df_alp.index, dtype=float)

    s = pd.Series(cr.values, index=df_alp["__ds__"])
    s = s[~s.index.isna()].copy()
    # Keep first occurrence per dataset
    s = s[~s.index.duplicated(keep="first")]
    s.name = "alp"
    return s


def build_zstd_series(df_zstd: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Return (zstd_series, tdt_plus_zstd_series) using RunType and/or CompressorName if available."""
    if df_zstd.empty:
        return pd.Series(dtype=float), pd.Series(dtype=float)

    ds_col = find_col(df_zstd, "dataset")
    df_zstd["__ds__"] = df_zstd[ds_col].map(normalize_filename_canonical)
    rcol = find_col(df_zstd, "ratio")
    if rcol is None:
        return pd.Series(dtype=float), pd.Series(dtype=float)

    runtype_col = find_col(df_zstd, "runtype")
    comp_col = find_col(df_zstd, "compressor")

    # zstd (standard)
    mask_zstd = pd.Series(True, index=df_zstd.index)
    if runtype_col:
        mask_zstd &= df_zstd[runtype_col].astype(str).str.contains("standard", case=False, na=False)
    if comp_col:
        # if compressor column exists, also accept rows where compressor == zstd
        mask_zstd |= df_zstd[comp_col].astype(str).str.lower().eq("zstd")

    zstd = (df_zstd.loc[mask_zstd, ["__ds__", rcol]]
            .dropna(subset=["__ds__"])
            .drop_duplicates("__ds__", keep="first")
            .set_index("__ds__")[rcol])
    zstd.name = "zstd"

    # tdt+zstd (any RunType mentioning TDT)
    mask_tdt = pd.Series(False, index=df_zstd.index)
    if runtype_col:
        mask_tdt |= df_zstd[runtype_col].astype(str).str.contains("tdt", case=False, na=False)
    tdt = (df_zstd.loc[mask_tdt, ["__ds__", rcol]]
           .dropna(subset=["__ds__"])
           .drop_duplicates("__ds__", keep="first")
           .set_index("__ds__")[rcol])
    tdt.name = "tdt+zstd"

    return zstd, tdt


def build_elf_series(df_elf: pd.DataFrame) -> dict[str, pd.Series]:
    """
    Return dict of Series for the four ELF compressors:
      ElfOnChimpNCompressor, ChimpNCompressor, GorillaCompressorOS, ElfCompressor
    """
    targets = ["ElfOnChimpNCompressor", "ChimpNCompressor", "GorillaCompressorOS", "ElfCompressor"]
    out = {t: pd.Series(dtype=float) for t in targets}
    if df_elf.empty:
        return out

    ds_col = find_col(df_elf, "dataset")
    comp_col = find_col(df_elf, "compressor")
    rcol = find_col(df_elf, "ratio")
    if ds_col is None or comp_col is None or rcol is None:
        return out

    df_elf["__ds__"] = df_elf[ds_col].map(normalize_filename_canonical)
    df_elf[comp_col] = df_elf[comp_col].astype(str)

    for name in targets:
        mask = df_elf[comp_col].str.lower().eq(name.lower())
        s = (df_elf.loc[mask, ["__ds__", rcol]]
             .dropna(subset=["__ds__"])
             .drop_duplicates("__ds__", keep="first")
             .set_index("__ds__")[rcol])
        s.name = name
        out[name] = s

    return out


# ---------------- Main ----------------

def main():
    ap = argparse.ArgumentParser(
        description="Build wide CSV with columns: dataset, zstd, tdt+zstd, alp, "
                    "ElfOnChimpNCompressor, ChimpNCompressor, GorillaCompressorOS, ElfCompressor"
    )
    ap.add_argument("--alp", required=True, type=Path, help="Path to alp.csv")
    ap.add_argument("--elf", required=True, type=Path, help="Path to elf.csv")
    ap.add_argument("--zstd", required=True, type=Path, help="Path to zstd.csv")
    ap.add_argument("--out", required=False, type=Path, default=Path("summary_wide.csv"),
                    help="Output CSV path (default: summary_wide.csv)")
    args = ap.parse_args()

    # load
    df_alp = smart_read(args.alp)
    df_elf = smart_read(args.elf)
    df_zst = smart_read(args.zstd)

    # series
    s_alp = build_alp_series(df_alp)
    s_zstd, s_tdt = build_zstd_series(df_zst)
    s_elf_map = build_elf_series(df_elf)

    # assemble union of datasets
    all_idx = s_alp.index.union(s_zstd.index).union(s_tdt.index)
    for s in s_elf_map.values():
        all_idx = all_idx.union(s.index)
    all_idx = pd.Index(sorted(all_idx))

    # wide frame
    wide = pd.DataFrame({"dataset": all_idx})
    wide = wide.merge(s_zstd.rename("zstd"), left_on="dataset", right_index=True, how="left")
    wide = wide.merge(s_tdt.rename("tdt+zstd"), left_on="dataset", right_index=True, how="left")
    wide = wide.merge(s_alp.rename("alp"), left_on="dataset", right_index=True, how="left")
    for label, series in s_elf_map.items():
        wide = wide.merge(series.rename(label), left_on="dataset", right_index=True, how="left")

    # save
    args.out.parent.mkdir(parents=True, exist_ok=True)
    wide.to_csv(args.out, index=False)

    # console summary
    print("Wrote:", args.out)
    print("Rows:", len(wide))
    print("Columns:", list(wide.columns))


if __name__ == "__main__":
    main()
