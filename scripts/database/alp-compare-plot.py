import pandas as pd
import matplotlib.pyplot as plt

# Load your final CSV file
#file_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip.csv"

#file_path = "/home/jamalids/Downloads/results/fully_matched_compression_data_Da.csv"
file_path ="/home/jamalids/Downloads/results/fully_matched_compression_fpzip_final_entropy.csv"
df = pd.read_csv(file_path)

# Calculate the absolute difference between StandardRatio and Ratio_Zstd
df['Diff_Standard_Zstd'] = (df['StandardRatio'] - df['Ratio_Zstd']).abs()

# Optionally filter datasets by difference (currently disabled)
# df = df[df['Diff_Standard_Zstd'] <= 10]

# Rename columns for clarity
rename_map = {
    'StandardRatio': 'Zstd',
    'DecomposedRatio_ColOrder': 'TDT-zstd',
    'Ratio_Gor': 'Gorilla',
    'Ratio_Ch': 'Chimp',
    'Ratio_Ch128': 'Chimp128',
    'Ratio_Patas': 'Patas',
    'Ratio_PDE': 'PDE',
    'Ratio_Elf': 'ELF',
    'Ratio_Alp': 'ALP',
    'Ratio_Zstd': 'Zstd_alp',
  #  'FPZIP':'FPZIP'
}
df = df.rename(columns=rename_map)

# Define y-axis columns after renaming
y_axis_cols = [
    'Zstd',
    'TDT-zstd',
    # 'Gorilla',
    # 'Chimp',
    # 'Chimp128',
    # 'Patas',
    # 'PDE',
    # 'ELF',
     'ALP',
    # 'Zstd_alp',
     'FPZIP'

]

# Use the correct dataset column name
dataset_col = 'Dataset_x' if 'Dataset_x' in df.columns else df.columns[0]

# Plot
plt.figure(figsize=(18, 9))
for col in y_axis_cols:
    if col in df.columns:
        plt.plot(df[dataset_col], df[col], marker='o', label=col)
#plt.yscale('log')
plt.xticks(rotation=90)
plt.ylabel("Compression Ratio")
plt.xlabel("Dataset")
plt.title("Compression Comparison Across Methods")
plt.legend()
plt.grid(True)
plt.tight_layout()

# Save the plot
plt.savefig('/home/jamalids/Downloads/results/alp-compare-plot_entropy1.png')
######################
# Dataset column
dataset_col = 'Dataset_x' if 'Dataset_x' in df.columns else df.columns[0]

# Determine dataset subsets
df['MaxRatio'] = df[y_axis_cols].max(axis=1)
df_low = df[df['MaxRatio'] <= 5]
df_high = df[df['MaxRatio'] > 5]

# Create subplots
fig, axes = plt.subplots(2, 1, figsize=(18, 10), sharex=False)

# Plot low-ratio datasets
for col in y_axis_cols:
    if col in df_low.columns:
        axes[0].plot(df_low[dataset_col], df_low[col], marker='o', label=col)
axes[0].set_title("Compression Ratios ≤ 5")
axes[0].set_ylabel("Ratio")
axes[0].legend()
axes[0].grid(True)
axes[0].tick_params(axis='x', rotation=90)
# Manually scale y-axis for better visibility
axes[0].set_ylim(0.8, 5.2)

# Plot high-ratio datasets
for col in y_axis_cols:
    if col in df_high.columns:
        axes[1].plot(df_high[dataset_col], df_high[col], marker='o', label=col)
axes[1].set_title("Compression Ratios > 5")
axes[1].set_ylabel("Ratio")
axes[1].set_xlabel("Dataset")
axes[1].legend()
axes[1].grid(True)
axes[1].tick_params(axis='x', rotation=90)
axes[1].set_yscale('log')
plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/results/alp-compare-split_entropy1.png')

