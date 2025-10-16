# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# import sys
# import os
# import math
# import numpy as np
# import pandas as pd
#
# # --------------------------------------------------------------------
# # Your compression + utilities (same imports you already use)
# # --------------------------------------------------------------------
# from modeling.xor_based import encode_xor_floats
# from modeling.utils import tuple_to_string, compute_entropy, list_to_string, find_max_consecutive_similar_values
# from modeling.compression_tools import (
#     zstd_comp, zlib_comp, bz2_comp, snappy_comp, fastlz_compress,
#     rle_compress, huffman_compress,
#     blosc_comp, blosc_comp_bit
# )
#
# # --------------------------------------------------------------------
# # Generic compression / analysis helpers
# # --------------------------------------------------------------------
# def compress_data(data_set_list, compress_method, order='F'):
#     """
#     Compress each subarray in data_set_list with compress_method.
#     Accepts 1D or 2D arrays; we flatten and convert to raw bytes first.
#     Returns (list_of_compressed_bytes, total_size).
#     """
#     compressed_data, compressed_size = [], 0
#     for cmp in data_set_list:
#         arr = np.asarray(cmp)
#         data_set_bytes = np.frombuffer(arr.flatten(order).tobytes(), dtype=np.byte)
#         compressed_comp = compress_method(data_set_bytes)
#         compressed_data.append(compressed_comp)
#         compressed_size += len(compressed_comp)
#     return compressed_data, compressed_size
#
# def analyze_data(data_set_list, data_set_word_bytes):
#     """
#     For each component array in data_set_list, compute byte-level stats.
#     data_set_word_bytes: the original stream in bytes (1D np.uint8/byte).
#     """
#     entropy_list, WE, tot_size = [], 0, 0
#     max_rep_lst, uniq_ratio_lst = [], []
#
#     for cmp in data_set_list:
#         tot_size += len(np.asarray(cmp).flatten().tobytes())
#
#     for cmp in data_set_list:
#         data_set_bytes = np.frombuffer(np.asarray(cmp).flatten('F').tobytes(), dtype=np.byte)
#         ent = compute_entropy(data_set_bytes)
#         entropy_list.append(ent)
#         max_rep = find_max_consecutive_similar_values(data_set_bytes)
#         max_rep_lst.append(max_rep)
#         uniq_ratio_lst.append(len(set(data_set_bytes)) / max(1, len(data_set_bytes)))
#         WE += ent * (len(data_set_bytes) / max(1, tot_size))
#
#     entropy_word = compute_entropy(np.frombuffer(np.asarray(data_set_word_bytes).tobytes(), dtype=np.byte))
#     return entropy_list, WE, entropy_word, max_rep_lst, uniq_ratio_lst
#
# # --------------------------------------------------------------------
# # Bit-packing & IEEE-754 field split (Sign / Exponent / Mantissa)
# # --------------------------------------------------------------------
# def _pack_bits(values: np.ndarray, bits_per_value: int) -> np.ndarray:
#     """
#     Bit-pack unsigned integers in `values` using exactly `bits_per_value` bits each,
#     producing a tight uint8 stream. Little-endian within each byte.
#     """
#     assert values.ndim == 1
#     assert bits_per_value >= 1
#     max_allowed = (1 << bits_per_value) - 1
#
#     if values.dtype != np.uint64:
#         values = values.astype(np.uint64, copy=False)
#
#     if np.any(values > max_allowed):
#         raise ValueError(f"Found value > {max_allowed} for {bits_per_value}-bit field.")
#
#     total_bits = int(values.size) * bits_per_value
#     out_len = (total_bits + 7) // 8
#     out = np.zeros(out_len, dtype=np.uint8)
#
#     bit_cursor = 0
#     for v in values:
#         bits_left = bits_per_value
#         shift = 0
#         while bits_left > 0:
#             byte_idx = bit_cursor >> 3
#             bit_off  = bit_cursor & 7
#             room = 8 - bit_off
#             take = room if room < bits_left else bits_left
#
#             chunk_mask = (1 << take) - 1
#             chunk = (v >> shift) & chunk_mask
#             out[byte_idx] |= (int(chunk) << bit_off) & 0xFF
#
#             bit_cursor += take
#             shift += take
#             bits_left -= take
#
#     return out
#
# def split_ieee754_components(data: np.ndarray, width_bytes: int):
#     """
#     Split float32/64 array into IEEE-754 components and bit-pack them.
#     Returns (sign_bytes, exponent_bytes, mantissa_bytes) as np.uint8 1-D arrays.
#     """
#     if width_bytes == 4:
#         ui = data.view(np.uint32)
#         sign = (ui >> 31) & 0x1
#         expo = (ui >> 23) & 0xFF      # 8 bits
#         mant =  ui        & 0x7FFFFF  # 23 bits
#
#         sign_bytes = _pack_bits(sign.astype(np.uint8), 1)
#         expo_bytes = expo.astype(np.uint8).copy().view(np.uint8)   # exactly 8 bits
#         mant_bytes = _pack_bits(mant.astype(np.uint32), 23)
#         return sign_bytes, expo_bytes, mant_bytes
#
#     elif width_bytes == 8:
#         ui = data.view(np.uint64)
#         sign = (ui >> 63) & 0x1
#         expo = (ui >> 52) & 0x7FF                 # 11 bits
#         mant =  ui        & 0xFFFFFFFFFFFFF       # 52 bits
#
#         sign_bytes = _pack_bits(sign.astype(np.uint8), 1)
#         expo_bytes = _pack_bits(expo.astype(np.uint64), 11)
#         mant_bytes = _pack_bits(mant.astype(np.uint64), 52)
#         return sign_bytes, expo_bytes, mant_bytes
#
#     else:
#         raise ValueError("width_bytes must be 4 (float32) or 8 (float64)")
#
# # --------------------------------------------------------------------
# # Core experiment: IEEE-only (one extra row per dataset: IEEE(S/E/M))
# # --------------------------------------------------------------------
# def test_ieee_field_split(data_set,
#                           dataset_name,
#                           comp_tool_dict={},
#                           m=4,
#                           chuck_no=-1,
#                           out_log_dir=''):
#     """
#     IEEE-only path:
#       - Split floats into Sign / Exponent / Mantissa streams (bit-packed).
#       - Compress each stream independently; sum sizes.
#       - Also compress the original stream (standard).
#     Returns a single-row stats list for the dataset (or per chunk).
#     """
#     type_byte = np.uint8
#     data_set_bytes = data_set.view(type_byte)
#     len_bytes = len(data_set_bytes)
#
#     # Split into fields
#     sign_b, expo_b, mant_b = split_ieee754_components(data_set, m)
#     comp_list = [sign_b, expo_b, mant_b]
#
#     stats = {
#         'dataset name': dataset_name,
#         'original size': len_bytes,
#         'type width': m,
#         'Dimension': len(data_set),
#         'decomposition': "IEEE(S/E/M)",
#         'chunk no': chuck_no
#     }
#
#     # Standard vs field-separated
#     for comp_name, comp_tool in comp_tool_dict.items():
#         # Standard: compress the original float bytes
#         _, full_comp_size = compress_data([data_set], comp_tool)
#
#         # Field-separated: compress each stream, sum sizes
#         total_sep_size = 0
#         for arr in comp_list:
#             arr_bytes = np.frombuffer(np.asarray(arr).tobytes(), dtype=np.uint8)
#             _, sz = compress_data([arr_bytes], comp_tool)
#             total_sep_size += sz
#
#         stats[f'standard {comp_name} compressed size (B)'] = full_comp_size
#         stats[f'field-sep {comp_name} total size (B)'] = total_sep_size
#
#         def ratio(orig, comp):
#             return float('inf') if comp == 0 else orig / comp
#
#         stats[f'standard {comp_name} ratio'] = ratio(len_bytes, full_comp_size)
#         stats[f'field-sep {comp_name} ratio'] = ratio(len_bytes, total_sep_size)
#
#     # Byte-level stats per component
#     fake_list = [np.asarray(arr).reshape(1, -1) for arr in comp_list]
#     entropy_list, WE, entropy_word, rle_max, uniq_ratio = analyze_data(fake_list, data_set_bytes)
#     stats['WE'] = WE
#     stats['entropy word'] = entropy_word
#     stats['entropy list'] = list_to_string(entropy_list)
#     stats['max rep'] = list_to_string(rle_max)
#     stats['unique ratio'] = list_to_string(uniq_ratio)
#
#     # Write CSV (append/overwrite per call depending on how you collect)
#     if out_log_dir != '':
#         stats_df = pd.DataFrame([stats])
#         if not os.path.exists(out_log_dir):
#             os.makedirs(out_log_dir)
#         # Append if exists, else create
#         out_path = f'{out_log_dir}/{dataset_name}_decomposition_stats.csv'
#         if os.path.exists(out_path):
#             prev = pd.read_csv(out_path)
#             pd.concat([prev, stats_df], ignore_index=True).to_csv(out_path, index=False)
#         else:
#             stats_df.to_csv(out_path, index=False)
#
#     return [stats]
#
# # --------------------------------------------------------------------
# # Runner
# # --------------------------------------------------------------------
# def main():
#     # Set your dataset folder and width:
#     # For float64: use the 64-bit folder and set m = 8
#     # dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64"
#     dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/final"
#     m = 8   # 4 for float32, 8 for float64
#
#     # If not -1, run in chunks of this many elements (optional)
#     chunk_size = 10485760
#
#     # Output logs folder
#     out_log_dir = '/home/jamalids/Documents/logs-c'
#
#     # Validate folder
#     if not os.path.isdir(dataset_folder):
#         print(f"Error: {dataset_folder} is not a valid directory.")
#         return
#
#     # Compression tools to evaluate
#     comp_tool_dict = {
#         'zstd': zstd_comp,
#         # 'snappy': snappy_comp,
#         # 'blosc': blosc_comp,
#         # 'bz2': bz2_comp,
#         # # 'huffman': huffman_compress,
#         # 'fastlz': fastlz_compress,
#         # # 'rle': rle_compress,
#     }
#
#     # Process each `.tsv` file
#     for file_name in sorted(os.listdir(dataset_folder)):
#         dataset_path = os.path.join(dataset_folder, file_name)
#         if not os.path.isfile(dataset_path) or not dataset_path.endswith(".tsv"):
#             continue
#
#         dataset_name = os.path.splitext(file_name)[0]
#         print("Processing Dataset:", dataset_name)
#
#         # Load TSV (assumes numeric target is the second column)
#         data_df = pd.read_csv(dataset_path, sep='\t')
#         if m == 2:
#             sliced_data = data_df.values[:, 1].astype(np.float16)
#         elif m == 4:
#             sliced_data = data_df.values[:, 1].astype(np.float32)
#         else:
#             sliced_data = data_df.values[:, 1].astype(np.float64)
#
#         if chunk_size == -1:
#             _ = test_ieee_field_split(
#                 data_set=sliced_data,
#                 dataset_name=dataset_name,
#                 m=m,
#                 comp_tool_dict=comp_tool_dict,
#                 out_log_dir=out_log_dir
#             )
#             print(f"Done: wrote stats in {out_log_dir}/{dataset_name}_decomposition_stats.csv")
#         else:
#             no_chunks = len(sliced_data) // chunk_size
#             stats_array = []
#             for i in range(no_chunks):
#                 block_data = sliced_data[i * chunk_size : (i + 1) * chunk_size]
#                 block_stats = test_ieee_field_split(
#                     data_set=block_data,
#                     dataset_name=dataset_name,
#                     m=m,
#                     comp_tool_dict=comp_tool_dict,
#                     chuck_no=i,
#                     out_log_dir='/home/jamalids/Documents/logs'  # or set to out_log_dir to write each chunk row
#                 )
#                 stats_array.extend(block_stats)
#
#             # Save final CSV (aggregate over chunks)
#             if stats_array:
#                 stats_df = pd.DataFrame(stats_array)
#                 if not os.path.exists(out_log_dir):
#                     os.makedirs(out_log_dir)
#                 stats_df.to_csv(f'{out_log_dir}/{dataset_name}_decomposition_streaming_stats.csv', index=False)
#                 print(f"Done: wrote chunk-based stats to {out_log_dir}/{dataset_name}_decomposition_streaming_stats.csv")
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import math
import numpy as np
import pandas as pd

