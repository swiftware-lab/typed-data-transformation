#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Plot OpenZL vs TDT+OpenZL compression ratios per dataset.

Examples:
  python plot-openzl-tdt.py --csv /path/to/openzl.csv \
    --dataset-col "dataset name" --baseline-col "openzl ratio" --tdt-col "TDT" \
    --style linebar --sort delta_desc --out openzl_tdt.png --summary-out openzl_tdt_summary.csv

Notes:
- Uses matplotlib only (no seaborn), no custom colors/styles.
- Robust to odd column spacing/casing.
"""

import argparse
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# ---------- helpers ----------
def norm(s: str) -> str:
    """Normalize a name for matching: strip spaces + lowercase."""
    return str(s).strip().lower()


def find_col(df: pd.DataFrame, candidates):
    """Return the first matching column from candidates (case/space-insensitive)."""
    norm_map = {norm(c): c for c in df.columns}
    for cand in candidates:
        key = norm(cand)
        if key in norm_map:
            return norm_map[key]
    return None


def auto_detect_columns(
    df: pd.DataFrame,
    dataset_candidates=("dataset name", "dataset", "name"),
    baseline_candidates=("standard openzl ratio", "openzl ratio", "standard openzl ratio (b)"),
    tdt_candidates=("tdt+openzl ratio",
                    "tdt+openzl ratio (b)",
                    "decomposed openzl col-order ratio",
                    "decomposed openzl row-order ratio",
                    "reordered openzl col-order ratio",
                    "reordered openzl row-order ratio",
                    "tdt")  # include bare "TDT" just in case
):
    dataset_col = find_col(df, dataset_candidates) or df.columns[0]
    baseline_col = find_col(df, baseline_candidates)
    tdt_col = find_col(df, tdt_candidates)

    # Fallback: any "openzl" + "ratio" for baseline, any "openzl"+"ratio" with "tdt"/"decomposed"/"reordered" for TDT
    if baseline_col is None or tdt_col is None:
        norm_map = {norm(c): c for c in df.columns}
        if baseline_col is None:
            k = next((k for k in norm_map if "openzl" in k and "ratio" in k and "standard" in k), None)
            baseline_col = norm_map.get(k, baseline_col)
            if baseline_col is None:
                k = next((k for k in norm_map if "openzl" in k and "ratio" in k), None)
                baseline_col = norm_map.get(k)
        if tdt_col is None:
            k = next((k for k in norm_map if "openzl" in k and "ratio" in k and ("tdt" in k or "decomposed" in k)), None)
            tdt_col = norm_map.get(k, tdt_col)
            if tdt_col is None:
                k = next((k for k in norm_map if "openzl" in k and "ratio" in k and "reordered" in k), None)
                tdt_col = norm_map.get(k)
            if tdt_col is None:
                # last-ditch: allow a raw "tdt" numeric column (already a ratio)
                k = next((k for k in norm_map if k == "tdt"), None)
                tdt_col = norm_map.get(k)

    if baseline_col is None or tdt_col is None:
        raise ValueError(
            "Could not detect required columns.\n"
            f"Available columns: {list(df.columns)}\n"
            "Expected something like: 'openzl ratio' and 'tdt+openzl ratio' (any case/space), "
            "or provide --dataset-col/--baseline-col/--tdt-col."
        )
    return dataset_col, baseline_col, tdt_col


def prepare_table(df: pd.DataFrame, dataset_col: str, baseline_col: str, tdt_col: str) -> pd.DataFrame:
    """
    Build a compact table with dataset, OpenZL_ratio, TDT+OpenZL_ratio.
    If multiple rows per dataset exist, keep the row with the **best (max) TDT+OpenZL_ratio**.
    """
    tbl = df[[dataset_col, baseline_col, tdt_col]].copy()
    tbl = tbl.rename(columns={baseline_col: "OpenZL_ratio", tdt_col: "TDT+OpenZL_ratio"})

    # convert to numeric where possible
    for c in ("OpenZL_ratio", "TDT+OpenZL_ratio"):
        tbl[c] = pd.to_numeric(tbl[c], errors="coerce")

    # Keep best TDT+OpenZL per dataset (FIXED casing)
    if tbl[dataset_col].duplicated().any():
        best_idx = tbl.groupby(dataset_col)["TDT+OpenZL_ratio"].idxmax()
        tbl = tbl.loc[best_idx].reset_index(drop=True)

    # compute deltas
    tbl["delta_abs"] = tbl["TDT+OpenZL_ratio"] - tbl["OpenZL_ratio"]
    tbl["delta_pct"] = (tbl["delta_abs"] / tbl["OpenZL_ratio"]) * 100.0

    return tbl


def sort_table(tbl: pd.DataFrame, dataset_col: str, sort_mode: str) -> pd.DataFrame:
    """
    sort_mode:
      none, openzl_asc, openzl_desc, tdt_asc, tdt_desc, delta_asc, delta_desc
    """
    if sort_mode == "none":
        return tbl.sort_values(by=dataset_col).reset_index(drop=True)

    key_map = {
        "openzl_asc": ("OpenZL_ratio", True),
        "openzl_desc": ("OpenZL_ratio", False),
        "tdt_asc": ("TDT+OpenZL_ratio", True),
        "tdt_desc": ("TDT+OpenZL_ratio", False),
        "delta_asc": ("delta_abs", True),
        "delta_desc": ("delta_abs", False),
    }
    if sort_mode not in key_map:
        raise ValueError(f"Unknown sort mode: {sort_mode}")
    col, asc = key_map[sort_mode]
    return tbl.sort_values(by=col, ascending=asc, kind="mergesort").reset_index(drop=True)


def plot_grouped_bar(tbl: pd.DataFrame, dataset_col: str, out: Path, width=0.38, figsize=(12, 5), labels=False):
    x = np.arange(len(tbl))
    fig, ax = plt.subplots(figsize=figsize)

    bars1 = ax.bar(x - width/2, tbl["OpenZL_ratio"].values, width, label="OpenZL")
    bars2 = ax.bar(x + width/2, tbl["TDT+OpenZL_ratio"].values, width, label="TDT+OpenZL")

    if labels:
        for b in list(bars1) + list(bars2):
            h = b.get_height()
            ax.text(b.get_x() + b.get_width()/2, h, f"{h:.2f}", ha="center", va="bottom", fontsize=8, rotation=0)

    ax.set_xlabel("Dataset")
    ax.set_ylabel("Compression Ratio (orig_size / comp_size)")
    ax.set_title("OpenZL vs. TDT+OpenZL — Compression Ratios by Dataset")
    ax.set_xticks(x)
    ax.set_xticklabels(tbl[dataset_col].astype(str).tolist(), rotation=60, ha="right")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_linebar(tbl: pd.DataFrame, dataset_col: str, out: Path, width=0.45, figsize=(12, 5), labels=False):
    """
    Bars for OpenZL; a line (with markers) for TDT+OpenZL.
    """
    x = np.arange(len(tbl))
    fig, ax = plt.subplots(figsize=figsize)

    # Bars (OpenZL)
    bars = ax.bar(x, tbl["OpenZL_ratio"].values, width, label="OpenZL")

    # Line (TDT+OpenZL)
    ax.plot(x, tbl["TDT+OpenZL_ratio"].values, marker="o", linewidth=2, label="TDT+OpenZL")

    if labels:
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width()/2, h, f"{h:.2f}", ha="center", va="bottom", fontsize=8, rotation=0)
        for xi, y in zip(x, tbl["TDT+OpenZL_ratio"].values):
            ax.text(xi, y, f"{y:.2f}", ha="center", va="bottom", fontsize=8, rotation=0)

    ax.set_xlabel("Dataset")
    ax.set_ylabel("Compression Ratio (orig_size / comp_size)")
    ax.set_title("OpenZL vs. TDT+OpenZL — Compression Ratios by Dataset (Bar+Line)")
    ax.set_xticks(x)
    ax.set_xticklabels(tbl[dataset_col].astype(str).tolist(), rotation=60, ha="right")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser(description="Plot OpenZL vs TDT+OpenZL ratios by dataset.")
    ap.add_argument("--csv", required=True, type=Path, help="Path to the input CSV.")
    ap.add_argument("--dataset-col", default=None, help="Override dataset column name.")
    ap.add_argument("--baseline-col", default=None, help="Override OpenZL baseline ratio column name.")
    ap.add_argument("--tdt-col", default=None, help="Override TDT+OpenZL ratio column name.")
    ap.add_argument("--style", choices=["grouped", "linebar"], default="grouped",
                    help="Plot style: grouped bars or bar+line.")
    ap.add_argument("--sort", default="none",
                    choices=["none", "openzl_asc", "openzl_desc", "tdt_asc", "tdt_desc", "delta_asc", "delta_desc"],
                    help="Sorting mode for the x-axis order.")
    ap.add_argument("--out", type=Path, default=Path("openzl_tdt_ratios.png"),
                    help="Output image path (png/jpg/pdf/svg).")
    ap.add_argument("--summary-out", type=Path, default=Path("openzl_tdt_summary.csv"),
                    help="Where to write the summary CSV.")
    ap.add_argument("--labels", action="store_true", help="Show numeric value labels above bars/points.")
    args = ap.parse_args()

    if not args.csv.exists():
        print(f"ERROR: CSV not found: {args.csv}", file=sys.stderr)
        sys.exit(2)

    df = pd.read_csv(args.csv)

    # Column auto-detection or overrides (accept your explicit names like --tdt-col TDT)
    if args.dataset_col and args.baseline_col and args.tdt_col:
        dataset_col = find_col(df, [args.dataset_col]) or args.dataset_col
        baseline_col = find_col(df, [args.baseline_col]) or args.baseline_col
        tdt_col = find_col(df, [args.tdt_col]) or args.tdt_col
        if dataset_col not in df.columns or baseline_col not in df.columns or tdt_col not in df.columns:
            # fall back to auto if any override doesn't exist exactly
            dataset_col, baseline_col, tdt_col = auto_detect_columns(df)
    else:
        dataset_col, baseline_col, tdt_col = auto_detect_columns(df)

    tbl = prepare_table(df, dataset_col, baseline_col, tdt_col)
    tbl = sort_table(tbl, dataset_col, args.sort)

    # Save summary CSV
    args.summary_out.parent.mkdir(parents=True, exist_ok=True)
    tbl_out = tbl[[dataset_col, "OpenZL_ratio", "TDT+OpenZL_ratio", "delta_abs", "delta_pct"]].copy()
    tbl_out.to_csv(args.summary_out, index=False)

    # Plot
    if args.style == "grouped":
        plot_grouped_bar(tbl, dataset_col, args.out, labels=args.labels)
    else:
        plot_linebar(tbl, dataset_col, args.out, labels=args.labels)

    print(f"Wrote plot: {args.out}")
    print(f"Wrote summary: {args.summary_out}")
    print("\nTop 5 improvements (by absolute delta):")
    print(tbl.sort_values("delta_abs", ascending=False).head(5)[[dataset_col, "OpenZL_ratio", "TDT+OpenZL_ratio", "delta_abs", "delta_pct"]])


if __name__ == "__main__":
    main()
