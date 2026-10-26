#!/usr/bin/env python3
"""
Compare floating-point transformation baselines with Zstandard.

Supported inputs
----------------
1. Delimited text files such as TSV and CSV:
   one selected numeric column is converted to float32 or float64.
2. Raw binary files (application/octet-stream):
   the file is interpreted as a contiguous array of IEEE-754 float32
   or float64 values.

Methods
-------
1. Raw Zstd
2. ByteShuffle + Zstd, using Blosc's byte shuffle
3. Bitshuffle + Zstd, using the Bitshuffle HDF5 filter
4. BytePlane-Split + Zstd, compressing each byte component independently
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


TEXT_SUFFIXES = {".tsv", ".csv", ".txt"}


def write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def raw_zstd_compress(data: np.ndarray, level: int) -> bytes:
    """Compress the original byte layout with Zstandard."""
    compressor = zstd.ZstdCompressor(level=level)
    return compressor.compress(np.ascontiguousarray(data).tobytes())


def byteshuffle_zstd_compress(data: np.ndarray, level: int) -> bytes:
    """Apply Blosc byte shuffle and compress with Blosc's Zstd codec."""
    if not 0 <= level <= 9:
        raise ValueError(
            "Blosc requires --zstd-level between 0 and 9."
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
    independently with python-zstandard.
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


def remove_nonfinite_values(
    data: np.ndarray,
    input_path: Path,
) -> tuple[np.ndarray, int, int]:
    """
    Remove NaN, positive infinity, and negative infinity.

    Raw binary files do not contain textual nulls. Any IEEE-754 NaN or
    infinity is treated as an invalid value and removed.
    """
    original_value_count = int(data.size)
    valid_mask = np.isfinite(data)
    removed_value_count = int(original_value_count - np.count_nonzero(valid_mask))

    if removed_value_count:
        data = data[valid_mask]
        print(
            f"  {input_path.name}: removed {removed_value_count:,} "
            f"NaN or infinite values; "
            f"{data.size:,} of {original_value_count:,} values remain."
        )

    if data.size == 0:
        raise ValueError(
            f"{input_path.name}: no finite numeric values remain after cleaning."
        )

    return (
        np.ascontiguousarray(data),
        original_value_count,
        removed_value_count,
    )


def load_text_column(
    input_path: Path,
    target_column: int,
    dtype: str,
    separator: str,
    no_header: bool,
) -> tuple[np.ndarray, int, int]:
    """Read one numeric column and remove invalid values."""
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
            f"in column {target_column}."
        )

    data = np.ascontiguousarray(numeric.to_numpy(dtype=dtype))
    return data, original_value_count, removed_value_count


def make_binary_dtype(dtype: str, endianness: str) -> np.dtype:
    """Construct the NumPy dtype used to interpret a raw binary file."""
    base = "f4" if dtype == "float32" else "f8"

    prefixes = {
        "little": "<",
        "big": ">",
        "native": "=",
    }
    return np.dtype(prefixes[endianness] + base)


def load_binary_floats(
    input_path: Path,
    dtype: str,
    endianness: str,
) -> tuple[np.ndarray, int, int]:
    """
    Read a raw binary file as consecutive float32 or float64 values.

    The file must not contain a header, record separators, or other fields.
    Its byte length must be divisible by the selected floating-point width.
    """
    binary_dtype = make_binary_dtype(dtype, endianness)
    file_size = input_path.stat().st_size

    if file_size == 0:
        raise ValueError(f"{input_path.name}: binary file is empty.")

    remainder = file_size % binary_dtype.itemsize
    if remainder:
        raise ValueError(
            f"{input_path.name}: file size {file_size:,} bytes is not "
            f"divisible by {binary_dtype.itemsize}. The file may contain "
            f"a header, use a different --dtype, or not be a raw float array."
        )

    data = np.fromfile(input_path, dtype=binary_dtype)

    # Convert to native byte order after correctly decoding the source bytes.
    native_dtype = np.dtype(np.float32 if dtype == "float32" else np.float64)
    data = data.astype(native_dtype, copy=False)

    return remove_nonfinite_values(data, input_path)


def resolve_input_format(input_path: Path, requested_format: str) -> str:
    """Resolve auto mode from the filename suffix."""
    if requested_format != "auto":
        return requested_format

    if input_path.suffix.lower() in TEXT_SUFFIXES:
        return "text"

    return "binary"