# --------------------------------------------------------------------
# Your compression + utilities (same imports you already use)
# --------------------------------------------------------------------
from modeling.xor_based import encode_xor_floats
from modeling.utils import tuple_to_string, compute_entropy, list_to_string, find_max_consecutive_similar_values
from modeling.compression_tools import (
    zstd_comp, zlib_comp, bz2_comp, snappy_comp, fastlz_compress,
    rle_compress, huffman_compress,
    blosc_comp, blosc_comp_bit
)

# --------------------------------------------------------------------
# Generic compression helper
# --------------------------------------------------------------------
def compress_data(data_set_list, compress_method, order='F'):
    """
    Compress each subarray in data_set_list with compress_method.
    Accepts 1D or 2D arrays; we flatten and convert to raw bytes first.
    Returns (list_of_compressed_bytes, total_size).
    """
    compressed_data, compressed_size = [], 0
    for cmp in data_set_list:
        arr = np.asarray(cmp)
        data_set_bytes = np.frombuffer(arr.flatten(order).tobytes(), dtype=np.byte)
        compressed_comp = compress_method(data_set_bytes)
        compressed_data.append(compressed_comp)
        compressed_size += len(compressed_comp)
    return compressed_data, compressed_size

# --------------------------------------------------------------------
# Bit-packing & IEEE-754 field split (Sign / Exponent / Mantissa)
# --------------------------------------------------------------------
def _pack_bits(values: np.ndarray, bits_per_value: int) -> np.ndarray:
    """
    Bit-pack unsigned integers in `values` using exactly `bits_per_value` bits each,
    producing a tight uint8 stream. Little-endian within each byte.
    """
    assert values.ndim == 1
    assert bits_per_value >= 1
    max_allowed = (1 << bits_per_value) - 1

    if values.dtype != np.uint64:
        values = values.astype(np.uint64, copy=False)

    if np.any(values > max_allowed):
        raise ValueError(f"Found value > {max_allowed} for {bits_per_value}-bit field.")

    total_bits = int(values.size) * bits_per_value
    out_len = (total_bits + 7) // 8
    out = np.zeros(out_len, dtype=np.uint8)

    bit_cursor = 0
    for v in values:
        bits_left = bits_per_value
        shift = 0
        while bits_left > 0:
            byte_idx = bit_cursor >> 3
            bit_off  = bit_cursor & 7
            room = 8 - bit_off
            take = room if room < bits_left else bits_left

            chunk_mask = (1 << take) - 1
            chunk = (v >> shift) & chunk_mask
            out[byte_idx] |= (int(chunk) << bit_off) & 0xFF

            bit_cursor += take
            shift += take
            bits_left -= take

    return out

