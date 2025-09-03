# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# """
# Blosc2 folder benchmark (raw .bin arrays)
#
# - Walks a directory (optionally recursive) and compresses each file with Blosc2.
# - Reports per-file compression ratio and compression/decompression throughputs.
# - Validates round-trip (optional).
# - Robust codec mapping (works even if ZSTDSEQ is not available in your blosc2 build).
#
# Examples
# --------
# python blosc_bench_dir.py \
#   --indir "/home/jamalids/Downloads/SDRBENCH-Hurricane-ISABEL-100x500x500/100x500x500" \
#   --ext .bin --dtype f32 \
#   --codec zstd --clevel 7 --threads 8 \
#   --measure_decompress --csv "/home/jamalids/Downloads/isabel_blosc2.csv"
#
# # Other useful flags:
# #   --shuffle auto|shuffle|bitshuffle|noshuffle   (default: auto)
# #   --recursive                                   (scan subfolders)
# #   --validate                                    (verify decompressed == original)
# """
#
# import os
# import argparse
# import time
# import csv
# from typing import Iterable, Tuple
# import numpy as np
#
# try:
#     import blosc2
# except Exception as e:
#     raise SystemExit(f"ERROR: blosc2 is required. Try: pip install -U blosc2\n{e}")
#
# # ------------------------------ codec / filter helpers ------------------------------
#
# def codec_from_str(name: str):
#     """
#     Map user string -> blosc2.Codec.* with safe fallback when ZSTDSEQ is not available.
#     """
#     n = (name or "").strip().lower()
#     base = {
#         "blosclz": getattr(blosc2.Codec, "BLOSCLZ"),
#         "lz4":     getattr(blosc2.Codec, "LZ4"),
#         "lz4hc":   getattr(blosc2.Codec, "LZ4HC"),
#         "zlib":    getattr(blosc2.Codec, "ZLIB"),
#         "zstd":    getattr(blosc2.Codec, "ZSTD"),   # always present
#     }
#     if n in base:
#         return base[n]
#     if n in ("zstdseq", "zstd-seq", "zstd_seq"):
#         if hasattr(blosc2.Codec, "ZSTDSEQ"):
#             return getattr(blosc2.Codec, "ZSTDSEQ")
#         raise ValueError(f"Requested codec '{name}' but this blosc2 ({blosc2.__version__}) "
#                          f"does not expose Codec.ZSTDSEQ. Use --codec zstd instead.")
#     raise ValueError(f"Unknown codec '{name}'. Choose from: blosclz, lz4, lz4hc, zlib, zstd")
#
# def filters_from_shuffle(shuffle: str, typesize: int):
#     """
#     Return (filters, filters_meta) for CParams based on shuffle mode.
#     """
#     s = (shuffle or "auto").lower()
#     # Fall back if NOFILTER const is missing (older builds)
#     NOFILTER = getattr(blosc2.Filter, "NOFILTER", 0)
#     if s == "shuffle":
#         return [blosc2.Filter.SHUFFLE], [0]
#     if s == "bitshuffle":
#         return [blosc2.Filter.BITSHUFFLE], [0]
#     if s == "noshuffle":
#         return [NOFILTER], [0]
#     # auto
#     if typesize > 1:
#         return [blosc2.Filter.SHUFFLE], [0]
#     return [NOFILTER], [0]
#
# def typesize_from_dtype(dtype_str: str) -> Tuple[np.dtype, int]:
#     """
#     Normalize dtype flag to numpy dtype and element size for Blosc's typesize.
#     """
#     m = {
#         "f32": np.float32,
#         "f64": np.float64,
#         "u16": np.uint16,
#         "i16": np.int16,
#         "u8":  np.uint8,
#         "i8":  np.int8,
#         "u32": np.uint32,
#         "i32": np.int32,
#         "u64": np.uint64,
#         "i64": np.int64,
#     }
#     if dtype_str not in m:
#         raise ValueError(f"--dtype {dtype_str} not supported. Try one of: {', '.join(m.keys())}")
#     dt = np.dtype(m[dtype_str])
#     return dt, int(dt.itemsize)
#
# # ------------------------------ file iteration ------------------------------
#
# def iter_files(indir: str, exts: Iterable[str], recursive: bool) -> Iterable[str]:
#     exts = tuple(e.lower() if e.startswith('.') else f".{e.lower()}" for e in exts)
#     if os.path.isfile(indir):
#         yield indir
#         return
#     if recursive:
#         for root, _, files in os.walk(indir):
#             for f in files:
#                 if f.lower().endswith(exts):
#                     yield os.path.join(root, f)
#     else:
#         for f in sorted(os.listdir(indir)):
#             p = os.path.join(indir, f)
#             if os.path.isfile(p) and f.lower().endswith(exts):
#                 yield p
#
# # ------------------------------ timing / metrics ------------------------------
#
# def gbps(nbytes: int, seconds: float) -> float:
#     if seconds <= 0.0:
#         return float("inf")
#     return (nbytes / 1e9) / seconds
#
# def ratio(original_bytes: int, compressed_bytes: int) -> float:
#     if compressed_bytes <= 0:
#         return float("inf")
#     return float(original_bytes) / float(compressed_bytes)
#
# # ------------------------------ core work ------------------------------
#
# def load_raw_bytes(path: str, dtype: np.dtype) -> bytes:
#     # Fast streaming into memory (contiguous). Using fromfile is fine here.
#     arr = np.fromfile(path, dtype=dtype)
#     # View as bytes without copying when possible
#     try:
#         bview = arr.view(np.uint8)
#         return bview.tobytes()  # contiguous
#     except Exception:
#         return arr.tobytes()
#
# def compress_once(buf: bytes, cparams: blosc2.CParams) -> Tuple[bytes, float]:
#     t0 = time.perf_counter()
#     cbytes = blosc2.compress2(buf, cparams=cparams)
#     t1 = time.perf_counter()
#     return cbytes, (t1 - t0)
#
# def decompress_once(cbytes: bytes) -> Tuple[bytes, float]:
#     t0 = time.perf_counter()
#     out = blosc2.decompress2(cbytes)
#     t1 = time.perf_counter()
#     return out, (t1 - t0)
#
# def run_on_file(path: str,
#                 np_dtype: np.dtype,
#                 typesize: int,
#                 codec_name: str,
#                 clevel: int,
#                 nthreads: int,
#                 shuffle: str,
#                 measure_decomp: bool,
#                 validate: bool) -> dict:
#
#     raw = load_raw_bytes(path, np_dtype)
#     nbytes = len(raw)
#
#     codec = codec_from_str(codec_name)
#     filters, filters_meta = filters_from_shuffle(shuffle, typesize)
#
#     # Let Blosc2 do the threading; do not also parallelize at Python level
#     blosc2.set_nthreads(max(1, int(nthreads)))
#
#     cparams = blosc2.CParams(
#         clevel=int(clevel),
#         codec=codec,
#         typesize=int(typesize),
#         nthreads=int(nthreads),
#         filters=filters,
#         filters_meta=filters_meta,
#     )
#
#     cbytes, t_comp = compress_once(raw, cparams)
#     comp_size = len(cbytes)
#
#     comp_ratio = ratio(nbytes, comp_size)
#     comp_gbps  = gbps(nbytes, t_comp)
#
#     decomp_time = None
#     decomp_gbps = None
#
#     if measure_decomp or validate:
#         decomp, t_decomp = decompress_once(cbytes)
#         decomp_time = t_decomp
#         decomp_gbps = gbps(nbytes, t_decomp)
#         if validate and decomp != raw:
#             raise RuntimeError(f"Validation failed: decompressed bytes differ for {path}")
#
#     return {
#         "file": path,
#         "size_bytes": nbytes,
#         "codec": codec_name,
#         "clevel": clevel,
#         "threads": nthreads,
#         "typesize": typesize,
#         "shuffle": shuffle,
#         "comp_size_bytes": comp_size,
#         "comp_ratio": comp_ratio,
#         "comp_time_s": t_comp,
#         "comp_throughput_gbps": comp_gbps,
#         "decomp_time_s": (decomp_time if decomp_time is not None else 0.0),
#         "decomp_throughput_gbps": (decomp_gbps if decomp_gbps is not None else 0.0),
#     }
#
# # ------------------------------ CLI ------------------------------
#
# def main():
#     ap = argparse.ArgumentParser(description="Blosc2 benchmark over a folder of .bin files.")
#     ap.add_argument("--indir", required=True, help="Directory to scan OR a single .bin file.")
#     ap.add_argument("--ext", default=".bin.f32", help="File extension filter (e.g., .bin).")
#     ap.add_argument("--recursive", action="store_true", help="Recurse into subfolders.")
#     ap.add_argument("--dtype", default="f32",
#                     choices=["f32","f64","u16","i16","u8","i8","u32","i32","u64","i64"],
#                     help="Element dtype used to interpret the raw file (typesize drives shuffle).")
#     ap.add_argument("--codec", default="zstd", help="blosclz | lz4 | lz4hc | zlib | zstd | zstdseq")
#     ap.add_argument("--clevel", type=int, default=7, help="Blosc2 compression level (0..9).")
#     ap.add_argument("--threads", type=int, default=8, help="Threads for Blosc2 nthreads.")
#     ap.add_argument("--shuffle", default="auto",
#                     choices=["auto", "shuffle", "bitshuffle", "noshuffle"],
#                     help="Filter policy (auto picks SHUFFLE for typesize>1).")
#     ap.add_argument("--measure_decompress", action="store_true",
#                     help="Also time decompression.")
#     ap.add_argument("--validate", action="store_true",
#                     help="Verify that decompressed bytes equal original.")
#     ap.add_argument("--csv", default="", help="Where to write CSV results (per-file rows).")
#     args = ap.parse_args()
#
#     np_dtype, typesize = typesize_from_dtype(args.dtype)
#
#     files = list(iter_files(args.indir, [args.ext], args.recursive))
#     if not files:
#         raise SystemExit("No matching files found.")
#
#     # CSV setup
#     writer = None
#     csv_fp = None
#     if args.csv:
#         os.makedirs(os.path.dirname(args.csv) or ".", exist_ok=True)
#         csv_fp = open(args.csv, "w", newline="")
#         writer = csv.writer(csv_fp, delimiter=',')
#         writer.writerow([
#             "file","size_bytes","codec","clevel","threads","typesize","shuffle",
#             "comp_size_bytes","comp_ratio","comp_time_s","comp_throughput_gbps",
#             "decomp_time_s","decomp_throughput_gbps"
#         ])
#
#     # Process
#     for f in files:
#         try:
#             res = run_on_file(
#                 path=f,
#                 np_dtype=np_dtype,
#                 typesize=typesize,
#                 codec_name=args.codec,
#                 clevel=args.clevel,
#                 nthreads=args.threads,
#                 shuffle=args.shuffle,
#                 measure_decomp=args.measure_decompress,
#                 validate=args.validate
#             )
#             # Pretty print
#             print(f"[OK] {f}")
#             print(f"     size={res['size_bytes']:,}  codec={res['codec']}  clevel={res['clevel']}  "
#                   f"threads={res['threads']}  shuffle={res['shuffle']}")
#             print(f"     ratio={res['comp_ratio']:.3f}  "
#                   f"comp: {res['comp_time_s']:.4f}s ({res['comp_throughput_gbps']:.3f} GB/s)  "
#                   f"decomp: {res['decomp_time_s']:.4f}s ({res['decomp_throughput_gbps']:.3f} GB/s)")
#
#             if writer:
#                 writer.writerow([
#                     res["file"], res["size_bytes"], res["codec"], res["clevel"], res["threads"],
#                     res["typesize"], res["shuffle"], res["comp_size_bytes"], f"{res['comp_ratio']:.6f}",
#                     f"{res['comp_time_s']:.6f}", f"{res['comp_throughput_gbps']:.6f}",
#                     f"{res['decomp_time_s']:.6f}", f"{res['decomp_throughput_gbps']:.6f}"
#                 ])
#         except Exception as e:
#             print(f"[SKIP] {f} ({e})")
#
#     if csv_fp:
#         csv_fp.close()
#         print(f"\nSaved CSV → {args.csv}")
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os, argparse, time, csv
from typing import Iterable, Tuple
import numpy as np