def load_input_data(
    input_path: Path,
    input_format: str,
    dtype: str,
    endianness: str,
    target_column: int,
    separator: str,
    no_header: bool,
) -> tuple[np.ndarray, int, int, str]:
    """Load either a delimited text column or a raw binary float array."""
    resolved_format = resolve_input_format(input_path, input_format)

    if resolved_format == "text":
        data, original_count, removed_count = load_text_column(
            input_path=input_path,
            target_column=target_column,
            dtype=dtype,
            separator=separator,
            no_header=no_header,
        )
    else:
        data, original_count, removed_count = load_binary_floats(
            input_path=input_path,
            dtype=dtype,
            endianness=endianness,
        )

    return data, original_count, removed_count, resolved_format


def process_dataset(
    input_path: Path,
    output_dir: Path,
    input_format: str,
    dtype: str,
    endianness: str,
    target_column: int,
    separator: str,
    no_header: bool,
    zstd_level: int,
    bitshuffle_block_size: int,
    verify: bool,
) -> dict[str, Any]:
    """Run all transformation baselines on one dataset."""
    dataset_name = input_path.stem or input_path.name

    (
        data,
        original_value_count,
        removed_value_count,
        resolved_format,
    ) = load_input_data(
        input_path=input_path,
        input_format=input_format,
        dtype=dtype,
        endianness=endianness,
        target_column=target_column,
        separator=separator,
        no_header=no_header,
    )

    original_size = int(data.nbytes)
    if original_size == 0:
        raise ValueError(f"{input_path.name}: no data remain to compress.")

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
        raw_reconstructed = zstd.ZstdDecompressor().decompress(raw_zstd)
        if raw_reconstructed != data.tobytes():
            raise RuntimeError(f"{dataset_name}: Raw Zstd verification failed.")

        byteshuffle_reconstructed = blosc.decompress(byteshuffle_zstd)
        if byteshuffle_reconstructed != data.tobytes():
            raise RuntimeError(
                f"{dataset_name}: ByteShuffle verification failed."
            )

        with h5py.File(bitshuffle_path, "r") as handle:
            bitshuffle_reconstructed = handle["data"][...]
        if not np.array_equal(bitshuffle_reconstructed, data):
            raise RuntimeError(
                f"{dataset_name}: Bitshuffle verification failed."
            )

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
        "source_file": input_path.name,
        "input_format": resolved_format,
        "dtype": str(data.dtype),
        "endianness": endianness if resolved_format == "binary" else "",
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
    print(f"  Input format:                 {resolved_format}")
    print(f"  Original values:              {original_value_count:,}")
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
            "and BytePlane-Split+Zstd on text or raw binary floats."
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
        help=(
            'Input filename pattern, such as "*.tsv", "*.bin", "*.dat", '
            'or "*". Default: "*.tsv"'
        ),
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "text", "binary"),
        default="auto",
        help=(
            "Input representation. In auto mode, .tsv/.csv/.txt are text; "
            "all other suffixes are treated as raw binary. Default: auto"
        ),
    )
    parser.add_argument(
        "--separator",
        default="\t",
        help=r'Input separator for text files. Default: tab ("\t").',
    )
    parser.add_argument(
        "--target-column",
        type=int,
        default=1,
        help=(
            "Zero-based numeric column index for text files. "
            "Ignored for binary files. Default: 1"
        ),
    )
    parser.add_argument(
        "--dtype",
        choices=("float32", "float64"),
        default="float64",
        help="Floating-point type stored in the input. Default: float64",
    )
    parser.add_argument(
        "--endianness",
        choices=("little", "big", "native"),
        default="little",
        help=(
            "Byte order of raw binary values. Ignored for text files. "
            "Default: little"
        ),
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
        help="Treat text files as having no header row.",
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
    input_files = sorted(
        path for path in args.input_dir.glob(args.pattern) if path.is_file()
    )

    if not input_files:
        raise FileNotFoundError(
            f'No files matching "{args.pattern}" were found in '
            f"{args.input_dir}"
        )

    print(f"Found {len(input_files)} input file(s).")
    print(f"Input directory:  {args.input_dir}")
    print(f"Output directory: {args.output_dir}")
    print(f"Input format:     {args.input_format}")
    print(f"Data type:        {args.dtype}")
    print(f"Endianness:       {args.endianness}")
    print(f"Target column:    {args.target_column}")
    print(f"Zstd level:       {args.zstd_level}")

    results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for input_path in input_files:
        try:
            result = process_dataset(
                input_path=input_path,
                output_dir=args.output_dir,
                input_format=args.input_format,
                dtype=args.dtype,
                endianness=args.endianness,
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
                    "dataset": input_path.stem or input_path.name,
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

  # --input-dir "/home/jamalids/Downloads/sdr-bench/D35_Hurricane_ISABEL/100x500x500"
  # --output-dir "/home/jamalids/Downloads/sdr-bench//db-results-binary-fp32"
  # --pattern "*.bin"
  # --input-format binary
  # --dtype float32
  # --endianness little
  # --zstd-level 3