# -*- coding: utf-8 -*-
"""
Batch lace signals over all files in a folder.

Outputs:
  - prints a compact table to stdout
  - writes lace_signals.csv in the output directory (default: same folder)

Notes:
  - Byte-plane entropies are exact (256 bins).
  - u32 entropy and duplicate ratios use a streaming hash-bucket estimator to stay memory safe.
    (You can switch to exact mode for small files.)

Usage:
  python lace_signals_batch.py /path/to/folder
  python lace_signals_batch.py /path/to/folder --glob "*.f32.raw" --out lace_signals.csv
  python lace_signals_batch.py /path/to/folder --exact-small 20000000
"""

import os
import sys
import csv
import glob
import argparse
import numpy as np


def shannon_entropy_from_counts(counts: np.ndarray) -> float:
    counts = counts.astype(np.float64, copy=False)
    total = counts.sum()
    if total <= 0:
        return 0.0
    p = counts / total
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def entropy_bytes(u8: np.ndarray) -> float:
    counts = np.bincount(u8, minlength=256)
    return shannon_entropy_from_counts(counts)


def _splitmix64(x: np.uint64) -> np.uint64:
    z = (x + np.uint64(0x9E3779B97F4A7C15)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9) & np.uint64(0xFFFFFFFFFFFFFFFF)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB) & np.uint64(0xFFFFFFFFFFFFFFFF)
    return z ^ (z >> np.uint64(31))


def approx_u32_entropy_and_dups(u32: np.ndarray, buckets_pow2: int = 22) -> tuple[float, float, float]:
    """
    Streaming-style estimator:
      - Hash each u32 into M buckets (M = 2^buckets_pow2), count bucket hits.
      - Approx unique estimate: U ~= M * (1 - exp(-n/M)) inverted from occupied buckets.
      - Use bucket-count entropy as a lower-resolution proxy for H(u32).

    Returns:
      (H_u32_proxy, dup1_est, dup2_est)
    """
    n = int(u32.size)
    if n == 0:
        return 0.0, 0.0, 0.0

    M = 1 << buckets_pow2
    mask = M - 1

    # 1-gram
    counts1 = np.zeros(M, dtype=np.uint32)
    h1 = _splitmix64(u32.astype(np.uint64))
    idx1 = (h1 & np.uint64(mask)).astype(np.int64)
    np.add.at(counts1, idx1, 1)
    occ1 = int(np.count_nonzero(counts1))
    p_occ1 = occ1 / M
    # U ~= -M * ln(1 - occ/M); guard numeric edge cases
    if p_occ1 >= 1.0:
        U1 = float(n)
    else:
        U1 = float(-M * np.log(max(1e-12, 1.0 - p_occ1)))
        U1 = min(U1, float(n))

    dup1 = float(1.0 - (U1 / n))

    # entropy proxy over hashed buckets (not true H over symbols, but correlates with dispersion)
    H_u32_proxy = shannon_entropy_from_counts(counts1)

    # 2-gram
    if n < 2:
        return H_u32_proxy, dup1, 0.0

    pairs = (u32[:-1].astype(np.uint64) << np.uint64(32)) | u32[1:].astype(np.uint64)
    counts2 = np.zeros(M, dtype=np.uint32)
    h2 = _splitmix64(pairs)
    idx2 = (h2 & np.uint64(mask)).astype(np.int64)
    np.add.at(counts2, idx2, 1)
    occ2 = int(np.count_nonzero(counts2))
    p_occ2 = occ2 / M
    if p_occ2 >= 1.0:
        U2 = float(n - 1)
    else:
        U2 = float(-M * np.log(max(1e-12, 1.0 - p_occ2)))
        U2 = min(U2, float(n - 1))
    dup2 = float(1.0 - (U2 / (n - 1)))

    return H_u32_proxy, dup1, dup2


def exact_u32_entropy_and_dups(u32: np.ndarray) -> tuple[float, float, float]:
    n = int(u32.size)
    if n == 0:
        return 0.0, 0.0, 0.0

    vals, counts = np.unique(u32, return_counts=True)
    H = shannon_entropy_from_counts(counts)

    uniq = int(vals.size)
    dup1 = float(1.0 - (uniq / n))

    if n < 2:
        return H, dup1, 0.0

    pairs = (u32[:-1].astype(np.uint64) << np.uint64(32)) | u32[1:].astype(np.uint64)
    uniq2 = int(np.unique(pairs).size)
    dup2 = float(1.0 - (uniq2 / (n - 1)))
    return H, dup1, dup2


