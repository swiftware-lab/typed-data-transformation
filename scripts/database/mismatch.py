import os
import numpy as np
import zstandard as zstd
import csv
from pathlib import Path

def compute_bpv_rowgroup_zstd(file_path, dtype=np.float64, level=3, rowgroup_size=131072):
    data = np.fromfile(file_path, dtype=dtype)
    total_values = 0
    total_compressed_bits = 0
    compressor = zstd.ZstdCompressor(level=level)

    for i in range(0, len(data), rowgroup_size):
        block = data[i:i + rowgroup_size]
        block_bytes = block.tobytes()
        compressed = compressor.compress(block_bytes)
        total_compressed_bits += len(compressed) * 8
        total_values += len(block)

    bpv = total_compressed_bits / total_values if total_values else float('inf')
    compressed_size_bytes = total_compressed_bits // 8
    return total_values, compressed_size_bytes, bpv

def process_all_bin_files(folder_path, output_csv_path, dtype=np.float64):
    results = []

    bin_files = sorted(Path(folder_path).glob("*.bin"))

    for file_path in bin_files:
        file_name = file_path.name
        dataset_name = file_path.stem  # Remove .bin extension

        try:
            total_vals, comp_size, bpv = compute_bpv_rowgroup_zstd(str(file_path), dtype=dtype)
            results.append([dataset_name, comp_size, total_vals, round(bpv, 4)])
            print(f"✔️ {dataset_name}: {round(bpv, 4)} bits/value")
        except Exception as e:
            print(f"❌ Error processing {file_name}: {e}")

    # Save to CSV
    with open(output_csv_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['column', 'compressed_size_bytes', 'total_values', 'bpv'])
        writer.writerows(results)

    print(f"\n✅ All results saved to: {output_csv_path}")

# Example usage
if __name__ == "__main__":
    input_folder = "/home/jamalids/Documents/dataalp"
    output_csv = "/home/jamalids/Downloads/zstd_bpv_results.csv"
    process_all_bin_files(input_folder, output_csv)