def split_ieee754_components(data: np.ndarray, width_bytes: int):
    """
    Split float32/64 array into IEEE-754 components and bit-pack them.
    Returns (sign_bytes, exponent_bytes, mantissa_bytes) as np.uint8 1-D arrays.
    """
    if width_bytes == 4:
        ui = data.view(np.uint32)
        sign = (ui >> 31) & 0x1
        expo = (ui >> 23) & 0xFF      # 8 bits
        mant =  ui        & 0x7FFFFF  # 23 bits

        sign_bytes = _pack_bits(sign.astype(np.uint8), 1)
        expo_bytes = expo.astype(np.uint8).copy().view(np.uint8)   # exactly 8 bits
        mant_bytes = _pack_bits(mant.astype(np.uint32), 23)
        return sign_bytes, expo_bytes, mant_bytes

    elif width_bytes == 8:
        ui = data.view(np.uint64)
        sign = (ui >> 63) & 0x1
        expo = (ui >> 52) & 0x7FF                 # 11 bits
        mant =  ui        & 0xFFFFFFFFFFFFF       # 52 bits

        sign_bytes = _pack_bits(sign.astype(np.uint8), 1)
        expo_bytes = _pack_bits(expo.astype(np.uint64), 11)
        mant_bytes = _pack_bits(mant.astype(np.uint64), 52)
        return sign_bytes, expo_bytes, mant_bytes

    else:
        raise ValueError("width_bytes must be 4 (float32) or 8 (float64)")

