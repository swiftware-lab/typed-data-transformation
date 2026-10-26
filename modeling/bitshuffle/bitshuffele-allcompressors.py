
#!/usr/bin/env python3

import os
import zlib
import numpy as np
import pandas as pd
import h5py
import zstandard as zstd
import lz4.block
import blosc
import bitshuffle
import bitshuffle.h5
import snappy


# ==========================================
# Configuration
# ==========================================

FOLDER_PATH = "/home/jamalids/Documents/2D/data1/Fcbench/strbrench/dataset"
OUT_DIR = "/home/jamalids/Documents/suffle3"

DTYPE = "float32"
TARGET_COLUMN = 1

ZSTD_LEVEL = 3
ZLIB_LEVEL = 3
LZ4_LEVEL = 3

os.makedirs(OUT_DIR, exist_ok=True)


# ==========================================
# ByteShuffle transformation
# ==========================================

def byte_shuffle(data):
    data = np.ascontiguousarray(data)
    itemsize = data.dtype.itemsize

    bytes_view = data.view(np.uint8)
    shuffled = bytes_view.reshape(-1, itemsize).T.copy()

    return shuffled.tobytes()


# ==========================================
# Bitshuffle transformation
# ==========================================

def bit_shuffle(data):
    data = np.ascontiguousarray(data)
    shuffled = bitshuffle.bitshuffle(data)

    return shuffled.tobytes()


# ==========================================
# Generic compression
# ==========================================

def compress_bytes(raw_bytes, codec):

    if codec == "zstd":
        return zstd.ZstdCompressor(
            level=ZSTD_LEVEL
        ).compress(raw_bytes)

    elif codec == "lz4":
        return lz4.block.compress(
            raw_bytes,
            mode="high_compression",
            compression=LZ4_LEVEL
        )

    elif codec == "zlib":
        return zlib.compress(
            raw_bytes,
            level=ZLIB_LEVEL
        )

    elif codec == "snappy":
        return snappy.compress(raw_bytes)

    else:
        raise ValueError(f"Unknown codec: {codec}")


def decompress_bytes(comp_bytes, codec):

    if codec == "zstd":
        return zstd.ZstdDecompressor().decompress(
            comp_bytes
        )

    elif codec == "lz4":
        return lz4.block.decompress(comp_bytes)

    elif codec == "zlib":
        return zlib.decompress(comp_bytes)

    elif codec == "snappy":
        return snappy.decompress(comp_bytes)

    else:
        raise ValueError(f"Unknown codec: {codec}")


# ==========================================
# Save compressed file
# ==========================================

def save_compressed(filename, raw_bytes, codec):

    compressed = compress_bytes(raw_bytes, codec)

    # Verify lossless compression/decompression
    restored = decompress_bytes(compressed, codec)

    if restored != raw_bytes:
        raise RuntimeError(
            f"Decompression verification failed: {filename}"
        )

    with open(filename, "wb") as f:
        f.write(compressed)

    return len(compressed)


# ==========================================
# Original Blosc ByteShuffle
# ==========================================

def blosc_byteshuffle(data, codec, level=3):

    return blosc.compress(
        data.tobytes(),
        typesize=data.dtype.itemsize,
        clevel=level,
        shuffle=blosc.SHUFFLE,
        cname=codec
    )


# ==========================================
# Original HDF5 Bitshuffle
# ==========================================

def create_hdf5_bitshuffle(filename, data, codec):

    block_size = 0

    if codec == "zstd":
        opts = (
            block_size,
            bitshuffle.h5.H5_COMPRESS_ZSTD,
            ZSTD_LEVEL
        )

    elif codec == "lz4":
        opts = (
            block_size,
            bitshuffle.h5.H5_COMPRESS_LZ4
        )

    else:
        raise ValueError("Unsupported HDF5 codec")

    with h5py.File(filename, "w") as f:
        f.create_dataset(
            "data",
            data=data,
            compression=bitshuffle.h5.H5FILTER,
            compression_opts=opts
        )

    # Verify restored dataset
    with h5py.File(filename, "r") as f:
        restored = f["data"][...]

    if not np.array_equal(restored, data, equal_nan=True):
        raise RuntimeError(
            f"HDF5 verification failed: {filename}"
        )

    return os.path.getsize(filename)


# ==========================================
# Process one dataset
# ==========================================

