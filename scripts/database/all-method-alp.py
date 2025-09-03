import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ======== CONFIG ========
COMBINED_CSV = "/home/jamalids/Downloads/combine-all.csv"   # Zstd/Snappy/... with RunType
ALP_CSV      = "/home/jamalids/Downloads/alp.csv"           # ALP (no RunType column)
OUT_PNG      = "/home/jamalids/Downloads/compare_all_with_alp_TDT.png"

# Columns in combined file
COLS_COMBINED = {
    "dataset": "DatasetName",
    "tool": "compression_tool",
    "runtype": "RunType",
    "cr": "CompressionRatio",
    "ct": "CompressionThroughput",    # GiB/s
    "dt": "DecompressionThroughput",  # GiB/s
}

# Columns in ALP file
COLS_ALP = {
    "dataset": "column",
    "cr": "compression_ratio_x",
    "ct": "comp_throughput_GiBps",    # GiB/s
    "dt": "decomp_throughput_GiBps",  # GiB/s
}

TARGET_RUNTYPE = "Chunked_Decompose_Parallel"

# ---------- Load ----------
df_combined = pd.read_csv(COMBINED_CSV)
df_alp = pd.read_csv(ALP_CSV)

# ---------- Filter combined by RunType ----------
df_combined = df_combined[
    df_combined[COLS_COMBINED["runtype"]].astype(str).str.strip().str.lower()
    == TARGET_RUNTYPE.lower()
].copy()

# ---------- Normalize combined ----------
df_combined_norm = df_combined[
    [COLS_COMBINED["dataset"], COLS_COMBINED["tool"], COLS_COMBINED["cr"], COLS_COMBINED["ct"], COLS_COMBINED["dt"]]
].copy()
df_combined_norm.columns = ["Dataset", "Tool", "CR", "CT", "DT"]

# Apply "TDT-" prefix to non-ALP tools
df_combined_norm["Tool"] = "TDT-" + df_combined_norm["Tool"].astype(str)

# ---------- Normalize ALP ----------
df_alp_norm = pd.DataFrame({
    "Dataset": df_alp[COLS_ALP["dataset"]].astype(str),
    "Tool": "ALP",   # keep as-is
    "CR": df_alp[COLS_ALP["cr"]].astype(float),
    "CT": df_alp[COLS_ALP["ct"]].astype(float),  # GiB/s
    "DT": df_alp[COLS_ALP["dt"]].astype(float),  # GiB/s
})

# ---------- Keep only common datasets ----------
common_datasets = sorted(set(df_combined_norm["Dataset"]) & set(df_alp_norm["Dataset"]))
df_combined_norm = df_combined_norm[df_combined_norm["Dataset"].isin(common_datasets)]
df_alp_norm = df_alp_norm[df_alp_norm["Dataset"].isin(common_datasets)]

# ---------- Merge ----------
df_all = pd.concat([df_combined_norm, df_alp_norm], ignore_index=True)

# ---------- Aggregate if duplicates ----------
agg = df_all.groupby(["Dataset", "Tool"], as_index=False).agg({
    "CR": "mean",
    "CT": "mean",
    "DT": "mean",
}).sort_values(["Dataset", "Tool"]).reset_index(drop=True)

# ---------- Pivot ----------
def pivot_metric(metric):
    piv = agg.pivot(index="Dataset", columns="Tool", values=metric)
    return piv.reindex(sorted(piv.columns), axis=1)  # tools sorted in legend

piv_cr = pivot_metric("CR")
piv_ct = pivot_metric("CT")
piv_dt = pivot_metric("DT")

# ---------- Plot ----------
datasets = list(piv_cr.index)
x = np.arange(len(datasets))

fig, axes = plt.subplots(nrows=3, ncols=1, figsize=(max(12, len(datasets)*0.7), 10), sharex=True)

def plot_group(ax, pivot_df, title, ylabel):
    for tool in pivot_df.columns:
        y = pivot_df[tool].values
        ax.plot(x, y, marker="o", label=tool)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.legend(title="Tool", fontsize=8)

plot_group(axes[0], piv_cr, "Compression Ratio (higher is better)", "Compression Ratio")
plot_group(axes[1], piv_ct, "Compression Throughput (GiB/s; higher is better)", "GiB/s (compress)")
plot_group(axes[2], piv_dt, "Decompression Throughput (GiB/s; higher is better)", "GiB/s (decompress)")

axes[2].set_xticks(x)
axes[2].set_xticklabels(datasets, rotation=45, ha="right")
axes[2].set_xlabel("Dataset")

fig.tight_layout()
fig.savefig(OUT_PNG, dpi=200, bbox_inches="tight")
print(f"Saved: {OUT_PNG}")
