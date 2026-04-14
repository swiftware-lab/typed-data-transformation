import argparse
import csv
import time

import numpy as np
import zlib
import bz2
import zstandard as zstd
import snappy
import lz4.frame
import zfpy
import fpzip
import blosc


# Optional GPU backend (python nvCOMP bindings may vary by environment)
try:
    import nvidia.nvcomp as nvcomp  # type: ignore
except Exception:
    nvcomp = None

import os


def load_sdrbench_file(file_path, shape=None):
    """
    Loads an SDRBench file and returns the data and detected dtype.

    :param file_path: Path to the .u16, .f32, etc. file
    :param shape: Optional tuple (e.g., (100, 512, 512)) if known
    :return: (data_array, detected_dtype)
    """
    # Mapping extensions to NumPy dtypes
    dtype_map = {
        '.u16': np.float16,
        '.i16': np.float16,
        '.i32': np.float32,
        '.f32': np.float32,
        '.f64': np.float64
    }

    # Extract extension
    _, ext = os.path.splitext(file_path)
    ext = ext.lower()

    if ext not in dtype_map:
        raise ValueError(
            f"Unknown extension {ext}. Please specify dtype manually.")

    dtype = dtype_map[ext]

    # Load the data
    try:
        data = np.fromfile(file_path, dtype=dtype)

        # Verify file size matches expected shape if provided
        if shape:
            expected_elements = np.prod(shape)
            if data.size != expected_elements:
                print(
                    f"Warning: Data size {data.size} does not match expected {expected_elements}")
            data = data.reshape(shape)

        return data, dtype

    except Exception as e:
        return None, f"Error loading file: {e}"


def get_sdr_data(size=1_000_000, file_name=None):
    """Generates synthetic floating-point data similar to scientific datasets."""
    if file_name is not None:
        # Specify the file path
        # uint16 corresponds to 16-bit unsigned integers
        #data = np.fromfile(file_name, dtype=np.uint16)
        data, dtype = load_sdrbench_file(file_name)
    else:
        x = np.linspace(0, 10, size)
        data = np.sin(x) + np.random.normal(0, 0.01, size)
        dtype = np.float32
    return data.astype(dtype)


