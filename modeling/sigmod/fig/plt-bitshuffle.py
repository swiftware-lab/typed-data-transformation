# import pandas as pd
# import matplotlib.pyplot as plt
# import matplotlib as mpl
# import matplotlib.ticker as mticker
# import re
#
# # ── VLDB style ──
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 11,
#     "axes.labelsize": 10,
#     "xtick.labelsize": 10,
#     "ytick.labelsize": 10,
#     "legend.fontsize": 10,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ── Load main compression data ──
# df = pd.read_csv("/home/jamalids/Documents/Sep 6/bitshuffle/joined_compression_stats1.csv")
#
# # ── Load dataset ID mapping ──
# df_entropy = pd.read_csv("/home/jamalids/Documents/Sep 6/DatasetId.csv")
#
# # ---- Validate expected columns
# need_df_cols = ["DatasetName"]
# need_map_cols = ["DatasetName", "ID"]
# for c in need_df_cols:
#     if c not in df.columns:
#         raise ValueError(f"Missing '{c}' in joined_compression_stats1.csv")
# for c in need_map_cols:
#     if c not in df_entropy.columns:
#         raise ValueError(f"Missing '{c}' in DatasetId.csv")
#
# # ---- Merge to attach DatasetID (ID -> DatasetID)
# mapping = df_entropy.rename(columns={"ID": "DatasetID"})[["DatasetName", "DatasetID"]]
# df = df.merge(mapping, on="DatasetName", how="inner")
#
# # Ensure DatasetID is string for plotting
# df["DatasetID"] = df["DatasetID"].astype(str)
#
# # ---- Sort by numeric part of ID (e.g., D12 -> 12)
# sort_key = (
#     df["DatasetID"]
#     .str.extract(r"[Dd]\s*(\d+)", expand=False)
#     .astype(int)
# )
# df = df.assign(DatasetID_SortKey=sort_key).sort_values("DatasetID_SortKey")
#
# # ---- Make x-axis categorical to preserve order and show all ticks
# order = df["DatasetID"].tolist()
# df["DatasetID"] = pd.Categorical(df["DatasetID"], categories=order, ordered=True)
#
# # ---- Column names for plotting (adjust if your CSV differs)
# # Expecting columns:
# #   - "TDT_zstd"                  (TDT+Zstd ratio)
# #   - "bitshuffle_zstd_ratio"     (Bitshuffle+Zstd ratio)
# #   - "raw_zstd_ratio_y"          (Standard Zstd ratio)
# for col in ["TDT_zstd", "bitshuffle_zstd_ratio", "raw_zstd_ratio_y"]:
#     if col not in df.columns:
#         raise ValueError(f"Missing '{col}' in joined_compression_stats1.csv")
#
# # Rename to shorter plot labels
# df = df.rename(columns={
#     "bitshuffle_zstd_ratio": "bitshuffle_zstd",
#     "raw_zstd_ratio_y": "standard_zstd",
# })
#
# # ── Plot ──
# plt.figure(figsize=(6.8, 3))
#
# x = df["DatasetID"]
# plt.plot(x, df["TDT_zstd"], marker="o", label="TDT+Zstd")
# plt.plot(x, df["bitshuffle_zstd"], marker="s", label="Bitshuffle+Zstd")
# plt.plot(x, df["standard_zstd"], marker="x", label="Zstd")
#
# #plt.yscale("log")
# ##########
# ax = plt.gca()
# ax.set_yscale("log")
# ax.yaxis.set_major_locator(mticker.LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))
# ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"{y:g}"))
# ax.yaxis.set_minor_formatter(mticker.NullFormatter())
#
#
# ##############
# plt.ylabel("Compression Ratio (log scale)", labelpad=4)
# plt.xticks(ticks=order, rotation=45, ha="right")
#
# #plt.grid(axis="y", which="both", linestyle="--", linewidth=0.5)
# plt.legend(loc="upper right", frameon=False)
#
# plt.tight_layout(pad=0.5)
# plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.pdf", bbox_inches="tight")
# plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.png", dpi=300, bbox_inches="tight")
# plt.close()
#
# print("✅ VLDB-style plot saved with DatasetID on x-axis.")
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
import matplotlib.ticker as mticker
import numpy as np
import re

# ── VLDB style ──
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 12,
    "xtick.labelsize": 12,
    "ytick.labelsize": 12,
    "legend.fontsize": 12,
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

# ---- Ensure required columns are present
for col in ["TDT_zstd", "bitshuffle_zstd_ratio", "raw_zstd_ratio_y"]:
    if col not in df.columns:
        raise ValueError(f"Missing '{col}' in joined_compression_stats1.csv")

# Rename to shorter plot labels
df = df.rename(columns={
    "bitshuffle_zstd_ratio": "bitshuffle_zstd",
    "raw_zstd_ratio_y": "standard_zstd",
})

# ── Prepare data for bars ──
x_labels = order
x_pos = np.arange(len(x_labels))
bar_w = 0.28

# If any ratio is 0 or negative, uncomment the clip to avoid log-scale errors.
TDT_vals = df["TDT_zstd"].to_numpy()          # .clip(min=1e-6)
BS_vals  = df["bitshuffle_zstd"].to_numpy()   # .clip(min=1e-6)
STD_vals = df["standard_zstd"].to_numpy()     # .clip(min=1e-6)

# ── Figure size that scales with number of datasets to avoid label crowding ──
fig_w = max(6.8, 0.28 * len(x_labels) + 1.8)
fig_h = 3.2

# ── Plot (grouped bars) ──
plt.figure(figsize=(fig_w, fig_h))

plt.bar(x_pos - bar_w, TDT_vals, width=bar_w, label="TDT+zstd")
plt.bar(x_pos,         BS_vals,  width=bar_w, label="Bitshuffle+zstd")
plt.bar(x_pos + bar_w, STD_vals, width=bar_w, label="zstd")

ax = plt.gca()
ax.set_yscale("log")
ax.yaxis.set_major_locator(mticker.LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"{y:g}"))
ax.yaxis.set_minor_formatter(mticker.NullFormatter())

plt.ylabel("Compression Ratio ", labelpad=4)
plt.xticks(x_pos, x_labels, rotation=45, ha="right")

# ── Horizontal legend INSIDE the plot (top-center) ──
plt.legend(
    loc="upper center",   # inside axes
    ncol=3,
    frameon=False,
    handlelength=1.2,
    columnspacing=1.0,
    borderaxespad=0.6,    # small padding from the top border
)

# Optional: light horizontal grid lines
# plt.grid(axis="y", which="both", linestyle="--", linewidth=0.5, alpha=0.6)

plt.tight_layout(pad=0.5)

plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.pdf", bbox_inches="tight")
plt.savefig("/home/jamalids/Documents/Sep 6/bitshuffle/transformation-plot-vldb.png", dpi=300, bbox_inches="tight")
plt.close()

print("✅ VLDB-style grouped bar plot with horizontal legend INSIDE saved.")
# --- GMean CRI: TDT over Bitshuffle ---
# CRI_i = TDT_zstd_i / bitshuffle_zstd_i,  GMean = exp(mean(log(CRI_i)))
ratios = (df["TDT_zstd"] / df["bitshuffle_zstd"]).to_numpy()

# guard against zeros/negatives before log
ratios = ratios[np.isfinite(ratios) & (ratios > 0)]

gmean_cri = float(np.exp(np.mean(np.log(ratios))))
print(f"{gmean_cri:.4f}x")