def process_file(path: str, exact_small_threshold_u32: int, buckets_pow2: int) -> dict:
    raw = np.fromfile(path, dtype=np.uint8)
    if raw.size == 0:
        return {
            "dataset": os.path.basename(path),
            "path": path,
            "bytes": 0,
            "u32_count": 0,
            "H_u32": 0.0,
            "H_b0": 0.0,
            "H_b1": 0.0,
            "H_b2": 0.0,
            "H_b3": 0.0,
            "plane_sum": 0.0,
            "gain_proxy": 0.0,
            "dup1": 0.0,
            "dup2": 0.0,
            "mode": "empty",
        }

    nbytes = int(raw.size - (raw.size % 4))
    raw = raw[:nbytes]
    u32 = raw.view(np.uint32)
    n = int(u32.size)

    planes = raw.reshape(-1, 4)
    b0, b1, b2, b3 = planes[:, 0], planes[:, 1], planes[:, 2], planes[:, 3]

    H_b0 = entropy_bytes(b0)
    H_b1 = entropy_bytes(b1)
    H_b2 = entropy_bytes(b2)
    H_b3 = entropy_bytes(b3)

    if n <= exact_small_threshold_u32:
        H_u32, dup1, dup2 = exact_u32_entropy_and_dups(u32)
        mode = "exact"
    else:
        H_u32, dup1, dup2 = approx_u32_entropy_and_dups(u32, buckets_pow2=buckets_pow2)
        mode = f"approx(M=2^{buckets_pow2})"

    plane_sum = H_b0 + H_b1 + H_b2 + H_b3
    gain_proxy = plane_sum - H_u32

    return {
        "dataset": os.path.basename(path),
        "path": path,
        "bytes": nbytes,
        "u32_count": n,
        "H_u32": float(H_u32),
        "H_b0": float(H_b0),
        "H_b1": float(H_b1),
        "H_b2": float(H_b2),
        "H_b3": float(H_b3),
        "plane_sum": float(plane_sum),
        "gain_proxy": float(gain_proxy),
        "dup1": float(dup1),
        "dup2": float(dup2),
        "mode": mode,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="Folder containing datasets")
    ap.add_argument("--glob", dest="pattern", default="*.f32.raw", help='Glob pattern (default: "*.f32.raw")')
    ap.add_argument("--out", default=None, help="Output CSV filename (default: lace_signals.csv in folder)")
    ap.add_argument("--exact-small", type=int, default=5_000_000,
                    help="Use exact u32 metrics if u32_count <= this (default: 5,000,000)")
    ap.add_argument("--buckets-pow2", type=int, default=22,
                    help="For approx mode: number of buckets is 2^b (default: 22)")
    args = ap.parse_args()

    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        raise SystemExit(f"Not a directory: {folder}")

    paths = sorted(glob.glob(os.path.join(folder, args.pattern)))
    if not paths:
        raise SystemExit(f"No files match {args.pattern} in {folder}")

    out_csv = args.out or os.path.join(folder, "lace_signals.csv")

    rows = []
    for p in paths:
        try:
            rows.append(process_file(p, args.exact_small, args.buckets_pow2))
        except Exception as e:
            rows.append({
                "dataset": os.path.basename(p),
                "path": p,
                "bytes": 0,
                "u32_count": 0,
                "H_u32": np.nan,
                "H_b0": np.nan,
                "H_b1": np.nan,
                "H_b2": np.nan,
                "H_b3": np.nan,
                "plane_sum": np.nan,
                "gain_proxy": np.nan,
                "dup1": np.nan,
                "dup2": np.nan,
                "mode": f"error: {type(e).__name__}: {e}",
            })

    cols = ["dataset", "bytes", "u32_count", "H_u32", "H_b0", "H_b1", "H_b2", "H_b3",
            "plane_sum", "gain_proxy", "dup1", "dup2", "mode", "path"]

    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # stdout summary
    print(f"Folder: {folder}")
    print(f"Files: {len(paths)}   Pattern: {args.pattern}")
    print(f"CSV: {out_csv}")
    print("")
    header = f"{'dataset':40s} {'bytes':>12s} {'H_u32':>8s} {'H_b3':>8s} {'gain':>8s} {'dup1':>8s} {'dup2':>8s} {'mode':>14s}"
    print(header)
    for r in rows:
        ds = (r["dataset"][:37] + "...") if len(r["dataset"]) > 40 else r["dataset"]
        print(f"{ds:40s} {int(r['bytes']):12d} {r['H_u32']:8.3f} {r['H_b3']:8.3f} {r['gain_proxy']:8.3f} {r['dup1']:8.3f} {r['dup2']:8.3f} {r['mode'][:14]:>14s}")


if __name__ == "__main__":
    main()