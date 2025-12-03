
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import gmean
import matplotlib as mpl
import seaborn as sns

import pandas as pd

import matplotlib as mpl



# ── VLDB font setup ────────────────────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 12,
    "axes.labelsize": 12,
    "xtick.labelsize": 12,
    "ytick.labelsize": 12,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ---------------------------------------------------------------
# 1.  READ + MERGE  (unchanged)
# ---------------------------------------------------------------
files = {

    'nvCOMP::lz4': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv',
   'nvCOMP::zstd': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv',
'nvCOMP::GDeflate': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv'
}

dfs = []
for tool, path in files.items():
    df = pd.read_csv(path)
    df['compression_tool'] = tool
    dfs.append(df)

combined_df = pd.concat(dfs, ignore_index=True)
combined_df['RunType'] = combined_df['Mode'].replace({
    "Chunked_TDT_Parallel": "TDT",
    "Chunk-TDT_Parallel":  "TDT",
    "Decompose_Chunk_Parallel":  "TDT",
    "Component":                 "TDT",
    "Whole":                     "standard",
    "Full":                      "standard",
    "Standard(Non-blocking)":          "standard"
})

entropy_df = pd.read_csv("/home/jamalids/Documents/Sep 6/gpu-f/DatasetId.csv")
df = pd.merge(combined_df, entropy_df, on='Dataset', how='inner')
combined_df.to_csv('/home/jamalids/Documents/Sep 6/gpu-f/combined_df.csv')


# ── Tool-specific colors ───────────────────────────────────────────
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

# ── Read and preprocess ────────────────────────────────────────────
df = pd.read_csv("/home/jamalids/Documents/Sep 6/gpu-f/combined_df.csv")

df['Mode'] = df['Mode'].replace({

    "Component(LZ4)":                 "TDT",
    "Component(GDeflate)":     "TDT",
    "Component(Zstd)":       "TDT",
    "Whole(Zstd)":                     "standard",
    "Whole(LZ4)":                     "standard",
    "Whole(GDeflate)":                     "standard"

})

# ───────────────────────────────────────────────────────────────────
# 📊 1. Plot: CRI (TDT vs Standard)
# ───────────────────────────────────────────────────────────────────
df_cri = df[df['Mode'].isin(['TDT', 'standard'])]
df_cri.to_csv("/home/jamalids/Documents/Sep 6/gpu-f/combined_df111.csv")
pivoted = df_cri.pivot_table(index=['Dataset', 'compression_tool'], columns='Mode', values='Ratio').dropna()
pivoted['CRI'] = (pivoted['TDT'] - pivoted['standard']) / pivoted['standard'] * 100
cri_per_tool = pivoted.reset_index().groupby('compression_tool')['CRI'].apply(list)

fig, ax = plt.subplots(figsize=(6.8, 2))
for i, (tool, values) in enumerate(cri_per_tool.items(), start=1):
    ax.boxplot([values], positions=[i], widths=0.36, patch_artist=True,
               boxprops=dict(facecolor=tool_colors.get(tool, 'lightgray'), color='black'),
               medianprops=dict(color='black'),
               whiskerprops=dict(color='black'),
               capprops=dict(color='black'),
               flierprops=dict(markerfacecolor='gray', marker='o', markersize=3,
                               linestyle='none', markeredgecolor='black'))

ax.set_xticks(range(1, len(cri_per_tool) + 1))
ax.set_xticklabels(cri_per_tool.index, rotation=45, ha='right')
ax.set_ylabel("CRI (%)", labelpad=6)
#ax.set_xlabel("Compression Tool", labelpad=6)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
#ax.grid(axis='y')
fig.tight_layout(pad=0.5)

fig.savefig("/home/jamalids/Documents/Sep 6/gpu-f/CRI_boxplot.pdf", format='pdf', bbox_inches='tight')
fig.savefig("/home/jamalids/Documents/Sep 6/gpu-f/CRI_boxplot.png", dpi=300, bbox_inches='tight')
plt.close(fig)

print("✅ CRI boxplot (TDT vs Standard) saved.")

#########################3

# Tool-specific colors
tool_colors = {
    'nvCOMP::zstd':   '#1f77b4',
    'gzip':   '#ff7f0e',
    'nvCOMP::lz4':    '#d62728',
    'FastLZ': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvCOMP::GDeflate': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a'
}

# Define final_palette with standard and TDT variants
final_palette = {}
for tool, col in tool_colors.items():
    final_palette[f'{tool} (standard)'] = sns.light_palette(col, n_colors=6, input="hex")[3]
    final_palette[f'{tool} (TDT)'] = col

# Group by (tool, Mode)
grouped_cr = df_cri .groupby(['compression_tool', 'Mode'])['Ratio'].apply(list)

tool_order = ['nvCOMP::zstd',  'nvCOMP::lz4', 'nvCOMP::GDeflate']

offset_between_tools = 1.2
offset_within_tool = 0.45

positions = []
data = []
colors = []
labels = []

current_pos = 1
for tool in tool_order:
    std_key = (tool, 'standard')
    tdt_key = (tool, 'TDT')

    if std_key in grouped_cr:
        positions.append(current_pos)
        data.append(grouped_cr[std_key])
        colors.append(final_palette.get(f"{tool} (standard)", 'lightgray'))
        labels.append(tool)

    if tdt_key in grouped_cr:
        positions.append(current_pos + offset_within_tool)
        data.append(grouped_cr[tdt_key])
        colors.append(final_palette.get(f"{tool} (TDT)", 'lightgray'))
        labels.append(f"TDT+{tool}")

    current_pos += offset_between_tools

# Create boxplot
fig, ax = plt.subplots(figsize=(6.8, 3))

for pos, vals, color in zip(positions, data, colors):
    ax.boxplot([vals], positions=[pos], widths=0.3, patch_artist=True,
               boxprops=dict(facecolor=color, color='black'),
               medianprops=dict(color='black'),
               whiskerprops=dict(color='black'),
               capprops=dict(color='black'),
               flierprops=dict(markerfacecolor='gray', marker='o', markersize=3,
                               linestyle='none', markeredgecolor='black'))

# Set x-axis
ax.set_xticks(positions)
ax.set_xticklabels(labels, rotation=25, ha='right')
ax.tick_params(axis='x', pad=0)


# Axis labels and style
ax.set_ylabel("Compression Ratio", labelpad=6)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.set_ylim(0.85, 3)  # crop y-axis range for better visibility
#ax.grid(axis='y')

fig.tight_layout(pad=0.5)

# Save
fig.savefig("/home/jamalids/Documents/Sep 6/gpu-f/CRI_boxplot_TDT_gpu1.pdf", format='pdf', bbox_inches='tight')
fig.savefig("/home/jamalids/Documents/Sep 6/gpu-f/CRI_boxplot_TDT_standard.png", dpi=300, bbox_inches='tight')
plt.close(fig)

print("✅ Paired standard & TDT boxplot saved with adjusted spacing and y-axis range.")
