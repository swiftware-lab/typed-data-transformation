#!/usr/bin/env python3
"""
Run controlled floating-point transformation baselines with Zstandard:

1. Raw Zstd
2. ByteShuffle + Zstd, using Blosc's byte shuffle
3. Bitshuffle + Zstd, using the Bitshuffle HDF5 filter
4. BytePlane-Split + Zstd, with each byte component compressed independently

The script reads one numeric column from every TSV file in an input directory
and writes a CSV containing compressed sizes and compression ratios.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path
from typing import Any

import blosc
import bitshuffle.h5
import h5py
import numpy as np
import pandas as pd
import zstandard as zstd


def write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def raw_zstd_compress(data: np.ndarray, level: int) -> bytes:
    """Compress the original byte layout with Zstandard."""
    compressor = zstd.ZstdCompressor(level=level)
    return compressor.compress(np.ascontiguousarray(data).tobytes())


def byteshuffle_zstd_compress(data: np.ndarray, level: int) -> bytes:
    """
    Apply Blosc byte shuffle and compress with Blosc's Zstd codec.

    Note: Blosc compression levels range from 0 to 9.
    """
    if not 0 <= level <= 9:
        raise ValueError(
            "Blosc requires --zstd-level between 0 and 9 for ByteShuffle."
        )

    data = np.ascontiguousarray(data)
    return blosc.compress(
        data.tobytes(),
        typesize=data.dtype.itemsize,
        clevel=level,
        shuffle=blosc.SHUFFLE,
        cname="zstd",
    )


def create_bitshuffle_zstd_hdf5(
    path: Path,
    data: np.ndarray,
    level: int,
    block_size: int,
    dataset_name: str = "data",
) -> tuple[int, int]:
    """
    Store data with Bitshuffle + Zstd in HDF5.

    Returns:
        payload_size: compressed storage allocated to the HDF5 dataset
        file_size: complete HDF5 file size, including container metadata
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.ascontiguousarray(data)

    compression_opts = (
        block_size,
        bitshuffle.h5.H5_COMPRESS_ZSTD,
        level,
    )

    with h5py.File(path, "w") as handle:
        dset = handle.create_dataset(
            dataset_name,
            data=data,
            compression=bitshuffle.h5.H5FILTER,
            compression_opts=compression_opts,
        )
        payload_size = int(dset.id.get_storage_size())

    return payload_size, path.stat().st_size


def byteplane_split_zstd_compress(
    data: np.ndarray,
    level: int,
) -> tuple[bytes, int]:
    """
    Split values into byte-position streams and compress each stream
    independently with the same python-zstandard compressor.

    The returned file format contains enough metadata for reconstruction:
      magic, item size, dtype string, value count, stream lengths, streams.

    Returns:
        serialized_output: complete encoded representation
        metadata_size: bytes used by the custom container metadata
    """
    data = np.ascontiguousarray(data)
    n_values = int(data.size)
    itemsize = int(data.dtype.itemsize)
    dtype_text = data.dtype.str.encode("ascii")

    if itemsize > 255 or len(dtype_text) > 255:
        raise ValueError("Unsupported dtype metadata size.")

    byte_matrix = data.view(np.uint8).reshape(n_values, itemsize)
    compressor = zstd.ZstdCompressor(level=level)

    compressed_streams = [
        compressor.compress(
            np.ascontiguousarray(byte_matrix[:, component_id]).tobytes()
        )
        for component_id in range(itemsize)
    ]

    # Header: magic(4), itemsize(1), dtype length(1), value count(8)
    output = bytearray(
        struct.pack("<4sBBQ", b"BPS1", itemsize, len(dtype_text), n_values)
    )
    output.extend(dtype_text)

    # Each stream is preceded by its compressed length.
    for stream in compressed_streams:
        output.extend(struct.pack("<Q", len(stream)))
        output.extend(stream)

    compressed_payload_size = sum(len(stream) for stream in compressed_streams)
    metadata_size = len(output) - compressed_payload_size
    return bytes(output), metadata_size


