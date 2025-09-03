# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# """
# Convert all .bin files in a folder to .tsv (one column per file).
# - Supports f16, f32, f64.
# - Each .bin → same basename .tsv.
# - Writes values line by line (one column).
# """
#
# import argparse
# import numpy as np
# from pathlib import Path
#
# DTYPE_MAP = {
#     ("f16", "little"): "<f2",
#     ("f16", "big"):    ">f2",
#     ("f32", "little"): "<f4",
#     ("f32", "big"):    ">f4",
#     ("f64", "little"): "<f8",
#     ("f64", "big"):    ">f8",
# }
#
# def convert_file(bin_path: Path, out_dir: Path, dtype: str, endian: str, fmt: str):
#     key = (dtype, endian)
#     if key not in DTYPE_MAP:
#         raise ValueError(f"Unsupported dtype/endian {key}")
#     np_dtype = np.dtype(DTYPE_MAP[key])
#
#     arr = np.fromfile(bin_path, dtype=np_dtype)
#     if dtype == "f16":
#         arr = arr.astype(np.float32)
#
#     out_path = out_dir / (bin_path.stem + ".tsv")
#     with open(out_path, "w", encoding="utf-8") as f:
#         for val in arr:
#             f.write(f"{format(val, fmt)}\n")
#
#     print(f"Converted {bin_path.name} -> {out_path.name} ({len(arr)} values)")
#
# def main():
#     ap = argparse.ArgumentParser()
#     ap.add_argument("--indir", required=True, help="Folder with .bin files")
#     ap.add_argument("--outdir", required=True, help="Folder to save .tsv files")
#     ap.add_argument("--dtype", choices=["f16", "f32", "f64"], required=True, help="Float type of .bin")
#     ap.add_argument("--endian", choices=["little", "big"], default="little", help="Endianness of .bin")
#     ap.add_argument("--fmt", default=".10g", help="Format specifier for numbers (e.g. .6g, .17g)")
#     args = ap.parse_args()
#
#     indir = Path(args.indir)
#     outdir = Path(args.outdir)
#     outdir.mkdir(parents=True, exist_ok=True)
#
#     for bin_file in indir.glob("*.bin"):
#         convert_file(bin_file, outdir, args.dtype, args.endian, args.fmt)
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Concatenate all .bin files in a folder into ONE .tsv (single column).
- Supports f16, f32, f64 (same dtype/endian for all input files).
- Streams in chunks (memory-friendly).
- Optional recursive traversal and filename pattern.
"""

import argparse
import os
import sys
import numpy as np
from pathlib import Path

DTYPE_MAP = {
    ("f16", "little"): "<f2",
    ("f16", "big"):    ">f2",
    ("f32", "little"): "<f4",
    ("f32", "big"):    ">f4",
    ("f64", "little"): "<f8",
    ("f64", "big"):    ">f8",
}

def iter_bin_files(indir: Path, pattern: str, recursive: bool):
    files = indir.rglob(pattern) if recursive else indir.glob(pattern)
    # Sort for reproducibility
    return sorted(p for p in files if p.is_file())

def append_bin_to_tsv(bin_path: Path, out_f, np_dtype: np.dtype, is_f16: bool, fmt: str, chunk_vals: int) -> int:
    # Validate size divisibility
    try:
        fsize = os.path.getsize(bin_path)
    except OSError as e:
        print(f"[WARN] Cannot stat {bin_path}: {e}", file=sys.stderr)
        return 0

    itemsize = np_dtype.itemsize
    if fsize % itemsize != 0:
        print(f"[WARN] Skipping {bin_path.name}: size {fsize} not divisible by {itemsize}", file=sys.stderr)
        return 0

    count = fsize // itemsize
    if count == 0:
        return 0

    # Memmap and stream
    try:
        arr = np.memmap(bin_path, dtype=np_dtype, mode="r")
    except Exception as e:
        print(f"[WARN] Failed to memmap {bin_path}: {e}", file=sys.stderr)
        return 0

    fmt_str = "{:" + fmt + "}"
    written = 0
    chunk = max(1, int(chunk_vals))

    for start in range(0, count, chunk):
        end = min(start + chunk, count)
        chunk_arr = arr[start:end]
        if is_f16:
            chunk_arr = chunk_arr.astype(np.float32, copy=False)

        # One big write per chunk (much faster than per-line writes)
        lines = "\n".join(fmt_str.format(x) for x in chunk_arr.tolist())
        if lines:
            out_f.write(lines)
            if end < count:
                out_f.write("\n")
        written += (end - start)

    return written

def main():
    ap = argparse.ArgumentParser(description="Make ONE TSV (single column) from all .bin files in a folder.")
    ap.add_argument("--indir", required=True, help="Folder containing .bin files")
    ap.add_argument("--out", required=True, help="Output .tsv path (single file)")
    ap.add_argument("--dtype", choices=["f16", "f32", "f64"], required=True, help="Float type for ALL .bin files")
    ap.add_argument("--endian", choices=["little", "big"], default="little", help="Endianness for ALL .bin files")
    ap.add_argument("--fmt", default=".10g", help="Numeric format (e.g. .6g, .17g). Default: .10g")
    ap.add_argument("--pattern", default="*.bin", help="Filename glob pattern. Default: *.bin")
    ap.add_argument("--recursive", action="store_true", help="Recurse into subdirectories")
    ap.add_argument("--chunk", type=int, default=2_000_000, help="Values per chunk (default: 2,000,000)")
    args = ap.parse_args()

    indir = Path(args.indir)
    if not indir.exists() or not indir.is_dir():
        print(f"Error: --indir '{indir}' does not exist or is not a directory.", file=sys.stderr)
        sys.exit(2)

    np_dtype = np.dtype(DTYPE_MAP[(args.dtype, args.endian)])
    is_f16 = (args.dtype == "f16")

    files = iter_bin_files(indir, args.pattern, args.recursive)
    if not files:
        print("No input files found.", file=sys.stderr)
        sys.exit(1)

    total_files = 0
    total_values = 0

    # Open output once and append all values
    try:
        with open(args.out, "w", encoding="utf-8", newline="\n") as out_f:
            first_file = True
            for bin_file in files:
                appended = append_bin_to_tsv(bin_file, out_f, np_dtype, is_f16, args.fmt, args.chunk)
                if appended > 0:
                    total_files += 1
                    total_values += appended
                    # Ensure exactly one newline between files if next file has data
                    # (avoid trailing blank line at end)
                    out_f.write("\n")
                    print(f"[OK] {bin_file} → appended {appended} values")
                else:
                    print(f"[SKIP] {bin_file}")
    except OSError as e:
        print(f"Error: cannot write output file '{args.out}': {e}", file=sys.stderr)
        sys.exit(1)

    # Trim a possible final trailing newline (optional; TSV readers don't mind)
    # with open(args.out, "rb+") as f:
    #     f.seek(0, os.SEEK_END)
    #     if f.tell() > 0:
    #         f.seek(-1, os.SEEK_END)
    #         if f.read(1) == b"\n":
    #             f.seek(-1, os.SEEK_END)
    #             f.truncate()

    print(f"Done. {total_files} files, {total_values} values → {args.out}")

if __name__ == "__main__":
    main()
