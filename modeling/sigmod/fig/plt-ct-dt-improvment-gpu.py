# import pandas as pd
# import matplotlib.pyplot as plt
# import seaborn as sns
# import matplotlib as mpl
# from scipy.stats import gmean
# import numpy as np
# import pandas as pd
# import matplotlib.pyplot as plt
# import seaborn as sns
# import matplotlib as mpl
# from pathlib import Path
# from scipy.stats import gmean
# # ── VLDB font setup ────────────────────────────────────────────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 14,
#     "axes.labelsize": 14,
#     "xtick.labelsize": 14,
#     "ytick.labelsize": 14,
#     "legend.fontsize": 14,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ---------------------------------------------------------------
# # 1.  READ + MERGE
# # ---------------------------------------------------------------
# files = {
#
#     'nvCOMP::lz4': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv',
#    'nvCOMP::zstd': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv',
# 'nvCOMP::GDeflate': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv'
# }
#
#
# dfs = []
# for tool, path in files.items():
#     df = pd.read_csv(path)
#     df['compression_tool'] = tool
#     dfs.append(df)
#
# combined_df = pd.concat(dfs, ignore_index=True)
# combined_df['Mode'] = combined_df['Mode'].replace({
#
#     "Component(LZ4)":                 "TDT",
#     "Component(GDeflate)":     "TDT",
#     "Component(Zstd)":       "TDT",
#     "Whole(Zstd)":                     "standard",
#     "Whole(LZ4)":                     "standard",
#     "Whole(GDeflate)":                     "standard"
#
# })
#
# combined_df.to_csv("/home/jamalids/Documents/Sep 6/gpu-f/combined_df.csv")
#
#
#
# df = combined_df
#
# # Only include TDT and standard
# df_filtered = df[df["Mode"].isin(["TDT", "standard"])]
#
# # Define the final palette
# tool_colors = {
#     'nvCOMP::zstd':   '#1f77b4',
#     'gzip':   '#ff7f0e',
#     'nvCOMP::lz4':    '#d62728',
#     'FastLZ': '#9467bd',
#     'huffman':'#8c564b',
#     'fpzip':  '#e377c2',
#     'xor':    '#7f7f7f',
#     'nvCOMP::GDeflate': '#bcbd22',
#     'bzip':   '#2ca02c',
#     'zlib':   '#17becf',
#     'snappy': '#6a3d9a'
# }
#
# final_palette = {}
# for tool, col in tool_colors.items():
#     final_palette[f"{tool} (TDT)"] = col
#     final_palette[f"{tool} (standard)"] = sns.light_palette(col, n_colors=6, input="hex")[3]
#
# # Grouping throughput data
# grouped_tp = df_filtered.groupby(['compression_tool', 'Mode'])['CompThroughput'].apply(list)
# grouped_dtp = df_filtered.groupby(['compression_tool', 'Mode'])['DecompThroughput'].apply(list)
#
# def plot_log_throughput(grouped_data, metric_name, output_path):
#     tool_order = ['nvCOMP::zstd',  'nvCOMP::lz4', 'nvCOMP::GDeflate']
#     offset_within_tool = 0.5
#     offset_between_tools = 1.3
#
#     data = []
#     positions = []
#     colors = []
#     labels = []
#
#     current_pos = 1
#     for tool in tool_order:
#         std_key = (tool, 'standard')
#         tdt_key = (tool, 'TDT')
#
#         if std_key in grouped_data:
#             positions.append(current_pos)
#             data.append(grouped_data[std_key])
#             colors.append(final_palette.get(f"{tool} (standard)", 'lightgray'))
#             labels.append(tool)
#
#         if tdt_key in grouped_data:
#             positions.append(current_pos + offset_within_tool)
#             data.append(grouped_data[tdt_key])
#             colors.append(final_palette.get(f"{tool} (TDT)", 'lightgray'))
#             labels.append(f"TDT+{tool}")
#
#         current_pos += offset_between_tools
#
#     fig, ax = plt.subplots(figsize=(6.8, 6))
#     #fig, ax = plt.subplots(figsize=(4, 2))
#     for i, (pos, d, c) in enumerate(zip(positions, data, colors)):
#         ax.boxplot([d], positions=[pos], widths=0.4, patch_artist=True,
#                    boxprops=dict(facecolor=c, color='black'),
#                    medianprops=dict(color='black'),
#                    whiskerprops=dict(color='black'),
#                    capprops=dict(color='black'),
#                    flierprops=dict(markerfacecolor='gray', marker='o', markersize=3,
#                                    linestyle='none', markeredgecolor='black'))
#
#     ax.set_xticks(positions)
#     ax.set_xticklabels(labels, rotation=45, ha='right')
#     ax.set_ylabel(f"({metric_name})", labelpad=6)
#     ax.set_yscale("log")
#     ax.spines['top'].set_visible(False)
#     ax.spines['right'].set_visible(False)
#
#     fig.tight_layout(pad=0.5)
#     fig.savefig(output_path.with_suffix(".pdf"), format='pdf', bbox_inches='tight')
#     fig.savefig(output_path.with_suffix(".png"), dpi=300, bbox_inches='tight')
#     plt.close(fig)
# # Plot compression throughput
# plot_log_throughput(grouped_tp, "CT", Path("/home/jamalids/Documents/Sep 6/gpu-f/compression_throughput_log"))
#
# # Plot decompression throughput
# plot_log_throughput(grouped_dtp, "DT", Path("/home/jamalids/Documents/Sep 6/gpu-f/decompression_throughput_log"))
#
# "✅ Log-scale compression and decompression throughput plots saved."
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import matplotlib as mpl
from pathlib import Path

