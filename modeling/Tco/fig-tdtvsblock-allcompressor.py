# # # import pandas as pd
# # # import numpy as np
# # # import matplotlib.pyplot as plt
# # #
# # # # ============================================================
# # # # Input / Output
# # # # ============================================================
# # # CSV_PATH = "/home/jamalids/Documents/Sep 6/taco/final.csv"
# # #
# # # OUTPUT_PNG = "/home/jamalids/Documents/Sep 6/taco/per_solver_ct_dt_clean.png"
# # # OUTPUT_PDF = "/home/jamalids/Documents/Sep 6/taco/per_solver_ct_dt_clean.pdf"
# # #
# # # # ============================================================
# # # # VLDB-style settings
# # # # ============================================================
# # # plt.rcParams.update({
# # #     "font.family": "serif",
# # #     "font.size": 8,
# # #     "axes.labelsize": 8,
# # #     "xtick.labelsize": 7,
# # #     "ytick.labelsize": 7,
# # #     "legend.fontsize": 7,
# # #     "axes.linewidth": 0.7,
# # #     "lines.linewidth": 1.0,
# # #     "pdf.fonttype": 42,
# # #     "ps.fonttype": 42,
# # # })
# # #
# # # # ============================================================
# # # # Load data
# # # # ============================================================
# # # df = pd.read_csv(CSV_PATH)
# # #
# # # compressors = ["snappy", "lz4", "zstd", "zlib", "bzip"]
# # #
# # # display_names = {
# # #     "snappy": "Snappy",
# # #     "lz4": "LZ4",
# # #     "zstd": "Zstd",
# # #     "zlib": "Zlib",
# # #     "bzip": "Bzip2",
# # # }
# # #
# # # cpu = df[
# # #     df["compression_tool"]
# # #     .astype(str)
# # #     .str.lower()
# # #     .isin(compressors)
# # # ].copy()
# # #
# # # # ============================================================
# # # # Geometric mean
# # # # ============================================================
# # # def gmean(series):
# # #     s = pd.to_numeric(series, errors="coerce")
# # #     s = s[(s > 0) & s.notna()]
# # #     return float(np.exp(np.log(s).mean()))
# # #
# # # # ============================================================
# # # # Compute per-solver GMeans
# # # # ============================================================
# # # rows = []
# # #
# # # for comp in compressors:
# # #     subc = cpu[
# # #         cpu["compression_tool"]
# # #         .astype(str)
# # #         .str.lower()
# # #         == comp
# # #     ]
# # #
# # #     for run_type in ["standard", "block", "TDT"]:
# # #         sub = subc[subc["RunType"] == run_type]
# # #
# # #         rows.append({
# # #             "Compressor": comp,
# # #             "RunType": run_type,
# # #             "CT": gmean(sub["CompressionThroughput"]),
# # #             "DT": gmean(sub["DecompressionThroughput"]),
# # #         })
# # #
# # # summary = pd.DataFrame(rows)
# # #
# # # print(summary)
# # #
# # # # ============================================================
# # # # Arrange values
# # # # ============================================================
# # # x = np.arange(len(compressors))
# # #
# # # ct_standard = []
# # # ct_block = []
# # # ct_tdt = []
# # #
# # # dt_standard = []
# # # dt_block = []
# # # dt_tdt = []
# # #
# # # for comp in compressors:
# # #     q = summary[summary["Compressor"] == comp].set_index("RunType")
# # #
# # #     ct_standard.append(q.loc["standard", "CT"])
# # #     ct_block.append(q.loc["block", "CT"])
# # #     ct_tdt.append(q.loc["TDT", "CT"])
# # #
# # #     dt_standard.append(q.loc["standard", "DT"])
# # #     dt_block.append(q.loc["block", "DT"])
# # #     dt_tdt.append(q.loc["TDT", "DT"])
# # #
# # # # ============================================================
# # # # Plot
# # # # ============================================================
# # # fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.55))
# # #
# # # bar_width = 0.17
# # #
# # # panel_data = [
# # #     (
# # #         axes[0],
# # #         ct_standard,
# # #         ct_block,
# # #         ct_tdt,
# # #         "(a) Compression",
# # #         "End-to-End Compression\nThroughput (GB/s)",
# # #     ),
# # #     (
# # #         axes[1],
# # #         dt_standard,
# # #         dt_block,
# # #         dt_tdt,
# # #         "(b) Decompression",
# # #         "End-to-End Decompression\nThroughput (GB/s)",
# # #     ),
# # # ]
# # #
# # # for ax, y1, y2, y3, title, ylabel in panel_data:
# # #     ax.bar(
# # #         x - bar_width,
# # #         y1,
# # #         width=bar_width,
# # #         label="Compressor (Sequential)",
# # #     )
# # #
# # #     ax.bar(
# # #         x,
# # #         y2,
# # #         width=bar_width,
# # #         label="Compressor + Block",
# # #     )
# # #
# # #     ax.bar(
# # #         x + bar_width,
# # #         y3,
# # #         width=bar_width,
# # #         label="Compressor + Block + TDT",
# # #     )
# # #
# # #     ax.set_xticks(x)
# # #     ax.set_xticklabels([display_names[c] for c in compressors])
# # #
# # #     ax.set_ylabel(ylabel)
# # #     ax.set_title(title, loc="left", pad=2)
# # #
# # #     # Use log scale because compressors differ a lot in throughput.
# # #     # If you want linear scale, comment out the next line.
# # #     ax.set_yscale("log")
# # #
# # #     ax.grid(
# # #         axis="y",
# # #         linestyle=":",
# # #         linewidth=0.5,
# # #         alpha=0.45,
# # #     )
# # #
# # #     ax.set_axisbelow(True)
# # #
# # #     ax.spines["top"].set_visible(False)
# # #     ax.spines["right"].set_visible(False)
# # #
# # #     ax.tick_params(
# # #         axis="both",
# # #         width=0.6,
# # #         length=2.5,
# # #         pad=2,
# # #     )
# # #
# # # # ============================================================
# # # # Shared legend (same style idea as Fig. 13)
# # # # ============================================================
# # # handles, labels = axes[0].get_legend_handles_labels()
# # #
# # # fig.legend(
# # #     handles,
# # #     labels,
# # #     loc="upper center",
# # #     bbox_to_anchor=(0.5, 1.04),
# # #     ncol=3,
# # #     frameon=False,
# # #     columnspacing=1.0,
# # #     handlelength=1.5,
# # #     handletextpad=0.4,
# # # )
# # #
# # # # ============================================================
# # # # Layout
# # # # ============================================================
# # # fig.tight_layout(
# # #     rect=[0, 0, 1, 0.92],
# # #     pad=0.3,
# # # )
# # #
# # # # ============================================================
# # # # Save
# # # # ============================================================
# # # plt.savefig(
# # #     OUTPUT_PNG,
# # #     dpi=600,
# # #     bbox_inches="tight",
# # #     pad_inches=0.02,
# # # )
# # #
# # # plt.savefig(
# # #     OUTPUT_PDF,
# # #     bbox_inches="tight",
# # #     pad_inches=0.02,
# # # )
# # #
# # # plt.show()
# #
# # import pandas as pd
# # import numpy as np
# # import matplotlib.pyplot as plt
# #
# # # ============================================================
# # # Input / Output
# # # ============================================================
# # CSV_PATH = "/home/jamalids/Documents/Sep 6/taco/final.csv"
# #
# # OUTPUT_PNG = "/home/jamalids/Documents/Sep 6/taco/per_solver_ct_dt_stacked.png"
# # OUTPUT_PDF = "/home/jamalids/Documents/Sep 6/taco/per_solver_ct_dt_stacked.pdf"
# #
# # # ============================================================
# # # VLDB-style settings
# # # ============================================================
# # plt.rcParams.update({
# #     "font.family": "serif",
# #     "font.size": 8,
# #     "axes.labelsize": 8,
# #     "xtick.labelsize": 7,
# #     "ytick.labelsize": 7,
# #     "legend.fontsize": 7,
# #     "axes.linewidth": 0.7,
# #     "lines.linewidth": 1.0,
# #     "pdf.fonttype": 42,
# #     "ps.fonttype": 42,
# # })
# #
# # # ============================================================
# # # Load data
# # # ============================================================
# # df = pd.read_csv(CSV_PATH)
# #
# # compressors = ["snappy", "lz4", "zstd", "zlib", "bzip"]
# #
# # display_names = {
# #     "snappy": "Snappy",
# #     "lz4": "LZ4",
# #     "zstd": "Zstd",
# #     "zlib": "Zlib",
# #     "bzip": "Bzip2",
# # }
# #
# # cpu = df[
# #     df["compression_tool"]
# #     .astype(str)
# #     .str.lower()
# #     .isin(compressors)
# # ].copy()
# #
# # # ============================================================
# # # Geometric mean
# # # ============================================================
# # def gmean(series):
# #     s = pd.to_numeric(series, errors="coerce")
# #     s = s[(s > 0) & s.notna()]
# #     return float(np.exp(np.log(s).mean()))
# #
# # # ============================================================
# # # Compute per-solver geometric means
# # # ============================================================
# # rows = []
# #
# # for comp in compressors:
# #     subc = cpu[
# #         cpu["compression_tool"]
# #         .astype(str)
# #         .str.lower()
# #         == comp
# #     ]
# #
# #     for run_type in ["standard", "block", "TDT"]:
# #         sub = subc[subc["RunType"] == run_type]
# #
# #         rows.append({
# #             "Compressor": comp,
# #             "RunType": run_type,
# #             "CT": gmean(sub["CompressionThroughput"]),
# #             "DT": gmean(sub["DecompressionThroughput"]),
# #         })
# #
# # summary = pd.DataFrame(rows)
# #
# # print(summary)
# #
# # # ============================================================
# # # Arrange values
# # # ============================================================
# # x = np.arange(len(compressors))
# #
# # ct_standard = []
# # ct_block = []
# # ct_tdt = []
# #
# # dt_standard = []
# # dt_block = []
# # dt_tdt = []
# #
# # for comp in compressors:
# #     q = summary[
# #         summary["Compressor"] == comp
# #     ].set_index("RunType")
# #
# #     ct_standard.append(q.loc["standard", "CT"])
# #     ct_block.append(q.loc["block", "CT"])
# #     ct_tdt.append(q.loc["TDT", "CT"])
# #
# #     dt_standard.append(q.loc["standard", "DT"])
# #     dt_block.append(q.loc["block", "DT"])
# #     dt_tdt.append(q.loc["TDT", "DT"])
# #
# # # ============================================================
# # # Plot
# # # ============================================================
# # # Vertical stack to reduce horizontal space.
# # fig, axes = plt.subplots(
# #     2,
# #     1,
# #     figsize=(3.35, 3.75),
# #     sharex=True,
# # )
# #
# # # Thinner bars, similar to Fig. 14.
# # bar_width = 0.115
# # offset = 0.14
# #
# # panel_data = [
# #     (
# #         axes[0],
# #         ct_standard,
# #         ct_block,
# #         ct_tdt,
# #         "End-to-End Compression Throughput (GB/s)",
# #     ),
# #     (
# #         axes[1],
# #         dt_standard,
# #         dt_block,
# #         dt_tdt,
# #         "End-to-End Decompression Throughput (GB/s)",
# #     ),
# # ]
# #
# # for ax, y1, y2, y3, ylabel in panel_data:
# #
# #     ax.bar(
# #         x - offset,
# #         y1,
# #         width=bar_width,
# #         label="Compressor (Sequential)",
# #     )
# #
# #     ax.bar(
# #         x,
# #         y2,
# #         width=bar_width,
# #         label="Compressor + Block",
# #     )
# #
# #     ax.bar(
# #         x + offset,
# #         y3,
# #         width=bar_width,
# #         label="Compressor + Block + TDT",
# #     )
# #
# #     ax.set_ylabel(ylabel)
# #
# #     # Keep log scale because throughput differs substantially
# #     # across compressors.
# #     ax.set_yscale("log")
# #
# #     ax.grid(
# #         axis="y",
# #         linestyle=":",
# #         linewidth=0.5,
# #         alpha=0.45,
# #     )
# #
# #     ax.set_axisbelow(True)
# #
# #     ax.spines["top"].set_visible(False)
# #     ax.spines["right"].set_visible(False)
# #
# #     ax.tick_params(
# #         axis="both",
# #         width=0.6,
# #         length=2.5,
# #         pad=2,
# #     )
# #
# # # ============================================================
# # # X-axis only on bottom panel
# # # ============================================================
# # axes[1].set_xticks(x)
# # axes[1].set_xticklabels(
# #     [display_names[c] for c in compressors]
# # )
# #
# # # ============================================================
# # # Shared legend
# # # ============================================================
# # handles, labels = axes[0].get_legend_handles_labels()
# #
# # fig.legend(
# #     handles,
# #     labels,
# #     loc="upper center",
# #     bbox_to_anchor=(0.5, 1.015),
# #     ncol=1,
# #     frameon=False,
# #     columnspacing=0.8,
# #     handlelength=1.25,
# #     handletextpad=0.4,
# #     labelspacing=0.25,
# # )
# #
# # # ============================================================
# # # Compact layout
# # # ============================================================
# # fig.subplots_adjust(
# #     left=0.20,
# #     right=0.99,
# #     bottom=0.10,
# #     top=0.80,
# #     hspace=0.16,
# # )
# #
# # # ============================================================
# # # Save
# # # ============================================================
# # plt.savefig(
# #     OUTPUT_PNG,
# #     dpi=600,
# #     bbox_inches="tight",
# #     pad_inches=0.02,
# # )
# #
# # plt.savefig(
# #     OUTPUT_PDF,
# #     bbox_inches="tight",
# #     pad_inches=0.02,
# # )
# #

# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
#
# # ============================================================
# # Input / Output
# # ============================================================
# CSV_PATH = "/home/jamalids/Documents/Sep 6/taco/final.csv"
#
# OUTPUT_PNG = "/home/jamalids/Documents/Sep 6/taco/per_compressor_boxplot_full_labels.png"
# OUTPUT_PDF = "/home/jamalids/Documents/Sep 6/taco/per_compressor_boxplot_full_labels.pdf"
#
# # ============================================================
# # VLDB-style settings
# # ============================================================
# plt.rcParams.update({
#     "font.family": "serif",
#     "font.size": 8,
#     "axes.labelsize": 8,
#     "xtick.labelsize": 7,
#     "ytick.labelsize": 7,
#     "legend.fontsize": 7,
#     "axes.linewidth": 0.7,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ============================================================
# # Load data
# # ============================================================
# df = pd.read_csv(CSV_PATH)
#
# df["compression_tool"] = (
#     df["compression_tool"]
#     .astype(str)
#     .str.lower()
#     .str.strip()
# )
#
# df["RunType"] = (
#     df["RunType"]
#     .astype(str)
#     .str.strip()
# )
#
# # ============================================================
# # Compressor order
# # ============================================================
# compressors = [
#     "zstd",
#     "snappy",
#     "lz4",
#     "zlib",
#     "bzip",
# ]
#
# display_names = {
#     "zstd": "Zstd",
#     "snappy": "Snappy",
#     "lz4": "LZ4",
#     "zlib": "Zlib",
#     "bzip": "Bzip2",
# }
#
# # ============================================================
# # Colors
# #
# # Three shades of the same family for each compressor:
# #   1. Compressor
# #   2. Compressor + Block
# #   3. Compressor + Block + TDT
# # ============================================================
# colors = {
#     "zstd":   ("#bdd7e7", "#6baed6", "#2171b5"),
#     "snappy": ("#d8c9e8", "#b39ddb", "#7b5aa6"),
#     "lz4":    ("#f7c6c6", "#ef9a9a", "#e53935"),
#     "zlib":   ("#b2ebf2", "#80deea", "#1eb6c1"),
#     "bzip":   ("#c8e6c9", "#81c784", "#2ca02c"),
# }
#
# # ============================================================
# # Keep CPU compressors only
# # ============================================================
# cpu = df[
#     df["compression_tool"].isin(compressors)
# ].copy()
#
# # ============================================================
# # Containers
# # ============================================================
# ct_data = []
# dt_data = []
#
# positions = []
# box_colors = []
# x_labels = []
#
# # ============================================================
# # Spacing
# # ============================================================
# within_gap = 0.28
# group_gap = 1.48
#
# position = 0.0
#
# # ============================================================
# # Build data
# # ============================================================
# for comp in compressors:
#
#     sub = cpu[
#         cpu["compression_tool"] == comp
#     ].copy()
#
#     # --------------------------------------------------------
#     # Sequential
#     # --------------------------------------------------------
#     sequential = sub[
#         sub["RunType"] == "standard"
#     ]
#
#     # --------------------------------------------------------
#     # Block
#     # --------------------------------------------------------
#     block = sub[
#         sub["RunType"] == "block"
#     ]
#
#     # --------------------------------------------------------
#     # TDT + Block
#     # --------------------------------------------------------
#     tdt = sub[
#         sub["RunType"] == "TDT"
#     ]
#
#     # ========================================================
#     # CT values
#     # ========================================================
#     seq_ct = pd.to_numeric(
#         sequential["CompressionThroughput"],
#         errors="coerce"
#     )
#     seq_ct = seq_ct[
#         seq_ct.notna() & (seq_ct > 0)
#     ]
#
#     block_ct = pd.to_numeric(
#         block["CompressionThroughput"],
#         errors="coerce"
#     )
#     block_ct = block_ct[
#         block_ct.notna() & (block_ct > 0)
#     ]
#
#     tdt_ct = pd.to_numeric(
#         tdt["CompressionThroughput"],
#         errors="coerce"
#     )
#     tdt_ct = tdt_ct[
#         tdt_ct.notna() & (tdt_ct > 0)
#     ]
#
#     # ========================================================
#     # DT values
#     # ========================================================
#     seq_dt = pd.to_numeric(
#         sequential["DecompressionThroughput"],
#         errors="coerce"
#     )
#     seq_dt = seq_dt[
#         seq_dt.notna() & (seq_dt > 0)
#     ]
#
#     block_dt = pd.to_numeric(
#         block["DecompressionThroughput"],
#         errors="coerce"
#     )
#     block_dt = block_dt[
#         block_dt.notna() & (block_dt > 0)
#     ]
#
#     tdt_dt = pd.to_numeric(
#         tdt["DecompressionThroughput"],
#         errors="coerce"
#     )
#     tdt_dt = tdt_dt[
#         tdt_dt.notna() & (tdt_dt > 0)
#     ]
#
#     # ========================================================
#     # Store data
#     # ========================================================
#     ct_data.extend([
#         seq_ct.values,
#         block_ct.values,
#         tdt_ct.values,
#     ])
#
#     dt_data.extend([
#         seq_dt.values,
#         block_dt.values,
#         tdt_dt.values,
#     ])
#
#     # ========================================================
#     # Positions
#     # ========================================================
#     positions_here = [
#         position,
#         position + within_gap,
#         position + 2 * within_gap,
#     ]
#
#     positions.extend(
#         positions_here
#     )
#
#     # ========================================================
#     # Colors
#     # ========================================================
#     box_colors.extend([
#         colors[comp][0],
#         colors[comp][1],
#         colors[comp][2],
#     ])
#
#     # ========================================================
#     # Full x-axis labels
#     # ========================================================
#     name = display_names[comp]
#
#     x_labels.extend([
#         name,
#         f"{name} + Block",
#         f"{name} + Block + TDT",
#     ])
#
#     # Move to next compressor group
#     position += group_gap
#
#
# # ============================================================
# # Boxplot function
# # ============================================================
# def draw_boxplot(
#     ax,
#     data,
#     ylabel,
# ):
#
#     bp = ax.boxplot(
#         data,
#         positions=positions,
#         widths=0.20,
#         patch_artist=True,
#         showfliers=True,
#
#         medianprops={
#             "color": "black",
#             "linewidth": 1.1,
#         },
#
#         whiskerprops={
#             "color": "black",
#             "linewidth": 0.8,
#         },
#
#         capprops={
#             "color": "black",
#             "linewidth": 0.8,
#         },
#
#         boxprops={
#             "edgecolor": "black",
#             "linewidth": 0.8,
#         },
#
#         flierprops={
#             "marker": "o",
#             "markersize": 2.6,
#             "markerfacecolor": "gray",
#             "markeredgecolor": "black",
#             "markeredgewidth": 0.5,
#             "alpha": 0.85,
#         },
#     )
#
#     # --------------------------------------------------------
#     # Apply colors
#     # --------------------------------------------------------
#     for patch, color in zip(
#         bp["boxes"],
#         box_colors
#     ):
#         patch.set_facecolor(color)
#
#     # --------------------------------------------------------
#     # Y-axis
#     # --------------------------------------------------------
#     ax.set_ylabel(
#         ylabel
#     )
#
#     ax.set_yscale(
#         "log"
#     )
#
#     # --------------------------------------------------------
#     # Grid
#     # --------------------------------------------------------
#     ax.grid(
#         axis="y",
#         linestyle=":",
#         linewidth=0.45,
#         alpha=0.35,
#     )
#
#     ax.set_axisbelow(True)
#
#     # --------------------------------------------------------
#     # Spines
#     # --------------------------------------------------------
#     ax.spines["top"].set_visible(False)
#     ax.spines["right"].set_visible(False)
#
#     # --------------------------------------------------------
#     # Ticks
#     # --------------------------------------------------------
#     ax.tick_params(
#         axis="both",
#         width=0.6,
#         length=2.4,
#         pad=1.5,
#     )
#
#
# # ============================================================
# # Figure
# # CT on top, DT below
# # ============================================================
# fig, axes = plt.subplots(
#     2,
#     1,
#     figsize=(8.2, 4.3),
#     sharex=True,
# )
#
# # ============================================================
# # CT
# # ============================================================
# draw_boxplot(
#     axes[0],
#     ct_data,
#     "CT (GB/s)",
# )
#
# # ============================================================
# # DT
# # ============================================================
# draw_boxplot(
#     axes[1],
#     dt_data,
#     "DT (GB/s)",
# )
#
# # ============================================================
# # X-axis labels
# # ============================================================
# axes[1].set_xticks(
#     positions
# )
#
# axes[1].set_xticklabels(
#     x_labels,
#     rotation=45,
#     ha="right",
#     rotation_mode="anchor",
# )
#
# # Do not show x-axis labels in upper panel
# axes[0].tick_params(
#     axis="x",
#     labelbottom=False,
# )
#
# # ============================================================
# # Layout
# # ============================================================
# fig.subplots_adjust(
#     left=0.08,
#     right=0.995,
#     bottom=0.31,
#     top=0.98,
#     hspace=0.10,
# )
#
# # ============================================================
# # Save
# # ============================================================
# plt.savefig(
#     OUTPUT_PNG,
#     dpi=600,
#     bbox_inches="tight",
#     pad_inches=0.02,
# )
#
# plt.savefig(
#     OUTPUT_PDF,
#     bbox_inches="tight",
#     pad_inches=0.02,
# )
#


