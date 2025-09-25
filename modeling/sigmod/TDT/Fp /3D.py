#!/usr/bin/env python3
# One figure with TWO subplots (ratio vs comp/decomp throughput) for:
# ALP, TDT+Zstd, LZ4, Snappy — using ONLY datasets listed in filter CSV
# and common to ALL FOUR codecs. Log–log axes; horizontal line at ratio=1.
# Colors requested:
#   "TDT+Zstd": "#1f77b4", "ALP": "#ff7f0e", "LZ4": "#d62728", "Snappy": "#6a3d9a"

import argparse
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Accept these as "TDT" synonyms for Zstd RunType filtering
TDT_SYNONYMS = {
    "Chunked_TDT_Parallel",
    "Chunk-TDT_Parallel",
    "TDT_Chunk_Parallel",
    "Chunked_parallel",
    "Component",
    "TDT"
}

# ---------- Utilities ----------

def _rename_cols(df: pd.DataFrame, mapping_pairs):
    """Rename any present 'from' columns to standardized names."""
    ren = {}
    for a, b in mapping_pairs:
        if a in df.columns and b not in df.columns:
            ren[a] = b
    return df.rename(columns=ren) if ren else df

def _unify_dataset_col(df: pd.DataFrame) -> pd.DataFrame:
    """
    Unify the dataset-name column to 'column'.
    Treat 'Application' (and common variants) as the dataset name (case-insensitive).
    """
    if "column" in df.columns:
        return df
    lower_map = {c.lower(): c for c in df.columns}
    for key in ["column", "application", "datasetname", "dataset", "name", "id"]:
        if key in lower_map:
            src = lower_map[key]
            return df.rename(columns={src: "column"})
    # Fallback: synthesize a name
    df = df.copy()
    df["column"] = [f"row{i}" for i in range(len(df))]
    return df

def _add_norm(df: pd.DataFrame) -> pd.DataFrame:
    """Add lowercase/trimmed name key for robust joining."""
    df = df.copy()
    df["column_norm"] = df["column"].astype(str).str.strip().str.lower()
    return df

def _derive_throughput_if_needed(df: pd.DataFrame) -> pd.DataFrame:
    """
    If comp/decomp throughput columns are missing but size+time exist,
    derive GB/s using decimal GB (1e9) so labels can say GB/s.
    """
    need_c = "comp_throughput_GBs" not in df.columns
    need_d = "decomp_throughput_GBs" not in df.columns
    if (need_c or need_d) and all(c in df.columns for c in
                                  ["orig_size_bytes", "compression_time_s", "decompression_time_s"]):
        gb = df["orig_size_bytes"] / 1e9
        if need_c:
            df["comp_throughput_GBs"] = gb / df["compression_time_s"]
        if need_d:
            df["decomp_throughput_GBs"] = gb / df["decompression_time_s"]
    return df

def load_codec_csv(path: Path, label: str, filter_tdt: bool=False) -> pd.DataFrame:
    """
    Load a codec CSV and normalize columns to:
      - column (dataset name)
      - comp_ratio
      - comp_throughput_GBs
      - decomp_throughput_GBs
    Optionally filters Zstd to TDT RunType if present.
    """
    df = pd.read_csv(path)
    # Normalize common column names
    df = _rename_cols(df, [
        ("Comp-ratio", "comp_ratio"),
        ("CompressionRatio", "comp_ratio"),
        ("Compression throughput (GB/s)", "comp_throughput_GBs"),
        ("Decompression throughput (GB/s)", "decomp_throughput_GBs"),
        ("CompressionThroughput", "comp_throughput_GBs"),
        ("DecompressionThroughput", "decomp_throughput_GBs"),
    ])
    df = _unify_dataset_col(df)
    df = _derive_throughput_if_needed(df)

    req = ["column", "comp_ratio", "comp_throughput_GBs", "decomp_throughput_GBs"]
    missing = [c for c in req if c not in df.columns]
    if missing:
        raise SystemExit(f"{label} CSV missing required columns: {missing}")

    # Zstd TDT filter (if requested and RunType exists)
    if filter_tdt and "RunType" in df.columns:
        def norm_rt(x):
            xs = str(x).strip()
            return "Chunked_TDT_Parallel" if xs in TDT_SYNONYMS else xs
        df["RunType_norm"] = df["RunType"].map(norm_rt)
        df = df[df["RunType_norm"] == "Chunked_TDT_Parallel"].copy()

    df = _add_norm(df[req].copy())
    return df

