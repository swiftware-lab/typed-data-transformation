import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl

# ------------------------------
# VLDB Plot Formatting
# ------------------------------
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 22,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ------------------------------
# Dataset and Preparation
# ------------------------------
dataset_path = r"C:\Users\jamalids\Downloads\solar-wind\New folder\solar_wind_f32.tsv"
dataset_name = os.path.basename(dataset_path).split('.')[0]

# Load dataset
data_set = pd.read_csv(dataset_path, sep='\t')

# Slice and cast to float32
sliced_data = data_set.values[61640:100000, 1].astype(np.float32)
#sliced_data = data_set.values[0:100000, 1].astype(np.float32)


# Define chunk size
element_size = np.dtype(np.float32).itemsize  # 4 bytes
chunk_size_bytes = 128 * 1024  # 128KB
elements_per_chunk = chunk_size_bytes // element_size

# Determine number of chunks
num_chunks = int(np.ceil(len(sliced_data) / elements_per_chunk))

# ------------------------------
# Generate one plot per chunk
# ------------------------------
for i in range(num_chunks):
    start_idx = i * elements_per_chunk
    end_idx = min((i + 1) * elements_per_chunk, len(sliced_data))
    chunk_data = sliced_data[start_idx:end_idx]

    # Create separate VLDB-style plot
    plt.figure(figsize=(6.8, 3))
    plt.plot(chunk_data, marker='o', linestyle='-', color='blue', markersize=2)
    plt.xlabel("Value Id")
    plt.ylabel("Value")
   # plt.grid(True)
   # plt.title(f"{dataset_name}: Values {start_idx}–{end_idx}")

    # Save each chunk to its own file
    output_path = fr"C:\Users\jamalids\Downloads\solar-wind\M{i+1}.pdf"
    plt.tight_layout()
    plt.savefig(output_path, bbox_inches='tight')
    plt.close()

print("Saved VLDB-style plots for each chunk.")
