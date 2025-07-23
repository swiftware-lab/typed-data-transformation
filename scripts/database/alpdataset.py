import pandas as pd
import os

# Load the uploaded CSV file
file_path = "/home/jamalids/Documents/clustering_compression_results.csv"
df = pd.read_csv(file_path)

# Select the row with the highest DecomposedRatio_ColOrder for each Dataset
df_max_colorder = df.loc[df.groupby("Dataset")["DecomposedRatio_ColOrder"].idxmax()]

# Save the result to a new CSV file
output_path = "/home/jamalids/Documents/max_decomposed_ratio.csv"
df_max_colorder.to_csv(output_path, index=False)


