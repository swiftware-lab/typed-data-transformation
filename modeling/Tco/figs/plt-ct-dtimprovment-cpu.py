#
#
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
#
# # ============================================================
# # Input / Output
# # ============================================================
# CSV_PATH = "/home/jamalids/Documents/Sep6-1/taco/final_new.csv"
#
# OUTPUT_PNG = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.png"
# OUTPUT_PDF = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.pdf"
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
# standard_positions = []
# block_positions = []
# tdt_positions = []
#
# ct_standard_labels = []
# ct_block_labels = []
# ct_tdt_labels = []
#
# dt_standard_labels = []
# dt_block_labels = []
# dt_tdt_labels = []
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
# # Helper: geometric mean
# # ============================================================
# def geometric_mean(values):
#
#     values = np.asarray(
#         values,
#         dtype=float,
#     )
#
#     values = values[
#         np.isfinite(values) &
#         (values > 0)
#     ]
#
#     if len(values) == 0:
#         return np.nan
#
#     return np.exp(
#         np.mean(
#             np.log(values)
#         )
#     )
#
#
# # ============================================================
# # Helper: format gmean label
# # ============================================================
# def make_gmean_label(value):
#
#     if not np.isfinite(value):
#         return ""
#
#     return f"{value:.2f}"
#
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
#     # Standard / Serialized
#     # --------------------------------------------------------
#     sequential = sub[
#         sub["RunType"] == "standard"
#     ].copy()
#
#     # --------------------------------------------------------
#     # Compressor + Block
#     # --------------------------------------------------------
#     block = sub[
#         sub["RunType"] == "block"
#     ].copy()
#
#     # --------------------------------------------------------
#     # Compressor + Block + TDT
#     # --------------------------------------------------------
#     tdt = sub[
#         sub["RunType"] == "TDT"
#     ].copy()
#
#     # ========================================================
#     # CT values
#     # ========================================================
#     seq_ct = pd.to_numeric(
#         sequential["CompressionThroughput"],
#         errors="coerce",
#     )
#
#     seq_ct = seq_ct[
#         seq_ct.notna() &
#         (seq_ct > 0)
#     ]
#
#     block_ct = pd.to_numeric(
#         block["CompressionThroughput"],
#         errors="coerce",
#     )
#
#     block_ct = block_ct[
#         block_ct.notna() &
#         (block_ct > 0)
#     ]
#
#     tdt_ct = pd.to_numeric(
#         tdt["CompressionThroughput"],
#         errors="coerce",
#     )
#
#     tdt_ct = tdt_ct[
#         tdt_ct.notna() &
#         (tdt_ct > 0)
#     ]
#
#     # ========================================================
#     # DT values
#     # ========================================================
#     seq_dt = pd.to_numeric(
#         sequential["DecompressionThroughput"],
#         errors="coerce",
#     )
#
#     seq_dt = seq_dt[
#         seq_dt.notna() &
#         (seq_dt > 0)
#     ]
#
#     block_dt = pd.to_numeric(
#         block["DecompressionThroughput"],
#         errors="coerce",
#     )
#
#     block_dt = block_dt[
#         block_dt.notna() &
#         (block_dt > 0)
#     ]
#
#     tdt_dt = pd.to_numeric(
#         tdt["DecompressionThroughput"],
#         errors="coerce",
#     )
#
#     tdt_dt = tdt_dt[
#         tdt_dt.notna() &
#         (tdt_dt > 0)
#     ]
#
#     # ========================================================
#     # Store boxplot data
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
#     standard_position = position
#     block_position = position + within_gap
#     tdt_position = position + 2 * within_gap
#
#     positions_here = [
#         standard_position,
#         block_position,
#         tdt_position,
#     ]
#
#     positions.extend(
#         positions_here
#     )
#
#     standard_positions.append(
#         standard_position
#     )
#
#     block_positions.append(
#         block_position
#     )
#
#     tdt_positions.append(
#         tdt_position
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
#     # X-axis labels
#     # ========================================================
#     name = display_names[comp]
#
#     x_labels.extend([
#         name,
#         f"{name} + Block",
#         f"{name} + Block + TDT",
#     ])
#
#     # ========================================================
#     # Compute actual geometric means
#     # ========================================================
#
#     # CT
#     seq_ct_gmean = geometric_mean(
#         seq_ct.values
#     )
#
#     block_ct_gmean = geometric_mean(
#         block_ct.values
#     )
#
#     tdt_ct_gmean = geometric_mean(
#         tdt_ct.values
#     )
#
#     # DT
#     seq_dt_gmean = geometric_mean(
#         seq_dt.values
#     )
#
#     block_dt_gmean = geometric_mean(
#         block_dt.values
#     )
#
#     tdt_dt_gmean = geometric_mean(
#         tdt_dt.values
#     )
#
#     # ========================================================
#     # Store gmean labels
#     # ========================================================
#     ct_standard_labels.append(
#         make_gmean_label(
#             seq_ct_gmean
#         )
#     )
#
#     ct_block_labels.append(
#         make_gmean_label(
#             block_ct_gmean
#         )
#     )
#
#     ct_tdt_labels.append(
#         make_gmean_label(
#             tdt_ct_gmean
#         )
#     )
#
#     dt_standard_labels.append(
#         make_gmean_label(
#             seq_dt_gmean
#         )
#     )
#
#     dt_block_labels.append(
#         make_gmean_label(
#             block_dt_gmean
#         )
#     )
#
#     dt_tdt_labels.append(
#         make_gmean_label(
#             tdt_dt_gmean
#         )
#     )
#
#     # ========================================================
#     # Print values
#     # ========================================================
#     print(
#         f"{name:8s} | "
#         f"CT: "
#         f"Standard={seq_ct_gmean:.3f}, "
#         f"Block={block_ct_gmean:.3f}, "
#         f"TDT={tdt_ct_gmean:.3f}"
#     )
#
#     print(
#         f"{'':8s} | "
#         f"DT: "
#         f"Standard={seq_dt_gmean:.3f}, "
#         f"Block={block_dt_gmean:.3f}, "
#         f"TDT={tdt_dt_gmean:.3f}"
#     )
#
#     # --------------------------------------------------------
#     # Move to next compressor
#     # --------------------------------------------------------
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
#
#         # Hide noisy outlier markers
#         showfliers=False,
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
#     )
#
#     # --------------------------------------------------------
#     # Apply colors
#     # --------------------------------------------------------
#     for patch, color in zip(
#         bp["boxes"],
#         box_colors,
#     ):
#         patch.set_facecolor(
#             color
#         )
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
#         alpha=0.25,
#     )
#
#     ax.set_axisbelow(
#         True
#     )
#
#     # --------------------------------------------------------
#     # Spines
#     # --------------------------------------------------------
#     ax.spines[
#         "top"
#     ].set_visible(
#         False
#     )
#
#     ax.spines[
#         "right"
#     ].set_visible(
#         False
#     )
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
# # Find visible upper whisker
# # ============================================================
# def visible_top(values):
#
#     values = np.asarray(
#         values,
#         dtype=float,
#     )
#
#     values = values[
#         np.isfinite(values) &
#         (values > 0)
#     ]
#
#     if len(values) == 0:
#         return np.nan
#
#     q1 = np.percentile(
#         values,
#         25,
#     )
#
#     q3 = np.percentile(
#         values,
#         75,
#     )
#
#     iqr = (
#         q3 - q1
#     )
#
#     upper_fence = (
#         q3 +
#         1.5 * iqr
#     )
#
#     visible_values = values[
#         values <= upper_fence
#     ]
#
#     if len(
#         visible_values
#     ) == 0:
#         return q3
#
#     return np.max(
#         visible_values
#     )
#
#
# # ============================================================
# # Add actual geometric mean values
# # ============================================================
# def add_gmean_annotations(
#     ax,
#     data,
#     standard_labels,
#     block_labels,
#     tdt_labels,
# ):
#
#     # Every compressor:
#     # 0 = Standard
#     # 1 = Block
#     # 2 = TDT
#     standard_data = data[0::3]
#     block_data = data[1::3]
#     tdt_data = data[2::3]
#
#     # --------------------------------------------------------
#     # Standard labels
#     # --------------------------------------------------------
#     for pos, values, label in zip(
#         standard_positions,
#         standard_data,
#         standard_labels,
#     ):
#
#         if label == "":
#             continue
#
#         y = visible_top(
#             values
#         )
#
#         if not np.isfinite(
#             y
#         ):
#             continue
#
#         ax.text(
#             pos,
#             y * 1.18,
#             label,
#             ha="center",
#             va="bottom",
#             fontsize=6.5,
#             # fontweight="bold",
#             clip_on=False,
#         )
#
#     # --------------------------------------------------------
#     # Block labels
#     # --------------------------------------------------------
#     for pos, values, label in zip(
#         block_positions,
#         block_data,
#         block_labels,
#     ):
#
#         if label == "":
#             continue
#
#         y = visible_top(
#             values
#         )
#
#         if not np.isfinite(
#             y
#         ):
#             continue
#
#         ax.text(
#             pos,
#             y * 1.18,
#             label,
#             ha="center",
#             va="bottom",
#             fontsize=6.5,
#             # fontweight="bold",
#             clip_on=False,
#         )
#
#     # --------------------------------------------------------
#     # TDT labels
#     # --------------------------------------------------------
#     for pos, values, label in zip(
#         tdt_positions,
#         tdt_data,
#         tdt_labels,
#     ):
#
#         if label == "":
#             continue
#
#         y = visible_top(
#             values
#         )
#
#         if not np.isfinite(
#             y
#         ):
#             continue
#
#         ax.text(
#             pos,
#             y * 1.18,
#             label,
#             ha="center",
#             va="bottom",
#             fontsize=6.5,
#             # fontweight="bold",
#             clip_on=False,
#         )
#
#
# # ============================================================
# # Figure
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
# # Add actual GMEAN values
# # ============================================================
# add_gmean_annotations(
#     axes[0],
#     ct_data,
#     ct_standard_labels,
#     ct_block_labels,
#     ct_tdt_labels,
# )
#
# add_gmean_annotations(
#     axes[1],
#     dt_data,
#     dt_standard_labels,
#     dt_block_labels,
#     dt_tdt_labels,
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
# # ============================================================
# # Hide x-axis labels in upper panel
# # ============================================================
# axes[0].tick_params(
#     axis="x",
#     labelbottom=False,
#     length=0,
# )
#
# # ============================================================
# # X limits
# # ============================================================
# axes[0].set_xlim(
#     min(positions) - 0.35,
#     max(positions) + 0.35,
# )
#
# axes[1].set_xlim(
#     min(positions) - 0.35,
#     max(positions) + 0.35,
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
# fig.savefig(
#     OUTPUT_PNG,
#     dpi=600,
#     bbox_inches="tight",
#     pad_inches=0.02,
# )
#
# fig.savefig(
#     OUTPUT_PDF,
#     bbox_inches="tight",
#     pad_inches=0.02,
# )
#
# # ============================================================
# # Show
# # ============================================================
#
#
# print()
# print("Saved:")
# print(OUTPUT_PNG)
# print(OUTPUT_PDF)

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

