#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sliding-window entropy (per bit) for float32 TSV data — 32 bit-planes only.
- Reads first *.tsv in FOLDER_PATH (no header assumed).
- Uses COLUMN_INDEX (0-based) as float32 values.
- For each bit index b in [0..31], extracts a 0/1 stream (one bit per float),
  then computes non-overlapping window entropies (range 0..1).
- Windows per bit-plane are measured in floats: FULL_WINDOW_SIZE // 4.

Outputs:
- <SAVE_BASENAME>_heatmap.png/.pdf : 32 x T heatmap (bit index x window)
- <SAVE_BASENAME>_grid.png/.pdf    : optional 8x4 small-multiples of all bits
"""

import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# =====================
# CONFIG
# =====================
FOLDER_PATH = Path("/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32")
COLUMN_INDEX = 1                  # float32 column (0-based)
FULL_WINDOW_SIZE = 65536          # bytes; must be >= 4 and divisible by 4
SAVE_BASENAME = Path("/home/jamalids/Documents/entropy_bits_only")
DRAW_GRID = True                  # set False to skip the 8x4 grid figure

# =====================
# Entropy utils
# =====================
def entropy_binary(bits01: np.ndarray) -> float:
    """Shannon entropy for a binary array (0/1), in bits per symbol (0..1)."""
    n = bits01.size
    if n == 0:
        return 0.0
    p1 = bits01.mean()
    p0 = 1.0 - p1
    h = 0.0
    if p1 > 0: h -= p1 * math.log2(p1)
    if p0 > 0: h -= p0 * math.log2(p0)
    return h

def sliding_entropy_bits(arr01: np.ndarray, window_size: int) -> list[float]:
    """Non-overlapping sliding-window entropy for a 0/1 array (includes final partial)."""
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    out = []
    n = arr01.size
    num_full = n // window_size
    for i in range(num_full):
        w = arr01[i * window_size:(i + 1) * window_size]
        out.append(entropy_binary(w))
    rem = n % window_size
    if rem:
        out.append(entropy_binary(arr01[-rem:]))
    return out

# =====================
# Data loading
# =====================
def find_first_tsv(folder: Path) -> Path:
    tsvs = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".tsv")
    if not tsvs:
        raise FileNotFoundError(f"No TSV files found in: {folder}")
    return tsvs[0]

def load_float32_column(tsv_path: Path, col_idx: int) -> np.ndarray:
    df = pd.read_csv(tsv_path, sep="\t", header=None)
    if col_idx < 0 or col_idx >= df.shape[1]:
        raise IndexError(f"Requested column {col_idx} out of range for shape {df.shape}")
    return df.iloc[:, col_idx].astype(np.float32).to_numpy(copy=False)

# =====================
# Bit-plane extraction
# =====================
def extract_bitplanes(floats: np.ndarray) -> list[np.ndarray]:
    """
    Return 32 arrays of 0/1 bits, one per bit index b in [0..31].
    Uses the raw byte layout; bit index b maps to byte b//8, bit (b%8) within that byte.
    """
    byte_stream = np.frombuffer(floats.tobytes(order="C"), dtype=np.uint8)  # shape (4*N,)
    # 4 interleaved byte streams (byte 0..3)
    components = [byte_stream[i::4] for i in range(4)]
    planes = []
    for b in range(32):
        byte_idx = b // 8
        bit_in_byte = b % 8
        bits01 = ((components[byte_idx] >> bit_in_byte) & 1).astype(np.uint8)
        planes.append(bits01)
    return planes

# =====================
# Main
# =====================
def main():
    if FULL_WINDOW_SIZE < 4 or FULL_WINDOW_SIZE % 4 != 0:
        raise ValueError("FULL_WINDOW_SIZE must be >= 4 and divisible by 4")

    tsv_path = find_first_tsv(FOLDER_PATH)
    print(f"Processing file: {tsv_path}")

    floats = load_float32_column(tsv_path, COLUMN_INDEX)
    if floats.size == 0:
        raise ValueError("No float32 values found in the selected column.")

    # Extract 32 bit-plane streams (length = number of floats)
    bitplanes = extract_bitplanes(floats)

    # Window size (in floats) so it corresponds to FULL_WINDOW_SIZE bytes of the raw stream
    floats_per_window = FULL_WINDOW_SIZE // 4

    # Compute entropies per bit-plane across windows
    bp_entropies = [sliding_entropy_bits(bp, floats_per_window) for bp in bitplanes]

    # Pack into 2D matrix for heatmap (pad ragged tails with NaN)
    max_len = max(len(row) for row in bp_entropies) if bp_entropies else 0
    ent_matrix = np.full((32, max_len), np.nan)
    for i, row in enumerate(bp_entropies):
        ent_matrix[i, :len(row)] = row

    # ---- Heatmap (bit index x window index)
    plt.figure(figsize=(14, 10))
    im = plt.imshow(ent_matrix, aspect="auto", interpolation="nearest",
                    origin="lower", vmin=0.0, vmax=1.0)
    plt.colorbar(im, label="Entropy (per bit)")
    plt.yticks(ticks=np.arange(32), labels=[f"bit {i}" for i in range(32)])
    plt.xlabel("Window Index")
    plt.ylabel("Bit Index")
    plt.title("Bit-Plane Entropy (Per Bit) Across Windows")
    plt.tight_layout()
    heat_png = SAVE_BASENAME.parent / f"{SAVE_BASENAME.stem}_heatmap.png"
    heat_pdf = SAVE_BASENAME.parent / f"{SAVE_BASENAME.stem}_heatmap.pdf"
    plt.savefig(heat_png)
    plt.savefig(heat_pdf)
    plt.close()
    print(f"Saved: {heat_png}")
    print(f"Saved: {heat_pdf}")

    # ---- Optional: 8×4 grid (one small plot per bit index)
    if DRAW_GRID:
        fig, axes = plt.subplots(8, 4, figsize=(20, 16), sharex=True, sharey=True)
        axes = axes.ravel()
        for i in range(32):
            axes[i].plot(bp_entropies[i], marker='o', linestyle='-')
            axes[i].set_title(f"bit {i}")
            axes[i].set_ylim(0.0, 1.0)
        for ax in axes[-4:]:
            ax.set_xlabel("Window Index")
        for r in range(8):
            axes[r*4].set_ylabel("H (per bit)")
        plt.tight_layout()
        grid_png = SAVE_BASENAME.parent / f"{SAVE_BASENAME.stem}_grid.png"
        grid_pdf = SAVE_BASENAME.parent / f"{SAVE_BASENAME.stem}_grid.pdf"
        plt.savefig(grid_png)
        plt.savefig(grid_pdf)
        plt.close()
        print(f"Saved: {grid_png}")
        print(f"Saved: {grid_pdf}")

if __name__ == "__main__":
    main()
