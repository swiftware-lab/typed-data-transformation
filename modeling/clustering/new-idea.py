#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Full experiment script: Adaptive byte‑lane partitioning with auto‑k selection,
fast entropy split, optional JS–K‑Medoids refinement, and detailed timing/throughput.

Outputs CSVs under ./logs with compression sizes, ratios, times (ms), and MB/s.

Dependencies (in your venv):
  pip install bitarray  # used by modeling.xor_based in your repo
  pip install scikit-learn-extra  # optional, for KMedoids refinement
"""

import os
import time
import numpy as np
import pandas as pd
from typing import List, Tuple, Optional, Dict

# ==== Your project imports ====
from modeling.xor_based import encode_xor_floats  # noqa: F401 (kept for completeness)
from modeling.utils import tuple_to_string, compute_entropy, list_to_string, find_max_consecutive_similar_values
from modeling.compression_tools import (
    zstd_comp,  # primary codec
    # zlib_comp, bz2_comp, snappy_comp, fastlz_compress, rle_compress,
    # huffman_compress, blosc_comp, blosc_comp_bit
)

try:
    from sklearn_extra.cluster import KMedoids  # optional
except Exception:
    KMedoids = None

# =============================
# Lane utilities
# =============================

def lane_bytes(data_set: np.ndarray, m: int) -> np.ndarray:
    """Return lanes view: shape (m, N) of uint8."""
    b = data_set.view(np.uint8)
    N = data_set.size
    lanes = np.empty((m, N), dtype=np.uint8)
    for i in range(m):
        lanes[i] = b[i::m]
    return lanes


def lane_entropy(lane: np.ndarray) -> float:
    counts = np.bincount(lane, minlength=256).astype(np.float64)
    s = counts.sum()
    if s == 0:
        return 0.0
    p = counts / s
    # stable log — no warnings on zeros
    nz = p > 0
    return float(-(p[nz] * np.log2(p[nz])).sum())


def lanes_entropy(lanes: np.ndarray) -> np.ndarray:
    return np.array([lane_entropy(lanes[i]) for i in range(lanes.shape[0])], dtype=np.float64)


# =============================
# Partitions
# =============================

def entropy_split_partition_by_k(m: int, ent: np.ndarray, k: int) -> Tuple[Tuple[int, ...], ...]:
    order = np.argsort(ent)
    cuts = np.linspace(0, m, k + 1, dtype=int)
    groups = []
    for i in range(k):
        grp = tuple(sorted(order[cuts[i]:cuts[i+1]].tolist()))
        if len(grp) > 0:
            groups.append(grp)
    return tuple(groups)


def entropy_split_default(m: int, ent: np.ndarray) -> Tuple[Tuple[int, ...], ...]:
    if m <= 4:
        return entropy_split_partition_by_k(m, ent, 2)
    # typical m==8 -> 3 groups
    order = np.argsort(ent)
    c1 = max(1, m // 3)
    c2 = max(c1 + 1, (2 * m) // 3)
    g1 = tuple(sorted(order[:c1].tolist()))
    g2 = tuple(sorted(order[c1:c2].tolist()))
    g3 = tuple(sorted(order[c2:].tolist()))
    groups = tuple([g for g in (g1, g2, g3) if len(g) > 0])
    return groups


# =============================
# JS + K-Medoids (optional)
# =============================

def lane_histograms(lanes: np.ndarray) -> np.ndarray:
    H = np.zeros((lanes.shape[0], 256), dtype=np.float64)
    for i in range(lanes.shape[0]):
        counts = np.bincount(lanes[i], minlength=256).astype(np.float64)
        s = counts.sum()
        H[i] = counts / s if s > 0 else np.full(256, 1.0 / 256)
    return H


def js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    m = 0.5 * (p + q)
    def _kl(a, b):
        nz = (a > 0) & (b > 0)
        return float((a[nz] * (np.log2(a[nz]) - np.log2(b[nz]))).sum())
    return 0.5 * (_kl(p, m) + _kl(q, m))


def js_distance_matrix(H: np.ndarray) -> np.ndarray:
    m = H.shape[0]
    D = np.zeros((m, m), dtype=np.float64)
    for i in range(m):
        for j in range(i + 1, m):
            d = js_divergence(H[i], H[j])
            D[i, j] = D[j, i] = d
    return D


def refine_kmedoids_by_js(lanes: np.ndarray, decomp: Tuple[Tuple[int, ...], ...]) -> Tuple[Tuple[int, ...], ...]:
    if KMedoids is None:
        return decomp
    k = len(decomp)
    if k <= 1:
        return decomp
    H = lane_histograms(lanes)
    D = js_distance_matrix(H)
    km = KMedoids(n_clusters=k, metric='precomputed', init='k-medoids++', random_state=0)
    labels = km.fit_predict(D)
    parts = []
    for c in range(k):
        grp = tuple(sorted(np.where(labels == c)[0].tolist()))
        if len(grp) > 0:
            parts.append(grp)
    return tuple(parts) if parts else decomp


# =============================
# Packing
# =============================

def pack_row_based_from_lanes(lanes: np.ndarray, decomp: Tuple[Tuple[int, ...], ...]) -> np.ndarray:
    parts = []
    for group in decomp:
        block = lanes[list(group), :].reshape(-1, order='C')
        parts.append(block)
    return np.concatenate(parts, axis=0)


def build_comp_list(comps: np.ndarray, decomp: Tuple[Tuple[int, ...], ...]) -> List[np.ndarray]:
    comp_list = []
    for group in decomp:
        cur = np.empty((len(group), comps.shape[1]), dtype=np.uint8)
        for idx, lane in enumerate(group):
            cur[idx] = comps[lane]
        comp_list.append(cur)
    return comp_list


# =============================
# Auto‑k selection
# =============================

def estimate_size_proxy(lanes: np.ndarray, decomp: Tuple[Tuple[int, ...], ...]) -> float:
    total = 0.0
    for group in decomp:
        block = lanes[list(group), :].reshape(-1, order='C')
        counts = np.bincount(block, minlength=256).astype(np.float64)
        s = counts.sum()
        if s <= 0:
            continue
        p = counts / s
        nz = p > 0
        H = float(-(p[nz] * np.log2(p[nz])).sum())  # bits per byte
        total += H * block.size / 8.0               # bytes
    return total


def estimate_size_probe(buffer_u8: np.ndarray, comp_func) -> int:
    sample = buffer_u8[: 64 * 1024] if buffer_u8.size > 64 * 1024 else buffer_u8
    return len(comp_func(sample))


def choose_k_auto(data: np.ndarray, m: int, comp_tool, method: str = 'probe', k_max: int = 3):
    """Search k in {1..k_max} and return (best_decomp, best_k, scores).
    method='probe' uses small zstd sample; method='proxy' uses entropy lower bound.
    """
    lanes = lane_bytes(data, m)
    ent = lanes_entropy(lanes)

    best_score, best_decomp, best_k = None, None, None
    scores: Dict[int, float] = {}

    for k in range(1, min(k_max, m) + 1):
        decomp = (tuple(range(m)),) if k == 1 else entropy_split_partition_by_k(m, ent, k)
        decomp = refine_kmedoids_by_js(lanes, decomp)

        if method == 'proxy':
            est_bytes = estimate_size_proxy(lanes, decomp)
        else:
            buf = pack_row_based_from_lanes(lanes, decomp)
            est_bytes = estimate_size_probe(buf, comp_tool)

        penalty = 16 * k  # bytes; tiny MDL-like term
        score = est_bytes + penalty
        scores[k] = float(score)
        if (best_score is None) or (score < best_score):
            best_score, best_decomp, best_k = score, decomp, k

    return best_decomp, best_k, scores


# =============================
# Compression harness (timing + ratios)
# =============================

def compress_data(data_set_list, compress_method, order='F'):
    compressed_data, compressed_size = [], 0
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        compressed_comp = compress_method(data_set_bytes)
        compressed_data.append(compressed_comp)
        compressed_size += len(compressed_comp)
    return compressed_data, compressed_size


def transform_data(data_set_list, order='C'):
    out = []
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        out.append(data_set_bytes)
    return np.concatenate(out, axis=0)


def analyze_data(data_set_list, data_set_word):
    entropy_list, WE, tot_size, entropy_word = [], 0, 0, 0
    max_rep_lst, uniq_ratio_lst = [], []
    for cmp in data_set_list:
        tot_size += len(cmp.flatten().tobytes())
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten('F').tobytes(), dtype=np.byte)
        entropy = compute_entropy(data_set_bytes)
        entropy_list.append(entropy)
        max_rep = find_max_consecutive_similar_values(data_set_bytes)
        max_rep_lst.append(max_rep)
        uniq_ratio_lst.append(len(set(data_set_bytes)) / len(data_set_bytes))
        WE += entropy * (len(data_set_bytes) / tot_size)
    entropy_word = compute_entropy(data_set_word)
    return entropy_list, WE, entropy_word, max_rep_lst, uniq_ratio_lst


def build_comp_list_from_bytes_view(data_set: np.ndarray, m: int) -> np.ndarray:
    data_set_bytes = data_set.view(np.uint8)
    N = data_set.size
    comps = np.empty((m, N), dtype=np.uint8)
    for i in range(m):
        comps[i] = data_set_bytes[i::m]
    return comps


def test_decomposition(data_set, dataset_name, comp_tool_dict={}, given_decomp=None, m=4, chuck_no=-1, out_log_dir=''):
    type_byte = np.uint8
    data_set_bytes = data_set.view(type_byte)
    len_bytes = len(data_set_bytes)
    in_MB = len_bytes / 1e6
    N = data_set.size

    comps = build_comp_list_from_bytes_view(data_set, m)

    if not given_decomp:
        given_decomp = [tuple([tuple(range(m))])]

    stat_array = []
    for idx, decomp in enumerate(given_decomp):
        stats = {
            'dataset name': dataset_name,
            'original size (B)': len_bytes,
            'input MB': in_MB,
            'type width': m,
            'Dimension': N,
            'decomposition': tuple_to_string(decomp),
            'chunk no': chuck_no
        }
        # Packing
        t_pack0 = time.perf_counter()
        comp_list = build_comp_list(comps, decomp)
        t_pack1 = time.perf_counter()
        reordered_full_data_row_based = transform_data(comp_list, order='C')
        t_pack2 = time.perf_counter()
        reordered_full_data = transform_data(comp_list, order='F')
        t_pack3 = time.perf_counter()

        stats['pack_decomposed_list_ms'] = (t_pack1 - t_pack0) * 1e3
        stats['pack_reordered_row_ms'] = (t_pack2 - t_pack1) * 1e3
        stats['pack_reordered_col_ms'] = (t_pack3 - t_pack2) * 1e3
        stats['total_pack_ms'] = (t_pack3 - t_pack0) * 1e3

        for comp_name, comp_tool in comp_tool_dict.items():
            # baseline
            t0 = time.perf_counter()
            _, full_comp_size = compress_data([data_set], comp_tool)
            t1 = time.perf_counter()
            # decomposed (multi-buffer)
            t2 = time.perf_counter()
            _, decomp_sz_F = compress_data(comp_list, comp_tool, order='F')
            t3 = time.perf_counter()
            t4 = time.perf_counter()
            _, decomp_sz_C = compress_data(comp_list, comp_tool, order='C')
            t5 = time.perf_counter()
            # reordered (single buffer)
            t6 = time.perf_counter()
            _, reorder_sz_F = compress_data([reordered_full_data], comp_tool)
            t7 = time.perf_counter()
            t8 = time.perf_counter()
            _, reorder_sz_C = compress_data([reordered_full_data_row_based], comp_tool)
            t9 = time.perf_counter()

            # sizes
            stats[f'standard {comp_name} compressed size (B)'] = full_comp_size
            stats[f'decomposed {comp_name} compressed size (B)'] = decomp_sz_F
            stats[f'decomposed row-ordered {comp_name} compressed size (B)'] = decomp_sz_C
            stats[f'reordered {comp_name} compressed size (B)'] = reorder_sz_F
            stats[f'reordered row-based {comp_name} compressed size (B)'] = reorder_sz_C

            # ratios
            def _ratio(sz):
                return (len_bytes / sz) if sz > 0 else float('inf')
            stats[f'standard {comp_name} compression ratio'] = _ratio(full_comp_size)
            stats[f'decomposed {comp_name} compression ratio'] = _ratio(decomp_sz_F)
            stats[f'decomposed row-ordered {comp_name} compression ratio'] = _ratio(decomp_sz_C)
            stats[f'reordered {comp_name} compression ratio'] = _ratio(reorder_sz_F)
            stats[f'reordered row-based {comp_name} compression ratio'] = _ratio(reorder_sz_C)

            # times (ms)
            sel = comp_name
            stats[f'standard {sel} time (ms)'] = (t1 - t0) * 1e3
            stats[f'decomposed {sel} time F (ms)'] = (t3 - t2) * 1e3
            stats[f'decomposed {sel} time C (ms)'] = (t5 - t4) * 1e3
            stats[f'reordered {sel} time F (ms)'] = (t7 - t6) * 1e3
            stats[f'reordered {sel} time C (ms)'] = (t9 - t8) * 1e3

            # throughput (MB/s)
            def _mbps(dt):
                return in_MB / (dt if dt > 0 else 1e-9)
            stats[f'standard {sel} MBps'] = _mbps(t1 - t0)
            stats[f'decomposed {sel} MBps F'] = _mbps(t3 - t2)
            stats[f'decomposed {sel} MBps C'] = _mbps(t5 - t4)
            stats[f'reordered {sel} MBps F'] = _mbps(t7 - t6)
            stats[f'reordered {sel} MBps C'] = _mbps(t9 - t8)

            print(
                f"decomp: {tuple_to_string(decomp)} : {comp_name} ratio std={_ratio(full_comp_size):.3f}, "
                f"decF={_ratio(decomp_sz_F):.3f}, decC={_ratio(decomp_sz_C):.3f}, "
                f"reF={_ratio(reorder_sz_F):.3f}, reC={_ratio(reorder_sz_C):.3f} | "
                f"time(ms) std={(t1-t0)*1e3:.2f}, decF={(t3-t2)*1e3:.2f}, decC={(t5-t4)*1e3:.2f}, reF={(t7-t6)*1e3:.2f}, reC={(t9-t8)*1e3:.2f}"
            )

        # diagnostics
        entropy_list, WE, entropy_word, rle_max, uniq_ratio = analyze_data(comp_list, data_set)
        stats['WE'] = WE
        stats['entropy word'] = entropy_word
        stats['entropy list'] = list_to_string(entropy_list)
        stats['max rep'] = list_to_string(rle_max)
        stats['unique ratio'] = list_to_string(uniq_ratio)

        stat_array.append(stats)

        if out_log_dir != '' and (((idx + 1) % 20 == 0) or ((idx + 1) == len(given_decomp))):
            df = pd.DataFrame(stat_array)
            os.makedirs(out_log_dir, exist_ok=True)
            df.to_csv(f'{out_log_dir}/{dataset_name}_decomposition_stats.csv', index=False)

    return stat_array


# =============================
# Experiment driver
# =============================

def main():
    dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32"
    m = 4  # 4 for float32, 8 for float64
    chunk_size = -1  # -1 => whole file; else per-chunk streaming
    AUTO_K = True     # turn on automatic k selection
    AUTO_METHOD = 'probe'  # 'probe' or 'proxy'

    if not os.path.isdir(dataset_folder):
        print(f"Error: {dataset_folder} is not a valid directory.")
        return

    comp_tool_dict = {
        'zstd': zstd_comp,
    }

    for file_name in sorted(os.listdir(dataset_folder)):
        dataset_path = os.path.join(dataset_folder, file_name)
        if not (os.path.isfile(dataset_path) and dataset_path.endswith('.tsv')):
            continue

        dataset_name = os.path.splitext(file_name)[0]
        print("Processing Dataset:", dataset_name)

        data_df = pd.read_csv(dataset_path, sep='\t')
        if m == 2:
            sliced_data = data_df.values[:, 1].astype(np.float16)
        elif m == 4:
            sliced_data = data_df.values[:, 1].astype(np.float32)
        else:
            sliced_data = data_df.values[:, 1].astype(np.float64)

        if chunk_size == -1:
            # === Whole-vector mode ===
            if AUTO_K:
                best_decomp, best_k, scores = choose_k_auto(
                    sliced_data, m=m, comp_tool=zstd_comp, method=AUTO_METHOD,
                    k_max=(3 if m == 8 else 2)
                )
                print("auto-k scores:", scores, "picked k=", best_k, "decomp=", best_decomp)
                given = [best_decomp]
            else:
                # Evaluate a small set: NONE, entropy default, optional k-medoids
                lanes = lane_bytes(sliced_data, m)
                ent = lanes_entropy(lanes)
                none = (tuple(range(m)),)
                es = entropy_split_default(m, ent)
                decomp_js = refine_kmedoids_by_js(lanes, es)
                given = [none, es, decomp_js]

            stats = test_decomposition(
                sliced_data,
                dataset_name,
                m=m,
                comp_tool_dict=comp_tool_dict,
                given_decomp=given,
                out_log_dir='logs'
            )
        else:
            # === Streaming mode ===
            no_chunks = int(min(100, max(0, len(sliced_data) // chunk_size)))
            stats_array = []
            prev_decomp: Optional[Tuple[Tuple[int, ...], ...]] = None
            prev_ent: Optional[np.ndarray] = None
            reuse_threshold = 0.05  # normalized entropy drift

            offset = 0
            for i in range(no_chunks):
                chunk = sliced_data[offset:offset + chunk_size]
                offset += chunk_size

                lanes = lane_bytes(chunk, m)
                ent = lanes_entropy(lanes)

                reuse = False
                if prev_ent is not None:
                    drift = float(np.mean(np.abs(ent - prev_ent) / np.maximum(prev_ent, 1e-9)))
                    reuse = (drift < reuse_threshold) and (prev_decomp is not None)

                if AUTO_K and not reuse:
                    best_decomp, best_k, scores = choose_k_auto(
                        chunk, m=m, comp_tool=zstd_comp, method=AUTO_METHOD,
                        k_max=(3 if m == 8 else 2)
                    )
                    given = [best_decomp]
                elif reuse:
                    given = [prev_decomp]
                else:
                    none = (tuple(range(m)),)
                    es = entropy_split_default(m, ent)
                    decomp_js = refine_kmedoids_by_js(lanes, es)
                    given = [none, es, decomp_js]

                stat_chunk = test_decomposition(
                    chunk,
                    dataset_name,
                    m=m,
                    comp_tool_dict=comp_tool_dict,
                    given_decomp=given,
                    chuck_no=i,
                    out_log_dir=''  # write once at end
                )
                stats_array.extend(stat_chunk)
                prev_decomp, prev_ent = given[-1], ent

            stats_df = pd.DataFrame(stats_array)
            os.makedirs('logs', exist_ok=True)
            stats_df.to_csv(f'logs/{dataset_name}_decomposition_streaming_stats.csv', index=False)


if __name__ == "__main__":
    main()
