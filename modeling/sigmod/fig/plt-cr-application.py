import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from scipy.stats import gmean
import matplotlib as mpl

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

# === Load data ===
df = pd.read_csv("/home/jamalids/Documents/Sep 6/all/nwrge.csv")

# === Compute geometric mean of CompressionRatio grouped by RunType, Domain, and compression_tool ===
gmean_df = (
    df.groupby(['Domain', 'compression_tool', 'RunType'])['CompressionRatio']
    .agg(gmean)
    .reset_index()
    .rename(columns={'CompressionRatio': 'GeometricMeanCR'})
)

# === Color palette for tools ===
base_colors = {
    'zstd':   '#1f77b4',
    'snappy': '#6a3d9a',
    'lz4':    '#d62728',
    'zlib':   '#17becf',
    'bzip':   '#2ca02c',
   # 'nvCOMP': '#bcbd22',
}

# Create final_palette
final_palette = {}
for tool, base_color in base_colors.items():
    final_palette[f'TDT+{tool}'] = base_color
    final_palette[f'{tool}'] = sns.light_palette(base_color, n_colors=6, input="hex")[3]

# Modify Tool_RunType column as requested
def format_tool_label(row):
    return f'TDT+{row["compression_tool"]}' if row['RunType'] == 'TDT' else row["compression_tool"]

gmean_df['Tool_RunType'] = gmean_df.apply(format_tool_label, axis=1)

# Define order for hue (TDT+tool, tool)
tool_order = ['zstd', 'snappy', 'lz4', 'zlib', 'bzip']
hue_order = [f'TDT+{t}' for t in tool_order] + [t for t in tool_order]

# === PLOT ===
fig, ax = plt.subplots(figsize=(6.8, 3))  # VLDB preferred figure size

sns.barplot(
    data=gmean_df,
    x='Domain',
    y='GeometricMeanCR',
    hue='Tool_RunType',
    hue_order=hue_order,
    palette=final_palette,
    dodge=True,
    ax=ax
)

ax.set_ylabel("Geometric Mean CR", labelpad=4)
ax.set_xlabel("Application", labelpad=4)
ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha='right')

# Clean up spines
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)

# Legend
ax.legend(title="Compression Tool", bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False)

fig.tight_layout(pad=0.5)

# Save
fig.savefig('/home/jamalids/Documents/Sep 6/all/gmean-each.png', dpi=300, bbox_inches="tight")
fig.savefig('/home/jamalids/Documents/Sep 6/all/gmean-application.pdf', dpi=300, bbox_inches="tight")
plt.close(fig)

print("✅ Legend uses TDT+tool and tool only, ordered as requested.")