def byteplane_split_zstd_decompress(payload: bytes) -> np.ndarray:
    """Decode files produced by byteplane_split_zstd_compress."""
    fixed_header_size = struct.calcsize("<4sBBQ")
    if len(payload) < fixed_header_size:
        raise ValueError("BytePlane-Split file is truncated.")

    magic, itemsize, dtype_length, n_values = struct.unpack(
        "<4sBBQ", payload[:fixed_header_size]
    )
    if magic != b"BPS1":
        raise ValueError("Invalid BytePlane-Split file signature.")

    offset = fixed_header_size
    dtype_end = offset + dtype_length
    dtype = np.dtype(payload[offset:dtype_end].decode("ascii"))
    offset = dtype_end

    if dtype.itemsize != itemsize:
        raise ValueError("Stored item size and dtype do not match.")

    decompressor = zstd.ZstdDecompressor()
    byte_matrix = np.empty((n_values, itemsize), dtype=np.uint8)

    for component_id in range(itemsize):
        if offset + 8 > len(payload):
            raise ValueError("Missing BytePlane-Split stream length.")

        stream_size = struct.unpack("<Q", payload[offset : offset + 8])[0]
        offset += 8
        stream_end = offset + stream_size

        if stream_end > len(payload):
            raise ValueError("BytePlane-Split stream is truncated.")

        raw_stream = decompressor.decompress(
            payload[offset:stream_end],
            max_output_size=n_values,
        )
        offset = stream_end

        component = np.frombuffer(raw_stream, dtype=np.uint8)
        if component.size != n_values:
            raise ValueError("Decoded byte-plane length is incorrect.")

        byte_matrix[:, component_id] = component

    return byte_matrix.reshape(-1).view(dtype).copy()


def load_numeric_column(
    input_path: Path,
    target_column: int,
    dtype: str,
    separator: str,
    no_header: bool,
) -> tuple[np.ndarray, int, int]:
    """
    Read one numeric column and remove null, non-numeric, and infinite values.

    Returns:
        data: cleaned contiguous NumPy array
        original_value_count: number of rows before cleaning
        removed_value_count: number of removed rows
    """
    header: int | None | str = None if no_header else "infer"
    frame = pd.read_csv(input_path, sep=separator, header=header)

    if target_column < 0 or target_column >= frame.shape[1]:
        raise IndexError(
            f"{input_path.name}: target column {target_column} is invalid; "
            f"the file has {frame.shape[1]} columns."
        )

    numeric = pd.to_numeric(
        frame.iloc[:, target_column],
        errors="coerce",
    )

    # Treat positive and negative infinity as invalid values.
    numeric = numeric.replace([np.inf, -np.inf], np.nan)

    original_value_count = int(len(numeric))
    removed_value_count = int(numeric.isna().sum())

    if removed_value_count:
        numeric = numeric.dropna()
        print(
            f"  {input_path.name}: removed {removed_value_count:,} "
            f"null, non-numeric, or infinite values; "
            f"{len(numeric):,} of {original_value_count:,} values remain."
        )

    if numeric.empty:
        raise ValueError(
            f"{input_path.name}: no valid numeric values remain "
            f"in column {target_column} after cleaning."
        )

    data = np.ascontiguousarray(numeric.to_numpy(dtype=dtype))
    return data, original_value_count, removed_value_count


