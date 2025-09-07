import pandas as pd

# Load your CSV
#csv_path = "/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/tsv/clustering_compression_full.csv"  # adjust path if needed
csv_path = "/home/jamalids/Documents/Sep 6/elf/dataset/clustering_compression_full.csv"
df = pd.read_csv(csv_path)

# Pick the row with the maximum DecomposedRatio_ColOrder per dataset
df_max = df.loc[df.groupby("Dataset")["DecomposedRatio_ColOrder"].idxmax()].reset_index(drop=True)

# Save to a new CSV
out_path = "/home/jamalids/Documents/Sep 6/elf/dataset/max_DecomposedRatio_ColOrder.csv"
df_max.to_csv(out_path, index=False)

print(f"Saved {len(df_max)} rows to {out_path}")
