import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
import matplotlib.ticker as mticker
import re

# ── VLDB style ──
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ── Load main compression data ──
df = pd.read_csv("/home/jamalids/Documents/Sep 6/bitshuffle/joined_compression_stats1.csv")

# ── Load dataset ID mapping ──
df_entropy = pd.read_csv("/home/jamalids/Documents/Sep 6/DatasetId.csv")

# ---- Validate expected columns
need_df_cols = ["DatasetName"]
need_map_cols = ["DatasetName", "ID"]
for c in need_df_cols:
    if c not in df.columns:
        raise ValueError(f"Missing '{c}' in joined_compression_stats1.csv")
for c in need_map_cols:
    if c not in df_entropy.columns:
        raise ValueError(f"Missing '{c}' in DatasetId.csv")

# ---- Merge to attach DatasetID (ID -> DatasetID)
mapping = df_entropy.rename(columns={"ID": "DatasetID"})[["DatasetName", "DatasetID"]]
df = df.merge(mapping, on="DatasetName", how="inner")

# Ensure DatasetID is string for plotting
df["DatasetID"] = df["DatasetID"].astype(str)

# ---- Sort by numeric part of ID (e.g., D12 -> 12)
sort_key = (
    df["DatasetID"]
    .str.extract(r"[Dd]\s*(\d+)", expand=False)
    .astype(int)
)
df = df.assign(DatasetID_SortKey=sort_key).sort_values("DatasetID_SortKey")

# ---- Make x-axis categorical to preserve order and show all ticks
order = df["DatasetID"].tolist()
df["DatasetID"] = pd.Categorical(df["DatasetID"], categories=order, ordered=True)

# ---- Column names for plotting (adjust if your CSV differs)
# Expecting columns:
#   - "TDT_zstd"                  (TDT+Zstd ratio)
#   - "bitshuffle_zstd_ratio"     (Bitshuffle+Zstd ratio)
#   - "raw_zstd_ratio_y"          (Standard Zstd ratio)
for col in ["TDT_zstd", "bitshuffle_zstd_ratio", "raw_zstd_ratio_y"]:
    if col not in df.columns:
        raise ValueError(f"Missing '{col}' in joined_compression_stats1.csv")

# Rename to shorter plot labels
df = df.rename(columns={
    "bitshuffle_zstd_ratio": "bitshuffle_zstd",
    "raw_zstd_ratio_y": "standard_zstd",
})

# ── Plot ──
plt.figure(figsize=(6.8, 3))

x = df["DatasetID"]
plt.plot(x, df["TDT_zstd"], marker="o", label="TDT+Zstd")
plt.plot(x, df["bitshuffle_zstd"], marker="s", label="Bitshuffle+Zstd")
plt.plot(x, df["standard_zstd"], marker="x", label="Zstd")

#plt.yscale("log")
##########
ax = plt.gca()
ax.set_yscale("log")
ax.yaxis.set_major_locator(mticker.LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"{y:g}"))
ax.yaxis.set_minor_formatter(mticker.NullFormatter())


##############
plt.ylabel("Compression Ratio (log scale)", labelpad=4)
plt.xticks(ticks=order, rotation=45, ha="right")

#plt.grid(axis="y", which="both", linestyle="--", linewidth=0.5)
plt.legend(loc="upper right", frameon=False)

plt.tight_layout(pad=0.5)
plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.pdf", bbox_inches="tight")
plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.png", dpi=300, bbox_inches="tight")
plt.close()

print("✅ VLDB-style plot saved with DatasetID on x-axis.")
