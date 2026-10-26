# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# from matplotlib.lines import Line2D
#
# CSV = "/home/jamalids/Downloads/CPU_GPU_full_same_format_as_your_file.csv"
# OUT = "/home/jamalids/Downloads/CPU_only_VLDB_speedup_plot.pdf"
#
# df = pd.read_csv(CSV)
#
# # =======================================================
# # CPU compressors only
# # =======================================================
# cpu_order = [
#     "snappy",
#     "lz4",
#     "zstd",
#     "zlib",
#     "bzip",
# ]
#
# display_name = {
#     "snappy": "Snappy",
#     "lz4": "LZ4",
#     "zstd": "Zstd",
#     "zlib": "Zlib",
#     "bzip": "Bzip2",
# }
#
# df = df[df["compression_tool"].isin(cpu_order)].copy()
#
# # =======================================================
# # Geometric mean
# # =======================================================
# def gmean_positive(series):
#     x = pd.to_numeric(series, errors="coerce")
#     x = x[np.isfinite(x) & (x > 0)]
#
#     if len(x) == 0:
#         return np.nan
#
#     return np.exp(np.mean(np.log(x)))
#
#
# summary = (
#     df.groupby(
#         ["compression_tool", "RunType"],
#         as_index=False
#     )
#     .agg(
#         CR=("CompressionRatio", gmean_positive),
#         CT=("CompressionThroughput", gmean_positive),
#         DT=("DecompressionThroughput", gmean_positive),
#         N=("DatasetName", "nunique"),
#     )
# )
#
# print("\nCPU geometric means:")
# print(summary.to_string(index=False))
#
# # =======================================================
# # VLDB-style settings
# # =======================================================
# plt.rcParams.update({
#     "font.family": "serif",
#     "font.size": 7.5,
#     "axes.labelsize": 8,
#     "axes.titlesize": 9,
#     "xtick.labelsize": 7,
#     "ytick.labelsize": 7,
#     "legend.fontsize": 7,
#     "axes.linewidth": 0.7,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# fig, axes = plt.subplots(
#     1,
#     2,
#     figsize=(7.0, 2.65)
# )
#
# panels = [
#     (
#         axes[0],
#         "CT",
#         "(a) Compression",
#         "Compression Throughput (GB/s)",
#     ),
#     (
#         axes[1],
#         "DT",
#         "(b) Decompression",
#         "Decompression Throughput (GB/s)",
#     ),
# ]
#
# # =======================================================
# # Fixed colors
# # =======================================================
# colors = {
#     "snappy": "tab:blue",
#     "lz4": "tab:orange",
#     "zstd": "tab:green",
#     "zlib": "tab:red",
#     "bzip": "tab:purple",
# }
#
# # Label offsets
# name_offset = {
#     "snappy": (4, 3),
#     "lz4": (4, 3),
#     "zstd": (4, 3),
#     "zlib": (4, 3),
#     "bzip": (4, 3),
# }
#
# # =======================================================
# # Draw panels
# # =======================================================
# for ax, metric, title, ylabel in panels:
#
#     for compressor in cpu_order:
#
#         sub = summary[
#             summary["compression_tool"] == compressor
#         ].set_index("RunType")
#
#         if not {"standard", "block", "TDT"}.issubset(sub.index):
#             print(
#                 f"Skipping {compressor} in {metric}: "
#                 f"missing standard/block/TDT"
#             )
#             continue
#
#         color = colors[compressor]
#
#         # ------------------------------------------------
#         # Values
#         # ------------------------------------------------
#         x_serial = sub.loc["standard", "CR"]
#         y_serial = sub.loc["standard", metric]
#
#         x_block = sub.loc["block", "CR"]
#         y_block = sub.loc["block", metric]
#
#         x_tdt = sub.loc["TDT", "CR"]
#         y_tdt = sub.loc["TDT", metric]
#
#         # ------------------------------------------------
#         # Connecting lines
#         # ------------------------------------------------
#         ax.plot(
#             [x_serial, x_block],
#             [y_serial, y_block],
#             color=color,
#             linewidth=1.2,
#             zorder=2,
#         )
#
#         ax.plot(
#             [x_block, x_tdt],
#             [y_block, y_tdt],
#             color=color,
#             linewidth=1.2,
#             zorder=2,
#         )
#
#         # ------------------------------------------------
#         # Serialized
#         # ------------------------------------------------
#         ax.scatter(
#             x_serial,
#             y_serial,
#             marker="s",
#             s=28,
#             facecolors="white",
#             edgecolors=color,
#             linewidths=1.1,
#             zorder=4,
#         )
#
#         # ------------------------------------------------
#         # Block
#         # ------------------------------------------------
#         ax.scatter(
#             x_block,
#             y_block,
#             marker="^",
#             s=38,
#             facecolors="white",
#             edgecolors=color,
#             linewidths=1.1,
#             zorder=5,
#         )
#
#         # ------------------------------------------------
#         # TDT
#         # ------------------------------------------------
#         ax.scatter(
#             x_tdt,
#             y_tdt,
#             marker="o",
#             s=34,
#             facecolors=color,
#             edgecolors=color,
#             linewidths=0.8,
#             zorder=6,
#         )
#
#         # ------------------------------------------------
#         # Compressor name
#         # ------------------------------------------------
#         dx, dy = name_offset[compressor]
#
#         ax.annotate(
#             display_name[compressor],
#             (x_tdt, y_tdt),
#             xytext=(dx, dy),
#             textcoords="offset points",
#             fontsize=7.2,
#             fontweight="bold",
#             color="black",
#             zorder=8,
#         )
#
#     # ===================================================
#     # Axes
#     # ===================================================
#     ax.set_title(
#         title,
#         loc="left",
#         pad=2.5,
#         fontweight="bold",
#     )
#
#     ax.set_xlabel(
#         "Compression Ratio (×)"
#     )
#
#     ax.set_ylabel(
#         ylabel
#     )
#
#     ax.set_yscale("log")
#
#     ax.grid(
#         True,
#         which="major",
#         alpha=0.18,
#         linewidth=0.45,
#     )
#
#     ax.grid(
#         True,
#         which="minor",
#         alpha=0.05,
#         linewidth=0.25,
#     )
#
#     ax.tick_params(
#         axis="both",
#         direction="in",
#         length=2.5,
#         width=0.65,
#         pad=2,
#     )
#
#     for spine in ax.spines.values():
#         spine.set_linewidth(0.65)
#
# # =======================================================
# # Shared legend
# # =======================================================
# legend_elements = [
#     Line2D(
#         [0], [0],
#         marker="s",
#         linestyle="None",
#         markerfacecolor="white",
#         markeredgecolor="black",
#         markeredgewidth=1.0,
#         markersize=4.5,
#         label="Serialized",
#     ),
#
#     Line2D(
#         [0], [0],
#         marker="^",
#         linestyle="None",
#         markerfacecolor="white",
#         markeredgecolor="black",
#         markeredgewidth=1.0,
#         markersize=5.0,
#         label="Block Parallel",
#     ),
#
#     Line2D(
#         [0], [0],
#         marker="o",
#         linestyle="None",
#         markerfacecolor="black",
#         markeredgecolor="black",
#         markersize=4.5,
#         label="TDT + Block",
#     ),
# ]
#
# fig.legend(
#     handles=legend_elements,
#     loc="lower center",
#     ncol=3,
#     frameon=False,
#     bbox_to_anchor=(0.5, -0.01),
#     columnspacing=1.3,
#     handletextpad=0.45,
# )
#
# plt.tight_layout(
#     rect=[0, 0.10, 1, 1]
# )
#
# # =======================================================
# # Save
# # =======================================================
# plt.savefig(
#     OUT,
#     dpi=600,
#     bbox_inches="tight",
# )
#
# print(f"\nSaved to: {OUT}")
#
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

