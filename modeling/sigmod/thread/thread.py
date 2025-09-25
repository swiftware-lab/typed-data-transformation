#!/usr/bin/env python3
# boxplot_cri_by_thread.py

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# === CONFIG ===
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/zstd/max_compression_new.csv")  # change if needed
THREADS_TO_PLOT = [1, 8, 16]
WANTED_RUNTYPES = ["Chunked_TDT_Parallel", "Standard(Non-blocking)"]
Y_LABEL = "Throughput (GB/s)"
OUTPUT = Path("CRI_boxplot_3subplots.png")

# Colors
COMP_COLOR = "tab:blue"
DECOMP_COLOR = "tab:orange"

def normalize_run_type(rt: str) -> str:
    if not isinstance(rt, str):
        return str(rt)
    s = rt.strip()
    if s in WANTED_RUNTYPES:
        return s
    if "Chunked" in s and "TDT" in s and "Parallel" in s:
        return "Chunked_TDT_Parallel"
    if "Standard" in s or "Non-blocking" in s or "Nonblocking" in s:
        return "Standard(Non-blocking)"
    return s

# --- Load & prep data ---
df = pd.read_csv(CSV_PATH)
df["RunTypeNorm"] = df["RunType"].astype(str).map(normalize_run_type)
df = df[df["RunTypeNorm"].isin(WANTED_RUNTYPES)].copy()

# Force numerics
for col in ["CompressionThroughput", "DecompressionThroughput", "Threads"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

# --- Build figure with 3 subplots ---
fig, axes = plt.subplots(1, 3, figsize=(18, 5), sharey=True)
if len(THREADS_TO_PLOT) != 3:
    raise ValueError("This script expects exactly three thread values.")

for ax, thr in zip(axes, THREADS_TO_PLOT):
    dft = df[df["Threads"] == thr]
    ax.set_title(f"Threads = {thr}")

    if dft.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", fontsize=12)
        ax.set_xticks(range(len(WANTED_RUNTYPES)))
        ax.set_xticklabels(WANTED_RUNTYPES, rotation=0)
        ax.set_ylabel(Y_LABEL)
        continue

    # Prepare data per RunType
    comp_groups = []
    decomp_groups = []
    for rt in WANTED_RUNTYPES:
        comp_groups.append(dft.loc[dft["RunTypeNorm"] == rt, "CompressionThroughput"].dropna().values)
        decomp_groups.append(dft.loc[dft["RunTypeNorm"] == rt, "DecompressionThroughput"].dropna().values)

    # Positions: two boxes per RunType (comp & decomp)
    gap = 2.0
    offset = 0.3
    comp_positions = [(i * gap) + (1 - offset) for i in range(len(WANTED_RUNTYPES))]
    decomp_positions = [(i * gap) + (1 + offset) for i in range(len(WANTED_RUNTYPES))]

    # Draw boxplots (matplotlib only)
    bp1 = ax.boxplot(
        comp_groups,
        positions=comp_positions,
        widths=0.5,
        patch_artist=True,
        manage_ticks=False,
        labels=[None]*len(WANTED_RUNTYPES),
    )
    bp2 = ax.boxplot(
        decomp_groups,
        positions=decomp_positions,
        widths=0.5,
        patch_artist=True,
        manage_ticks=False,
        labels=[None]*len(WANTED_RUNTYPES),
    )

    # === Color & style ===
    def style_boxplot(bp, color):
        for patch in bp['boxes']:
            patch.set_facecolor(color)
            patch.set_edgecolor("black")
            patch.set_alpha(0.6)
        for median in bp['medians']:
            median.set_color("black")
            median.set_linewidth(1.5)
        for whisker in bp['whiskers']:
            whisker.set_color("black")
        for cap in bp['caps']:
            cap.set_color("black")
        for flier in bp.get('fliers', []):
            flier.set_markeredgecolor("black")

    style_boxplot(bp1, COMP_COLOR)
    style_boxplot(bp2, DECOMP_COLOR)

    # Group tick labels centered between the pair of boxes for each RunType
    xticks = [(c + d) / 2.0 for c, d in zip(comp_positions, decomp_positions)]
    ax.set_xticks(xticks)
    ax.set_xticklabels(WANTED_RUNTYPES, rotation=0)

    ax.set_xlabel("RunType")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

axes[0].set_ylabel(Y_LABEL)
fig.suptitle("Compression & Decompression Throughput by RunType (Boxplots)", fontsize=14, y=1.02)

# Legend with matching colors
legend_handles = [
    Patch(facecolor=COMP_COLOR, edgecolor="black", alpha=0.6, label="CompressionThroughput"),
    Patch(facecolor=DECOMP_COLOR, edgecolor="black", alpha=0.6, label="DecompressionThroughput"),
]
axes[-1].legend(handles=legend_handles, loc="upper right", frameon=True)

fig.tight_layout()
fig.subplots_adjust(top=0.85)



fig.savefig("/home/jamalids/Documents/Sep 6/zstd/thread.png", dpi=200)
print(f"Saved: {OUTPUT.resolve()}")