# ============================================================
# Input / Output
# ============================================================
CSV_PATH = "/home/jamalids/Documents/Sep6-1/taco/final-3.csv"

OUTPUT_PNG = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.png"
OUTPUT_PDF = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.pdf"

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
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ============================================================
# Load data
# ============================================================
df = pd.read_csv(CSV_PATH)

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

# ============================================================
# Compressor order
# ============================================================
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

# Three shades per compressor:
# Seq, Block, TDT
colors = {
    "zstd":   ("#bdd7e7", "#6baed6", "#2171b5"),
    "snappy": ("#d8c9e8", "#b39ddb", "#7b5aa6"),
    "lz4":    ("#f7c6c6", "#ef9a9a", "#e53935"),
    "zlib":   ("#b2ebf2", "#80deea", "#1eb6c1"),
    "bzip":   ("#c8e6c9", "#81c784", "#2ca02c"),
}

# ============================================================
# Keep CPU compressors only
# ============================================================
cpu = df[
    df["compression_tool"].isin(compressors)
].copy()

# ============================================================
# Containers
# ============================================================
ct_data = []
dt_data = []

positions = []
box_colors = []
x_labels = []

standard_positions = []
block_positions = []
tdt_positions = []

ct_standard_labels = []
ct_block_labels = []
ct_tdt_labels = []