CSV = "/home/jamalids/Documents/Sep6-1/taco/final_new.csv"
OUT = "/home/jamalids/Documents/fig1-1.pdf"

df = pd.read_csv(CSV)

# =======================================================
# CPU compressors only
# =======================================================
cpu_order = ["snappy", "lz4", "zstd", "zlib", "bzip"]

display_name = {
    "snappy": "Snappy",
    "lz4": "LZ4",
    "zstd": "Zstd",
    "zlib": "Zlib",
    "bzip": "Bzip2",
}

df = df[df["compression_tool"].isin(cpu_order)].copy()

# =======================================================
# Geometric mean
# =======================================================
def gmean_positive(series):
    x = pd.to_numeric(series, errors="coerce")
    x = x[np.isfinite(x) & (x > 0)]
    if len(x) == 0:
        return np.nan
    return np.exp(np.mean(np.log(x)))

summary = (
    df.groupby(["compression_tool", "RunType"], as_index=False)
      .agg(
          CR=("CompressionRatio", gmean_positive),
          CT=("CompressionThroughput", gmean_positive),
          DT=("DecompressionThroughput", gmean_positive),
          N=("DatasetName", "nunique"),
      )
)

print("\nCPU geometric means:")
print(summary.to_string(index=False))

# =======================================================
# VLDB-style settings
# =======================================================
plt.rcParams.update({
    "font.family": "serif",
    "font.size": 8,
    "axes.labelsize": 8.5,
    "axes.titlesize": 9,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.8))

