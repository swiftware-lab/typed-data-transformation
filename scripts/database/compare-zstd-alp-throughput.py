import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# ======== CONFIG ========
# ZSTD_CSV   = "/home/jamalids/Downloads/zstd.csv"
ZSTD_CSV   = "/home/jamalids/Documents/level1/zstd_level1.csv"
# ZSTD_CSV   = "/home/jamalids/Documents/results2/blosc/blosc.csv"
ALP_CSV    = "/home/jamalids/Documents/alp3.csv"
SNAPPY_CSV = "/home/jamalids/Downloads/snappy1.csv"

OUT_PNG    = "/home/jamalids/Downloads/compare_zstd_line2.png"

# Column names for Zstd/Snappy-style files
GENERIC_COLS = {
    "dataset": "DatasetName",
    "runtype": "RunType",
    "cr": "CompressionRatio",
    "ct": "CompressionThroughput",     # GiB/s (make sure your CSV uses GiB/s)
    "dt": "DecompressionThroughput",   # GiB/s
}

# Column names for ALP file (these look like GB/s; rename your headers to GiB/s if needed)
ALP_COLS = {
    "dataset": "column",
    "cr": "compression_ratio_x",
    "ct": "comp_GBps",   # if these are GB/s and you want GiB/s, divide by (1e9 / 1024**3)
    "dt": "decomp_GBps",
}

# Runtype filters
ZSTD_RUNTYPE_REQUIRED   = "Chunked_TDT_Parallel"
SNAPPY_RUNTYPE_REQUIRED = "Chunk-TDT_Parallel"
#SNAPPY_RUNTYPE_REQUIRED = "Standard(Non-blocking)"


# ---------- Load files ----------
zstd   = pd.read_csv(ZSTD_CSV)
alp    = pd.read_csv(ALP_CSV)
snappy = pd.read_csv(SNAPPY_CSV)

# ---------- Filter runtype ----------
zstd = zstd[zstd[GENERIC_COLS["runtype"]].astype(str).str.strip().str.lower()
          == ZSTD_RUNTYPE_REQUIRED.lower()].copy()
snappy = snappy[snappy[GENERIC_COLS["runtype"]].astype(str).str.strip().str.lower()
            == SNAPPY_RUNTYPE_REQUIRED.lower()].copy()

# ---------- Normalize ----------
zstd_norm = zstd.rename(columns={
    GENERIC_COLS["dataset"]: "Dataset",
    GENERIC_COLS["cr"]: "CR",
    GENERIC_COLS["ct"]: "CT_GiBs",
    GENERIC_COLS["dt"]: "DT_GiBs",
})[["Dataset", "CR", "CT_GiBs", "DT_GiBs"]]
zstd_norm["Tool"] = "TDT+zstd"

snappy_norm = snappy.rename(columns={
    GENERIC_COLS["dataset"]: "Dataset",
    GENERIC_COLS["cr"]: "CR",
    GENERIC_COLS["ct"]: "CT_GiBs",
    GENERIC_COLS["dt"]: "DT_GiBs",
})[["Dataset", "CR", "CT_GiBs", "DT_GiBs"]]
snappy_norm["Tool"] = "TDT+Snappy"

alp_norm = pd.DataFrame({
    "Dataset":  alp[ALP_COLS["dataset"]].astype(str),
    "CR":       alp[ALP_COLS["cr"]].astype(float),
    "CT_GiBs":  alp[ALP_COLS["ct"]].astype(float),  # convert if needed
    "DT_GiBs":  alp[ALP_COLS["dt"]].astype(float),
})
alp_norm["Tool"] = "ALP"

# ---------- Keep only datasets common to all three ----------
both_names = pd.concat(
    [zstd_norm[["Dataset"]], alp_norm[["Dataset"]], snappy_norm[["Dataset"]]],
    ignore_index=True
)["Dataset"]
datasets_common = both_names.value_counts()
datasets_common = datasets_common[datasets_common >= 3].index.tolist()

zstd_norm   = zstd_norm[zstd_norm["Dataset"].isin(datasets_common)]
alp_norm    = alp_norm[alp_norm["Dataset"].isin(datasets_common)]
snappy_norm = snappy_norm[snappy_norm["Dataset"].isin(datasets_common)]

# ---------- Combine ----------
df = pd.concat([zstd_norm, alp_norm, snappy_norm], ignore_index=True)

agg = df.groupby(["Dataset", "Tool"], as_index=False).agg({
    "CR": "mean",
    "CT_GiBs": "mean",
    "DT_GiBs": "mean",
}).sort_values(["Dataset", "Tool"]).reset_index(drop=True)

# ---------- Pivot ----------
def pivot_metric(metric):
    piv = agg.pivot(index="Dataset", columns="Tool", values=metric)
    cols = [c for c in ["TDT+zstd", "ALP", "TDT+Snappy"] if c in piv.columns]
    return piv[cols] if cols else piv

piv_cr = pivot_metric("CR")
piv_ct = pivot_metric("CT_GiBs")
piv_dt = pivot_metric("DT_GiBs")

# ---------- Plot ----------
datasets = list(piv_cr.index)
x = np.arange(len(datasets))

fig, axes = plt.subplots(nrows=3, ncols=1, figsize=(max(12, len(datasets)*0.7), 10), sharex=True)

def plot_group(ax, pivot_df, title, ylabel):
    for col in pivot_df.columns:
        ax.plot(x, pivot_df[col].values, marker="o", label=col)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.legend(title="Tool")

# Top: Compression Ratio with baseline CR=1
plot_group(axes[0], piv_cr, "Compression Ratio (higher is better)", "Compression Ratio")

# --- Add red baseline at CR = 1 on the top subplot ---
y_baseline = 1.0
ymin, ymax = axes[0].get_ylim()
if not (ymin <= y_baseline <= ymax):
    pad = 0.05 * (ymax - ymin if ymax > ymin else 1.0)
    axes[0].set_ylim(min(ymin, y_baseline - pad), max(ymax, y_baseline + pad))
axes[0].axhline(y=y_baseline, color="red", linestyle="--", linewidth=1.5, label="CR = 1")

# De-duplicate legend after adding baseline
handles, labels = axes[0].get_legend_handles_labels()
uniq = dict(zip(labels, handles))
axes[0].legend(uniq.values(), uniq.keys(), title="Tool")

# Middle + bottom: Throughputs
plot_group(axes[1], piv_ct, "Compression Throughput (GiB/s; higher is better)", "GB/s (compress)")
plot_group(axes[2], piv_dt, "Decompression Throughput (GiB/s; higher is better)", "GB/s (decompress)")

axes[2].set_xticks(x)
axes[2].set_xticklabels(datasets, rotation=45, ha="right")
axes[2].set_xlabel("Dataset")

fig.tight_layout()
fig.savefig(OUT_PNG, dpi=200, bbox_inches="tight")
print(f"Saved: {OUT_PNG}")