dt_standard_labels = []
dt_block_labels = []
dt_tdt_labels = []

# ============================================================
# Spacing
# ============================================================
within_gap = 0.28
group_gap = 1.48

position = 0.0

# ============================================================
# Helper: geometric mean
# ============================================================
def geometric_mean(values):

    values = np.asarray(values, dtype=float)

    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    return np.exp(np.mean(np.log(values)))


def make_gmean_label(value):

    if not np.isfinite(value):
        return ""

    return f"{value:.2f}"


# ============================================================
# Build data
# ============================================================
for comp in compressors:

    sub = cpu[
        cpu["compression_tool"] == comp
    ].copy()

    # Sequential
    sequential = sub[
        sub["RunType"] == "standard"
    ].copy()

    # Blocked
    block = sub[
        sub["RunType"] == "block"
    ].copy()

    # TDT
    tdt = sub[
        sub["RunType"] == "TDT"
    ].copy()

    # ========================================================
    # Compression throughput
    # ========================================================
    seq_ct = pd.to_numeric(
        sequential["CompressionThroughput"],
        errors="coerce"
    )

    seq_ct = seq_ct[
        seq_ct.notna() & (seq_ct > 0)
    ]

    block_ct = pd.to_numeric(
        block["CompressionThroughput"],
        errors="coerce"
    )

    block_ct = block_ct[
        block_ct.notna() & (block_ct > 0)
    ]

    tdt_ct = pd.to_numeric(
        tdt["CompressionThroughput"],
        errors="coerce"
    )

    tdt_ct = tdt_ct[
        tdt_ct.notna() & (tdt_ct > 0)
    ]

    # ========================================================
    # Decompression throughput
    # ========================================================
    seq_dt = pd.to_numeric(
        sequential["DecompressionThroughput"],
        errors="coerce"
    )

    seq_dt = seq_dt[
        seq_dt.notna() & (seq_dt > 0)
    ]

    block_dt = pd.to_numeric(
        block["DecompressionThroughput"],
        errors="coerce"
    )

    block_dt = block_dt[
        block_dt.notna() & (block_dt > 0)
    ]

    tdt_dt = pd.to_numeric(
        tdt["DecompressionThroughput"],
        errors="coerce"
    )

    tdt_dt = tdt_dt[
        tdt_dt.notna() & (tdt_dt > 0)
    ]

    # ========================================================
    # Store boxplot data
    # ========================================================
    ct_data.extend([
        seq_ct.values,
        block_ct.values,
        tdt_ct.values,
    ])

    dt_data.extend([
        seq_dt.values,
        block_dt.values,
        tdt_dt.values,
    ])

    # ========================================================
    # Positions
    # ========================================================
    standard_position = position
    block_position = position + within_gap
    tdt_position = position + 2 * within_gap

    positions.extend([
        standard_position,
        block_position,
        tdt_position,
    ])

    standard_positions.append(standard_position)
    block_positions.append(block_position)
    tdt_positions.append(tdt_position)

    # ========================================================
    # Colors
    # ========================================================
    box_colors.extend([
        colors[comp][0],
        colors[comp][1],
        colors[comp][2],
    ])

    # ========================================================
    # X-axis labels: short, horizontal
    # ========================================================
    x_labels.extend([
        "Seq",
        "Block",
        "TDT",
    ])

    name = display_names[comp]

    # ========================================================
    # Compute geometric means
    # ========================================================
    seq_ct_gmean = geometric_mean(seq_ct.values)
    block_ct_gmean = geometric_mean(block_ct.values)
    tdt_ct_gmean = geometric_mean(tdt_ct.values)

    seq_dt_gmean = geometric_mean(seq_dt.values)
    block_dt_gmean = geometric_mean(block_dt.values)
    tdt_dt_gmean = geometric_mean(tdt_dt.values)

    # ========================================================
    # Store geometric mean annotations
    # ========================================================
    ct_standard_labels.append(
        make_gmean_label(seq_ct_gmean)
    )

    ct_block_labels.append(
        make_gmean_label(block_ct_gmean)
    )

    ct_tdt_labels.append(
        make_gmean_label(tdt_ct_gmean)
    )

    dt_standard_labels.append(
        make_gmean_label(seq_dt_gmean)
    )

    dt_block_labels.append(
        make_gmean_label(block_dt_gmean)
    )

    dt_tdt_labels.append(
        make_gmean_label(tdt_dt_gmean)
    )

    # ========================================================
    # Print geometric mean values
    # ========================================================
    print(
        f"{name:8s} | "
        f"CT: Standard={seq_ct_gmean:.3f}, "
        f"Block={block_ct_gmean:.3f}, "
        f"TDT={tdt_ct_gmean:.3f}"
    )

    print(
        f"{'':8s} | "
        f"DT: Standard={seq_dt_gmean:.3f}, "
        f"Block={block_dt_gmean:.3f}, "
        f"TDT={tdt_dt_gmean:.3f}"
    )

    position += group_gap


