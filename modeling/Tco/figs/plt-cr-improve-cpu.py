import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
import seaborn as sns

# ============================================================
# Paths
# ============================================================
CSV = "/home/jamalids/Documents/Sep6-1/taco/final_new.csv"
OUT_PNG = "/home/jamalids/Documents/Sep6-1/taco/cr/CPU_TDT_standard_CR_no_outliers.png"
OUT_PDF = "/home/jamalids/Documents/Sep6-1/taco/cr/CPU_TDT_standard_CR_no_outliers.pdf"

# ============================================================
# VLDB font setup
# ============================================================
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ============================================================
# Tool-specific colors
# ============================================================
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

# ============================================================
# Define final_palette with standard and TDT variants
# ============================================================
final_palette = {}
for tool, col in tool_colors.items():
    final_palette[f'{tool} (standard)'] = sns.light_palette(
        col, n_colors=6, input="hex"
    )[3]
    final_palette[f'{tool} (TDT)'] = col

# ============================================================
# Load data
# ============================================================
df = pd.read_csv(CSV)

# ============================================================
# Only CPU compressors, only standard and TDT
# ============================================================
cpu_tools = ['zstd', 'snappy', 'lz4', 'zlib', 'bzip']

df = df[
    (df['compression_tool'].isin(cpu_tools)) &
    (df['RunType'].isin(['TDT', 'standard']))
].copy()

# ============================================================
# Group by (tool, RunType)
# ============================================================
grouped_cr = (
    df.groupby(['compression_tool', 'RunType'])['CompressionRatio']
    .apply(list)
)

tool_order = ['zstd', 'snappy', 'lz4', 'zlib', 'bzip']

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

# ============================================================
# Plot
# ============================================================
fig, ax = plt.subplots(figsize=(6.8, 3))

for pos, vals, color in zip(positions, data, colors):
    ax.boxplot(
        [vals],
        positions=[pos],
        widths=0.4,
        patch_artist=True,
        showfliers=False,   # <- remove outliers
        boxprops=dict(facecolor=color, color='black'),
        medianprops=dict(color='black'),
        whiskerprops=dict(color='black'),
        capprops=dict(color='black')
    )

# ============================================================
# Axis
# ============================================================
ax.set_xticks(positions)
ax.set_xticklabels(labels, rotation=45, ha='right')
ax.set_ylabel("Compression Ratio", labelpad=6)

ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)

fig.tight_layout(pad=0.5)

# ============================================================
# Save
# ============================================================
fig.savefig(OUT_PNG, dpi=300, bbox_inches='tight')
fig.savefig(OUT_PDF, format='pdf', bbox_inches='tight')



print("Saved:")
print(OUT_PNG)
print(OUT_PDF)