import pandas as pd
import numpy as np
from scipy.stats import entropy
import zstandard as zstd
import fpzip

# 1) Load the matrix from the file and extract the first 8x8 block
c = 'mmm/output.weight.tsv'  # Replace with the actual path to your file
df = pd.read_csv(c, sep='\t', header=None)
center_row = df.shape[0] // 2  # Middle row index
center_col = df.shape[1] // 2  # Middle column index

# Extract an 8x8 matrix and divide by 10,000 to make values float
M = df.values[center_row-4:center_row+4, center_col-4:center_col+4].astype(np.float16) / 10000.0  # Divide by 10,000 to make values float
# Print the original 8x8 matrix
print(f"Original 8x8 Matrix (scaled by 10000):\n{M}")

# 2) Function to compress a matrix using ZSTD (lossless) and return the compressed data and its size
def compress_zstd(matrix):
    c = zstd.ZstdCompressor(level=3)
    zstd_bytes = c.compress(matrix.tobytes())  # Directly compress the byte sequence
    zstd_size = len(zstd_bytes)
    return zstd_bytes, zstd_size

# 3) Function to decompress a matrix using ZSTD and return the decompressed data
def decompress_zstd(compressed_bytes, matrix_shape):
    c = zstd.ZstdDecompressor()
    decompressed = c.decompress(compressed_bytes)
    decompressed_matrix = np.frombuffer(decompressed, dtype=np.float32).reshape(matrix_shape)
    return decompressed_matrix

# 4) Function to compress a matrix using FPZIP (lossy) and return the compression size
def compress_fpzip(matrix, precision_threshold):
    matrix_float32 = matrix.astype(np.float32)
    fpz_bytes = fpzip.compress(matrix_float32, precision_threshold)
    fpz_size = len(fpz_bytes)
    return fpz_bytes, fpz_size

# 5) Function to decompress a matrix using FPZIP and return the decompressed data
def decompress_fpzip(compressed_bytes, matrix_shape, precision_threshold):
    fpz_bytes = fpzip.decompress(compressed_bytes)
    decompressed_matrix = np.frombuffer(fpz_bytes, dtype=np.float32).reshape(matrix_shape)
    return decompressed_matrix

# 6) Split matrix into 2x2 submatrices and calculate entropy
block_size = 2  # Using 2x2 blocks
n = M.shape[0] // block_size  # Number of blocks per row/column

subs = [
    M[i*block_size:(i+1)*block_size, j*block_size:(j+1)*block_size]
    for i in range(n) for j in range(n)
]

# Print each submatrix
print("\nSubmatrices with Entropy:")
entropies = []
for i, sub in enumerate(subs):
    flat = sub.flatten()
    symbols, counts = np.unique(flat, return_counts=True)
    p = counts / counts.sum()
    ent = entropy(p, base=2)
    entropies.append(ent)
    print(f"Submatrix {i+1}:\n{sub}\nEntropy: {ent:.4f}\n")

# 7) Reorder the submatrices based on entropy
sorted_subs = [sub for _, sub in sorted(zip(entropies, subs), key=lambda x: x[0])]
sorted_entropies = sorted(entropies)

# Print reordered submatrices with their entropy values
print("\nReordered Submatrices with Entropy:")
for i, sub in enumerate(sorted_subs):
    print(f"Submatrix {i+1}:\n{sub}\nEntropy: {sorted_entropies[i]:.4f}\n")

# Reassemble the matrix with the reordered submatrices
reordered_matrix_blocks = []
idx = 0
for i in range(n):
    row = []
    for j in range(n):
        row.append(sorted_subs[idx])
        idx += 1
    reordered_matrix_blocks.append(np.concatenate(row, axis=1))

reordered_matrix = np.concatenate(reordered_matrix_blocks, axis=0)

# Print the reordered matrix
print("\nReordered Matrix:\n", reordered_matrix)

# 8) Perform compression for both the original and reordered matrices using ZSTD and FPZIP
precision_threshold = 1e-2  # FPZIP precision threshold

# ZSTD Compression
original_zstd_bytes, original_zstd_compression_size = compress_zstd(M)
reordered_zstd_bytes, reordered_zstd_compression_size = compress_zstd(reordered_matrix)

# FPZIP Compression
original_fpzip_bytes, original_fpzip_compression_size = compress_fpzip(M, precision_threshold)
reordered_fpzip_bytes, reordered_fpzip_compression_size = compress_fpzip(reordered_matrix, precision_threshold)

# 9) Decompress both the original and reordered matrices using ZSTD and FPZIP
decompressed_original_zstd_matrix = decompress_zstd(original_zstd_bytes, M.shape)
decompressed_reordered_zstd_matrix = decompress_zstd(reordered_zstd_bytes, reordered_matrix.shape)

decompressed_original_fpzip_matrix = decompress_fpzip(original_fpzip_bytes, M.shape, precision_threshold)
decompressed_reordered_fpzip_matrix = decompress_fpzip(reordered_fpzip_bytes, reordered_matrix.shape, precision_threshold)

# 10) Calculate the compression ratios
original_zstd_compression_ratio = (M.nbytes) / original_zstd_compression_size
reordered_zstd_compression_ratio = (reordered_matrix.nbytes) / reordered_zstd_compression_size

original_fpzip_compression_ratio = (M.nbytes) / original_fpzip_compression_size
reordered_fpzip_compression_ratio = (reordered_matrix.nbytes) / reordered_fpzip_compression_size

# 11) Output the results for the current block size, including uncompressed size
uncompressed_size = M.nbytes  # Uncompressed size of the original matrix
uncompressed_reordered_size = reordered_matrix.nbytes  # Uncompressed size of the reordered matrix

print(f"\nUncompressed size of original matrix (block {block_size}): {uncompressed_size:.2f} bytes")
print(f"Uncompressed size of reordered matrix (block {block_size}): {uncompressed_reordered_size:.2f} bytes")

# ZSTD compression results
print(f"ZSTD Compression size for original matrix (block {block_size}): {original_zstd_compression_size:.2f} bytes")
print(f"ZSTD Compression ratio for original matrix (block {block_size}): {original_zstd_compression_ratio:.2f}")
print(f"ZSTD Compression size for reordered matrix (block {block_size}): {reordered_zstd_compression_size:.2f} bytes")
print(f"ZSTD Compression ratio for reordered matrix (block {block_size}): {reordered_zstd_compression_ratio:.2f}")

# FPZIP compression results
print(f"FPZIP Compression size for original matrix (block {block_size}): {original_fpzip_compression_size:.2f} bytes")
print(f"FPZIP Compression ratio for original matrix (block {block_size}): {original_fpzip_compression_ratio:.2f}")
print(f"FPZIP Compression size for reordered matrix (block {block_size}): {reordered_fpzip_compression_size:.2f} bytes")
print(f"FPZIP Compression ratio for reordered matrix (block {block_size}): {reordered_fpzip_compression_ratio:.2f}")

# 12) Output decompressed matrix size
print("\nDecompressed size of original matrix (ZSTD):", decompressed_original_zstd_matrix.nbytes)
print("Decompressed size of reordered matrix (ZSTD):", decompressed_reordered_zstd_matrix.nbytes)

print("\nDecompressed size of original matrix (FPZIP):", decompressed_original_fpzip_matrix.nbytes)
print("Decompressed size of reordered matrix (FPZIP):", decompressed_reordered_fpzip_matrix.nbytes)
