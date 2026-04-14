import numpy as np
import zstandard as zstd
from numba import njit, prange, objmode
from numba.typed import List
import os


def zstd_compress_oneshot(data_bytes):
    """Standalone compression call to avoid pickling issues."""
    return zstd.compress(data_bytes, 3)


@njit(parallel=True, cache=True)
def TDT_num(input_array, clustering_list, block_size):
    """
    TDT using Numba Typed List for clustering.
    :param clustering_list: A numba.typed.List containing numpy arrays.
    """
    # View as bytes (N, 4) for float32
    raw_bytes = input_array.view(np.uint8).reshape(-1, 4)
    num_blocks = len(input_array) // block_size

    for b in prange(num_blocks):
        block_start = b * block_size
        block_end = block_start + block_size
        block_data = raw_bytes[block_start:block_end]

        # Iterate through the typed list directly
        for cluster_indices in clustering_list:
            group_size = len(cluster_indices)

            # Grouping logic: Interleave bytes from the cluster
            temp = np.empty(block_size * group_size, dtype=np.uint8)
            for i in range(group_size):
                byte_idx = cluster_indices[i]
                temp[i::group_size] = block_data[:, byte_idx]

            # Parallel-safe compression via objmode
            with objmode():
                out_blk = zstd_compress_oneshot(temp.tobytes())

    return "Test Run Complete"
#
#
# # --- Test Execution ---
# if __name__ == "__main__":
#     data_size = 1_000_000
#     test_data = np.random.randn(data_size).astype(np.float32)
#
#     # 1. Create the clusters as standard numpy arrays
#     c1 = np.array([0, 1], dtype=np.int32)
#     c2 = np.array([2], dtype=np.int32)
#     c3 = np.array([3], dtype=np.int32)
#
#     # 2. Wrap them in a Numba Typed List
#     # This is the "Readable" part: no more padding with -1
#     clustering_list = List([c1, c2, c3])
#
#     block_size = 1024
#
#     print(
#         f"Starting TDT test with {data_size} elements and Typed List clustering...")
#     result = TDT(test_data, clustering_list, block_size)
#     print(result)


# import numpy as np
# import zstandard as zstd
# from numba import njit, prange
# from numba.typed import List
#
#
# def TDT(input_array, clustering_list, block_size):
#     """
#     Complete TDT implementation.
#     1. Use Numba to shuffle bytes at lightning speed.
#     2. Use Python to compress the results.
#     """
#     num_blocks = len(input_array) // block_size
#     num_clusters = len(clustering_list)
#
#     # 1. PRE-PROCESS: Use Numba for the CPU-intensive shuffling
#     # This returns a structured 3D array: [Block, Cluster, GroupedBytes]
#     # We must determine the size of the largest cluster for the buffer
#     max_cluster_len = max([len(c) for c in clustering_list])
#
#     # Run the Numba shuffler
#     shuffled_data = shuffle_core(input_array, clustering_list, block_size,
#                                  max_cluster_len)
#
#     # 2. COMPRESS: Standard Python loop for Zstd
#     # Zstd is already highly optimized in C; a Python loop here is not a bottleneck
#     all_results = []
#     for b in range(num_blocks):
#         block_results = []
#         for c_idx in range(num_clusters):
#             # Get the actual number of bytes for this specific cluster
#             actual_bytes = len(clustering_list[c_idx]) * block_size
#             # Slice the buffer and compress
#             data_to_compress = shuffled_data[b, c_idx, :actual_bytes]
#             block_results.append(zstd.compress(data_to_compress.tobytes(), 3))
#         all_results.append(block_results)
#
#     return all_results
#
#
# @njit(parallel=True)
# def shuffle_core(input_array, clustering_list, block_size, max_cluster_len):
#     raw_bytes = input_array.view(np.uint8).reshape(-1, 4)
#     num_blocks = len(input_array) // block_size
#     num_clusters = len(clustering_list)
#
#     # Pre-allocate a 3D array to hold all shuffled blocks
#     # Shape: (Blocks, Clusters, Max bytes per cluster-block)
#     out = np.zeros((num_blocks, num_clusters, max_cluster_len * block_size),
#                    dtype=np.uint8)
#
#     for b in prange(num_blocks):
#         block_start = b * block_size
#         block_end = block_start + block_size
#         block_data = raw_bytes[block_start:block_end]
#
#         for c_idx in range(num_clusters):
#             cluster_indices = clustering_list[c_idx]
#             group_size = len(cluster_indices)
#
#             # Perform shuffling directly into the output buffer
#             for i in range(group_size):
#                 byte_idx = cluster_indices[i]
#                 # Map column of bytes to interleaved positions in the output
#                 out[b, c_idx, i::group_size][:block_size] = block_data[
#                     :, byte_idx]
#
#     return out
#
#
# # --- Test Execution ---
# if __name__ == "__main__":
#     # 1. Prepare Data
#     test_data = np.random.random(10000).astype(np.float32)
#
#     # 2. Prepare Clusters (using Numba Typed List)
#     c1 = np.array([0, 1], dtype=np.int32)  # Cluster of 2 bytes
#     c2 = np.array([2], dtype=np.int32)  # Cluster of 1 byte
#     c3 = np.array([3], dtype=np.int32)  # Cluster of 1 byte
#     clusters = List([c1, c2, c3])
#
#     print("Running TDT (Shuffle in Numba, Compress in Python)...")
#     try:
#         output = TDT(test_data, clusters, 1024)
#         print(f"Success! Processed {len(output)} blocks.")
#         print(
#             f"Compressed size of Block 0, Cluster 0: {len(output[0][0])} bytes")
#     except Exception as e:
#         import traceback
#
#         traceback.print_exc()

