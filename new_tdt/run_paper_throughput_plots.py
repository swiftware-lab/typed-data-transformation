#!/usr/bin/env python3
"""Generate paper-style ZSTD throughput plots (compression + decompression)."""

from plot_graphs import plot_throughput_paper_style_both

INPUT_CSV_DIR = "/home/kazem/development/big-data-compression/new_tdt/random_sweep/"
OUTPUT_DIR = "/home/kazem/development/big-data-compression/new_tdt/throughput_plots/"
FIXED_BLOCK_KB = 256


if __name__ == "__main__":
    plot_throughput_paper_style_both(
        csv_dir=INPUT_CSV_DIR,
        out_path=OUTPUT_DIR,
        fixed_block_kb=FIXED_BLOCK_KB,
    )

