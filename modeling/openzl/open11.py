#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import csv
import sys
import time
from pathlib import Path
from typing import List, Iterable, Tuple, Optional

import numpy as np
import openzl.ext as zl  # OpenZL Python bindings


# ---------- I/O helpers ----------

def read_second_column_as_float(path: Path,
                                bits: int,
                                skip_header: bool = False,
                                limit: Optional[int] = None) -> np.ndarray:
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
            s = row[1].strip()  # <-- SECOND COLUMN
            if not s:
                continue
            try:
                vals.append(float(s))
            except ValueError:
                continue
            if limit is not None and len(vals) >= limit:
                break
    if not vals:
        raise ValueError("No valid float values found in second column.")
    arr = np.asarray(vals, dtype=dtype)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = np.ascontiguousarray(arr)
    return arr


def iter_input_files(target: Path, recursive: bool, pattern: str) -> Iterable[Path]:
    if target.is_file():
        yield target
    else:
        globber = target.rglob if recursive else target.glob
        yield from (p for p in globber(pattern) if p.is_file())


# ---------- OpenZL helpers ----------

def build_serial_compressor() -> zl.Compressor:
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


# ---------- Metrics ----------

def gib_per_s(num_bytes: int, seconds: float) -> float:
    """Throughput in GiB/s (binary GB)."""
    return (num_bytes / (1024 ** 3)) / max(seconds, 1e-9)


def bench_one_file(tsv_path: Path,
                   bits: int,
                   skip_header: bool,
                   limit: Optional[int],
                   iters: int,
                   comp: zl.Compressor) -> Tuple[str, int, str, float, float, float, float, str]:
    """
    Returns:
      (Dataset, Rows, Dtype, InputMiB, CompressedMiB, CR, Comp_GBps, Decomp_GBps, Path)
    """
    arr = read_second_column_as_float(tsv_path, bits, skip_header, limit)
    in_bytes = arr.nbytes
    payload = arr.tobytes()

    # Compress (avg timing)
    comp_sizes, comp_times = [], []
    last_comp = None
    for _ in range(iters):
        t0 = time.perf_counter()
        comp_bytes = compress_serial(comp, payload)
        t1 = time.perf_counter()
        comp_times.append(t1 - t0)
        comp_sizes.append(len(comp_bytes))
        last_comp = comp_bytes
    avg_c_time = sum(comp_times) / len(comp_times)
    avg_c_size = int(sum(comp_sizes) / len(comp_sizes))
    cr = (in_bytes / avg_c_size) if avg_c_size > 0 else float("inf")

    # Decompress (avg timing)
    decomp_times = []
    for _ in range(iters):
        t0 = time.perf_counter()
        out_bytes = decompress_to_bytes(last_comp)
        t1 = time.perf_counter()
        decomp_times.append(t1 - t0)
    avg_d_time = sum(decomp_times) / len(decomp_times)

    # Verify
    if len(out_bytes) != in_bytes:
        raise RuntimeError(f"[{tsv_path.name}] Decompressed size mismatch.")
    out_arr = np.frombuffer(out_bytes, dtype=np.float32 if bits == 32 else np.float64)
    if out_arr.shape != arr.shape:
        raise RuntimeError(f"[{tsv_path.name}] Decompressed array shape mismatch.")

    # Sizes (for reference)
    in_mib = in_bytes / (1024 ** 2)
    comp_mib = avg_c_size / (1024 ** 2)

    # Throughputs in GB/s (GiB/s)
    comp_gbps = gib_per_s(in_bytes, avg_c_time)
    decomp_gbps = gib_per_s(in_bytes, avg_d_time)

    return (
        tsv_path.stem,
        arr.size,
        f"float{bits}",
        in_mib,
        comp_mib,
        cr,
        comp_gbps,
        decomp_gbps,
        str(tsv_path),
    )


# ---------- Main ----------

def main():
    ap = argparse.ArgumentParser(
        description="Scan .tsv files, read 2nd column, compress with OpenZL (Serial), write summary CSV with GB/s."
    )
    ap.add_argument("--in", dest="inp", type=Path, required=True,
                    help="Path to a .tsv file OR a directory containing .tsv files")
    ap.add_argument("--out", type=Path, default=None,
                    help="Output CSV path (default: openzl_summary_<name>.csv)")
    ap.add_argument("--pattern", type=str, default="*.tsv",
                    help="Glob pattern when input is a directory (default: *.tsv)")
    ap.add_argument("--recursive", action="store_true",
                    help="Recurse into subdirectories when input is a directory")
    ap.add_argument("--bits", type=int, choices=[32, 64], default=64,
                    help="Float width of the second column (default: 64)")
    ap.add_argument("--skip-header", action="store_true",
                    help="Skip first row if files have a header")
    ap.add_argument("--limit", type=int, default=None,
                    help="Optional row cap per file (quick runs)")
    ap.add_argument("--iters", type=int, default=3,
                    help="Repeat comp/decomp to average timings (default: 3)")
    args = ap.parse_args()

    target = args.inp
    files = list(iter_input_files(target, args.recursive, args.pattern))
    if not files:
        print("No input files found.", file=sys.stderr)
        sys.exit(2)

    # Default output name
    if args.out is None:
        base = target.stem if target.is_file() else target.name
        args.out = Path.cwd() / f"openzl_summary_{base}.csv"

    comp = build_serial_compressor()

    header = [
        "Dataset", "Rows", "Dtype",
        "InputMiB", "CompressedMiB", "CompressionRatio",
        "Comp_GBps", "Decomp_GBps", "Path"
    ]

    rows = []
    for f in files:
        try:
            ds, nrows, dtype, in_mib, comp_mib, cr, comp_gb, decomp_gb, path_str = bench_one_file(
                f, args.bits, args.skip_header, args.limit, args.iters, comp
            )
            rows.append([
                ds, nrows, dtype,
                f"{in_mib:.6f}", f"{comp_mib:.6f}", f"{cr:.6f}",
                f"{comp_gb:.6f}", f"{decomp_gb:.6f}", path_str
            ])
            print(f"[OK] {f.name}: CR={cr:.3f}  C={comp_gb:.3f} GB/s  D={decomp_gb:.3f} GB/s")
        except Exception as e:
            print(f"[SKIP] {f} -> {e}", file=sys.stderr)

    if not rows:
        print("No successful results.", file=sys.stderr)
        sys.exit(3)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as outf:
        w = csv.writer(outf)
        w.writerow(header)
        w.writerows(rows)

    print(f"\nWrote summary: {args.out}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