import numpy as np
import zstandard as zstd
import time
from concurrent.futures import ThreadPoolExecutor
from numba import njit


# --- TDT Core Logic ---
@njit(cache=True)
def shuffle_block_cluster(block_data, cluster_indices):
    block_size = block_data.shape[0]
    group_size = len(cluster_indices)
    temp = np.empty(block_size * group_size, dtype=np.uint8)
    for i in range(group_size):
        byte_idx = cluster_indices[i]
        temp[i::group_size] = block_data[:, byte_idx]
    return temp


def process_task(block_data, cluster, b_idx, c_idx, output_list):
    shuffled_chunk = shuffle_block_cluster(block_data, cluster)
    compressed = zstd.compress(shuffled_chunk.tobytes(), 3)
    output_list[b_idx][c_idx] = compressed


def TDT_compress(input_array, clustering, block_size):
    raw_bytes = input_array.view(np.uint8).reshape(-1, 4)
    num_blocks = len(input_array) // block_size
    num_clusters = len(clustering)
    output_list = [[None for _ in range(num_clusters)] for _ in
                   range(num_blocks)]
    n_threads = os.cpu_count()

    # Manually map equal blocks to n_threads
    blocks_per_thread = (num_blocks + n_threads - 1) // n_threads  # Ceiling division

    def worker_thread(thread_id):
        start_block = thread_id * blocks_per_thread
        end_block = min((thread_id + 1) * blocks_per_thread, num_blocks)
        for b in range(start_block, end_block):
            block_data = raw_bytes[b * block_size: (b + 1) * block_size]
            for c_idx, cluster in enumerate(clustering):
                process_task(block_data, cluster, b, c_idx, output_list)

    with ThreadPoolExecutor(max_workers=n_threads) as executor:
        futures = [executor.submit(worker_thread, t) for t in range(n_threads)]
        for future in futures:
            future.result()

    return output_list


import numpy as np
import zstandard as zstd
from concurrent.futures import ThreadPoolExecutor
import time


def process_baseline_task(block_bytes, b_idx, output_list):
    """
    Simple worker: Take raw block bytes and compress.
    """
    # Standard Zstd compression on the raw interleaved bytes

    compressed = zstd.compress(block_bytes, 3)
    output_list[b_idx] = compressed


def Zstd_Parallel(input_array, block_size):
    """
    Parallel Zstd baseline: Processes data block-by-block using a ThreadPool.
    """
    n_threads = os.cpu_count()
    # Convert input to raw bytes
    raw_bytes = input_array.tobytes()
    # itemsize for float32 is 4
    bytes_per_block = block_size * input_array.itemsize
    num_blocks = len(input_array) // block_size

    # Pre-allocate output list
    output_list = [None for _ in range(num_blocks)]

    # Manually map equal blocks to n_threads
    blocks_per_thread = (num_blocks + n_threads - 1) // n_threads  # Ceiling division

    def worker_thread(thread_id):
        start_block = thread_id * blocks_per_thread
        end_block = min((thread_id + 1) * blocks_per_thread, num_blocks)
        for b in range(start_block, end_block):
            start = b * bytes_per_block
            end = start + bytes_per_block
            block_data = raw_bytes[start:end]
            process_baseline_task(block_data, b, output_list)

    with ThreadPoolExecutor(max_workers=n_threads) as executor:
        futures = [executor.submit(worker_thread, t) for t in range(n_threads)]
        for future in futures:
            future.result()

    return output_list