try:
    import blosc2
except Exception as e:
    raise SystemExit(f"ERROR: blosc2 is required. Try: pip install -U blosc2\n{e}")

# ------------------------------ codec / filter helpers ------------------------------

def codec_from_str(name: str):
    n = (name or "").strip().lower()
    base = {
        "blosclz": getattr(blosc2.Codec, "BLOSCLZ"),
        "lz4":     getattr(blosc2.Codec, "LZ4"),
        "lz4hc":   getattr(blosc2.Codec, "LZ4HC"),
        "zlib":    getattr(blosc2.Codec, "ZLIB"),
        "zstd":    getattr(blosc2.Codec, "ZSTD"),
    }
    if n in base:
        return base[n]
    if n in ("zstdseq", "zstd-seq", "zstd_seq"):
        if hasattr(blosc2.Codec, "ZSTDSEQ"):
            return getattr(blosc2.Codec, "ZSTDSEQ")
        raise ValueError(f"Requested codec '{name}' but this blosc2 ({blosc2.__version__}) "
                         f"does not expose Codec.ZSTDSEQ. Use --codec zstd instead.")
    raise ValueError(f"Unknown codec '{name}'. Choose from: blosclz, lz4, lz4hc, zlib, zstd")

def filters_from_shuffle(shuffle: str, typesize: int):
    s = (shuffle or "auto").lower()
    NOFILTER = getattr(blosc2.Filter, "NOFILTER", 0)
    if s == "shuffle":
        return [blosc2.Filter.SHUFFLE], [0]
    if s == "bitshuffle":
        return [blosc2.Filter.BITSHUFFLE], [0]
    if s == "noshuffle":
        return [NOFILTER], [0]
    return ([blosc2.Filter.SHUFFLE], [0]) if typesize > 1 else ([NOFILTER], [0])