def process_dataset(tsv_path):

    dataset_name = os.path.splitext(
        os.path.basename(tsv_path)
    )[0]

    df = pd.read_csv(tsv_path, sep="\t")

    data = np.ascontiguousarray(
        df.iloc[:, TARGET_COLUMN].to_numpy(
            dtype=DTYPE
        )
    )

    original_size = data.nbytes

    print(f"\nDataset: {dataset_name}")
    print(f"Original size: {original_size} bytes")

    result = {
        "dataset": dataset_name,
        "original_size": original_size,
    }

    # Prepare the three data representations once
    transformed_data = {
        "raw": data.tobytes(),
        "byteshuffle": byte_shuffle(data),
        "bitshuffle": bit_shuffle(data)
    }

    # --------------------------------------
    # All four codecs and three modes
    # --------------------------------------

    codecs = [
        "zstd",
        "lz4",
        "zlib",
        "snappy"
    ]

    for codec in codecs:

        for mode, input_bytes in transformed_data.items():

            filename = os.path.join(
                OUT_DIR,
                f"{dataset_name}_{mode}_{codec}.bin"
            )

            compressed_size = save_compressed(
                filename,
                input_bytes,
                codec
            )

            ratio = (
                original_size / compressed_size
                if compressed_size > 0
                else np.nan
            )

            result[f"{mode}_{codec}_size"] = compressed_size
            result[f"{mode}_{codec}_ratio"] = ratio

            print(
                f"{codec.upper():8s} "
                f"{mode:12s} "
                f"Size={compressed_size:12d} "
                f"CR={ratio:.4f}"
            )

    # --------------------------------------
    # Keep original HDF5 comparisons
    # --------------------------------------

    for codec in ["zstd", "lz4"]:

        filename = os.path.join(
            OUT_DIR,
            f"{dataset_name}_bitshuffle_{codec}.h5"
        )

        compressed_size = create_hdf5_bitshuffle(
            filename,
            data,
            codec
        )

        result[f"hdf5_bitshuffle_{codec}_size"] = compressed_size
        result[f"hdf5_bitshuffle_{codec}_ratio"] = (
            original_size / compressed_size
        )

    # --------------------------------------
    # Keep original Blosc comparisons
    # --------------------------------------

    for codec in ["zstd", "lz4"]:

        compressed = blosc_byteshuffle(
            data,
            codec,
            level=3
        )

        filename = os.path.join(
            OUT_DIR,
            f"{dataset_name}_blosc_byteshuffle_{codec}.bin"
        )

        with open(filename, "wb") as f:
            f.write(compressed)

        # Verify Blosc decompression
        restored = blosc.decompress(compressed)

        if restored != data.tobytes():
            raise RuntimeError(
                f"Blosc verification failed: {filename}"
            )

        compressed_size = len(compressed)

        result[f"blosc_byteshuffle_{codec}_size"] = compressed_size
        result[f"blosc_byteshuffle_{codec}_ratio"] = (
            original_size / compressed_size
        )

    return result


# ==========================================
# Main
# ==========================================

def main():

    tsv_files = sorted([
        f for f in os.listdir(FOLDER_PATH)
        if f.lower().endswith(".tsv")
    ])

    print(f"Found {len(tsv_files)} datasets")

    results = []

    for filename in tsv_files:

        path = os.path.join(FOLDER_PATH, filename)

        try:
            result = process_dataset(path)
            results.append(result)

        except Exception as e:
            print(f"ERROR processing {filename}: {e}")

    if not results:
        print("No datasets successfully processed")
        return

    results_df = pd.DataFrame(results)

    csv_output = os.path.join(
        OUT_DIR,
        "datasets_compression_all_codecs.csv"
    )

    results_df.to_csv(csv_output, index=False)

    # Long format for plotting
    rows = []

    for result in results:

        for codec in ["zstd", "lz4", "zlib", "snappy"]:

            for mode in ["raw", "byteshuffle", "bitshuffle"]:

                rows.append({
                    "dataset": result["dataset"],
                    "codec": codec,
                    "method": mode,
                    "original_size": result["original_size"],
                    "compressed_size": result[
                        f"{mode}_{codec}_size"
                    ],
                    "compression_ratio": result[
                        f"{mode}_{codec}_ratio"
                    ],
                })

    long_df = pd.DataFrame(rows)

    long_csv = os.path.join(
        OUT_DIR,
        "datasets_compression_long.csv"
    )

    long_df.to_csv(long_csv, index=False)

    print("\nFinished!")
    print(f"Wide CSV: {csv_output}")
    print(f"Long CSV: {long_csv}")


if __name__ == "__main__":
    main()