import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ============================================================
# Input / Output
# ============================================================
CSV_PATH = "/home/jamalids/Documents/Sep6-1/taco/final-3.csv"

OUTPUT_PNG = "/home/jamalids/Documents/Sep6-1/taco/per_solver_ct_dt_stacked_thin1.png"
OUTPUT_PDF = "/home/jamalids/Documents/Sep6-1/taco/per_solver_ct_dt_stacked_thin1.pdf"

# ============================================================
# VLDB-style settings
# ============================================================
plt.rcParams.update({
    "font.family": "serif",
    "font.size": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.linewidth": 0.7,
    "lines.linewidth": 1.0,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ============================================================
# Load data
# ============================================================
df = pd.read_csv(CSV_PATH)

# Desired order:
# Zstd -> Snappy -> LZ4 -> Zlib -> Bzip2
compressors = [
    "zstd",
    "snappy",
    "lz4",
    "zlib",
    "bzip",
]

display_names = {
    "zstd": "Zstd",
    "snappy": "Snappy",
    "lz4": "LZ4",
    "zlib": "Zlib",
    "bzip": "Bzip2",
}

# Normalize names
df["compression_tool"] = (
    df["compression_tool"]
    .astype(str)
    .str.lower()
    .str.strip()
)

df["RunType"] = (
    df["RunType"]
    .astype(str)
    .str.strip()
)

# Keep only CPU compressors
cpu = df[
    df["compression_tool"].isin(compressors)
].copy()

# ============================================================
# Geometric mean
# ============================================================
def gmean(series):
    s = pd.to_numeric(series, errors="coerce")
    s = s[(s > 0) & s.notna()]

    if len(s) == 0:
        return np.nan

    return float(np.exp(np.log(s).mean()))

# ============================================================
# Compute per-compressor GMeans
# ============================================================
rows = []

for comp in compressors:

    subc = cpu[
        cpu["compression_tool"] == comp
    ]

    for run_type in [
        "standard",
        "block",
        "TDT",
    ]:

        sub = subc[
            subc["RunType"] == run_type
        ]

        rows.append({
            "Compressor": comp,
            "RunType": run_type,
            "CT": gmean(
                sub["CompressionThroughput"]
            ),
            "DT": gmean(
                sub["DecompressionThroughput"]
            ),
        })

summary = pd.DataFrame(rows)

print("\n================ SUMMARY =================")
print(summary.to_string(index=False))

# ============================================================
# Arrange values
# ============================================================
x = np.arange(len(compressors))

ct_standard = []
ct_block = []
ct_tdt = []

dt_standard = []
dt_block = []
dt_tdt = []

for comp in compressors:

    q = summary[
        summary["Compressor"] == comp
    ].set_index("RunType")

    ct_standard.append(
        q.loc["standard", "CT"]
    )

    ct_block.append(
        q.loc["block", "CT"]
    )

    ct_tdt.append(
        q.loc["TDT", "CT"]
    )

    dt_standard.append(
        q.loc["standard", "DT"]
    )

    dt_block.append(
        q.loc["block", "DT"]
    )

    dt_tdt.append(
        q.loc["TDT", "DT"]
    )

# ============================================================
# Plot
# CT on top, DT below
# ============================================================
fig, axes = plt.subplots(
    2,
    1,
    figsize=(3.15, 3.45),
    sharex=True,
)

# Very thin bars
bar_width = 0.075
offset = 0.10

panel_data = [
    (
        axes[0],
        ct_standard,
        ct_block,
        ct_tdt,
        "CT (GB/s)",
    ),
    (
        axes[1],
        dt_standard,
        dt_block,
        dt_tdt,
        "DT (GB/s)",
    ),
]

for ax, y1, y2, y3, ylabel in panel_data:

    # --------------------------------------------------------
    # Compressor Sequential
    # --------------------------------------------------------
    ax.bar(
        x - offset,
        y1,
        width=bar_width,
        label="Compressor (Sequential)",
    )

    # --------------------------------------------------------
    # Compressor + Block
    # --------------------------------------------------------
    ax.bar(
        x,
        y2,
        width=bar_width,
        label="Compressor + Block",
    )

    # --------------------------------------------------------
    # Compressor + Block + TDT
    # --------------------------------------------------------
    ax.bar(
        x + offset,
        y3,
        width=bar_width,
        label="Compressor + Block + TDT",
    )

    # --------------------------------------------------------
    # Y-axis
    # --------------------------------------------------------
    ax.set_ylabel(ylabel)

    # Log scale
    ax.set_yscale("log")

    # --------------------------------------------------------
    # Grid
    # --------------------------------------------------------
    ax.grid(
        axis="y",
        linestyle=":",
        linewidth=0.5,
        alpha=0.45,
    )

    ax.set_axisbelow(True)

    # --------------------------------------------------------
    # Clean axes
    # --------------------------------------------------------
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.tick_params(
        axis="both",
        width=0.6,
        length=2.3,
        pad=1.5,
    )

# ============================================================
# X-axis
# ============================================================
axes[1].set_xticks(x)

axes[1].set_xticklabels(
    [
        display_names[c]
        for c in compressors
    ]
)

# ============================================================
# Shared legend
# ============================================================
handles, labels = (
    axes[0].get_legend_handles_labels()
)

fig.legend(
    handles,
    labels,
    loc="upper center",
    bbox_to_anchor=(0.5, 1.01),
    ncol=1,
    frameon=False,
    handlelength=1.1,
    handletextpad=0.35,
    labelspacing=0.20,
)

# ============================================================
# Compact layout
# ============================================================
fig.subplots_adjust(
    left=0.17,
    right=0.99,
    bottom=0.10,
    top=0.79,
    hspace=0.12,
)

# ============================================================
# Save
# ============================================================
plt.savefig(
    OUTPUT_PNG,
    dpi=600,
    bbox_inches="tight",
    pad_inches=0.01,
)

plt.savefig(
    OUTPUT_PDF,
    bbox_inches="tight",
    pad_inches=0.01,
)
