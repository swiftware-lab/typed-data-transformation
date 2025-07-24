import numpy as np
import zstandard as zstd

def compute_bpv_full_vector(file_path, dtype=np.float64, level=3):
    # Step 1: Load all float64 values
    data = np.fromfile(file_path, dtype=dtype)
    total_values = len(data)

    # Step 2: Compress full vector in one call (ALP does this)
    compressor = zstd.ZstdCompressor(level=level)
    compressed = compressor.compress(data.tobytes())  # ✅ NO blocks

    compressed_size_bytes = len(compressed)
    bpv = (compressed_size_bytes * 8) / total_values

    # Step 3: Report
    print(f"File: {file_path}")
    print(f"Compressed Size: {compressed_size_bytes} bytes")
    print(f"Total Values: {total_values}")
    print(f"Bits Per Value (bpv): {round(bpv, 4)}")

# ✅ Use this path for gov40
file_path = "/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/datasets_rowgroup_bin/basel_temp_f_tw.bin"
compute_bpv_full_vector(file_path)
