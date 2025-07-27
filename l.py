import pandas as pd
import numpy as np
import os
import fpzip
import zstandard as zstd
from scipy.stats import entropy

# 1) Load matrix and cast to float16 (already in float16 here for FPZIP and ZSTD compression)
c = 'mmm/output.weight.tsv'
df = pd.read_csv(c, sep='\t', header=None)
M = (df.values[:2048, :2048].astype(int) / 10000.0).astype(np.float16)  # Matrix is already in float16

# 2) Function to compress a matrix using FPZIP (lossy) and return the compression size
def compress_fpzip(matrix, precision_threshold):
    # Convert to float32 before passing to FPZIP
    matrix_float32 = matrix.astype(np.float32)
    
    # FPZIP compress with a given precision threshold (e.g., 1e-3)
    fpz_bytes = fpzip.compress(matrix_float32, precision_threshold)
    fpz_size = len(fpz_bytes)
    return fpz_size

# 3) Function to compress a matrix using ZSTD (lossless) and return the compression size
def compress_zstd(matrix):
    # Compress using ZSTD
    c = zstd.ZstdCompressor(level=3)
    zstd_bytes = c.compress(matrix.tobytes())  # Directly compress the byte sequence
    zstd_size = len(zstd_bytes)
    return zstd_size

# 4) Reorder the matrix based on entropy for each block size
block_sizes = [512, 256, 128, 64, 32, 16]
for block in block_sizes:
    print(f"\nProcessing Block Size: {block}x{block}")

    # 5) Split matrix into submatrices and compute entropy for each block
    n = M.shape[0] // block
    subs = [
        M[i*block:(i+1)*block, j*block:(j+1)*block]
        for i in range(n) for j in range(n)
    ]

    entropies = []
    for sub in subs:
        flat = sub.flatten()
        # symbol-based probabilities
        symbols, counts = np.unique(flat, return_counts=True)
        p = counts / counts.sum()
        entropies.append(entropy(p, base=2))

    # 6) Reorder the submatrices based on entropy
    sorted_indexes = [i for i, _ in sorted(enumerate(entropies), key=lambda x: x[1])]
    sorted_subs = [subs[i] for i in sorted_indexes]

    # 7) Output the indexes showing how the matrix blocks have been reordered
    print(f"Reordered block indexes for block size {block}: {sorted_indexes}")

    # 8) Reassemble the matrix with the reordered submatrices
    reordered_matrix_blocks = []
    idx = 0
    for i in range(n):
        row = []
        for j in range(n):
            row.append(sorted_subs[idx])
            idx += 1
        reordered_matrix_blocks.append(np.concatenate(row, axis=1))
    reordered_matrix = np.concatenate(reordered_matrix_blocks, axis=0)

    # 9) Perform compression for both the original and reordered matrices
    # Set precision threshold for FPZIP
    precision_threshold = 1e-2  # You can adjust this threshold for FPZIP

    original_fpzip_compression_size = compress_fpzip(M, precision_threshold)
    reordered_fpzip_compression_size = compress_fpzip(reordered_matrix, precision_threshold)

    original_zstd_compression_size = compress_zstd(M)
    reordered_zstd_compression_size = compress_zstd(reordered_matrix)

    # 10) Calculate the compression ratios
    original_fpzip_compression_ratio = (M.nbytes) / original_fpzip_compression_size
    reordered_fpzip_compression_ratio = (reordered_matrix.nbytes) / reordered_fpzip_compression_size

    original_zstd_compression_ratio = (M.nbytes) / original_zstd_compression_size
    reordered_zstd_compression_ratio = (reordered_matrix.nbytes) / reordered_zstd_compression_size

    # 11) Output the results for the current block size, including uncompressed size
    uncompressed_size = M.nbytes  # Uncompressed size of the original matrix
    uncompressed_reordered_size = reordered_matrix.nbytes  # Uncompressed size of the reordered matrix

    print(f"Uncompressed size of original matrix (block {block}): {uncompressed_size:.2f} bytes")
    print(f"Uncompressed size of reordered matrix (block {block}): {uncompressed_reordered_size:.2f} bytes")

    print(f"FPZIP Compression size for original matrix (block {block}): {original_fpzip_compression_size:.2f} bytes")
    print(f"FPZIP Compression ratio for original matrix (block {block}): {original_fpzip_compression_ratio:.2f}")
    print(f"FPZIP Compression size for reordered matrix (block {block}): {reordered_fpzip_compression_size:.2f} bytes")
    print(f"FPZIP Compression ratio for reordered matrix (block {block}): {reordered_fpzip_compression_ratio:.2f}")

    print(f"ZSTD Compression size for original matrix (block {block}): {original_zstd_compression_size:.2f} bytes")
    print(f"ZSTD Compression ratio for original matrix (block {block}): {original_zstd_compression_ratio:.2f}")
    print(f"ZSTD Compression size for reordered matrix (block {block}): {reordered_zstd_compression_size:.2f} bytes")
    print(f"ZSTD Compression ratio for reordered matrix (block {block}): {reordered_zstd_compression_ratio:.2f}")
