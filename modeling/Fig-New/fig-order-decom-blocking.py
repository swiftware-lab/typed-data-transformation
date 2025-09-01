import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from scipy.stats import gmean

# VLDB‐style fonts and plot settings
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 10,
    "axes.labelsize": 11,
    "xtick.labelsize": 11,
    "ytick.labelsize": 10,
    "legend.fontsize": 9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# 1) Load combined CSV
df = pd.read_csv(r"C:\Users\jamalids\Downloads\figs\results\result-throughput\combine-all.csv")

# 2) Compute geometric means per (compression_tool, RunType)
grouped = df.groupby(['compression_tool', 'RunType'])
gmean_df = grouped.agg({
    'CompressionThroughput': lambda x: gmean(x[x > 0]),
    'DecompressionThroughput': lambda x: gmean(x[x > 0])
}).reset_index()

# 3) Rename RunType values for readability
gmean_df['RunType'] = gmean_df['RunType'].replace({
    'Full': 'standard',
    'full': 'standard',
    'Chunked_Decompose_Parallel': 'first Block then decompose',
    'Decompose_Chunk_Parallel': 'first decompose then Block'
})

# 4) Pivot so that each RunType becomes a separate column
pivot_df = gmean_df.pivot(
    index='compression_tool',
    columns='RunType',
    values=['CompressionThroughput', 'DecompressionThroughput']
)

# 5) Plot geometric‐mean bars side by side (compression vs. decompression)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.2, 2.8), sharex=True)
bar_width = 0.25
x = np.arange(len(pivot_df.index))

# 5a) Compression Throughput panel
for i, runtype in enumerate(pivot_df['CompressionThroughput'].columns):
    ax1.bar(
        x + i * bar_width,
        pivot_df['CompressionThroughput'][runtype],
        width=bar_width,
        label=runtype
    )
ax1.set_ylabel("GMean\nCompression Throughput")
#ax1.set_title("Geometric Mean Compression Throughput")

# 5b) Decompression Throughput panel
for i, runtype in enumerate(pivot_df['DecompressionThroughput'].columns):
    ax2.bar(
        x + i * bar_width,
        pivot_df['DecompressionThroughput'][runtype],
        width=bar_width,
        label=runtype
    )
ax2.set_ylabel("GMean\nDecompression Throughput")
#ax2.set_title("Geometric Mean Decompression Throughput")

# 6) X‐axis: compression tools, with custom label mapping
tool_mapping = {
    "Bzip": "bzip",
    "Snappy": "snappy",
    "Zstd": "zstd",
    "Zlib": "zlib"
}
xticks = x + bar_width
orig_tools = pivot_df.index.tolist()
mapped_labels = [tool_mapping.get(tool, tool) for tool in orig_tools]

ax2.set_xticks(xticks)
ax2.set_xticklabels(mapped_labels, rotation=45, ha='right')

# 7) Add legends
ax1.legend(ncol=1)
ax2.legend(ncol=1)

plt.tight_layout()
plt.savefig(r"C:\Users\jamalids\Downloads\Throughput-geomean.pdf", bbox_inches='tight')
plt.close(fig)