def load_filter_list(path: Path) -> pd.DataFrame:
    """Load the dataset whitelist CSV and normalize names."""
    df = pd.read_csv(path)
    df = _unify_dataset_col(df)
    return _add_norm(df[["column"]].copy())

def _drop_nonpositive_for_log(df, xcol, ycol):
    """Drop rows that would break log scales (<=0)."""
    return df[(df[xcol] > 0) & (df[ycol] > 0)].copy()

# ---------- Robust merge (prevents KeyError: 'column') ----------

def _merge_side_by_side(alp, zst, lz4, snp):
    """
    Merge the four dataframes on 'column_norm', keeping codec-specific
    names and metrics. Dataset display name chosen as the first non-null
    among codec-specific name columns.
    """
    a = alp.rename(columns={
        "column": "column_alp",
        "comp_ratio": "alp_comp_ratio",
        "comp_throughput_GBs": "alp_comp_throughput_GBs",
        "decomp_throughput_GBs": "alp_decomp_throughput_GBs"
    })[["column_norm", "column_alp", "alp_comp_ratio",
        "alp_comp_throughput_GBs", "alp_decomp_throughput_GBs"]]

    z = zst.rename(columns={
        "column": "column_zstd",
        "comp_ratio": "zstd_comp_ratio",
        "comp_throughput_GBs": "zstd_comp_throughput_GBs",
        "decomp_throughput_GBs": "zstd_decomp_throughput_GBs"
    })[["column_norm", "column_zstd", "zstd_comp_ratio",
        "zstd_comp_throughput_GBs", "zstd_decomp_throughput_GBs"]]

    l = lz4.rename(columns={
        "column": "column_lz4",
        "comp_ratio": "lz4_comp_ratio",
        "comp_throughput_GBs": "lz4_comp_throughput_GBs",
        "decomp_throughput_GBs": "lz4_decomp_throughput_GBs"
    })[["column_norm", "column_lz4", "lz4_comp_ratio",
        "lz4_comp_throughput_GBs", "lz4_decomp_throughput_GBs"]]

    s = snp.rename(columns={
        "column": "column_snappy",
        "comp_ratio": "snappy_comp_ratio",
        "comp_throughput_GBs": "snappy_comp_throughput_GBs",
        "decomp_throughput_GBs": "snappy_decomp_throughput_GBs"
    })[["column_norm", "column_snappy", "snappy_comp_ratio",
        "snappy_comp_throughput_GBs", "snappy_decomp_throughput_GBs"]]

    m = a.merge(z, on="column_norm", how="inner") \
         .merge(l, on="column_norm", how="inner") \
         .merge(s, on="column_norm", how="inner")

    # First non-null dataset name across sources
    m["dataset"] = m[["column_alp", "column_zstd", "column_lz4", "column_snappy"]].bfill(axis=1).iloc[:, 0]
    return m

