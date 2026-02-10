# import pandas as pd
# import matplotlib.pyplot as plt
#
# path = "/home/jamalids/Documents/permutation_between_clusters.csv"
# df = pd.read_csv(path)
#
# # Compute ratios
# df["TDT_ratio"] = df["original size"] / df["decomposed zstd compressed size (B)"]
# df["Reordered_ratio"] = df["original size"] / df["reordered zstd compressed size (B)"]
#
# # Compute diff
# df["diff_pct"] = (df["Reordered_ratio"] - df["TDT_ratio"]) / df["TDT_ratio"] * 100
#
# # Plot
# plt.figure(figsize=(10,5))
# plt.bar(df["dataset name"], df["diff_pct"])
# plt.ylabel("Relative Difference (%)")
# plt.xticks(rotation=45, ha='right')
# plt.title("Effect of Cluster Reordering on Compression Ratio (TDT vs. Reordered Zstd)")
# plt.tight_layout()
# plt.savefig("/home/jamalids/Documents/reorder.png")
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

# Load the CSV that contains your reorder ratio for inter-cluster permutations
path = "/home/jamalids/Documents/permutation_between_clusters.csv"
df = pd.read_csv(path)

# Use your existing column
ratio_column = "reordered zstd compression ratio"   # <-- change this if your column name differs

# Prepare jittered scatter plot
datasets = df["dataset name"].unique()
x_positions = {ds: i for i, ds in enumerate(datasets)}

x_vals, y_vals = [], []
for _, row in df.iterrows():
    ds = row["dataset name"]
    base_x = x_positions[ds]

    # Jitter to avoid overlapping dots
    jitter = (np.random.rand() - 0.5) * 0.25

    x_vals.append(base_x + jitter)
    y_vals.append(row[ratio_column])

plt.figure(figsize=(12,5))
plt.scatter(x_vals, y_vals, s=40, color="orange")

plt.xticks(range(len(datasets)), datasets, rotation=45, ha='right')
plt.ylabel("Reordered zstd compression ratio")
plt.title("Impact of Inter-Cluster Permutations on Reordered zstd Compression Ratio")
plt.grid(axis='y', linestyle='--', alpha=0.4)
plt.tight_layout()
plt.savefig("/home/jamalids/Documents/reorder1.png")
