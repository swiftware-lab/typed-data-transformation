#!/usr/bin/env python3
"""
Test script to generate compression and decompression throughput plots.
"""

import sys
sys.path.insert(0, '/home/kazem/development/big-data-compression/new_tdt')

from plot_graphs import plot_throughput_by_input_size

# Input and output paths
csv_dir = "/home/kazem/development/big-data-compression/new_tdt/random_sweep/"
out_path = "/home/kazem/development/big-data-compression/new_tdt/throughput_plots/"
block_size = 128

print("=" * 80)
print("Generating Compression Throughput Plot")
print("=" * 80)
plot_throughput_by_input_size(csv_dir, out_path, metric="comp_mb_s", fixed_block_kb=block_size)

print("\n" + "=" * 80)
print("Generating Decompression Throughput Plot")
print("=" * 80)
plot_throughput_by_input_size(csv_dir, out_path, metric="decomp_mb_s", fixed_block_kb=block_size)

print("\n" + "=" * 80)
print("Done! Plots saved to:", out_path)
print("=" * 80)

# other block sizes: 16, 32, 64, 128, 256, 512, 1024


