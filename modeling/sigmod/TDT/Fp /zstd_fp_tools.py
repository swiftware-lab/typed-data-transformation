#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Produce two VLDB-style horizontal CRI plots with custom colors:

  (1) TDT+Zstd vs FP methods
  (2) Zstd (Standard(Non-blocking)) vs FP methods

CRI(tool) = GM_over_datasets( baseline_compressor_ratio / tool_ratio )

Baseline for (1) is TDT+Zstd; for (2) is Zstd (RunType == 'standard').

Edit the paths below to point to your CSVs. The code is robust to minor column
name differences and will try 'sep=None, engine="python"' if needed.

Outputs:
  - <OUT_DIR>/CRI_TDTZstd_vs_FP.{png,pdf,csv}
  - <OUT_DIR>/CRI_ZstdStandard_vs_FP.{png,pdf,csv}
"""

import os
import math
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from pathlib import Path

# ========= Paths (EDIT THESE) =========
# Linux-style example
PATH_ZSTD = Path("/home/jamalids/Documents/Sep 6/all/zstd.csv")
PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine_fp.csv")   # wide table with 'dataset' + FP method columns
PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")      # optional
OUT_DIR   = Path("/home/jamalids/Documents/Sep 6/plot_cri_dual")

# Windows-style example (uncomment and adjust if needed)
# PATH_ZSTD = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\all\zstd.csv")
# PATH_COMB = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\combine_fp.csv")
# PATH_ALP  = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\alp_all.csv")
# OUT_DIR   = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\plot_cri_dual")

OUT_DIR.mkdir(parents=True, exist_ok=True)

# ========= Style =========
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman","Latin Modern Roman","Times","DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ========= Helpers =========
def read_any(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.read_csv(path, sep=None, engine="python")

def gmean_np(x: pd.Series) -> float:
    a = pd.to_numeric(x, errors="coerce").dropna()
    a = a[a > 0]
    if len(a) == 0:
        return float("nan")
    return float(np.exp(np.log(a).mean()))

def sem_np(x: pd.Series) -> float:
    a = pd.to_numeric(x, errors="coerce").dropna()
    if len(a) <= 1:
        return 0.0
    return float(a.std(ddof=1) / math.sqrt(len(a)))

def lighten_hex(hex_color: str, amount: float = 0.40) -> str:
    """Lighten color by mixing with white; amount in [0,1]."""
    r, g, b = mcolors.to_rgb(hex_color)
    r = r + (1.0 - r) * amount
    g = g + (1.0 - g) * amount
    b = b + (1.0 - b) * amount
    return mcolors.to_hex((r, g, b), keep_alpha=False)

BASE_BLUE   = "#1f77b4"                    # TDT+Zstd
ZSTD_LIGHT  = lighten_hex(BASE_BLUE, 0.40) # Zstd (lighter shade)

def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
    """
    baseline: DataFrame with columns ['DatasetName','Baseline'] (ratios)
    fp_long:  DataFrame with columns ['DatasetName','CompressionRatio','compression_tool']
    Returns DF with columns: Tool, Label, N_datasets, CRI_GM, CRI_SEM (sorted ascending by CRI_GM).
    """
    rows = []
    for tool in sorted(fp_long["compression_tool"].dropna().unique()):
        base = (fp_long[fp_long["compression_tool"] == tool]
                [["DatasetName","CompressionRatio"]]
                .rename(columns={"CompressionRatio": "FP"}))
        merged = pd.merge(baseline, base, on="DatasetName", how="inner")
        if len(merged) == 0:
            continue
        ratios = merged["Baseline"] / merged["FP"]
        rows.append({
            "Tool": tool,
            "Label": f"{label_prefix}/{tool}",
            "N_datasets": int(len(ratios)),
            "CRI_GM": gmean_np(ratios),
            "CRI_SEM": sem_np(ratios),
        })
    out = pd.DataFrame(rows).dropna(subset=["CRI_GM"])
    return out.sort_values("CRI_GM", ascending=True).reset_index(drop=True)

def plot_cri_table(cri: pd.DataFrame, xlabel_math: str, out_png: Path, out_pdf: Path,
                   bar_color: str = BASE_BLUE, left_margin: float = 0.34):
    """
    Horizontal bar plot with SEM error bars and value annotations.
    """
    fig, ax = plt.subplots(figsize=(6.8, 3.8))
    ax.barh(cri["Label"], cri["CRI_GM"], xerr=cri["CRI_SEM"],
            height=0.48, alpha=0.9, capsize=3.0, color=bar_color, ecolor=bar_color)
    ax.set_xlabel(xlabel_math)
    ax.axvline(1.0, ls="--", lw=0.8, color="black")
    xmax = max(float(cri["CRI_GM"].max()), 1.05)
    ax.set_xlim(0, xmax * 1.15)
    for side in ("top","right","left"):
        ax.spines[side].set_visible(False)
    # largest bar at top if you wish:
    ax.invert_yaxis()
    # annotate values
    for (y, v) in zip(cri["Label"], cri["CRI_GM"]):
        ax.text(v + xmax*0.03, y, f"{v:.2f}", va="center", ha="left", fontsize=14)
    fig.tight_layout(pad=0.6)
    plt.gcf().subplots_adjust(left=left_margin)
    fig.savefig(out_png, dpi=300)
    fig.savefig(out_pdf)
    plt.close(fig)

# ========= Load inputs =========
zstd_df = read_any(PATH_ZSTD)
comb_df = read_any(PATH_COMB)
alp_df  = read_any(PATH_ALP) if PATH_ALP.exists() else None

# Normalize zstd run types and keep the essential columns
zstd = zstd_df.copy()
zstd["RunType"] = zstd["RunType"].replace({
    "Chunked_TDT_Parallel": "TDT",
    "Chunk-TDT_Parallel":   "TDT",
    "TDT_Chunk_Parallel":   "TDT",
    "Component":            "TDT",
    "Whole":                "standard",
    "Full":                 "standard",
    "Chunked_parallel":     "standard",
    "Standard(Non-blocking)":"standard",
})
zstd = zstd[["DatasetName","RunType","CompressionRatio"]]

# Build baselines
tdt_baseline = (zstd[zstd["RunType"]=="TDT"][["DatasetName","CompressionRatio"]]
                .rename(columns={"CompressionRatio":"Baseline"}))
std_baseline = (zstd[zstd["RunType"]=="standard"][["DatasetName","CompressionRatio"]]
                .rename(columns={"CompressionRatio":"Baseline"}))

# FP methods from wide combine file -> long
if "dataset" not in comb_df.columns:
    raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")
fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]

fp_frames = []
for m in fp_cols:
    sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
    sub["compression_tool"] = m
    fp_frames.append(sub)

# Optional ALP (if not already in combine_fp)
if alp_df is not None and {"column","Comp-ratio"}.issubset(set(alp_df.columns)):
    alp_long = pd.DataFrame({
        "DatasetName": alp_df["column"].astype(str),
        "CompressionRatio": pd.to_numeric(alp_df["Comp-ratio"], errors="coerce"),
        "compression_tool": "ALP"
    })
    fp_frames.append(alp_long)

fp_long = pd.concat(fp_frames, ignore_index=True)
fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()

# ========= Compute tables =========
cri_tdt = compute_cri_table(tdt_baseline, fp_long, label_prefix="TDT+Zstd")
cri_std = compute_cri_table(std_baseline, fp_long, label_prefix="Zstd (Standard)")

# Save tables
cri_tdt.to_csv(OUT_DIR / "CRI_TDTZstd_vs_FP.csv", index=False)
cri_std.to_csv(OUT_DIR / "CRI_ZstdStandard_vs_FP.csv", index=False)

# ========= Plot with requested colors =========
plot_cri_table(
    cri_tdt,
    xlabel_math=r"$\mathrm{CRI}=\frac{\mathrm{GM}(\mathrm{TDT\!+\!Zstd})}{\mathrm{GM}(\mathrm{tool})}$",
    out_png=OUT_DIR / "CRI_TDTZstd_vs_FP.png",
    out_pdf=OUT_DIR / "CRI_TDTZstd_vs_FP.pdf",
    bar_color=BASE_BLUE,
    left_margin=0.34
)

plot_cri_table(
    cri_std,
    xlabel_math=r"$\mathrm{CRI}=\frac{\mathrm{GM}(\mathrm{Zstd})}{\mathrm{GM}(\mathrm{tool})}$"
                + "\n(Standard = Standard(Non-blocking))",
    out_png=OUT_DIR / "CRI_ZstdStandard_vs_FP.png",
    out_pdf=OUT_DIR / "CRI_ZstdStandard_vs_FP.pdf",
    bar_color=ZSTD_LIGHT,
    left_margin=0.34
)

print("[OK] Wrote:")
print(" ", (OUT_DIR / "CRI_TDTZstd_vs_FP.png").as_posix())
print(" ", (OUT_DIR / "CRI_TDTZstd_vs_FP.pdf").as_posix())
print(" ", (OUT_DIR / "CRI_TDTZstd_vs_FP.csv").as_posix())
print(" ", (OUT_DIR / "CRI_ZstdStandard_vs_FP.png").as_posix())
print(" ", (OUT_DIR / "CRI_ZstdStandard_vs_FP.pdf").as_posix())
print(" ", (OUT_DIR / "CRI_ZstdStandard_vs_FP.csv").as_posix())