def typesize_from_dtype(dtype_str: str) -> Tuple[np.dtype, int]:
    m = {
        "f32": np.float32, "f64": np.float64,
        "u16": np.uint16,  "i16": np.int16,
        "u8":  np.uint8,   "i8":  np.int8,
        "u32": np.uint32,  "i32": np.int32,
        "u64": np.uint64,  "i64": np.int64,
    }
    if dtype_str not in m:
        raise ValueError(f"--dtype {dtype_str} not supported. Try one of: {', '.join(m.keys())}")
    dt = np.dtype(m[dtype_str])
    return dt, int(dt.itemsize)

# ------------------------------ file iteration ------------------------------

def iter_files(indir: str, exts: Iterable[str], recursive: bool) -> Iterable[str]:
    exts = tuple(e.lower() if e.startswith('.') else f".{e.lower()}" for e in exts)
    if os.path.isfile(indir):
        yield indir; return
    if recursive:
        for root, _, files in os.walk(indir):
            for f in files:
                if f.lower().endswith(exts):
                    yield os.path.join(root, f)
    else:
        for f in sorted(os.listdir(indir)):
            p = os.path.join(indir, f)
            if os.path.isfile(p) and f.lower().endswith(exts):
                yield p

# ------------------------------ timing / metrics ------------------------------

