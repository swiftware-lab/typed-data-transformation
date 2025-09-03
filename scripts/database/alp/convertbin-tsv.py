#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Convert all .bin files in a folder to .tsv (two columns: idx, value).

- Writes one .tsv per .bin with the same basename (e.g., data.bin -> data.tsv).
- Column 1: idx (0-based), Column 2: value
- Supports f16, f32, f64 with specified endianness.
- Can infer dtype from filename suffixes like *_f16.bin / *_f32.bin / *_f64.bin.
- Streams in chunks, so it works for very large files.

Examples
--------
# Simple (all files are little-endian float32)
python bin2tsv.py --indir "/path/to/folder" --dtype f32 --endian little

# Big-endian float64, search recursively
python bin2tsv.py --indir "/path/to/folder" --dtype f64 --endian big --recursive

# Try to infer dtype from file names like *_f32.bin; fallback to f32
python bin2tsv.py --indir "/path/to/folder" --infer-dtype --dtype f32

"""

import argparse
from pathlib import Path
import numpy as np
import sys

DTYPE_MAP = {
    ("f16", "little"): "<f2",
    ("f16", "big"):    ">f2",
    ("f32", "little"): "<f4",
    ("f32", "big"):    ">f4",
    ("f64", "little"): "<f8",
    ("f64", "big"):    ">f8",
}

def infer_dtype_from_name(path: Path):
    name = path.name.lower()
    if "_f16" in name:
        return "f16"
    if "_f32" in name:
        return "f32"
    if "_f64" in name:
        return "f64"
    # Common alternates
    if name.endswith(".f16.bin") or ".f16." in name:
        return "f16"
    if name.endswith(".f32.bin") or ".f32." in name:
        return "f32"
    if name.endswith(".f64.bin") or ".f64." in name:
        return "f64"
    return None

def dtype_to_numpy(dtype: str, endian: str) -> np.dtype:
    key = (dtype, endian)
    if key not in DTYPE_MAP:
        raise ValueError(f"Unsupported dtype/endian {key}. Use f16/f32/f64 with little/big.")
    return np.dtype(DTYPE_MAP[key])

def convert_one(bin_path: Path, out_path: Path, dtype_np: np.dtype, chunk_elems: int = 2_000_000):
    """Stream-read a .bin file of dtype_np and write TSV with columns: idx, value."""
    elem_size = dtype_np.itemsize
    file_size = bin_path.stat().st_size
    if file_size % elem_size != 0:
        print(f"[WARN] {bin_path} size {file_size} is not a multiple of element size {elem_size}. "
              f"Truncating the last {file_size % elem_size} bytes.", file=sys.stderr)
    total_elems = file_size // elem_size

    with open(bin_path, "rb") as f_in, open(out_path, "w", encoding="utf-8") as f_out:
        # header
        f_out.write("idx\tvalue\n")

        idx_start = 0
        # Compute how many bytes per chunk
        bytes_per_chunk = chunk_elems * elem_size

        while idx_start < total_elems:
            # Read a chunk
            to_read = min(total_elems - idx_start, chunk_elems)
            buf = f_in.read(to_read * elem_size)
            if not buf:
                break
            arr = np.frombuffer(buf, dtype=dtype_np, count=to_read)

            # Build index column
            idxs = np.arange(idx_start, idx_start + to_read, dtype=np.int64)

            # Write lines: "idx\tvalue\n"
            # Use vectorized join for speed
            # Convert to strings efficiently
            idx_strs = idxs.astype(str)
            val_strs = arr.astype(object).astype(str)  # robust for special floats

            # Interleave with tabs and newlines
            lines = [f"{i}\t{v}\n" for i, v in zip(idx_strs, val_strs)]
            f_out.writelines(lines)

            idx_start += to_read

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--indir", required=True, type=Path, help="Folder containing .bin files")
    ap.add_argument("--outdir", type=Path, default=None,
                    help="Where to put .tsv files (default: same as input file's folder)")
    ap.add_argument("--dtype", choices=["f16", "f32", "f64"], default="f32",
                    help="Element type (used if inference disabled or fails)")
    ap.add_argument("--endian", choices=["little", "big"], default="little",
                    help="Endianness")
    ap.add_argument("--infer-dtype", action="store_true",
                    help="Infer dtype from filename (e.g., *_f32.bin), fallback to --dtype")
    ap.add_argument("--recursive", action="store_true",
                    help="Search recursively for .bin files")
    ap.add_argument("--chunk-elems", type=int, default=2_000_000,
                    help="Elements per chunk (tune for memory/perf)")
    args = ap.parse_args()

    pattern = "**/*.bin" if args.recursive else "*.bin"
    bin_files = sorted(args.indir.glob(pattern))

    if not bin_files:
        print(f"[INFO] No .bin files found in {args.indir} (recursive={args.recursive}).")
        return

    for bin_path in bin_files:
        # Decide dtype
        use_dtype = args.dtype
        if args.infer_dtype:
            inferred = infer_dtype_from_name(bin_path)
            if inferred:
                use_dtype = inferred

        dtype_np = dtype_to_numpy(use_dtype, args.endian)

        # Output path
        outdir = args.outdir if args.outdir else bin_path.parent
        outdir.mkdir(parents=True, exist_ok=True)
        out_path = outdir / (bin_path.stem + ".tsv")

        print(f"[OK] {bin_path} -> {out_path}  (dtype={use_dtype}, endian={args.endian})")
        convert_one(bin_path, out_path, dtype_np, chunk_elems=args.chunk_elems)

if __name__ == "__main__":
    main()
