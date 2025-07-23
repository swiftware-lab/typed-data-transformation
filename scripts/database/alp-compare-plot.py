import pandas as pd
import matplotlib.pyplot as plt

# Load your final CSV file
file_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip.csv"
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
    'FPZIP':'FPZIP'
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
     'Zstd_alp',
     'FPZIP'

]

# Use the correct dataset column name
dataset_col = 'Dataset_x' if 'Dataset_x' in df.columns else df.columns[0]

# Plot
plt.figure(figsize=(18, 9))
for col in y_axis_cols:
    if col in df.columns:
        plt.plot(df[dataset_col], df[col], marker='o', label=col)

plt.xticks(rotation=90)
plt.ylabel("Compression/Decompression Ratio")
plt.xlabel("Dataset")
plt.title("Compression Comparison Across Methods")
plt.legend()
plt.grid(True)
plt.tight_layout()

# Save the plot
plt.savefig('/home/jamalids/Downloads/results/alp-compare-plot2.png')