# --------------------------------------------------------------------
# Per-chunk compression (returns sizes for accumulation)
# --------------------------------------------------------------------
def compress_chunk_ieee_totals(data_chunk: np.ndarray, m: int, comp_tool_dict: dict):
    """
    For a given chunk of floats:
      - compute original size (bytes)
      - compress original stream per compressor (standard)
      - split into S/E/M, compress each per compressor and sum (field-sep)
    Returns: (orig_bytes, {comp_name: std_bytes}, {comp_name: field_bytes})
    """
    # Original size in bytes of this chunk
    orig_bytes = data_chunk.view(np.uint8).size

    # Split fields (bit-packed)
    s_b, e_b, m_b = split_ieee754_components(data_chunk, m)

    std_sizes = {}
    fld_sizes = {}

    for comp_name, comp_tool in comp_tool_dict.items():
        # Standard
        _, std_sz = compress_data([data_chunk], comp_tool)

        # Field-separated (sum of S/E/M)
        tot_field = 0
        for arr in (s_b, e_b, m_b):
            _, sz = compress_data([np.frombuffer(arr.tobytes(), dtype=np.uint8)], comp_tool)
            tot_field += sz

        std_sizes[comp_name] = std_sz
        fld_sizes[comp_name] = tot_field

    return orig_bytes, std_sizes, fld_sizes