def process_dataset(
    input_path: Path,
    output_dir: Path,
    dtype: str,
    target_column: int,
    separator: str,
    no_header: bool,
    zstd_level: int,
    bitshuffle_block_size: int,
    verify: bool,
) -> dict[str, Any]:
    """Run all transformation baselines on one dataset."""
    dataset_name = input_path.stem
    data, original_value_count, removed_value_count = load_numeric_column(
        input_path=input_path,
        target_column=target_column,
        dtype=dtype,
        separator=separator,
        no_header=no_header,
    )

    original_size = int(data.nbytes)
    if original_size == 0:
        raise ValueError(f"{input_path.name}: selected column is empty.")

    dataset_output_dir = output_dir / dataset_name
    dataset_output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Raw Zstd
    raw_zstd = raw_zstd_compress(data, zstd_level)
    raw_zstd_path = dataset_output_dir / f"{dataset_name}_raw_zstd.bin"
    write_bytes(raw_zstd_path, raw_zstd)

    # 2. ByteShuffle + Zstd
    byteshuffle_zstd = byteshuffle_zstd_compress(data, zstd_level)
    byteshuffle_path = (
        dataset_output_dir / f"{dataset_name}_byteshuffle_zstd.blosc"
    )
    write_bytes(byteshuffle_path, byteshuffle_zstd)

    # 3. Bitshuffle + Zstd
    bitshuffle_path = (
        dataset_output_dir / f"{dataset_name}_bitshuffle_zstd.h5"
    )
    bitshuffle_payload_size, bitshuffle_file_size = (
        create_bitshuffle_zstd_hdf5(
            path=bitshuffle_path,
            data=data,
            level=zstd_level,
            block_size=bitshuffle_block_size,
        )
    )

    # 4. BytePlane-Split + Zstd
    byteplane_output, byteplane_metadata_size = (
        byteplane_split_zstd_compress(data, zstd_level)
    )
    byteplane_path = (
        dataset_output_dir / f"{dataset_name}_byteplane_split_zstd.bps"
    )
    write_bytes(byteplane_path, byteplane_output)

    if verify:
        # Raw Zstd verification
        raw_reconstructed = zstd.ZstdDecompressor().decompress(raw_zstd)
        if raw_reconstructed != data.tobytes():
            raise RuntimeError(f"{dataset_name}: Raw Zstd verification failed.")

        # ByteShuffle verification
        byteshuffle_reconstructed = blosc.decompress(byteshuffle_zstd)
        if byteshuffle_reconstructed != data.tobytes():
            raise RuntimeError(
                f"{dataset_name}: ByteShuffle verification failed."
            )

        # Bitshuffle verification
        with h5py.File(bitshuffle_path, "r") as handle:
            bitshuffle_reconstructed = handle["data"][...]
        if not np.array_equal(bitshuffle_reconstructed, data):
            raise RuntimeError(
                f"{dataset_name}: Bitshuffle verification failed."
            )

        # BytePlane-Split verification
        byteplane_reconstructed = byteplane_split_zstd_decompress(
            byteplane_output
        )
        if not np.array_equal(byteplane_reconstructed, data):
            raise RuntimeError(
                f"{dataset_name}: BytePlane-Split verification failed."
            )

    raw_zstd_size = len(raw_zstd)
    byteshuffle_size = len(byteshuffle_zstd)
    byteplane_size = len(byteplane_output)

    result = {
        "dataset": dataset_name,
        "dtype": str(data.dtype),
        "original_value_count": original_value_count,
        "removed_value_count": removed_value_count,
        "num_values": int(data.size),
        "original_size_bytes": original_size,
        "raw_zstd_size_bytes": raw_zstd_size,
        "raw_zstd_ratio": original_size / raw_zstd_size,
        "byteshuffle_zstd_size_bytes": byteshuffle_size,
        "byteshuffle_zstd_ratio": original_size / byteshuffle_size,
        "bitshuffle_zstd_payload_size_bytes": bitshuffle_payload_size,
        "bitshuffle_zstd_file_size_bytes": bitshuffle_file_size,
        "bitshuffle_zstd_payload_ratio": (
            original_size / bitshuffle_payload_size
        ),
        "bitshuffle_zstd_file_ratio": original_size / bitshuffle_file_size,
        "byteplane_split_zstd_size_bytes": byteplane_size,
        "byteplane_split_zstd_metadata_bytes": byteplane_metadata_size,
        "byteplane_split_zstd_ratio": original_size / byteplane_size,
    }

    print(f"\nDataset: {dataset_name}")
    print(f"  Original rows:                {original_value_count:,}")
    print(f"  Removed invalid values:       {removed_value_count:,}")
    print(f"  Valid values compressed:      {data.size:,}")
    print(f"  Original size after cleaning: {original_size:,} bytes")
    print(
        f"  Raw Zstd:                     {raw_zstd_size:,} bytes | "
        f"CR {result['raw_zstd_ratio']:.4f}x"
    )
    print(
        f"  ByteShuffle + Zstd:           {byteshuffle_size:,} bytes | "
        f"CR {result['byteshuffle_zstd_ratio']:.4f}x"
    )
    print(
        f"  Bitshuffle + Zstd payload:    "
        f"{bitshuffle_payload_size:,} bytes | "
        f"CR {result['bitshuffle_zstd_payload_ratio']:.4f}x"
    )
    print(
        f"  Bitshuffle + Zstd full HDF5:  "
        f"{bitshuffle_file_size:,} bytes | "
        f"CR {result['bitshuffle_zstd_file_ratio']:.4f}x"
    )
    print(
        f"  BytePlane-Split + Zstd:       {byteplane_size:,} bytes | "
        f"CR {result['byteplane_split_zstd_ratio']:.4f}x"
    )

    return result


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare Raw Zstd, ByteShuffle+Zstd, Bitshuffle+Zstd, "
            "and BytePlane-Split+Zstd on floating-point TSV datasets."
        )
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Directory containing input files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory for compressed outputs and summary CSV.",
    )
    parser.add_argument(
        "--pattern",
        default="*.tsv",
        help='Input filename pattern. Default: "*.tsv"',
    )
    parser.add_argument(
        "--separator",
        default="\t",
        help=r'Input separator. Default: tab ("\t").',
    )
    parser.add_argument(
        "--target-column",
        type=int,
        default=1,
        help="Zero-based numeric column index. Default: 1",
    )
    parser.add_argument(
        "--dtype",
        choices=("float32", "float64"),
        default="float64",
        help="Output floating-point type. Default: float64",
    )
    parser.add_argument(
        "--zstd-level",
        type=int,
        default=3,
        help=(
            "Zstd level. Use 0 through 9 because Blosc uses this range. "
            "Default: 3"
        ),
    )
    parser.add_argument(
        "--bitshuffle-block-size",
        type=int,
        default=0,
        help=(
            "Bitshuffle block size in elements. Zero lets Bitshuffle choose. "
            "Default: 0"
        ),
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="Treat input files as having no header row.",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip lossless round-trip verification.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    if not args.input_dir.is_dir():
        raise NotADirectoryError(
            f"Input directory does not exist: {args.input_dir}"
        )

    if not 0 <= args.zstd_level <= 9:
        raise ValueError("--zstd-level must be between 0 and 9.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    input_files = sorted(args.input_dir.glob(args.pattern))

    if not input_files:
        raise FileNotFoundError(
            f'No files matching "{args.pattern}" were found in '
            f"{args.input_dir}"
        )

    print(f"Found {len(input_files)} input file(s).")
    print(f"Input directory:  {args.input_dir}")
    print(f"Output directory: {args.output_dir}")
    print(f"Data type:        {args.dtype}")
    print(f"Target column:    {args.target_column}")
    print(f"Zstd level:       {args.zstd_level}")

    results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for input_path in input_files:
        try:
            result = process_dataset(
                input_path=input_path,
                output_dir=args.output_dir,
                dtype=args.dtype,
                target_column=args.target_column,
                separator=args.separator,
                no_header=args.no_header,
                zstd_level=args.zstd_level,
                bitshuffle_block_size=args.bitshuffle_block_size,
                verify=not args.no_verify,
            )
            results.append(result)
        except Exception as exc:
            print(f"\nERROR: {input_path.name}: {exc}")
            failures.append(
                {
                    "dataset": input_path.stem,
                    "file": str(input_path),
                    "error": str(exc),
                }
            )

    if results:
        summary_path = args.output_dir / "transformation_baselines_zstd.csv"
        pd.DataFrame(results).to_csv(summary_path, index=False)
        print(f"\nSummary CSV: {summary_path}")
    else:
        print("\nNo dataset completed successfully.")

    if failures:
        failure_path = args.output_dir / "failed_datasets.csv"
        pd.DataFrame(failures).to_csv(failure_path, index=False)
        print(f"Failure log: {failure_path}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()

# cd /mnt/c/Users/jamalids/Documents/typed-data-transformation
# source .venv-wsl/bin/activate
#
# python /mnt/c/Users/jamalids/Documents/typed-data-transformation/modeling/TACO/run_transform_baselines_drop_nulls.py \
#   --input-dir "/home/jamalids/Downloads/alp"
#   --output-dir "/home/jamalids/Downloads/alpdb-results-fp64_1"
#   --dtype float64
#   --target-column 0
#   --zstd-level 3