# --- Evaluation Function ---
def run_benchmark(data_size=4000000, block_size=128*1024):  # ~16MB of float32
    # 1. Generate Synthetic Scientific Data (Sine wave + Noise)
    # Pure random data doesn't compress; patterns are needed to see TDT benefits
    t = np.linspace(0, 100, data_size)
    data = (np.sin(t) + np.random.normal(0, 0.1, data_size)).astype(np.float32)
    original_size_mb = data.nbytes / (1024 * 1024)

    # Define Clusters: {{0,1}, {2}, {3}}
    clustering = [np.array([0], dtype=np.int32), np.array([1], dtype=np.int32),
                  np.array([2], dtype=np.int32), np.array([3], dtype=np.int32)]

    print(f"--- Benchmarking {original_size_mb:.2f} MB of float32 data ---")


    # --- Baseline: Standard Zstd ---
    start_time = time.time()
    baseline_compressed = zstd.compress(data.tobytes(), 3)
    baseline_time = time.time() - start_time
    baseline_size = len(baseline_compressed) / (1024 * 1024)


    # --- Baseline: Parallel Zstd ---
    start_time = time.time()
    baseline_output = Zstd_Parallel(data, block_size)
    baseline_parallel_time = time.time() - start_time
    baseline_parallel_size = sum( len(block) for block in baseline_output )  / (1024 * 1024)


    # --- Proposed: TDT + Zstd ---
    # Warm up Numba first
    _ = shuffle_block_cluster(data[:block_size].view(np.uint8).reshape(-1, 4),
                              clustering[0])

    start_time = time.time()
    tdt_output = TDT_compress(data, clustering, block_size)
    tdt_time = time.time() - start_time
    # Calculate TDT total size
    tdt_size_bytes = sum(
        len(cluster_data) for block in tdt_output for cluster_data in block)
    tdt_size_mb = tdt_size_bytes / (1024 * 1024)


    # TDT without blocking
    block_size = len(data)  # Process entire data as one block
    start_time = time.time()
    tdt_output_no_blocking = TDT_compress(data, clustering, block_size)
    tdt_time_no_blocking = time.time() - start_time
    tdt_size_no_blocking_mb = sum(len(cluster_data) for block in tdt_output_no_blocking for cluster_data in block) /(1024 * 1024)



    # --- Results Table ---
    print(f"{'Metric':<20} | {'Baseline (Zstd)':<15} | {'TDT + Zstd + Blocking':<15} | {'TDT + Zstd (No Blocking)':<15} | {'Zstd + Blocking':<15}")
    print("-" * 55)

    print(
        f"{'Compression Ratio':<20} | {original_size_mb / baseline_size:>14.2f}x | {original_size_mb / tdt_size_mb:>14.2f}x | {original_size_mb / tdt_size_no_blocking_mb:>14.2f}x | {original_size_mb / baseline_parallel_size:>14.2f}x")
    print(
        f"{'Throughput (MB/s)':<20} | {original_size_mb / baseline_time:>14.2f} | {original_size_mb / tdt_time:>14.2f} | {original_size_mb / tdt_time_no_blocking:>14.2f} | {original_size_mb / baseline_parallel_time:>14.2f}")
    print(
        f"{'Final Size (MB)':<20} | {baseline_size:>14.4f} | {tdt_size_mb:>14.4f} | {tdt_size_no_blocking_mb:>14.4f} | {baseline_parallel_size:>14.4f}")


if __name__ == "__main__":
    MB = 1024 * 1024
    KB = 1024
    for size in [1*MB, 2*MB, 4*MB, 8*MB, 16*MB, 32*MB, 512*MB]:
        print(f"\n\n========== Running benchmark for {size} elements... \n\n")
        for block_size in [4*KB, 8*KB, 64*KB, 128*KB, 256*KB, 512*KB, MB]:
            run_benchmark(size, block_size)