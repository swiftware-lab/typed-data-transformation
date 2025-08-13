# # Split-plot version: top (MA > 5), bottom (MA <= 5)
#
# import pandas as pd
# import matplotlib.pyplot as plt
# from pathlib import Path
#
# # ---- Inputs ----
# in_path = Path("/home/jamalids/Downloads/results/fully_matched_compression_fpzip_final_entropy.csv")
# png_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_filtered_split.png")
# pdf_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_filtered_split.pdf")
#
# # ---- Load CSV ----
# df = pd.read_csv(in_path)
# if "Dataset" in df.columns:
#     df = df.sort_values(["Dataset"]).reset_index(drop=True)
# df["row_order"] = df.index + 1
#
# # ---- Map columns to tool names ----
# tool_mapping = {
#     "DecomposedRatio_ColOrder": "TDT+zstd",
#     "StandardRatio": "zstd",
#     "FPZIP": "FPZIP",
#     "Ratio_Alp": "ALP"
# }
#
# # Melt only selected columns
# selected_cols = [c for c in tool_mapping.keys() if c in df.columns]
# long_df = df.melt(
#     id_vars=[c for c in df.columns if c not in selected_cols],
#     value_vars=selected_cols,
#     var_name="colname",
#     value_name="CompressionRatio"
# )
# long_df["tool"] = long_df["colname"].map(tool_mapping)
#
# # Coerce numeric
# long_df["CompressionRatio"] = pd.to_numeric(long_df["CompressionRatio"], errors="coerce")
# long_df = long_df.dropna(subset=["CompressionRatio", "tool"]).copy()
#
# # ---- Moving average ----
# window = 5
# ma_frames = []
# for tool, grp in long_df.groupby("tool"):
#     g = grp.sort_values("row_order").reset_index(drop=True).copy()
#     g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
#     g["order"] = g["row_order"]
#     g["tool"] = tool
#     ma_frames.append(g)
#
# ma_df = pd.concat(ma_frames, ignore_index=True)
#
# # ---- Determine which orders go to top vs bottom subplot ----
# # Any tool's MA > 5 -> top; otherwise bottom
# max_ma_per_order = ma_df.groupby("order")["MA"].max()
# high_orders = set(max_ma_per_order[max_ma_per_order > 5].index.tolist())
# low_orders = set(max_ma_per_order[max_ma_per_order <= 5].index.tolist())
#
# # ---- Plot (two subplots) ----
# palette = {
#     "TDT+zstd": "#1f77b4",
#     "zstd": "#aec7e8",
#     "FPZIP": "#e377c2",
#     "ALP": "#ff7f0e"
# }
#
# fig, (ax_top, ax_bot) = plt.subplots(
#     2, 1, figsize=(7.2, 5.8), sharex=True,
#     gridspec_kw={"height_ratios": [3, 2]}
# )
#
# # Top subplot: MA > 5
# for tool, grp in ma_df.groupby("tool"):
#     gg = grp[grp["order"].isin(high_orders)]
#     if not gg.empty:
#         ax_top.plot(gg["order"], gg["MA"], linewidth=2.2, label=tool, color=palette.get(tool, None))
# ax_top.set_ylabel("Compression ratio (5-pt MA)\n(> 5)")
# ax_top.legend(loc="upper right", ncols=2)
# ax_top.grid(False)
#
# # Bottom subplot: MA <= 5
# for tool, grp in ma_df.groupby("tool"):
#     gg = grp[grp["order"].isin(low_orders)]
#     if not gg.empty:
#         ax_bot.plot(gg["order"], gg["MA"], linewidth=2.2, label=tool, color=palette.get(tool, None))
# ax_bot.set_xlabel("Dataset order")
# ax_bot.set_ylabel("Compression ratio (5-pt MA)\n(≤ 5)")
# ax_bot.set_ylim(0, 5.05)  # lock the lower panel to <=5 to emphasize differences
# ax_bot.grid(False)
#
# plt.tight_layout()
# fig.savefig(pdf_out, format="pdf")
# fig.savefig(png_out)
# print("Saved:", png_out, pdf_out)
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# ==== INPUT FILES ====
main_csv = Path("/home/jamalids/Downloads/results/fully_matched_compression_fpzip_final_entropy.csv")
entropy_csv = Path("/home/jamalids/Documents/dataalp/dataset_entropies_float64.csv")
png_split_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_filtered_split_entropy.png")
pdf_split_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_filtered_split_entropy.pdf")
png_all_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_all_entropy.png")
pdf_all_out = Path("/home/jamalids/Downloads/results/entropy_like_plot_all_entropy.pdf")

# ==== LOAD DATA ====
df_main = pd.read_csv(main_csv)
df_entropy = pd.read_csv(entropy_csv)

# Join on Dataset
df = df_main.merge(df_entropy, on="Dataset", how="inner")

