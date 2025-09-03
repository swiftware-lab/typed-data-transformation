import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# ======== CONFIG: update/extend as needed ========
ZSTD_LEVEL_FILES = {
    1: "/home/jamalids/Documents/zstd-level/1.csv",
    3: "/home/jamalids/Documents/zstd-level/3.csv",
    7: "/home/jamalids/Documents/zstd-level/-7.csv",   # <-- fix if your file is actually '-7.csv'
}

GENERIC_COLS = {
    "dataset": "DatasetName",
    "runtype": "RunType",
    "cr": "CompressionRatio",
    "ct": "CompressionThroughput",     # GiB/s
    "dt": "DecompressionThroughput",   # GiB/s
}

ZSTD_RUNTYPE_REQUIRED = "Chunked_TDT_Parallel"  # e.g., "Chunked_TDT_Parallel" or keep None to skip filtering

OUT_FIG = "/home/jamalids/Documents/zstd-level/zstd_levels_3subplots.png"

def load_and_normalize(csv_path: str, level: int) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    if ZSTD_RUNTYPE_REQUIRED and GENERIC_COLS["runtype"] in df.columns:
        df = df[
            df[GENERIC_COLS["runtype"]].astype(str).str.strip().str.lower()
            == ZSTD_RUNTYPE_REQUIRED.lower()
        ].copy()
    out = df.rename(columns={
        GENERIC_COLS["dataset"]: "Dataset",
        GENERIC_COLS["cr"]: "CR",
        GENERIC_COLS["ct"]: "CT_GiBs",
        GENERIC_COLS["dt"]: "DT_GiBs",
    })[["Dataset", "CR", "CT_GiBs", "DT_GiBs"]].copy()
    out["Level"] = level
    out["Tool"] = f"Zstd L{level}"
    return out

def keep_common_datasets(dfs):
    common = None
    for d in dfs:
        names = set(d["Dataset"].astype(str))
        common = names if common is None else common.intersection(names)
    common = sorted(common) if common else []
    return [d[d["Dataset"].isin(common)].copy() for d in dfs], common

def aggregate_mean(df):
    return (
        df.groupby(["Dataset", "Tool", "Level"], as_index=False)
          .agg({"CR":"mean","CT_GiBs":"mean","DT_GiBs":"mean"})
          .sort_values(["Dataset","Level"]).reset_index(drop=True)
    )

def pivot_for_metric(agg_df, metric: str):
    piv = agg_df.pivot(index="Dataset", columns="Tool", values=metric)
    try:
        piv = piv[sorted(piv.columns, key=lambda c: int(str(c).split("L")[-1]))]
    except Exception:
        pass
    return piv

# ======== Load, combine ========
frames, missing = [], []
for lvl, p in ZSTD_LEVEL_FILES.items():
    if not Path(p).exists():
        missing.append((lvl, p)); continue
    frames.append(load_and_normalize(p, level=lvl))
assert frames, "No valid Zstd level CSVs were found. Check paths."

frames, common = keep_common_datasets(frames)
combined = pd.concat(frames, ignore_index=True)
agg = aggregate_mean(combined)

piv_cr = pivot_for_metric(agg, "CR")
piv_ct = pivot_for_metric(agg, "CT_GiBs")
piv_dt = pivot_for_metric(agg, "DT_GiBs")

# ======== ONE FIGURE with 3 SUBPLOTS ========
datasets = list(piv_cr.index)  # all three pivots share the same index after intersection
x = np.arange(len(datasets))

fig, axes = plt.subplots(nrows=3, ncols=1, figsize=(max(12, len(datasets)*0.7), 11), sharex=True)

def plot_lines(ax, pivot_df, title, ylabel):
    for col in pivot_df.columns:
        ax.plot(x, pivot_df[col].values, marker="o", label=col)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(True, linestyle="--", alpha=0.3)

plot_lines(axes[0], piv_ct, "Compression Throughput (GiB/s; higher is better)", "GiB/s (compress)")
plot_lines(axes[1], piv_dt, "Decompression Throughput (GiB/s; higher is better)", "GiB/s (decompress)")
plot_lines(axes[2], piv_cr, "Compression Ratio (higher is better)", "Compression Ratio")

# Shared X labels
axes[2].set_xticks(x)
axes[2].set_xticklabels(datasets, rotation=45, ha="right")
axes[2].set_xlabel("Dataset")

# Single shared legend (use handles from one axis)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, title="Tool", loc="upper center", ncol=min(4, len(labels)), frameon=False, bbox_to_anchor=(0.5, 1.02))

fig.tight_layout(rect=[0, 0, 1, 0.98])
fig.savefig(OUT_FIG, dpi=200, bbox_inches="tight")
print(f"Saved: {OUT_FIG}")
if missing:
    print("Missing files:", missing)
