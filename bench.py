import numpy as np
import zlib
import bz2
import zstandard as zstd
import snappy
import lz4.frame
import zfp
import fpzip
import blosc
import time


def get_sdr_data(size=1_000_000):
    """Generates synthetic floating-point data similar to scientific datasets."""
    # Create a smooth, structured dataset (gradients)
    x = np.linspace(0, 10, size)
    data = np.sin(x) + np.random.normal(0, 0.01, size)
    return data.astype(np.float64)


def benchmark():
    data = get_sdr_data()
    raw_size = data.nbytes
    data_bytes = data.tobytes()

    results = {}

    # Define Compressors
    compressors = {
        "zlib": lambda b: zlib.compress(b),
        "bz2": lambda b: bz2.compress(b),
        "zstd": lambda b: zstd.ZstdCompressor().compress(b),
        "snappy": lambda b: snappy.compress(b),
        "lz4": lambda b: lz4.frame.compress(b),
        "zfp": lambda b: zfp.compress(data, tolerance=1e-3),
        "fpzip": lambda b: fpzip.compress(data),
        "blosc": lambda b: blosc.compress(data.tobytes(), typesize=8)
    }

    print(f"{'Compressor':<12} | {'Ratio':<10} | {'Size (MB)':<10}")
    print("-" * 40)

    for name, func in compressors.items():
        try:
            start = time.time()
            compressed = func(data_bytes)
            ratio = raw_size / len(compressed)
            results[name] = ratio
            print(f"{name:<12} | {ratio:>8.2f}x | {len(compressed) / 1e6:>8.2f}")
        except Exception as e:
            print(f"{name:<12} | Failed: {e}")


if __name__ == "__main__":
    benchmark()