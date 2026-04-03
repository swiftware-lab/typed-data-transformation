import argparse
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



def get_sdr_data(size=1_000_000):
    """Generates synthetic floating-point data similar to scientific datasets."""
    x = np.linspace(0, 10, size)
    data = np.sin(x) + np.random.normal(0, 0.01, size)
    return data.astype(np.float64)


def _cpu_compressors(data):
    return {
        "zlib": lambda b: zlib.compress(b),
        "bz2": lambda b: bz2.compress(b),
        "zstd": lambda b: zstd.ZstdCompressor().compress(b),
        "snappy": lambda b: snappy.compress(b),
        "lz4": lambda b: lz4.frame.compress(b),
        "zfp": lambda b: zfpy.compress_numpy(data, tolerance=1e-3),
        "fpzip": lambda b: fpzip.compress(data),
        "blosc": lambda b: blosc.compress(b, typesize=8),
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
        # We return a lambda that wraps the encode call
        codec = nvcomp.Codec(algorithm=codec_name)
        return lambda b: codec.encode(b)
    except (AttributeError, ValueError, Exception):
        pass

    # 2. Check for Manager-based API (e.g., LZ4Manager, ZstdManager)
    manager_attr = f"{codec_name}Manager"
    if hasattr(nvcomp, manager_attr):
        try:
            # Most managers require an uncompressed chunk size; 64KB is a safe default
            manager_class = getattr(nvcomp, manager_attr)
            manager = manager_class(uncomp_chunk_size=65536)
            return lambda b: manager.compress(b)
        except Exception:
            pass

    # 3. Fallback: Search for function-style attributes (lz4_compress, etc.)
    candidates = [
        f"{codec_name.lower()}_compress",
        f"compress_{codec_name.lower()}",
        codec_name,
        codec_name.lower()
    ]
    for attr in candidates:
        if hasattr(nvcomp, attr):
            fn = getattr(nvcomp, attr)
            if callable(fn):
                return fn

    return None


def _gpu_compressors():
    """
    Returns a dictionary of available nvcomp compressors.
    Note: These expect GPU-resident data (e.g., nvcomp.as_array() or cupy/torch).
    """
    algorithms = [
        "LZ4", "Snappy", "GDeflate", "Deflate",
        "Bitcomp", "ANS", "Zstd", "Cascaded"
    ]
    compressors = {}

    for name in algorithms:
        fn = _resolve_nvcomp_codec(name)
        if fn is not None:
            # We wrap the call to ensure we return the compressed buffer
            compressors[f"nvcomp:{name}"] = fn

    return compressors


# Use a robust size getter:
def get_size(obj):
    if hasattr(obj, "buffer_size"):
        return obj.buffer_size  # For nvcomp.Array
    return len(obj)


def _run_table(title, compressors, data_bytes, raw_size):
    print(f"\n[{title}]")
    print(f"{'Compressor':<16} | {'Ratio':<10} | {'Size (MB)':<10} | {'Throughput':<10}")
    print("-" * 48)

    for name, func in compressors.items():
        try:
            start = time.time()
            compressed = func(data_bytes)
            elapsed = time.time() - start
            ratio = raw_size / get_size(compressed)
            throughput = get_size(compressed) / (elapsed * 1e6)
            print(f"{name:<16} | {ratio:>8.2f}x | {get_size(compressed) / 1e6:>8.2f} | {throughput:>8.2f} MB/s")
        except Exception as e:
            print(f"{name:<16} | Failed: {e}")


def benchmark(size=1_000_000, category="all"):
    data = get_sdr_data(size=size)
    raw_size = data.nbytes
    data_bytes = data.tobytes()

    if category in ("all", "cpu"):
        _run_table("CPU", _cpu_compressors(data), data_bytes, raw_size)

    if category in ("all", "gpu"):
        gpu = _gpu_compressors()
        if not gpu:
            reason = "nvcomp not installed or no compatible codec API found"
            print(f"\n[GPU]\nSkipped: {reason}")
        else:
            _run_table("GPU (nvcomp)", gpu, data_bytes, raw_size)


def _parse_args():
    parser = argparse.ArgumentParser(description="CPU/GPU compression benchmark")
    parser.add_argument("--size", type=int, default=1_000_000, help="Number of float64 samples")
    parser.add_argument(
        "--category",
        choices=["all", "cpu", "gpu"],
        default="all",
        help="Benchmark category",
    )
    return parser.parse_args()


if __name__ == "__main__":

    import nvidia.nvcomp as nvcomp

    # List of codecs to check
    algorithms = ["LZ4", "Snappy", "GDeflate", "Deflate", "Bitcomp", "ANS",
                  "Zstd", "Cascaded"]

    print(f"{'Algorithm':<12} | {'Status':<15}")
    print("-" * 30)

    for algo in algorithms:
        try:
            # Attempt to initialize the codec
            codec = nvcomp.Codec(algorithm=algo)
            print(f"{algo:<12} | Available")
        except Exception as e:
            print(f"{algo:<12} | Not Supported")


    args = _parse_args()
    benchmark(size=args.size, category=args.category)