def _cpu_compressors(data):
    zstd_compressor = zstd.ZstdCompressor()
    zstd_decompressor = zstd.ZstdDecompressor()

    return {
        "zlib": {
            "compress": lambda b: zlib.compress(b),
            "decompress": lambda c: zlib.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
        "bz2": {
            "compress": lambda b: bz2.compress(b),
            "decompress": lambda c: bz2.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
        "zstd": {
            "compress": lambda b: zstd_compressor.compress(b),
            "decompress": lambda c: zstd_decompressor.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
        "snappy": {
            "compress": lambda b: snappy.compress(b),
            "decompress": lambda c: snappy.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
        "lz4": {
            "compress": lambda b: lz4.frame.compress(b),
            "decompress": lambda c: lz4.frame.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
        "zfp": {
            "compress": lambda b: zfpy.compress_numpy(data, tolerance=1e-3),
            "decompress": lambda c: zfpy.decompress_numpy(c),
            # zfp is lossy in this benchmark mode; only shape/dtype are validated.
            "verify": lambda out, raw, arr: isinstance(out, np.ndarray)
            and out.shape == arr.shape
            and out.dtype == arr.dtype,
        },
        "fpzip": {
            "compress": lambda b: fpzip.compress(data),
            "decompress": lambda c: fpzip.decompress(c),
            "verify": lambda out, raw, arr: isinstance(out, np.ndarray),
        },
        "blosc": {
            "compress": lambda b: blosc.compress(b, typesize=8),
            "decompress": lambda c: blosc.decompress(c),
            "verify": lambda out, raw, arr: out == raw,
        },
    }


def _resolve_nvcomp_codec(codec_name):
    """
    Best-effort resolver for different python nvcomp API layouts.
    Returns a function that takes a GPU-resident buffer/array and returns compressed data.
    """
    if nvcomp is None:
        return None

    # 1. Check for the unified Codec API (Standard in newer nvcomp versions)
    try:
        codec = nvcomp.Codec(algorithm=codec_name)
        if hasattr(codec, "encode") and hasattr(codec, "decode"):
            return {
                "compress": lambda b: codec.encode(b),
                "decompress": lambda c: codec.decode(c),
                "verify": lambda out, raw, arr: get_size(out) == len(raw),
            }
    except (AttributeError, ValueError, Exception):
        pass

    # 2. Check for Manager-based API (e.g., LZ4Manager, ZstdManager)
    manager_attr = f"{codec_name}Manager"
    if hasattr(nvcomp, manager_attr):
        try:
            # Most managers require an uncompressed chunk size; 64KB is a safe default
            manager_class = getattr(nvcomp, manager_attr)
            manager = manager_class(uncomp_chunk_size=65536)
            if hasattr(manager, "compress") and hasattr(manager, "decompress"):
                return {
                    "compress": lambda b: manager.compress(b),
                    "decompress": lambda c: manager.decompress(c),
                    "verify": lambda out, raw, arr: get_size(out) == len(raw),
                }
        except Exception:
            pass

    # 3. Fallback: Search for function-style attributes (lz4_compress, etc.)
    compress_candidates = [
        f"{codec_name.lower()}_compress",
        f"compress_{codec_name.lower()}",
        codec_name,
        codec_name.lower(),
    ]
    decompress_candidates = [
        f"{codec_name.lower()}_decompress",
        f"decompress_{codec_name.lower()}",
        f"{codec_name.lower()}_decode",
        f"decode_{codec_name.lower()}",
    ]

    compress_fn = None
    decompress_fn = None

    for attr in compress_candidates:
        if hasattr(nvcomp, attr) and callable(getattr(nvcomp, attr)):
            compress_fn = getattr(nvcomp, attr)
            break
    for attr in decompress_candidates:
        if hasattr(nvcomp, attr) and callable(getattr(nvcomp, attr)):
            decompress_fn = getattr(nvcomp, attr)
            break

    if compress_fn and decompress_fn:
        return {
            "compress": compress_fn,
            "decompress": decompress_fn,
            "verify": lambda out, raw, arr: get_size(out) == len(raw),
        }

    return None


def _gpu_compressors():
    """
    Returns a dictionary of available nvcomp compressor/decompressor pairs.
    Note: Some nvcomp APIs expect GPU-resident data (e.g., nvcomp.as_array() or cupy/torch).
    """
    algorithms = [
        "LZ4", "Snappy", "GDeflate", "Deflate",
        "Bitcomp", "ANS", "Zstd", "Cascaded"
    ]
    codecs = {}

    for name in algorithms:
        fn = _resolve_nvcomp_codec(name)
        if fn is not None:
            codecs[f"nvcomp:{name}"] = fn

    return codecs


# Use a robust size getter:
def get_size(obj):
    if hasattr(obj, "buffer_size"):
        return obj.buffer_size  # For nvcomp.Array
    if hasattr(obj, "nbytes"):
        return int(obj.nbytes)  # For numpy arrays
    return len(obj)


def _write_results_csv(csv_path, rows):
    fields = [
        "category",
        "file_name",
        "data_type",
        "compressor",
        "status",
        "error",
        "iterations",
        "raw_size_mb",
        "compressed_size_mb",
        "ratio",
        "compression_throughput_mb_s",
        "decompression_throughput_mb_s",
    ]
    with open(csv_path, "w", newline="", encoding="ascii") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _run_table(title, codecs, data_bytes, data, iterations, file_name):
    raw_size = len(data_bytes)
    if iterations <= 0:
        if raw_size < 1e8:
            iterations = 3
        else:
            iterations = 1
    rows = []

    print(f"\n[{title}]")
    print(
        f"{'Compressor':<16} | {'Ratio':<10} | {'Size (MB)':<10} | {'Comp (MB/s)':<12} | {'Decomp (MB/s)':<14}"
    )
    print("-" * 84)

    for name, ops in codecs.items():
        row = {
            "category": title,
            "file_name": file_name,
            "data_type": data.dtype.name,
            "compressor": name,
            "status": "ok",
            "error": "",
            "iterations": iterations,
            "raw_size_mb": f"{raw_size / 1e6:.6f}",
            "compressed_size_mb": "",
            "ratio": "",
            "compression_throughput_mb_s": "",
            "decompression_throughput_mb_s": "",
        }
        try:
            start = time.perf_counter()
            compressed = None
            for _ in range(iterations):
                compressed = ops["compress"](data_bytes)
            comp_elapsed = time.perf_counter() - start

            if compressed is None:
                raise RuntimeError("compression produced no output")

            compressed_size = get_size(compressed)
            ratio = raw_size / compressed_size

            start = time.perf_counter()
            decompressed = None
            for _ in range(iterations):
                decompressed = ops["decompress"](compressed)
            decomp_elapsed = time.perf_counter() - start

            if decompressed is None:
                raise RuntimeError("decompression produced no output")

            verify_fn = ops.get("verify")
            if callable(verify_fn) and not verify_fn(decompressed, data_bytes, data):
                raise ValueError("verification failed")

            comp_throughput = (raw_size * iterations) / (comp_elapsed * 1e6)
            decomp_throughput = (raw_size * iterations) / (decomp_elapsed * 1e6)

            row["compressed_size_mb"] = f"{compressed_size / 1e6:.6f}"
            row["ratio"] = f"{ratio:.6f}"
            row["compression_throughput_mb_s"] = f"{comp_throughput:.6f}"
            row["decompression_throughput_mb_s"] = f"{decomp_throughput:.6f}"

            print(
                f"{name:<16} | {ratio:>8.2f}x | {compressed_size / 1e6:>8.2f} | "
                f"{comp_throughput:>10.2f} | {decomp_throughput:>12.2f}"
            )
        except Exception as e:
            row["status"] = "failed"
            row["error"] = str(e)
            print(f"{name:<16} | Failed: {e}")

        rows.append(row)

    return rows


def benchmark(size=1_000_000, file_name=None, category="all", iterations=5, csv_path="benchmark_results.csv"):
    data = get_sdr_data(size=size, file_name=file_name)
    data_bytes = data.tobytes()
    all_rows = []
    if file_name is None:
        file_name = "synthetic_data"+str(size)+".f32"

    if category in ("all", "cpu"):
        all_rows.extend(_run_table("CPU", _cpu_compressors(data), data_bytes, data, iterations, file_name))

    if category in ("all", "gpu"):
        gpu_codecs = _gpu_compressors()
        if not gpu_codecs:
            reason = "nvcomp not installed or no compatible codec API found"
            print(f"\n[GPU]\nSkipped: {reason}")
            all_rows.append(
                {
                    "category": "GPU",
                    "file_name": file_name,
                    "data_type": data.dtype.name,
                    "compressor": "nvcomp",
                    "status": "skipped",
                    "error": reason,
                    "iterations": iterations,
                    "raw_size_mb": f"{len(data_bytes) / 1e6:.6f}",
                    "compressed_size_mb": "",
                    "ratio": "",
                    "compression_throughput_mb_s": "",
                    "decompression_throughput_mb_s": "",
                }
            )
        else:
            all_rows.extend(_run_table("GPU (nvcomp)", gpu_codecs, data_bytes, data, iterations, file_name))

    _write_results_csv(csv_path, all_rows)
    print(f"\nWrote CSV results: {csv_path}")


def _parse_args():
    parser = argparse.ArgumentParser(description="CPU/GPU compression benchmark")
    parser.add_argument("--size", type=int, default=1_000_000, help="Number of float64 samples")
    parser.add_argument("--file", type=str, default=None, help="Path to a file to compress")
    parser.add_argument(
        "--iterations",
        type=int,
        default=-1,
        help="Compression and decompression iterations per codec",
    )
    parser.add_argument(
        "--csv",
        default="benchmark_results.csv",
        help="Output CSV file path",
    )
    parser.add_argument(
        "--category",
        choices=["all", "cpu", "gpu"],
        default="all",
        help="Benchmark category",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    benchmark(
        size=args.size,
        file_name=args.file,
        category=args.category,
        iterations=args.iterations,
        csv_path=args.csv,
    )
