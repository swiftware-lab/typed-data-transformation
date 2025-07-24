import pandas as pd

# Load compression results
compression_path = "/home/jamalids/Downloads/results/fully_matched_compression_data.csv"
df = pd.read_csv(compression_path)

# Load entropy file
entropy_path = "/home/jamalids/Downloads/results/entropy_float64.csv"
entropy_df = pd.read_csv(entropy_path)

# Normalize names for join
df['StandardName'] = df['Dataset'].str.lower().str.replace("_", "-").str.replace("__f", "").str.replace("-f", "").str.strip()
entropy_df['StandardName'] = entropy_df['StandardName'].str.strip().str.lower()

# Merge
df_merged = pd.merge(df, entropy_df[['StandardName', 'Entropy']], on='StandardName', how='left')

# Conditions
cond1 = df_merged['Ratio_Zstd'] < df_merged['Ratio_Alp']
cond2 = df_merged['DecomposedRatio_ColOrder'] < df_merged['Ratio_Alp']

# Results
count1 = cond1.sum()
count2 = cond2.sum()

print("Zstd < ALP count:", count1)
print("TDT-Zstd < ALP count:", count2)

# Optional: Show datasets and entropy
print("\nDatasets where Zstd < ALP:")
print(df_merged[cond1][['Dataset', 'Ratio_Zstd', 'Ratio_Alp', 'Entropy']])

print("\nDatasets where TDT-Zstd < ALP:")
print(df_merged[cond2][['Dataset', 'DecomposedRatio_ColOrder', 'Ratio_Alp', 'Entropy']])
