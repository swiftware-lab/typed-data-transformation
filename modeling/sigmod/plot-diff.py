import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ---------- Load ----------
file_path = "/home/jamalids/Documents/compare.csv"
df = pd.read_csv(file_path)

# ---------- Normalize columns ----------
# Subset: "part" vs "full"
name_norm = df["DatasetName"].astype(str).str.strip().str.lower()
df["Subset"] = np.where(name_norm.str.contains("full"), "full", "part")

# Keep ONLY the two requested RunTypes
keep = ["Standard(Non-blocking)", "Chunked_TDT_Parallel"]
df = df[df["RunType"].isin(keep)].copy()

# Map run types to desired display names
label_map = {
    "Standard(Non-blocking)": "zstd",
    "Chunked_TDT_Parallel": "tdt+zstd",
}
df["Algo"] = df["RunType"].map(label_map)

# ---------- Aggregate in case of duplicates ----------
metrics = ["CompressionRatio", "TotalTimeCompressed", "TotalTimeDecompressed"]
agg = (df.groupby(["Subset", "Algo"], as_index=False)[metrics]
         .mean(numeric_only=True))

# Ensure both subsets exist and are ordered
subset_order = ["part", "full"]
algo_order = ["zstd", "tdt+zstd"]
idx = pd.MultiIndex.from_product([subset_order, algo_order], names=["Subset","Algo"])
agg_full = (agg.set_index(["Subset","Algo"])
              .reindex(idx)
              .reset_index())

# ---------- Prepare plotting ----------
x = np.arange(len(subset_order))  # positions for 'part', 'full'
bar_w = 0.35
fig, axes = plt.subplots(1, 3, figsize=(14, 5))

titles = ["Compression Ratio", "Total Compression Time (s)", "Total Decompression Time (s)"]
for ax, mcol, title in zip(axes, metrics, titles):
    vals_zstd = []
    vals_tdt  = []
    for s in subset_order:
        row_z = agg_full[(agg_full["Subset"]==s) & (agg_full["Algo"]=="zstd")]
        row_t = agg_full[(agg_full["Subset"]==s) & (agg_full["Algo"]=="tdt+zstd")]
        vals_zstd.append(float(row_z[mcol]) if not row_z[mcol].isna().all() else np.nan)
        vals_tdt.append(float(row_t[mcol]) if not row_t[mcol].isna().all() else np.nan)

    b1 = ax.bar(x - bar_w/2, vals_zstd, width=bar_w, label="zstd")
    b2 = ax.bar(x + bar_w/2, vals_tdt, width=bar_w, label="tdt+zstd")
    ax.set_xticks(x, subset_order)
    ax.set_title(title)
    ax.set_ylabel(mcol)
    ax.legend(title="RunType")

    # annotate
    def annotate(bars):
        for bar in bars:
            h = bar.get_height()
            if not np.isnan(h) and h != 0:
                ax.annotate(f"{h:.3g}",
                            xy=(bar.get_x() + bar.get_width()/2, h),
                            xytext=(0, 3), textcoords="offset points",
                            ha="center", va="bottom", fontsize=9)
    annotate(b1); annotate(b2)

plt.tight_layout()
out_path = "/home/jamalids/Documents/full_vs_part_zstd_vs_tdtzstd.png"
plt.savefig(out_path, bbox_inches="tight", dpi=200)
plt.show()

out_path