# ============================================================
# Boxplot function
# ============================================================
def draw_boxplot(ax, data, ylabel):

    bp = ax.boxplot(
        data,
        positions=positions,
        widths=0.20,
        patch_artist=True,
        showfliers=False,

        medianprops={
            "color": "black",
            "linewidth": 1.1,
        },

        whiskerprops={
            "color": "black",
            "linewidth": 0.8,
        },

        capprops={
            "color": "black",
            "linewidth": 0.8,
        },

        boxprops={
            "edgecolor": "black",
            "linewidth": 0.8,
        },
    )

    for patch, color in zip(
        bp["boxes"],
        box_colors,
    ):
        patch.set_facecolor(color)

    ax.set_ylabel(ylabel)
    ax.set_yscale("log")

    ax.grid(
        axis="y",
        linestyle=":",
        linewidth=0.45,
        alpha=0.25,
    )

    ax.set_axisbelow(True)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.tick_params(
        axis="both",
        width=0.6,
        length=2.4,
        pad=1.5,
    )


# ============================================================
# Find visible upper whisker
# ============================================================
def visible_top(values):

    values = np.asarray(values, dtype=float)

    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    q1 = np.percentile(values, 25)
    q3 = np.percentile(values, 75)

    iqr = q3 - q1
    upper_fence = q3 + 1.5 * iqr

    visible_values = values[
        values <= upper_fence
    ]

    if len(visible_values) == 0:
        return q3

    return np.max(visible_values)


