import pandas as pd
import matplotlib.pyplot as plt
import numpy as np



# Define file paths and corresponding compression tool names
files = {
'nvcomp::GDeflate': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv',
 'nvcomp::zstd': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv',
 'nvcomp::lz4': '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv',
}

# Read and process each CSV
dfs = []
for comp_tool, path in files.items():
    df = pd.read_csv(path)
    # Add new column with the compression tool name
    df['compression_tool'] = comp_tool
    dfs.append(df)

# Combine all dataframes into one
combined_df = pd.concat(dfs, ignore_index=True)

# Print the DataFrame columns to check available metric columns
print("Columns in the combined DataFrame:", combined_df.columns)

# Replace Mode values:
# "Chunked_Decompose_Parallel" or "Chunk-decompose_Parallel" become "TDT"
# "Full" becomes "standard"
combined_df['Mode'] = combined_df['Mode'].replace({
    "Component(GDeflate)": "TDT",
    "Component(LZ4)": "TDT",
    "Component(Zstd)": "TDT",
    "Component":"TDT",
    "Whole(LZ4)":"standard",
    "Whole(Zstd)": "standard",
    "Chunked_parallel":"standard"
})

# Save the combined DataFrame to a CSV file
# combined_csv_path = "/mnt/c/Users/jamalids/Downloads/figs/combine-com-through/combine-all.csv/combine.csv"
# combined_df.to_csv(combined_csv_path, index=False)
# print(f"Combined CSV saved to: {combined_csv_path}")

# === 1. Load max_compression_throughput_pairs.csv and entropy results ===
df_pairs = combined_df
df_entropy =  pd.read_csv("/home/jamalids/Documents/Sep 6/gpu-f/DatasetId.csv")

# === 2. Merge them by DatasetName ===
df = pd.merge(df_pairs, df_entropy, on='Dataset', how='inner')
df.to_csv(("/home/jamalids/Documents/Sep 6/gpu-f/nwrge.csv"))