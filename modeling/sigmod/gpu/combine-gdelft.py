import os
import re
import pandas as pd
import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt

# =========================
# 0) Config
# =========================
INPUT_DIRS = ['/home/jamalids/Documents/Sep 6/gpu-f/gdelft-gpu1']   # folders containing your per-dataset CSVs
ALL_OUT = '/home/jamalids/Documents/Sep 6/gpu-f/gdelft-gpu1/combined_all_data.csv'
MEDIAN_OUT = '/home/jamalids/Documents/Sep 6/gpu-f/gdelft-gpu1/combined_median_rows.csv'
PLOT_BASE = '/home/jamalids/Documents/Sep 6/gpu-f/gdelft-gpu1/gpu'  # saves {gpu}.pdf and {gpu}.png

# =========================
# 1) Load & combine
# =========================
dfs = []
for d in INPUT_DIRS:
    if not os.path.isdir(d):
        print(f"Warning: not a directory: {d}")
        continue
    for fname in os.listdir(d):
        if fname.endswith('.csv'):
            path = os.path.join(d, fname)
            try:
                df = pd.read_csv(path, sep=',')
                df.fillna(0, inplace=True)

                # Normalize dataset name column
                if 'DatasetName' not in df.columns and 'dataset' in df.columns:
                    df = df.rename(columns={'dataset': 'DatasetName'})
                if 'DatasetName' not in df.columns:
                    df['DatasetName'] = os.path.basename(path).replace('.csv', '')

                # Some of your downstream code expects 'Dataset'
                if 'Dataset' not in df.columns:
                    df['Dataset'] = df['DatasetName']

                dfs.append(df)
            except Exception as e:
                print(f"Error reading {path}: {e}")

if not dfs:
    raise SystemExit("No CSV files were processed. Check INPUT_DIRS.")

combined = pd.concat(dfs, ignore_index=True)
combined.fillna(0, inplace=True)
if 'Index' in combined.columns:
    combined = combined.drop(columns=['Index'])

print("Columns in combined:", combined.columns.tolist())
combined.to_csv(ALL_OUT, index=False)
print(f"✅ Combined CSV saved to: {ALL_OUT}")

# =========================
# 2) Median aggregation
# =========================
required_cols = ['Dataset', 'Mode', 'Config', 'CompThroughput', 'DecompThroughput', 'Ratio']
missing = [c for c in required_cols if c not in combined.columns]
if missing:
    raise SystemExit(f"Missing columns in combined: {missing}")

group_cols = ['Dataset', 'Mode', 'Config']
median_df = combined.groupby(group_cols, as_index=False).median(numeric_only=True)
median_df.to_csv(MEDIAN_OUT, index=False)
print(f"✅ Median-aggregated CSV saved to: {MEDIAN_OUT}")

# =========================
# 3) Build pivot for Whole vs Component(GDeflate), compute ratio
# =========================
# We’ll plot per DatasetName; ensure it exists
median_df['DatasetName'] = median_df.get('DatasetName', median_df['Dataset'])
pairs = median_df.groupby(['DatasetName', 'Mode'], as_index=False).mean(numeric_only=True)

pivot = pairs.pivot(index='DatasetName', columns='Mode', values='Ratio')
# Keep only rows that have both Whole(GDeflate) and Component(GDeflate)
for needed in ['Whole(GDeflate)', 'Component(GDeflate)']:
    if needed not in pivot.columns:
        raise SystemExit(f"Cannot plot: missing Mode='{needed}' in your data.")
pivot = pivot.dropna(subset=['Whole(GDeflate)', 'Component(GDeflate)'])

# Make a stable order and assign DatasetID = D1, D2, ...
pivot = pivot.sort_index().reset_index()
pivot['DatasetID'] = [f"D{i+1}" for i in range(len(pivot))]

# Ratio we want to plot: TDT/Standard = Component(GDeflate) / Whole(GDeflate)
pivot['TDT_over_Whole'] = pivot['Component(GDeflate)'] / pivot['Whole(GDeflate)']

# =========================
# 4) Plot
# =========================
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman", "Times", "Latin Modern Roman"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, ax = plt.subplots(figsize=(6.8, 3))
bars = ax.bar(pivot["DatasetID"], pivot["TDT_over_Whole"])  # default color (no specific color)

ax.set_ylabel("TDT / Standard CR (nvCOMP)")
ax.axhline(y=1.0, linestyle='--', linewidth=1)

# Ticks (sparser if many datasets)
if len(pivot) > 40:
    step = max(1, len(pivot)//40)
    ticks = pivot["DatasetID"][::step]
    ax.set_xticks(ticks)
    ax.set_xticklabels(ticks, rotation=45)
else:
    ax.set_xticks(pivot["DatasetID"])
    ax.set_xticklabels(pivot["DatasetID"], rotation=45)

ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout(pad=0.5)

fig.savefig(f"{PLOT_BASE}.pdf", bbox_inches="tight", dpi=300)
fig.savefig(f"{PLOT_BASE}.png", bbox_inches="tight", dpi=300)
plt.close(fig)

print(f"✅ Plot saved to: {PLOT_BASE}.pdf and {PLOT_BASE}.png")