def gbps(nbytes: int, seconds: float) -> float:
    if seconds <= 0.0: return float("inf")
    return (nbytes / 1e9) / seconds

def mbps(nbytes: int, seconds: float) -> float:
    if seconds <= 0.0: return float("inf")
    return (nbytes / 1e6) / seconds

def ratio(original_bytes: int, compressed_bytes: int) -> float:
    if compressed_bytes <= 0: return float("inf")
    return float(original_bytes) / float(compressed_bytes)

# ------------------------------ core work ------------------------------

def load_raw_bytes(path: str, dtype: np.dtype) -> bytes:
    arr = np.fromfile(path, dtype=dtype)
    try:
        return arr.view(np.uint8).tobytes()
    except Exception:
        return arr.tobytes()

def compress_once(buf: bytes, cparams: blosc2.CParams):
    t0 = time.perf_counter()
    cbytes = blosc2.compress2(buf, cparams=cparams)
    t1 = time.perf_counter()
    return cbytes, (t1 - t0)

def decompress_once(cbytes: bytes):
    t0 = time.perf_counter()
    out = blosc2.decompress2(cbytes)
    t1 = time.perf_counter()
    return out, (t1 - t0)

def run_on_file(path: str, np_dtype: np.dtype, typesize: int,
                codec_name: str, clevel: int, nthreads: int, shuffle: str,
                measure_decomp: bool, validate: bool) -> dict:

    raw = load_raw_bytes(path, np_dtype)
    nbytes = len(raw)

    codec = codec_from_str(codec_name)
    filters, filters_meta = filters_from_shuffle(shuffle, typesize)

    blosc2.set_nthreads(max(1, int(nthreads)))
    cparams = blosc2.CParams(
        clevel=int(clevel), codec=codec, typesize=int(typesize),
        nthreads=int(nthreads), filters=filters, filters_meta=filters_meta,
    )

    cbytes, t_comp = compress_once(raw, cparams)
    comp_size = len(cbytes)
    comp_ratio = ratio(nbytes, comp_size)
    comp_gbps  = gbps(nbytes, t_comp)
    comp_mbps  = mbps(nbytes, t_comp)

    decomp_time = 0.0
    decomp_gbps = 0.0
    decomp_mbps = 0.0

    if measure_decomp or validate:
        decomp, t_decomp = decompress_once(cbytes)
        decomp_time = t_decomp
        decomp_gbps = gbps(nbytes, t_decomp)
        decomp_mbps = mbps(nbytes, t_decomp)
        if validate and decomp != raw:
            raise RuntimeError(f"Validation failed: decompressed bytes differ for {path}")

    return {
        "file": path, "size_bytes": nbytes, "codec": codec_name, "clevel": clevel,
        "threads": nthreads, "typesize": typesize, "shuffle": shuffle,
        "comp_size_bytes": comp_size, "comp_ratio": comp_ratio,
        "comp_time_s": t_comp, "comp_throughput_gbps": comp_gbps, "comp_throughput_MBps": comp_mbps,
        "decomp_time_s": decomp_time, "decomp_throughput_gbps": decomp_gbps, "decomp_throughput_MBps": decomp_mbps,
    }