# ============================================================
# Add geometric mean annotations
# ============================================================
def add_gmean_annotations(
    ax,
    data,
    standard_labels,
    block_labels,
    tdt_labels,
):

    standard_data = data[0::3]
    block_data = data[1::3]
    tdt_data = data[2::3]

    label_groups = [
        (
            standard_positions,
            standard_data,
            standard_labels,
        ),
        (
            block_positions,
            block_data,
            block_labels,
        ),
        (
            tdt_positions,
            tdt_data,
            tdt_labels,
        ),
    ]

    for group_positions, group_data, group_labels in label_groups:

        for pos, values, label in zip(
            group_positions,
            group_data,
            group_labels,
        ):

            if label == "":
                continue

            y = visible_top(values)

            if not np.isfinite(y):
                continue

            ax.text(
                pos,
                y * 1.18,
                label,
                ha="center",
                va="bottom",
                fontsize=6.5,
                clip_on=False,
            )


# ============================================================
# Figure
# ============================================================
fig, axes = plt.subplots(
    2,
    1,
    figsize=(8.2, 4.3),
    sharex=True,
)

# Compression throughput
draw_boxplot(
    axes[0],
    ct_data,
    "CT (GB/s)",
)

# Decompression throughput
draw_boxplot(
    axes[1],
    dt_data,
    "DT (GB/s)",
)

# ============================================================
# Add geometric mean annotations
# ============================================================
add_gmean_annotations(
    axes[0],
    ct_data,
    ct_standard_labels,
    ct_block_labels,
    ct_tdt_labels,
)

add_gmean_annotations(
    axes[1],
    dt_data,
    dt_standard_labels,
    dt_block_labels,
    dt_tdt_labels,
)

# ============================================================
# X-axis labels: NO rotation
# ============================================================
axes[1].set_xticks(positions)

axes[1].set_xticklabels(
    x_labels,
    rotation=0,
    ha="center",
    fontsize=7,
)

axes[0].tick_params(
    axis="x",
    labelbottom=False,
    length=0,
)

# ============================================================
# X-axis limits
# ============================================================
for ax in axes:
    ax.set_xlim(
        min(positions) - 0.35,
        max(positions) + 0.35,
    )

# ============================================================
# Compressor legend: BOTTOM LEFT
# ============================================================
legend_handles = [
    Patch(
        facecolor=colors[comp][2],
        edgecolor="black",
        linewidth=0.5,
        label=display_names[comp],
    )
    for comp in compressors
]