# Sort by entropy and assign order
# (If your entropy column name is different, adjust here)
entropy_col = "Entropy_bits_per_float"
df = df.sort_values([entropy_col]).reset_index(drop=True)
df["row_order"] = df.index + 1

# ==== MAP COLUMNS TO TOOLS ====
tool_mapping = {
   # "DecomposedRatio_ColOrder": "TDT+zstd",
    "StandardRatio": "zstd",
    #"Ratio_Zstd":"ZSTD_ALP",
  #   "FPZIP": "FPZIP",
    "Ratio_Alp": "ALP",
  #   "Ratio_Ch":"Chimp",
     "Ratio_Ch128":"Chimp128",
  # #  "Ratio_Patas":"Patas",
   "Ratio_Elf":"Elf",
    "Ratio_Gor":"Gorilla"
}

selected_cols = [c for c in tool_mapping.keys() if c in df.columns]
long_df = df.melt(
    id_vars=[c for c in df.columns if c not in selected_cols],
    value_vars=selected_cols,
    var_name="colname",
    value_name="CompressionRatio"
)
long_df["tool"] = long_df["colname"].map(tool_mapping)

# Ensure numeric
long_df["CompressionRatio"] = pd.to_numeric(long_df["CompressionRatio"], errors="coerce")
long_df = long_df.dropna(subset=["CompressionRatio", "tool"]).copy()

# ==== COMPUTE MOVING AVERAGE ====
window = 5
ma_frames = []
for tool, grp in long_df.groupby("tool"):
    g = grp.sort_values("row_order").reset_index(drop=True).copy()
    g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
    g["order"] = g["row_order"]
    g["tool"] = tool
    ma_frames.append(g)

ma_df = pd.concat(ma_frames, ignore_index=True)

# ==== DETERMINE HIGH / LOW GROUPS ====
max_ma_per_order = ma_df.groupby("order")["MA"].max()
high_orders = set(max_ma_per_order[max_ma_per_order > 5].index.tolist())
low_orders = set(max_ma_per_order[max_ma_per_order <= 5].index.tolist())

# ==== COLORS ====
palette = {
    "TDT+zstd": "#1f77b4",   # dark blue
    "zstd": "#aec7e8",       # light blue
"ZSTD_ALP":"#d62728",
   #  "FPZIP": "#e377c2",      # pink
    "ALP": "#ff7f0e",        # orange
   #  "Chimp": "#2ca02c",      # green
     "Chimp128": "#98df8a",   # light green
   # # "Patas": "#d62728",      # red
   "Elf": "#9467bd"         # purple
}

# ==== SPLIT PLOTS (two subplots) ====
fig, (ax_top, ax_bot) = plt.subplots(
    2, 1, figsize=(7.2, 5.8), sharex=True,
    gridspec_kw={"height_ratios": [3, 2]}
)

# Top subplot: MA > 5
for tool, grp in ma_df.groupby("tool"):
    gg = grp[grp["order"].isin(high_orders)]
    if not gg.empty:
        ax_top.plot(gg["order"], gg["MA"], linewidth=2.2, label=tool, color=palette.get(tool, None))
ax_top.set_ylabel("Compression ratio (5-pt MA)\n(> 5)")
ax_top.legend(loc="upper right", ncols=2)
ax_top.grid(False)

# Bottom subplot: MA <= 5
for tool, grp in ma_df.groupby("tool"):
    gg = grp[grp["order"].isin(low_orders)]
    if not gg.empty:
        ax_bot.plot(gg["order"], gg["MA"], linewidth=2.2, label=tool, color=palette.get(tool, None))
ax_bot.set_xlabel("Dataset order (sorted by entropy)")
ax_bot.set_ylabel("Compression ratio (5-pt MA)\n(≤ 5)")
ax_bot.set_ylim(0, 5.05)
ax_bot.grid(False)

plt.tight_layout()
fig.savefig(pdf_split_out, format="pdf")
fig.savefig(png_split_out)
print("Saved split plots:", png_split_out, pdf_split_out)

# ==== ALL-IN-ONE PLOT (single axis) ====
fig2, ax = plt.subplots(figsize=(7.2, 3.2))
for tool, grp in ma_df.groupby("tool"):
    ax.plot(grp["order"], grp["MA"], linewidth=2.4, label=tool, color=palette.get(tool, None))

# Optional: use entropy values on a twin x-axis for readability
# (Left x = order; Right/top x = actual entropy ticks)
ax.set_yscale("log")
ax.set_xlabel("Dataset order (sorted by entropy)")
ax.set_ylabel("log(Compression ratio )(5-pt MA)")
ax.legend(loc="upper right", ncols=2)
ax.grid(False)

plt.tight_layout()
fig2.savefig(pdf_all_out, format="pdf")
fig2.savefig(png_all_out)
print("Saved all-in-one plot:", png_all_out, pdf_all_out)