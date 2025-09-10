#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Adaptive byte-*unit* partitioning with configurable lane granularity (8-bit bytes or 4-bit nibbles).
- Set LANE_BITS=4 to treat a float32 as **8 lanes** and float64 as **16 lanes** (your request).
- Auto-k selection (probe or proxy), optional JS–K-Medoids refinement, timing & throughput.

Notes
-----
• In nibble mode we pack two 4-bit values into one byte when forming the reordered buffer.
• We keep the baseline "standard" compression on the original byte stream for a fair comparison.
• Decomposed multi-buffer paths are disabled in nibble mode to avoid many tiny chunks; the
  reordered row-based single buffer is the one you care about for throughput and ratio.

Dependencies
------------
  pip install bitarray            # required by your repo
  pip install scikit-learn-extra  # optional, for KMedoids refinement
"""

import os
import time
import numpy as np
import pandas as pd
from typing import List, Tuple, Optional, Dict

# ==== Your project imports ====
from modeling.utils import tuple_to_string, compute_entropy, list_to_string, find_max_consecutive_similar_values
from modeling.compression_tools import zstd_comp

try:
    from sklearn_extra.cluster import KMedoids  # optional
except Exception:
    KMedoids = None

# =============================
# Config
# =============================
LANE_BITS = 4        # << set to 4 for nibbles (8 lanes for f32, 16 for f64). Use 8 for bytes.
AUTO_METHOD = 'probe'  # 'probe' uses small zstd sample; 'proxy' uses entropy lower bound

# =============================
# Lane / unit extraction
# =============================

def dtype_bytes_from_m(m_when_bytes: int) -> int:
    """Given m under the byte model, return dtype size in bytes (4 for f32, 8 for f64)."""
    if m_when_bytes == 4:
        return 4
    elif m_when_bytes == 8:
        return 8
    else:
        raise ValueError("m must be 4 (float32) or 8 (float64) when using byte model")


def extract_units(data_set: np.ndarray, lane_bits: int) -> np.ndarray:
    """Return lanes/units view of shape (M, N) where M = (dtype_bytes*8)//lane_bits.
    For lane_bits=8: units are bytes (0..255). For lane_bits=4: units are nibbles (0..15).
    """
    b = data_set.view(np.uint8)             # raw bytes interleaved per value
    N_vals = data_set.size
    dtype_bytes = b.size // N_vals          # 4 or 8
    if lane_bits not in (4, 8):
        raise ValueError("lane_bits must be 4 or 8")

    if lane_bits == 8:
        M = dtype_bytes
        units = np.empty((M, N_vals), dtype=np.uint8)
        for i in range(M):
            units[i] = b[i::dtype_bytes]
        return units

    # lane_bits == 4  (nibbles)
    # For each byte position j, create two lanes: low nibble then high nibble.
    M = dtype_bytes * 2
    units = np.empty((M, N_vals), dtype=np.uint8)  # values 0..15
    idx = 0
    for j in range(dtype_bytes):
        col = b[j::dtype_bytes]
        low = col & 0x0F
        high = (col >> 4) & 0x0F
        units[idx] = low
        units[idx + 1] = high
        idx += 2
    return units


# =============================
# Entropy / histograms
# =============================

def units_entropy(units: np.ndarray, bins: int) -> np.ndarray:
    ent = np.zeros(units.shape[0], dtype=np.float64)
    for i in range(units.shape[0]):
        counts = np.bincount(units[i], minlength=bins).astype(np.float64)
        s = counts.sum()
        if s == 0:
            ent[i] = 0.0
        else:
            p = counts / s
            nz = p > 0
            ent[i] = float(-(p[nz] * np.log2(p[nz])).sum())
    return ent


def units_histograms(units: np.ndarray, bins: int) -> np.ndarray:
    H = np.zeros((units.shape[0], bins), dtype=np.float64)
    for i in range(units.shape[0]):
        counts = np.bincount(units[i], minlength=bins).astype(np.float64)
        s = counts.sum()
        H[i] = counts / s if s > 0 else np.full(bins, 1.0 / bins)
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


# =============================
# Partitions & refinement
# =============================

def entropy_split_partition_by_k(M: int, ent: np.ndarray, k: int) -> Tuple[Tuple[int, ...], ...]:
    order = np.argsort(ent)
    cuts = np.linspace(0, M, k + 1, dtype=int)
    groups = []
    for i in range(k):
        grp = tuple(sorted(order[cuts[i]:cuts[i+1]].tolist()))
        if len(grp) > 0:
            groups.append(grp)
    return tuple(groups)


def refine_kmedoids_by_js(units: np.ndarray, decomp: Tuple[Tuple[int, ...], ...], bins: int) -> Tuple[Tuple[int, ...], ...]:
    if KMedoids is None:
        return decomp
    k = len(decomp)
    if k <= 1:
        return decomp
    H = units_histograms(units, bins)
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

def pack_row_based(units: np.ndarray, decomp: Tuple[Tuple[int, ...], ...], lane_bits: int) -> np.ndarray:
    """Concatenate groups row-wise to a single byte buffer.
    If lane_bits=8: just stack bytes.
    If lane_bits=4: pack two nibbles -> one byte (low nibble first, then high nibble).
    """
    parts = []
    for group in decomp:
        block = units[list(group), :].reshape(-1, order='C')  # 1D of unit values
        if lane_bits == 8:
            parts.append(block)
        else:
            # pack nibbles: [n0, n1, n2, n3, ...] -> bytes: (n0 | n1<<4), (n2 | n3<<4), ...
            if block.size % 2 == 1:
                block = np.concatenate([block, np.zeros(1, dtype=np.uint8)])
            low = block[0::2]
            high = block[1::2]
            byte_block = (low | (high << 4)).astype(np.uint8)
            parts.append(byte_block)
    return np.concatenate(parts, axis=0)


def pack_col_based(units: np.ndarray, decomp: Tuple[Tuple[int, ...], ...], lane_bits: int) -> np.ndarray:
    """Concatenate groups column-wise (Fortran order) — this corresponds to the previous 'reF'.
    If lane_bits=8: just take column-major flatten.
    If lane_bits=4: pack adjacent nibbles in the col-major sequence.
    """
    parts = []
    for group in decomp:
        block2d = units[list(group), :]
        block = block2d.reshape(-1, order='F')  # column-major flatten
        if lane_bits == 8:
            parts.append(block)
        else:
            if block.size % 2 == 1:
                block = np.concatenate([block, np.zeros(1, dtype=np.uint8)])
            low = block[0::2]
            high = block[1::2]
            byte_block = (low | (high << 4)).astype(np.uint8)
            parts.append(byte_block)
    return np.concatenate(parts, axis=0)


# =============================
# Auto‑k selection
# =============================

def estimate_size_proxy(units: np.ndarray, decomp: Tuple[Tuple[int, ...], ...], lane_bits: int) -> float:
    bins = 16 if lane_bits == 4 else 256
    total = 0.0
    for group in decomp:
        block = units[list(group), :].reshape(-1, order='C')
        counts = np.bincount(block, minlength=bins).astype(np.float64)
        s = counts.sum()
        if s <= 0:
            continue
        p = counts / s
        nz = p > 0
        H = float(-(p[nz] * np.log2(p[nz])).sum())  # bits per unit
        bytes_per_unit = 0.5 if lane_bits == 4 else 1.0
        total += (H / 8.0) * (block.size * bytes_per_unit)
    return total


def estimate_size_probe(buffer_u8: np.ndarray, comp_func) -> int:
    sample = buffer_u8[: 64 * 1024] if buffer_u8.size > 64 * 1024 else buffer_u8
    return len(comp_func(sample))


def choose_k_auto(data: np.ndarray, lane_bits: int, comp_tool, method: str = 'probe', k_max: int = 4):
    """Search k in {1..k_max} and return (best_decomp, best_k, scores)."""
    units = extract_units(data, lane_bits)
    bins = 16 if lane_bits == 4 else 256
    M = units.shape[0]
    ent = units_entropy(units, bins)

    best_score, best_decomp, best_k = None, None, None
    scores: Dict[int, float] = {}

    for k in range(1, min(k_max, M) + 1):
        decomp = (tuple(range(M)),) if k == 1 else entropy_split_partition_by_k(M, ent, k)
        decomp = refine_kmedoids_by_js(units, decomp, bins)

        if method == 'proxy':
            est_bytes = estimate_size_proxy(units, decomp, lane_bits)
        else:
            buf = pack_row_based(units, decomp, lane_bits)
            est_bytes = estimate_size_probe(buf, comp_tool)

        penalty = 16 * k  # bytes; tiny MDL-like term
        score = est_bytes + penalty
        scores[k] = float(score)
        if (best_score is None) or (score < best_score):
            best_score, best_decomp, best_k = score, decomp, k

    return best_decomp, best_k, scores


# =============================
# Compression harness
# =============================

def compress_bytes(buffer_u8: np.ndarray, comp_func) -> Tuple[bytes, int]:
    comped = comp_func(buffer_u8)
    return comped, len(comped)


def test_layouts(data_set: np.ndarray, dataset_name: str, m_when_bytes: int, comp_tool_dict: Dict[str, callable],
                 decomp_list: List[Tuple[Tuple[int, ...], ...]], lane_bits: int, out_log_dir: str = ''):
    data_bytes = data_set.view(np.uint8)
    len_bytes = data_bytes.size
    in_MB = len_bytes / 1e6

    # baseline: original layout (byte stream)
    stats_all = []
    for decomp in decomp_list:
        stats = {
            'dataset name': dataset_name,
            'decomposition': tuple_to_string(decomp),
            'lane_bits': lane_bits,
            'original size (B)': len_bytes,
            'input MB': in_MB,
            'type width (bytes)': m_when_bytes,
        }
        # Build reordered buffer from units according to current lane_bits
        units = extract_units(data_set, lane_bits)
        t_pack0 = time.perf_counter()
        reordered_row = pack_row_based(units, decomp, lane_bits)
        t_pack1 = time.perf_counter()
        t_pack2 = time.perf_counter()
        reordered_col = pack_col_based(units, decomp, lane_bits)
        t_pack3 = time.perf_counter()
        stats['pack_row_based_ms'] = (t_pack1 - t_pack0) * 1e3
        stats['pack_col_based_ms'] = (t_pack3 - t_pack2) * 1e3

        for name, comp in comp_tool_dict.items():
            # Baseline
            t0 = time.perf_counter()
            _, base_sz = compress_bytes(data_bytes, comp)
            t1 = time.perf_counter()

            # Reordered (row-based, single buffer)
            t2 = time.perf_counter()
            _, row_sz = compress_bytes(reordered_row, comp)
            t3 = time.perf_counter()

            # Reordered (col-based, a.k.a. reF)
            t4 = time.perf_counter()
            _, col_sz = compress_bytes(reordered_col, comp)
            t5 = time.perf_counter()

            # Ratios
            def _ratio(sz):
                return (len_bytes / sz) if sz > 0 else float('inf')
            stats[f'standard {name} compressed size (B)'] = base_sz
            stats[f'reordered row-based {name} compressed size (B)'] = row_sz
            stats[f'reordered col-based {name} compressed size (B)'] = col_sz
            # Aliases (keep old columns AND add short reC/reF names)
            stats[f'reC {name} compressed size (B)'] = row_sz
            stats[f'reF {name} compressed size (B)'] = col_sz

            stats[f'standard {name} compression ratio'] = _ratio(base_sz)
            stats[f'reordered row-based {name} compression ratio'] = _ratio(row_sz)
            stats[f'reordered col-based {name} compression ratio'] = _ratio(col_sz)
            # Aliases for ratios
            stats[f'reC {name} compression ratio'] = _ratio(row_sz)
            stats[f'reF {name} compression ratio'] = _ratio(col_sz)

            # Times & Throughput
            stats[f'standard {name} time (ms)'] = (t1 - t0) * 1e3
            stats[f'reordered row-based {name} time (ms)'] = (t3 - t2) * 1e3
            stats[f'reordered col-based {name} time (ms)'] = (t5 - t4) * 1e3
            # Aliases for times (reC/reF)
            stats[f'reC {name} time (ms)'] = (t3 - t2) * 1e3
            stats[f'reF {name} time (ms)'] = (t5 - t4) * 1e3

            def _mbps(dt):
                return in_MB / (dt if dt > 0 else 1e-9)
            stats[f'standard {name} MBps'] = _mbps(t1 - t0)
            stats[f'reordered row-based {name} MBps'] = _mbps(t3 - t2)
            stats[f'reordered col-based {name} MBps'] = _mbps(t5 - t4)
            # Aliases for throughput
            stats[f'reC {name} MBps'] = _mbps(t3 - t2)
            stats[f'reF {name} MBps'] = _mbps(t5 - t4)

            print(
                "decomp: {} : {} std={:.3f} | reF={:.3f} reC={:.3f} "
                "time(ms) std={:.2f}, reF={:.2f}, reC={:.2f}".format(
                    tuple_to_string(decomp),
                    name,
                    _ratio(base_sz),
                    _ratio(col_sz),
                    _ratio(row_sz),
                    (t1 - t0) * 1e3,
                    (t5 - t4) * 1e3,
                    (t3 - t2) * 1e3,
                )
            )

        stats_all.append(stats)

    if out_log_dir:
        os.makedirs(out_log_dir, exist_ok=True)
        pd.DataFrame(stats_all).to_csv(f"{out_log_dir}/{dataset_name}_nibble_{lane_bits}_stats.csv", index=False)

    return stats_all


# =============================
# Driver
# =============================

def main():
    dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/OBS"
    # m_when_bytes is the *byte-lane* count for the dtype (4 for f32, 8 for f64). We infer dtype by reading the file.
    m_when_bytes = 4  # set 4 for float32 datasets; set 8 for float64 datasets

    if not os.path.isdir(dataset_folder):
        print(f"Error: {dataset_folder} is not a valid directory.")
        return

    comp_tool_dict = {'zstd': zstd_comp}

    for file_name in sorted(os.listdir(dataset_folder)):
        dataset_path = os.path.join(dataset_folder, file_name)
        if not (os.path.isfile(dataset_path) and dataset_path.endswith('.tsv')):
            continue

        dataset_name = os.path.splitext(file_name)[0]
        print("Processing Dataset:", dataset_name)

        df = pd.read_csv(dataset_path, sep='\t')
        if m_when_bytes == 4:
            data = df.values[:, 1].astype(np.float32)
        else:
            data = df.values[:, 1].astype(np.float64)

        # === Auto-k on current lane granularity ===
        best_decomp, best_k, scores = choose_k_auto(
            data, lane_bits=LANE_BITS, comp_tool=zstd_comp, method=AUTO_METHOD,
            k_max=4 if LANE_BITS == 4 else 3
        )
        print("auto-k scores (lane_bits=", LANE_BITS, "):", scores, "picked k=", best_k, "decomp=", best_decomp)

        # Evaluate baseline vs best partition with row-based pack
        _ = test_layouts(
            data, dataset_name, m_when_bytes, comp_tool_dict,
            decomp_list=[best_decomp], lane_bits=LANE_BITS, out_log_dir='logs'
        )


if __name__ == "__main__":
    main()
