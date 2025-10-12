#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import csv
import sys
import time
from pathlib import Path
from typing import List

import numpy as np
import openzl.ext as zl  # OpenZL Python bindings


def read_second_column_as_float(path: Path,
                                bits: int,
                                skip_header: bool = False,
                                limit: int | None = None) -> np.ndarray:
    """Read .tsv second column (index 1) as float32/float64."""
    dtype = np.float32 if bits == 32 else np.float64
    vals: List[float] = []
    with path.open("r", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        if skip_header:
            next(reader, None)
        for row in reader:
            if len(row) < 2:
                continue
            s = row[1].strip()
            if not s:
                continue
            try:
                vals.append(float(s))
            except ValueError:
                # skip non-numeric rows
                continue
            if limit is not None and len(vals) >= limit:
                break
    if not vals:
        raise ValueError("No valid float values found in second column.")
    arr = np.asarray(vals, dtype=dtype)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = np.ascontiguousarray(arr)
    return arr


def build_serial_compressor() -> zl.Compressor:
    """Minimal compressor graph for Serial input."""
    comp = zl.Compressor()
    graph = zl.graphs.Compress()(comp)
    comp.select_starting_graph(graph)
    return comp


def compress_serial(comp: zl.Compressor, data: bytes) -> bytes:
    cctx = zl.CCtx()
    cctx.ref_compressor(comp)
    cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
    return cctx.compress([zl.Input(zl.Type.Serial, data)])


def decompress_to_bytes(comp_bytes: bytes) -> bytes:
    dctx = zl.DCtx()
    outs = dctx.decompress(comp_bytes)
    if len(outs) != 1:
        raise RuntimeError("Expected a single output from decompression.")
    return outs[0].content.as_bytes()


def mb_per_s(num_bytes: int, seconds: float) -> float:
    return (num_bytes / (1024 * 1024)) / max(seconds, 1e-9)


def main():
    ap = argparse.ArgumentParser(description="TSV (2nd col) → OpenZL Serial compress/throughput")
    ap.add_argument("--tsv", type=Path, required=True, help="Path to .tsv file")
    ap.add_argument("--bits", type=int, choices=[32, 64], default=64,
                    help="Float width of the second column (default: 64)")
    ap.add_argument("--skip-header", action="store_true",
                    help="Skip first row if file has a header")
    ap.add_argument("--limit", type=int, default=None,
                    help="Optional row cap for quick runs")
    ap.add_argument("--iters", type=int, default=3,
                    help="Repeat comp/decomp to average timings (default: 3)")
    args = ap.parse_args()

    # 1) Load floats (second column)
    arr = read_second_column_as_float(args.tsv, args.bits, args.skip_header, args.limit)
    in_bytes = arr.nbytes
    payload = arr.tobytes()  # feed as Serial bytes to avoid Numeric graph issues

    # 2) Build compressor (Serial)
    comp = build_serial_compressor()

    # 3) Compress (repeat & average)
    comp_sizes, comp_times = [], []
    last_comp = None
    for _ in range(args.iters):
        t0 = time.perf_counter()
        comp_bytes = compress_serial(comp, payload)
        t1 = time.perf_counter()
        comp_times.append(t1 - t0)
        comp_sizes.append(len(comp_bytes))
        last_comp = comp_bytes
    avg_c_time = sum(comp_times) / len(comp_times)
    avg_c_size = int(sum(comp_sizes) / len(comp_sizes))
    cr = (in_bytes / avg_c_size) if avg_c_size > 0 else float("inf")

    # 4) Decompress (repeat & average)
    decomp_times = []
    for _ in range(args.iters):
        t0 = time.perf_counter()
        out_bytes = decompress_to_bytes(last_comp)
        t1 = time.perf_counter()
        decomp_times.append(t1 - t0)
    avg_d_time = sum(decomp_times) / len(decomp_times)

    # 5) Verify round-trip and dtype
    if len(out_bytes) != in_bytes:
        raise RuntimeError("Decompressed size mismatch.")
    out_arr = np.frombuffer(out_bytes, dtype=np.float32 if args.bits == 32 else np.float64)
    if out_arr.shape != arr.shape:
        raise RuntimeError("Decompressed array shape mismatch.")

    # 6) Report
    print("=== OpenZL TSV (second column) Benchmark ===")
    print(f"Path: {args.tsv}")
    print(f"Rows parsed: {arr.size}")
    print(f"Dtype: float{args.bits}")
    print(f"Input size: {in_bytes/1024/1024:.3f} MiB")
    print(f"Compressed size (avg): {avg_c_size/1024/1024:.3f} MiB")
    print(f"Compression Ratio: {cr:.3f}x")
    print(f"Compress Throughput: {mb_per_s(in_bytes, avg_c_time):.2f} MB/s")
    print(f"Decompress Throughput: {mb_per_s(in_bytes, avg_d_time):.2f} MB/s")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