# ------------------------------ CLI ------------------------------

def main():
    ap = argparse.ArgumentParser(description="Blosc2 benchmark over a folder of .bin files.")
    ap.add_argument("--indir", required=True, help="Directory to scan OR a single .bin file.")
    ap.add_argument("--ext", default=".bin.f32", help="File extension filter (e.g., .bin.f32).")
    ap.add_argument("--recursive", action="store_true", help="Recurse into subfolders.")
    ap.add_argument("--dtype", default="f32",
                    choices=["f32","f64","u16","i16","u8","i8","u32","i32","u64","i64"],
                    help="Element dtype used to interpret the raw file (typesize drives shuffle).")
    ap.add_argument("--codec", default="zstd", help="blosclz | lz4 | lz4hc | zlib | zstd | zstdseq")
    ap.add_argument("--clevel", type=int, default=7, help="Blosc2 compression level (0..9).")
    ap.add_argument("--threads", type=int, default=8, help="Threads for Blosc2 nthreads.")
    ap.add_argument("--shuffle", default="auto",
                    choices=["auto", "shuffle", "bitshuffle", "noshuffle"],
                    help="Filter policy (auto picks SHUFFLE for typesize>1).")
    ap.add_argument("--measure_decompress", action="store_true", help="Also time decompression.")
    ap.add_argument("--validate", action="store_true", help="Verify decompressed == original.")
    ap.add_argument("--csv", default="", help="Write CSV results here.")
    args = ap.parse_args()

    np_dtype, typesize = typesize_from_dtype(args.dtype)

    files = list(iter_files(args.indir, [args.ext], args.recursive))
    if not files:
        raise SystemExit("No matching files found.")

    writer = None
    csv_fp = None
    if args.csv:
        os.makedirs(os.path.dirname(args.csv) or ".", exist_ok=True)
        csv_fp = open(args.csv, "w", newline="")
        writer = csv.writer(csv_fp, delimiter=',')
        writer.writerow([
            "file","size_bytes","codec","clevel","threads","typesize","shuffle",
            "comp_size_bytes","comp_ratio","comp_time_s","comp_throughput_gbps","comp_throughput_MBps",
            "decomp_time_s","decomp_throughput_gbps","decomp_throughput_MBps"
        ])

    # Aggregates for ONE overall ratio & throughputs
    total_raw_bytes = 0
    total_comp_bytes = 0
    total_comp_time = 0.0
    total_decomp_time = 0.0

    for f in files:
        try:
            res = run_on_file(
                path=f, np_dtype=np_dtype, typesize=typesize,
                codec_name=args.codec, clevel=args.clevel, nthreads=args.threads,
                shuffle=args.shuffle, measure_decomp=args.measure_decompress, validate=args.validate
            )
            print(f"[OK] {f}")
            print(f"     size={res['size_bytes']:,}  codec={res['codec']}  clevel={res['clevel']}  "
                  f"threads={res['threads']}  shuffle={res['shuffle']}")
            print(f"     ratio={res['comp_ratio']:.3f}  "
                  f"comp: {res['comp_time_s']:.4f}s ({res['comp_throughput_gbps']:.3f} GB/s, {res['comp_throughput_MBps']:.1f} MB/s)  "
                  f"decomp: {res['decomp_time_s']:.4f}s ({res['decomp_throughput_gbps']:.3f} GB/s, {res['decomp_throughput_MBps']:.1f} MB/s)")

            if writer:
                writer.writerow([
                    res["file"], res["size_bytes"], res["codec"], res["clevel"], res["threads"],
                    res["typesize"], res["shuffle"], res["comp_size_bytes"], f"{res['comp_ratio']:.6f}",
                    f"{res['comp_time_s']:.6f}", f"{res['comp_throughput_gbps']:.6f}", f"{res['comp_throughput_MBps']:.2f}",
                    f"{res['decomp_time_s']:.6f}", f"{res['decomp_throughput_gbps']:.6f}", f"{res['decomp_throughput_MBps']:.2f}"
                ])

            # accumulate for overall
            total_raw_bytes  += res["size_bytes"]
            total_comp_bytes += res["comp_size_bytes"]
            total_comp_time  += res["comp_time_s"]
            total_decomp_time += res["decomp_time_s"]

        except Exception as e:
            print(f"[SKIP] {f} ({e})")

    # ----- ONE overall number for the whole folder -----
    if total_raw_bytes == 0 or total_comp_bytes == 0:
        print("\nNo successful rows to aggregate.")
    else:
        overall_ratio = ratio(total_raw_bytes, total_comp_bytes)
        overall_comp_gbps = gbps(total_raw_bytes, total_comp_time)
        overall_comp_MBps = mbps(total_raw_bytes, total_comp_time)
        overall_decomp_gbps = gbps(total_raw_bytes, total_decomp_time) if total_decomp_time > 0 else 0.0
        overall_decomp_MBps = mbps(total_raw_bytes, total_decomp_time) if total_decomp_time > 0 else 0.0

        print("\n=== OVERALL (single number for all files) ===")
        print(f"files={len(files)}  total_size={total_raw_bytes:,} bytes")
        print(f"compression_ratio = {overall_ratio:.6f}")
        print(f"comp_throughput   = {overall_comp_gbps:.3f} GB/s  ({overall_comp_MBps:.1f} MB/s)")
        if total_decomp_time > 0:
            print(f"decomp_throughput = {overall_decomp_gbps:.3f} GB/s  ({overall_decomp_MBps:.1f} MB/s)")

        # write a TOTAL row
        if writer:
            writer.writerow([
                "TOTAL", total_raw_bytes, args.codec, args.clevel, args.threads,
                typesize, args.shuffle, total_comp_bytes, f"{overall_ratio:.6f}",
                f"{total_comp_time:.6f}", f"{overall_comp_gbps:.6f}", f"{overall_comp_MBps:.2f}",
                f"{total_decomp_time:.6f}", f"{overall_decomp_gbps:.6f}", f"{overall_decomp_MBps:.2f}",
            ])

    if csv_fp:
        csv_fp.close()
        print(f"\nSaved CSV → {args.csv}")

if __name__ == "__main__":
    main()