panels = [
    (axes[0], "CT", "(a) Compression", "Compression Throughput (GB/s)"),
    (axes[1], "DT", "(b) Decompression", "Decompression Throughput (GB/s)"),
]

# =======================================================
# Colors similar to your example image
# =======================================================
colors = {
    "zstd":   "#74a9cf",   # light blue
    "bzip":   "#74c476",   # light green
    "zlib":   "#5bc0de",   # cyan
    "snappy": "#b39ddb",   # light purple
    "lz4":    "#b07d6d",   # brown-ish
}

# darker filled TDT marker if you want stronger emphasis
tdt_colors = {
    "zstd":   "#2171b5",
    "bzip":   "#2ca02c",
    "zlib":   "#17becf",
    "snappy": "#6a3d9a",
    "lz4":    "#8c564b",
}

# =======================================================
# Draw panels
# =======================================================
for ax, metric, title, ylabel in panels:

    for compressor in cpu_order:

        sub = summary[
            summary["compression_tool"] == compressor
        ].set_index("RunType")

        if not {"standard", "block", "TDT"}.issubset(sub.index):
            print(f"Skipping {compressor} in {metric}: missing standard/block/TDT")
            continue

        base_color = colors[compressor]
        tdt_color = tdt_colors[compressor]

        x_serial = sub.loc["standard", "CR"]
        y_serial = sub.loc["standard", metric]

        x_block = sub.loc["block", "CR"]
        y_block = sub.loc["block", metric]

        x_tdt = sub.loc["TDT", "CR"]
        y_tdt = sub.loc["TDT", metric]

        # ------------------------------------------------
        # Connecting line
        # ------------------------------------------------
        ax.plot(
            [x_serial, x_block, x_tdt],
            [y_serial, y_block, y_tdt],
            color=base_color,
            linewidth=1.1,
            zorder=2,
        )

        # ------------------------------------------------
        # Serialized
        # ------------------------------------------------
        ax.scatter(
            x_serial,
            y_serial,
            marker="s",
            s=28,
            facecolors="white",
            edgecolors=base_color,
            linewidths=1.0,
            zorder=4,
        )

        # ------------------------------------------------
        # Block
        # ------------------------------------------------
        ax.scatter(
            x_block,
            y_block,
            marker="^",
            s=38,
            facecolors="white",
            edgecolors=base_color,
            linewidths=1.0,
            zorder=5,
        )

        # ------------------------------------------------
        # TDT
        # ------------------------------------------------
        ax.scatter(
            x_tdt,
            y_tdt,
            marker="o",
            s=34,
            facecolors=tdt_color,
            edgecolors="black",
            linewidths=0.4,
            zorder=6,
        )

        # ------------------------------------------------
        # Compressor name above Block -> TDT line
        # ------------------------------------------------
        x_name = (x_block + x_tdt) / 2
        y_name = np.sqrt(y_block * y_tdt) * 1.10

        ax.text(
            x_name,
            y_name,
            display_name[compressor],
            fontsize=7.2,

            color="black",
            ha="center",
            va="bottom",
            zorder=10,
        )

    # ===================================================
    # Axes style
    # ===================================================
    ax.set_title(title, loc="left", pad=3)
    ax.set_xlabel("Compression Ratio (×)")
    ax.set_ylabel(ylabel)
    ax.set_yscale("log")

    # No grid
    ax.grid(False)

    # Keep only left and bottom spines
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)

    ax.tick_params(
        axis="both",
        direction="out",
        length=2.5,
        width=0.7,
        pad=2,
        top=False,
        right=False,
    )

    # Give extra top space for labels
    ymin, ymax = ax.get_ylim()
    ax.set_ylim(ymin, ymax * 1.16)

# =======================================================
# Shared legend
# =======================================================
legend_elements = [
    Line2D(
        [0], [0],
        marker="s",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.0,
        markersize=4.7,
        label="Compressor (Sequential)",
    ),
    Line2D(
        [0], [0],
        marker="^",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.0,
        markersize=5.2,
        label="Compressor + Block",
    ),
    Line2D(
        [0], [0],
        marker="o",
        linestyle="None",
        markerfacecolor="black",
        markeredgecolor="black",
        markersize=4.7,
        label="Compressor + Block + TDT",
    ),
]

fig.legend(
    handles=legend_elements,
    loc="lower center",
    ncol=3,
    frameon=False,
    bbox_to_anchor=(0.5, -0.01),
    columnspacing=1.3,
    handletextpad=0.5,
)

plt.tight_layout(rect=[0, 0.10, 1, 1])

plt.savefig(
    OUT,
    dpi=600,
    bbox_inches="tight",
)

print(f"\nSaved to: {OUT}")
