import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import matplotlib as mpl
from pathlib import Path
from scipy.stats import gmean

# ── VLDB font setup ────────────────────────────────────────────────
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

# ---------------------------------------------------------------
# 1.  READ + MERGE
# ---------------------------------------------------------------
files = {
    'lz4':    '/home/jamalids/Documents/Sep 6/all/lz4.csv',
    'snappy': '/home/jamalids/Documents/Sep 6/all/snappy.csv',
    'zlib':   '/home/jamalids/Documents/Sep 6/all/zlib.csv',
    'zstd':   '/home/jamalids/Documents/Sep 6/all/zstd_with_standard_parallel_from_new.csv',
    'bzip':   '/home/jamalids/Documents/Sep 6/all/bzip.csv',
    # 'FastLZ': '/mnt/c/Users/jamalids/Downloads/figs/results/fig7/fastlz.csv',
    # 'nvCOMP': '/mnt/c/Users/jamalids/Downloads/figs/results/fig7/nvcomp.csv'
}

dfs = []
for tool, path in files.items():
    df = pd.read_csv(path)
    df['compression_tool'] = tool
    dfs.append(df)

combined_df = pd.concat(dfs, ignore_index=True)

# ── Normalize RunType names ───────────────────────────────────────
combined_df['RunType'] = combined_df['RunType'].replace({
    "Chunked_TDT_Parallel":  "TDT",
    "Chunk-TDT_Parallel":    "TDT",
    "TDT_Chunk_Parallel":    "TDT",
    "Component":             "TDT",
    "Whole":                 "standard",
    "Full":                  "standard",
    "Standard(Non-blocking)": "standard",
    # keep parallel standard runs as a THIRD category
    "Standard-parallel(Non-blocking)": "standard_parallel"
})

combined_df.to_csv("/home/jamalids/Documents/Sep 6/all/combined_df.csv", index=False)

# ---------------------------------------------------------------
# 2.  PLOTTING
# ---------------------------------------------------------------
# Load combined dataset
csv_path = Path("/home/jamalids/Documents/Sep 6/all/combined_df.csv")
df = pd.read_csv(csv_path)

# Only include TDT, standard, and standard_parallel
df_filtered = df[df["RunType"].isin(["TDT", "standard", "standard_parallel"])]

# Define the base palette per tool
tool_colors = {
    'zstd':   '#1f77b4',
    'gzip':   '#ff7f0e',
    'lz4':    '#d62728',
    'FastLZ': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvCOMP': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a'
}

# Build final palette for (TDT / standard / parallel)
final_palette = {}
for tool, col in tool_colors.items():
    # TDT uses the base color
    final_palette[f"{tool} (TDT)"] = col
    # standard: medium shade
    light_palette = sns.light_palette(col, n_colors=6, input="hex")
    final_palette[f"{tool} (standard)"] = light_palette[3]
    # parallel: slightly different shade
    final_palette[f"{tool} (parallel)"] = light_palette[1]

# Grouping throughput data
grouped_tp = df_filtered.groupby(['compression_tool', 'RunType'])['CompressionThroughput'].apply(list)
grouped_dtp = df_filtered.groupby(['compression_tool', 'RunType'])['DecompressionThroughput'].apply(list)

def plot_log_throughput(grouped_data, metric_name, output_path):
    # fixed tool order on x-axis
    tool_order = ['zstd', 'snappy', 'lz4', 'zlib', 'bzip', 'nvCOMP']

    # offsets inside each tool group
    offset_within_tool = 0.4     # distance between standard / TDT / parallel
    offset_between_tools = 1.6   # distance between tools

    data = []
    positions = []
    colors = []
    labels = []

    current_pos = 1
    for tool in tool_order:
        std_key   = (tool, 'standard')
        tdt_key   = (tool, 'TDT')
        par_key   = (tool, 'standard_parallel')

        # standard (non-blocking)
        local_pos = current_pos
        if std_key in grouped_data:
            positions.append(local_pos)
            data.append(grouped_data[std_key])
            colors.append(final_palette.get(f"{tool} (standard)", 'lightgray'))
            labels.append(tool)   # e.g., "zstd"

        # TDT
        if tdt_key in grouped_data:
            positions.append(local_pos + offset_within_tool)
            data.append(grouped_data[tdt_key])
            colors.append(final_palette.get(f"{tool} (TDT)", 'lightgray'))
            labels.append(f"TDT+{tool}")   # e.g., "TDT+zstd"

        # parallel baseline (only exists for zstd in your data, but code is generic)
        if par_key in grouped_data:
            positions.append(local_pos + 2 * offset_within_tool)
            data.append(grouped_data[par_key])
            colors.append(final_palette.get(f"{tool} (parallel)", 'lightgray'))
            labels.append(f"{tool}-parallel")  # e.g., "zstd-parallel"

        current_pos += offset_between_tools

    fig, ax = plt.subplots(figsize=(6.8, 3))

    for pos, d, c in zip(positions, data, colors):
        ax.boxplot(
            [d], positions=[pos], widths=0.5, patch_artist=True,
            boxprops=dict(facecolor=c, color='black'),
            medianprops=dict(color='black'),
            whiskerprops=dict(color='black'),
            capprops=dict(color='black'),
            flierprops=dict(markerfacecolor='gray', marker='o', markersize=3,
                            linestyle='none', markeredgecolor='black')
        )

    ax.set_xticks(positions)
    ax.set_xticklabels(labels, rotation=45, ha='right')
    ax.set_ylabel(f"log({metric_name})", labelpad=6)
    ax.set_yscale("log")

    # clean frame
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.tight_layout(pad=0.5)
    fig.savefig(output_path.with_suffix(".pdf"), format='pdf', bbox_inches='tight')
    fig.savefig(output_path.with_suffix(".png"), dpi=300, bbox_inches='tight')
    plt.close(fig)

# Plot compression throughput
plot_log_throughput(grouped_tp, "CT", Path("/home/jamalids/Documents/Sep 6/all/compression_throughput_log"))

# Plot decompression throughput
plot_log_throughput(grouped_dtp, "DT", Path("/home/jamalids/Documents/Sep 6/all/decompression_throughput_log"))

print("✅ Log-scale compression and decompression throughput plots saved.")