# fig.legend(
#     handles=legend_handles,
#     loc="lower left",
#     bbox_to_anchor=(0.08, 0.01),
#     ncol=5,
#     frameon=False,
#     fontsize=7,
#     handlelength=1.3,
#     columnspacing=1.5,
# )
axes[1].legend(
    handles=legend_handles,
    loc="lower left",
    bbox_to_anchor=(0.02, 0.04),
    ncol=5,
    frameon=False,
    fontsize=7,
    handlelength=1.3,
    labelspacing=0.4,
)

# ============================================================
# Layout
# ============================================================
fig.subplots_adjust(
    left=0.08,
    right=0.995,
    bottom=0.16,
    top=0.98,
    hspace=0.10,
)

# ============================================================
# Save
# ============================================================
fig.savefig(
    OUTPUT_PNG,
    dpi=600,
    bbox_inches="tight",
    pad_inches=0.02,
)

fig.savefig(
    OUTPUT_PDF,
    bbox_inches="tight",
    pad_inches=0.02,
)


import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ============================================================
# Input / Output
# ============================================================
CSV_PATH = "/home/jamalids/Documents/Sep6-1/taco/final-3.csv"

OUTPUT_PNG = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.png"
OUTPUT_PDF = "/home/jamalids/Documents/tdt-ct-dt-gmean-values1.pdf"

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
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ============================================================
# Compressors and colors
# ============================================================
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

# One color per compressor
colors = {
    "zstd":   "#2171b5",
    "snappy": "#7b5aa6",
    "lz4":    "#e53935",
    "zlib":   "#1eb6c1",
    "bzip":   "#2ca02c",
}

# ============================================================
# Load data
# ============================================================
df = pd.read_csv(CSV_PATH)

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

cpu = df[
    df["compression_tool"].isin(compressors)
].copy()

# ============================================================
# Helpers
# ============================================================
def clean_values(data):
    values = pd.to_numeric(data, errors="coerce")
    return values[
        values.notna() & (values > 0)
    ].to_numpy(dtype=float)


def geometric_mean(values):
    values = np.asarray(values, dtype=float)
    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    return np.exp(np.mean(np.log(values)))


def visible_top(values):
    values = np.asarray(values, dtype=float)
    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    q1 = np.percentile(values, 25)
    q3 = np.percentile(values, 75)
    upper_fence = q3 + 1.5 * (q3 - q1)

    visible_values = values[
        values <= upper_fence
    ]

    if len(visible_values) == 0:
        return q3

    return np.max(visible_values)


# ============================================================
# Build data
# ============================================================
ct_data = []
dt_data = []

positions = []
box_colors = []
x_labels = []

# Position of Block, the center of each compressor group
group_centers = []

within_gap = 0.28
group_gap = 1.48

for i, comp in enumerate(compressors):

    sub = cpu[
        cpu["compression_tool"] == comp
    ]

    base_position = i * group_gap

    group_positions = [
        base_position,
        base_position + within_gap,
        base_position + 2 * within_gap,
    ]

    positions.extend(group_positions)

    # Block is the central box
    group_centers.append(group_positions[1])

    x_labels.extend([
        "Base",
        "Block",
        "TDT",
    ])

    box_colors.extend([
        colors[comp],
        colors[comp],
        colors[comp],
    ])

    for run_type in ["standard", "block", "TDT"]:

        subset = sub[
            sub["RunType"] == run_type
        ]

        ct_data.append(
            clean_values(subset["CompressionThroughput"])
        )

        dt_data.append(
            clean_values(subset["DecompressionThroughput"])
        )

# ============================================================
# Plot function
# ============================================================
def draw_boxplot(ax, data, ylabel):

    # Matplotlib boxplot requires nonempty datasets.
    # Preserve positions while handling missing combinations.
    valid_indices = [
        i for i, values in enumerate(data)
        if len(values) > 0
    ]

    if valid_indices:
        valid_data = [data[i] for i in valid_indices]
        valid_positions = [positions[i] for i in valid_indices]

        bp = ax.boxplot(
            valid_data,
            positions=valid_positions,
            widths=0.20,
            patch_artist=True,
            showfliers=False,

            medianprops={
                "color": "black",
                "linewidth": 1.1,
            },

            whiskerprops={
                "color": "black",
                "linewidth": 0.8,
            },

            capprops={
                "color": "black",
                "linewidth": 0.8,
            },

            boxprops={
                "edgecolor": "black",
                "linewidth": 0.8,
            },
        )

        for patch, i in zip(bp["boxes"], valid_indices):
            patch.set_facecolor(box_colors[i])

    ax.set_ylabel(ylabel)
    ax.set_yscale("log")

    ax.grid(
        axis="y",
        linestyle=":",
        linewidth=0.45,
        alpha=0.25,
    )

    ax.set_axisbelow(True)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.tick_params(
        axis="both",
        width=0.6,
        length=2.4,
        pad=1.5,
    )


