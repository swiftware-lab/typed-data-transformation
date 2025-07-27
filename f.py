import pandas as pd
import numpy as np
import fpzip
import zstandard as zstd
from scipy.stats import entropy, skew, kurtosis

# 1) Load matrix and cast to float16 (already in float16 here for FPZIP and ZSTD compression)
c = 'mmm/layers.3.feed_forward.w2.weight.tsv'
df = pd.read_csv(c, sep='\t', header=None)
M = (df.values[:2048, :2048].astype(int) / 10000.0).astype(np.float16)  # Matrix is already in float16

# 2) Function to compress a matrix using FPZIP (lossy) and return the compression size
def compress_fpzip(matrix, precision_threshold):
    matrix_float32 = matrix.astype(np.float32)
    fpz_bytes = fpzip.compress(matrix_float32, precision_threshold)
    return len(fpz_bytes)

# 3) Function to compress a matrix using ZSTD (lossless) and return the compression size
def compress_zstd(matrix):
    c = zstd.ZstdCompressor(level=3)
    zstd_bytes = c.compress(matrix.tobytes())
    return len(zstd_bytes)

# 4) Function to calculate the compression ratio
def compute_compression_ratio(original_matrix, compressed_size):
    original_size = original_matrix.nbytes
    return original_size / compressed_size

# 5) Reorder the matrix based on each statistical measure
block_size = 16
n = M.shape[0] // block_size

# Split matrix into submatrices
subs = [M[i*block_size:(i+1)*block_size, j*block_size:(j+1)*block_size] for i in range(n) for j in range(n)]

# Statistical measures for reordering:
measures = ['variance', 'mad', 'skewness', 'kurtosis', 'entropy']

results = {}

for measure in measures:
    print(f"\nProcessing Measure: {measure}")
    
    # Calculate the measure for each submatrix
    if measure == 'variance':
        values = [np.var(sub) for sub in subs]
    elif measure == 'mad':
        values = [np.mean(np.abs(sub - np.mean(sub))) for sub in subs]
    elif measure == 'skewness':
        values = [skew(sub.flatten()) for sub in subs]
    elif measure == 'kurtosis':
        values = [kurtosis(sub.flatten()) for sub in subs]
    elif measure == 'entropy':
        values = [entropy(np.histogram(sub.flatten(), bins=50, range=(0, 1))[0]) for sub in subs]

    # Reorder submatrices based on the current measure
    sorted_subs = [sub for _, sub in sorted(zip(values, subs), key=lambda x: x[0])]

    # Reassemble the matrix
    reordered_matrix_blocks = []
    idx = 0
    for i in range(n):
        row = []
        for j in range(n):
            row.append(sorted_subs[idx])
            idx += 1
        reordered_matrix_blocks.append(np.concatenate(row, axis=1))
    reordered_matrix = np.concatenate(reordered_matrix_blocks, axis=0)

    # Perform compression for both the original and reordered matrices
    precision_threshold = 1e-3  # Adjust as needed for FPZIP
    original_fpzip_size = compress_fpzip(M, precision_threshold)
    reordered_fpzip_size = compress_fpzip(reordered_matrix, precision_threshold)

    original_zstd_size = compress_zstd(M)
    reordered_zstd_size = compress_zstd(reordered_matrix)

    # Compute the compression ratios
    original_fpzip_ratio = compute_compression_ratio(M, original_fpzip_size)
    reordered_fpzip_ratio = compute_compression_ratio(reordered_matrix, reordered_fpzip_size)

    original_zstd_ratio = compute_compression_ratio(M, original_zstd_size)
    reordered_zstd_ratio = compute_compression_ratio(reordered_matrix, reordered_zstd_size)

    # Store the results
    results[measure] = {
        'original_fpzip_ratio': original_fpzip_ratio,
        'reordered_fpzip_ratio': reordered_fpzip_ratio,
        'original_zstd_ratio': original_zstd_ratio,
        'reordered_zstd_ratio': reordered_zstd_ratio
    }

    # Output the results for the current measure
    print(f"FPZIP Compression ratio for original matrix (measure: {measure}): {original_fpzip_ratio:.2f}")
    print(f"FPZIP Compression ratio for reordered matrix (measure: {measure}): {reordered_fpzip_ratio:.2f}")
    print(f"ZSTD Compression ratio for original matrix (measure: {measure}): {original_zstd_ratio:.2f}")
    print(f"ZSTD Compression ratio for reordered matrix (measure: {measure}): {reordered_zstd_ratio:.2f}")
    print('-' * 80)

# Print summary of all results
print("\nSummary of Results:")
for measure, res in results.items():
    print(f"Measure: {measure}")
    print(f"  FPZIP (original): {res['original_fpzip_ratio']:.2f}, FPZIP (reordered): {res['reordered_fpzip_ratio']:.2f}")
    print(f"  ZSTD (original): {res['original_zstd_ratio']:.2f}, ZSTD (reordered): {res['reordered_zstd_ratio']:.2f}")
    print('-' * 40)
