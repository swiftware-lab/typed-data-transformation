import pandas as pd
import numpy as np

# ==== CONFIG ====
CPU_FREQ = 2.5e9  # Hz (Intel i7-13700 base frequency)
INPUT_FILE = "/home/jamalids/Documents/alp-fork/ALP/benchmarks/your_own_dataset_result.csv"
OUTPUT_FILE = "/home/jamalids/Documents/alp_fcbench_style_results.csv"

# ==== Helper functions ====
def value_size(dtype: str) -> int:
    if dtype == "float":
        return 4
    elif dtype == "double":
        return 8
    return 4

def to_throughput(cycles_per_val, dtype):
    if cycles_per_val <= 0:
        return np.nan
    return (CPU_FREQ * value_size(dtype)) / (cycles_per_val * (2**30))

# ==== Load and compute ====
df = pd.read_csv(INPUT_FILE)

# Compute Compression Ratio
df["CR"] = df.apply(
    lambda row: (32 if row["data_type"] == "float" else 64) / row["size"]
    if row["size"] > 0 else np.nan, axis=1
)

# Compute Throughputs (GiB/s)
df["CompressionThroughput (GiB/s)"] = df.apply(
    lambda row: to_throughput(row["compression_speed(cycles_per_value)"], row["data_type"]), axis=1
)
df["DecompressionThroughput (GiB/s)"] = df.apply(
    lambda row: to_throughput(row["decompression_speed(cycles_per_value)"], row["data_type"]), axis=1
)

# Select FCBench-style table
fcbench_style = df[[
    "column", "CR", "CompressionThroughput (GiB/s)", "DecompressionThroughput (GiB/s)"
]].rename(columns={"column": "Dataset"})

# Save to CSV
fcbench_style.to_csv(OUTPUT_FILE, index=False)
print(f"Saved results to {OUTPUT_FILE}")