# ============================================================
# Geometric mean annotations
# ============================================================
def add_gmean_annotations(ax, data):

    for pos, values in zip(positions, data):

        gmean = geometric_mean(values)

        if not np.isfinite(gmean):
            continue

        y = visible_top(values)

        if not np.isfinite(y):
            continue

        ax.text(
            pos,
            y * 1.18,
            f"{gmean:.2f}",
            ha="center",
            va="bottom",
            fontsize=6.5,
            clip_on=False,
        )


# ============================================================
# Figure: CT and DT
# ============================================================
fig, axes = plt.subplots(
    2,
    1,
    figsize=(8.2, 4.3),
    sharex=True,
)

draw_boxplot(
    axes[0],
    ct_data,
    "CT (GB/s)",
)

draw_boxplot(
    axes[1],
    dt_data,
    "DT (GB/s)",
)

add_gmean_annotations(axes[0], ct_data)
add_gmean_annotations(axes[1], dt_data)

# ============================================================
# X-axis labels
# ============================================================
axes[1].set_xticks(positions)

axes[1].set_xticklabels(
    x_labels,
    rotation=0,
    ha="center",
    fontsize=7,
)

axes[0].tick_params(
    axis="x",
    labelbottom=False,
    length=0,
)

for ax in axes:
    ax.set_xlim(
        min(positions) - 0.35,
        max(positions) + 0.35,
    )

# ============================================================
# Compressor labels BELOW the X-axis
# Aligned with "Block" of each group
# ============================================================
# for comp, center in zip(compressors, group_centers):
#
#     axes[1].annotate(
#         display_names[comp],
#         xy=(center, 0),
#         xycoords=axes[1].get_xaxis_transform(),
#         xytext=(0, -25),
#         textcoords="offset points",
#         ha="center",
#         va="top",
#         fontsize=8,
#         fontweight="bold",
#         color=colors[comp],
#         annotation_clip=False,
#     )
# ============================================================
# Compressor names INSIDE DT plot
# Aligned with the Block of each group
# ============================================================
for comp, center in zip(compressors, group_centers):

    axes[1].text(
        center,
        0.04,
        display_names[comp],
        transform=axes[1].get_xaxis_transform(),
        ha="center",
        va="bottom",
        fontsize=8,
        fontweight="bold",
        color=colors[comp],
        clip_on=False,
    )
# ============================================================
# Print geometric means
# ============================================================
for i, comp in enumerate(compressors):

    start = 3 * i
    name = display_names[comp]

    ct_means = [
        geometric_mean(values)
        for values in ct_data[start:start + 3]
    ]

    dt_means = [
        geometric_mean(values)
        for values in dt_data[start:start + 3]
    ]

    print(
        f"{name:8s} | CT: "
        f"Seq={ct_means[0]:.3f}, "
        f"Block={ct_means[1]:.3f}, "
        f"TDT={ct_means[2]:.3f}"
    )

    print(
        f"{'':8s} | DT: "
        f"Seq={dt_means[0]:.3f}, "
        f"Block={dt_means[1]:.3f}, "
        f"TDT={dt_means[2]:.3f}"
    )

# ============================================================
# Layout
# ============================================================
fig.subplots_adjust(
    left=0.08,
    right=0.995,
    bottom=0.17,
    top=0.98,
    hspace=0.10,
)

# ============================================================
# Save
# ============================================================
fig.savefig(
    OUTPUT_PNG,
    dpi=600,
    bbox_inches="tight",
    pad_inches=0.02,
)

fig.savefig(
    OUTPUT_PDF,
    bbox_inches="tight",
    pad_inches=0.02,
)



print()
print("Saved:")
print(OUTPUT_PNG)
print(OUTPUT_PDF)


print()
print("Saved:")
print(OUTPUT_PNG)
print(OUTPUT_PDF)