# --------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------
def main():
    # === Configure dataset & width ===
    # dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/test"; m = 4
    dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32"; m = 4

    # Chunking: number of ELEMENTS per chunk (-1 = no chunking)
    # Example: 10,485,760 elements for float64 ~ 80 MiB of raw input
    chunk_size = 10_485_760

    # Output logs folder
    out_log_dir = "/home/jamalids/Documents/logs-c"

    # Validate folder
    if not os.path.isdir(dataset_folder):
        print(f"Error: {dataset_folder} is not a valid directory.")
        return

    # Compression tools to evaluate
    comp_tool_dict = {
        'zstd': zstd_comp,
        # 'snappy': snappy_comp,
        # 'blosc': blosc_comp,
        # 'bz2': bz2_comp,
        # 'fastlz': fastlz_compress,
    }

    # Process each `.tsv` file
    for file_name in sorted(os.listdir(dataset_folder)):
        dataset_path = os.path.join(dataset_folder, file_name)
        if not os.path.isfile(dataset_path) or not dataset_path.endswith(".tsv"):
            continue

        dataset_name = os.path.splitext(file_name)[0]
        print("Processing Dataset:", dataset_name)

        # Load TSV (assumes numeric target is the second column)
        data_df = pd.read_csv(dataset_path, sep='\t')
        if m == 2:
            full_data = data_df.values[:, 1].astype(np.float16)
        elif m == 4:
            full_data = data_df.values[:, 1].astype(np.float32)
        else:
            full_data = data_df.values[:, 1].astype(np.float64)

        # Accumulators over all chunks
        total_orig_bytes = 0
        total_std = {k: 0 for k in comp_tool_dict.keys()}
        total_fld = {k: 0 for k in comp_tool_dict.keys()}

        n = len(full_data)
        if chunk_size == -1 or chunk_size >= n:
            # Single shot (no chunking)
            ob, stds, flds = compress_chunk_ieee_totals(full_data, m, comp_tool_dict)
            total_orig_bytes += ob
            for k in comp_tool_dict.keys():
                total_std[k] += stds[k]
                total_fld[k] += flds[k]
            chunks_used = 1
            chunk_elems = n
        else:
            # Chunked path (include the tail/remainder chunk!)
            chunks_used = 0
            for start in range(0, n, chunk_size):
                end = min(start + chunk_size, n)
                block = full_data[start:end]
                ob, stds, flds = compress_chunk_ieee_totals(block, m, comp_tool_dict)
                total_orig_bytes += ob
                for k in comp_tool_dict.keys():
                    total_std[k] += stds[k]
                    total_fld[k] += flds[k]
                chunks_used += 1
            chunk_elems = chunk_size

        # Build a single summary table (ONE ROW PER COMPRESSOR)
        rows = []
        for comp_name in comp_tool_dict.keys():
            std_sz = total_std[comp_name]
            fld_sz = total_fld[comp_name]

            # One combined ratio per compressor
            # ratio = original_total / compressed_total
            std_ratio = float('inf') if std_sz == 0 else (total_orig_bytes / std_sz)
            fld_ratio = float('inf') if fld_sz == 0 else (total_orig_bytes / fld_sz)

            rows.append({
                'dataset name': dataset_name,
                'type width (bytes)': m,
                'elements': n,
                'chunks': chunks_used,
                'chunk_elems': chunk_elems,
                'original size (B)': total_orig_bytes,
                'compressor': comp_name,
                'standard compressed size (B)': std_sz,
                'field-sep compressed size (B)': fld_sz,
                'standard ratio': std_ratio,
                'field-sep ratio': fld_ratio,
            })

        out_df = pd.DataFrame(rows)
        if not os.path.exists(out_log_dir):
            os.makedirs(out_log_dir)
        out_path = os.path.join(out_log_dir, f"{dataset_name}_ieee_totals.csv")
        out_df.to_csv(out_path, index=False)
        print(f"Done: wrote totals to {out_path}")

if __name__ == "__main__":
    main()