# ── VLDB font setup ────────────────────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 16,
    "axes.labelsize": 16,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "legend.fontsize": 16,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ---------------------------------------------------------------
# 1) READ + MERGE
# ---------------------------------------------------------------
files = {
    "nvCOMP::lz4":      "/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv",
    "nvCOMP::zstd":     "/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv",
    "nvCOMP::GDeflate": "/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv",
}

dfs = []
for tool, path in files.items():
    df = pd.read_csv(path)
    df["compression_tool"] = tool
    dfs.append(df)

combined_df = pd.concat(dfs, ignore_index=True)

# Normalize Mode names
combined_df["Mode"] = combined_df["Mode"].replace({
    "Component(LZ4)":      "TDT",
    "Component(GDeflate)": "TDT",
    "Component(Zstd)":     "TDT",
    "Whole(Zstd)":         "standard",
    "Whole(LZ4)":          "standard",
    "Whole(GDeflate)":     "standard",
})

# (Optional) persist combined CSV
combined_out = Path("/home/jamalids/Documents/Sep 6/gpu-f/combined_df.csv")
combined_df.to_csv(combined_out, index=False)

# ---------------------------------------------------------------
# 2) FILTER + PALETTE
# ---------------------------------------------------------------
df = combined_df
df_filtered = df[df["Mode"].isin(["TDT", "standard"])]

tool_colors = {
    "nvCOMP::zstd":     "#1f77b4",
    "gzip":             "#ff7f0e",
    "nvCOMP::lz4":      "#d62728",
    "FastLZ":           "#9467bd",
    "huffman":          "#8c564b",
    "fpzip":            "#e377c2",
    "xor":              "#7f7f7f",
    "nvCOMP::GDeflate": "#bcbd22",
    "bzip":             "#2ca02c",
    "zlib":             "#17becf",
    "snappy":           "#6a3d9a",
}

final_palette = {}
for tool, col in tool_colors.items():
    final_palette[f"{tool} (TDT)"] = col
    # a lighter shade for "standard"
    final_palette[f"{tool} (standard)"] = sns.light_palette(col, n_colors=6, input="hex")[3]

# Grouped lists for boxplots
grouped_tp = df_filtered.groupby(["compression_tool", "Mode"])["CompThroughput"].apply(list)
grouped_dtp = df_filtered.groupby(["compression_tool", "Mode"])["DecompThroughput"].apply(list)

# ---------------------------------------------------------------
# 3) PLOTTER
# ---------------------------------------------------------------
def plot_log_throughput(grouped_data, metric_label, output_path: Path):
    """
    Draws paired boxplots (standard vs TDT) for each tool on a log y-axis.

    Args:
        grouped_data: Series indexed by (compression_tool, Mode) with list-of-values
        metric_label: Full y-axis label, e.g., "Compression Throughput (GiB/s)"
        output_path:  Path (without suffix) to save as .pdf and .png
    """
    tool_order = ["nvCOMP::zstd", "nvCOMP::lz4", "nvCOMP::GDeflate"]
    offset_within_tool = 0.5
    offset_between_tools = 1.3

    data = []
    positions = []
    colors = []
    labels = []

    current_pos = 1.0
    for tool in tool_order:
        std_key = (tool, "standard")
        tdt_key = (tool, "TDT")

        if std_key in grouped_data:
            positions.append(current_pos)
            data.append(grouped_data[std_key])
            colors.append(final_palette.get(f"{tool} (standard)", "lightgray"))
            labels.append(tool)

        if tdt_key in grouped_data:
            positions.append(current_pos + offset_within_tool)
            data.append(grouped_data[tdt_key])
            colors.append(final_palette.get(f"{tool} (TDT)", "lightgray"))
            labels.append(f"TDT+{tool}")

        current_pos += offset_between_tools

    fig, ax = plt.subplots(figsize=(6.8, 6))
    for pos, values, c in zip(positions, data, colors):
        ax.boxplot(
            [values],
            positions=[pos],
            widths=0.4,
            patch_artist=True,
            boxprops=dict(facecolor=c, color="black"),
            medianprops=dict(color="black"),
            whiskerprops=dict(color="black"),
            capprops=dict(color="black"),
            flierprops=dict(markerfacecolor="gray", marker="o", markersize=3,
                            linestyle="none", markeredgecolor="black"),
        )

    ax.set_xticks(positions)
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_ylabel(metric_label, labelpad=6)
    ax.set_yscale("log")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.tight_layout(pad=0.5)
    fig.savefig(output_path.with_suffix(".pdf"), format="pdf", bbox_inches="tight")
    fig.savefig(output_path.with_suffix(".png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

# ---------------------------------------------------------------
# 4) CREATE PLOTS
# ---------------------------------------------------------------
plot_log_throughput(
    grouped_tp,
    "Compression Throughput",
    Path("/home/jamalids/Documents/Sep 6/gpu-f/compression_throughput_gpu1"),
)

plot_log_throughput(
    grouped_dtp,
    "Decompression Throughput",
    Path("/home/jamalids/Documents/Sep 6/gpu-f/decompression_throughput_gpu1"),
)

print("✅ Log-scale compression and decompression throughput plots saved.")