# ---------- Main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alp_csv", type=str, required=True)
    ap.add_argument("--zstd_csv", type=str, required=True)
    ap.add_argument("--lz4_csv", type=str, required=True)
    ap.add_argument("--snappy_csv", type=str, required=True)
    ap.add_argument("--filter_csv", type=str, required=True,
                    help="CSV listing datasets to include (e.g., Application column)")
    ap.add_argument("--out_base", type=str, default="overlay_four_codecs_subplots")
    ap.add_argument("--title", type=str, default="Compression Ratio vs Throughput ")
    args = ap.parse_args()

    # Load codec CSVs
    alp = load_codec_csv(Path(args.alp_csv), "ALP")
    zst = load_codec_csv(Path(args.zstd_csv), "Zstd", filter_tdt=True)
    lz4 = load_codec_csv(Path(args.lz4_csv), "LZ4")
    snp = load_codec_csv(Path(args.snappy_csv), "Snappy")

    # Filter list (whitelist)
    flt = load_filter_list(Path(args.filter_csv))

    # Restrict each codec to datasets present in the filter list
    alp = alp[alp["column_norm"].isin(flt["column_norm"])].copy()
    zst = zst[zst["column_norm"].isin(flt["column_norm"])].copy()
    lz4 = lz4[lz4["column_norm"].isin(flt["column_norm"])].copy()
    snp = snp[snp["column_norm"].isin(flt["column_norm"])].copy()

    # Keep only datasets common to all four codecs
    common = set(alp["column_norm"]) & set(zst["column_norm"]) & set(lz4["column_norm"]) & set(snp["column_norm"])
    if not common:
        raise SystemExit("No common datasets across ALP, Zstd, LZ4, and Snappy after applying DatasetId.csv.")

    alp = alp[alp["column_norm"].isin(common)].copy()
    zst = zst[zst["column_norm"].isin(common)].copy()
    lz4 = lz4[lz4["column_norm"].isin(common)].copy()
    snp = snp[snp["column_norm"].isin(common)].copy()

    # Merged CSV (side-by-side metrics per dataset)
    merged = _merge_side_by_side(alp, zst, lz4, snp)
    merged_out = f"{args.out_base}_common_side_by_side.csv"
    merged.to_csv(merged_out, index=False)

    # Prepare plotting (log scales require >0)
    alp_c = _drop_nonpositive_for_log(alp, "comp_throughput_GBs", "comp_ratio")
    zst_c = _drop_nonpositive_for_log(zst, "comp_throughput_GBs", "comp_ratio")
    lz4_c = _drop_nonpositive_for_log(lz4, "comp_throughput_GBs", "comp_ratio")
    snp_c = _drop_nonpositive_for_log(snp, "comp_throughput_GBs", "comp_ratio")

    alp_d = _drop_nonpositive_for_log(alp, "decomp_throughput_GBs", "comp_ratio")
    zst_d = _drop_nonpositive_for_log(zst, "decomp_throughput_GBs", "comp_ratio")
    lz4_d = _drop_nonpositive_for_log(lz4, "decomp_throughput_GBs", "comp_ratio")
    snp_d = _drop_nonpositive_for_log(snp, "decomp_throughput_GBs", "comp_ratio")

    # ----- ONE FIGURE with TWO SUBPLOTS -----
    fig = plt.figure(figsize=(12, 6))

    # Requested colors & labels
    COLORS = {
        "TDT+Zstd": "#1f77b4",
        "ALP":      "#ff7f0e",
        "LZ4":      "#d62728",
        "Snappy":   "#6a3d9a",
    }

    # Left subplot: comp throughput vs ratio
    ax1 = fig.add_subplot(1, 2, 1)
    ax1.scatter(zst_c["comp_throughput_GBs"], zst_c["comp_ratio"], alpha=0.9, label="TDT+Zstd", color=COLORS["TDT+Zstd"])
    ax1.scatter(alp_c["comp_throughput_GBs"], alp_c["comp_ratio"], alpha=0.9, label="ALP",      color=COLORS["ALP"])
    ax1.scatter(lz4_c["comp_throughput_GBs"], lz4_c["comp_ratio"], alpha=0.9, label="LZ4",      color=COLORS["LZ4"])
    ax1.scatter(snp_c["comp_throughput_GBs"], snp_c["comp_ratio"], alpha=0.9, label="Snappy",   color=COLORS["Snappy"])
    ax1.axhline(1.0, linestyle="--", linewidth=1.0, color="gray")
    ax1.set_xscale("log"); ax1.set_yscale("log")
    ax1.set_xlabel("Compression Throughput (GB/s, log)")
    ax1.set_ylabel("Compression Ratio (log)")
    ax1.set_title(f"{args.title} — Compression")
    ax1.legend()

    # Right subplot: decomp throughput vs ratio
    ax2 = fig.add_subplot(1, 2, 2)
    ax2.scatter(zst_d["decomp_throughput_GBs"], zst_d["comp_ratio"], alpha=0.9, label="TDT+Zstd", color=COLORS["TDT+Zstd"])
    ax2.scatter(alp_d["decomp_throughput_GBs"], alp_d["comp_ratio"], alpha=0.9, label="ALP",      color=COLORS["ALP"])
    ax2.scatter(lz4_d["decomp_throughput_GBs"], lz4_d["comp_ratio"], alpha=0.9, label="LZ4",      color=COLORS["LZ4"])
    ax2.scatter(snp_d["decomp_throughput_GBs"], snp_d["comp_ratio"], alpha=0.9, label="Snappy",   color=COLORS["Snappy"])
    ax2.axhline(1.0, linestyle="--", linewidth=1.0, color="gray")
    ax2.set_xscale("log"); ax2.set_yscale("log")
    ax2.set_xlabel("Decompression Throughput (GB/s, log)")
    ax2.set_ylabel("Compression Ratio (log)")
    ax2.set_title(f"{args.title} — Decompression")
    ax2.legend()

    fig.tight_layout()
    fig_png = f"{args.out_base}.png"
    fig_pdf = f"{args.out_base}.pdf"
    fig.savefig(fig_png, dpi=300)
    fig.savefig(fig_pdf)

    # Save list of datasets used
    pd.DataFrame({"dataset": merged["dataset"].tolist()}).to_csv(f"{args.out_base}_datasets_plotted.csv", index=False)

if __name__ == "__main__":
    main()
