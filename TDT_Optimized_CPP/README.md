# TDT — Typed Data Transformation

Lossless compression of floating-point data with general-purpose compressors.

## 1. Overview

TDT is the method of the paper *Floating-Point Data Transformation for
General-Purpose Lossless Compression*. General-purpose compressors treat a
floating-point array as a plain byte stream. TDT inspects a small sample of
the data, determines which byte positions of the values behave alike,
regroups the bytes accordingly, and hands the groups to a standard compressor
(Zstandard, LZ4, Snappy, zlib or bzip2). Groups and blocks are compressed
independently, so compression and decompression run in parallel.

This repository contains a C++17 library, the `tdt` command-line tool, a test
suite and a benchmark framework. Reconstruction is bit-exact for any input,
including NaN payloads, signed zeros, infinities and subnormal numbers.

## 2. Requirements and installation

* Linux on x86-64 (tested with GCC 11.4, GCC 13.3 and Clang 18).
* A C++17 compiler, CMake 3.16 or newer, and `git`.
* Optional: OpenMP (multithreading) and the development packages of
  Zstandard, LZ4, Snappy, zlib and bzip2. Libraries that are not installed
  are downloaded and built automatically, except zlib.
* Python 3 only for the result summary and the optional helper scripts.

```bash
# Debian / Ubuntu
sudo apt install build-essential cmake git zlib1g-dev \
     libzstd-dev liblz4-dev libsnappy-dev libbz2-dev
```

## 3. Build and test

Run from the repository root:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTDT_FETCH_MISSING=ON
cmake --build build -j
(cd build && ctest --output-on-failure)
```

`build/tdt codecs` lists the compressors available in your build.

## 4. Quick Start

Generate a small example file, compress it with TDT, restore it and check
that the result is identical. No dataset download is needed.

```bash
build/tdt sample -o sample.f32                      # 4,000,000 float32 values (16 MB)
build/tdt compress   -i sample.f32 -o sample.tdt -v
build/tdt decompress -i sample.tdt -o restored.f32 -v
cmp sample.f32 restored.f32 && echo "bit-exact"
```

`-v` prints the original and compressed size, the compression ratio, the
selected byte grouping and the time taken. Without `-v` the tool is silent.
TDT chooses everything itself; no parameters are required.

## 5. Using TDT on your own data

### Input format

TDT reads **raw binary arrays**: the values one after another, in
little-endian IEEE 754 format, with no header and no separators. The
precision is taken from the file extension:

| Precision | Extension | Bytes per value |
|---|---|---|
| half (FP16) | `.f16` | 2 |
| single (FP32) | `.f32` | 4 |
| double (FP64) | `.f64` | 8 |

A file with any other name works too if you state the precision with
`-t f16`, `-t f32` or `-t f64`. Text files (CSV, TSV), NumPy `.npy`, HDF5 or
NetCDF files must be converted first (see "Converting your data" below).

### Compress, decompress, verify

```bash
build/tdt compress   -i my_data.f32 -o my_data.tdt -v
build/tdt decompress -i my_data.tdt -o my_data.restored.f32 -v
cmp my_data.f32 my_data.restored.f32 && echo "bit-exact"
```

The same commands work for `my_data.f16` and `my_data.f64`. For a file
without one of these extensions, add the precision when compressing
(decompression reads it from the compressed file):

```bash
build/tdt compress -i my_data.bin -o my_data.bin.tdt -t f64 -v
```

Useful options:

| Option | Meaning | Default |
|---|---|---|
| `-c NAME` | compressor: `zstd`, `lz4`, `snappy`, `zlib`, `bzip2` | `zstd` |
| `-l N` | compression level of the compressor | its default |
| `-j N` | number of threads | all cores |
| `-t TYPE` | precision `f16`, `f32`, `f64` | from the extension |
| `-v` | print sizes, compression ratio and timings | off |
| `-f` | overwrite an existing output file | off |

```bash
build/tdt compress -i my_data.f32 -o my_data.lz4.tdt -c lz4 -v    # another compressor
```

The times printed by `-v` cover the whole operation including reading and
writing the files. For measurements without file I/O, and for a comparison
with the plain compressor, use the benchmark below.

### Benchmark your data

```bash
# one file: plain compressor (base), blocked compressor (block) and TDT
scripts/run_benchmarks.sh -i my_data.f32 -o results/my_data

# every .f16 / .f32 / .f64 file in a directory
scripts/run_benchmarks.sh -d /path/to/datasets -o results/my_datasets
```

Each run prints compression ratio and compression / decompression throughput
per compressor and method, and writes a CSV file and a summary
(`benchmark_*.summary.md`) into the output directory. See sections 6 and 7.

### Converting your data

From Python (NumPy), for an array or a numerical CSV file:

```python
import numpy as np

values = np.array([1.5, 2.25, 3.0])              # any numeric array
values.astype("<f4").tofile("values.f32")         # "<f2" -> .f16, "<f4" -> .f32, "<f8" -> .f64

table = np.loadtxt("my_table.csv", delimiter=",") # numerical CSV without a header line
table.astype("<f8").tofile("my_table.f64")        # values are stored row by row
```

Use the precision your data really has: converting float64 values to
`.f32` rounds them. To read a restored file back:
`np.fromfile("values.f32", dtype="<f4")`.

Tab-separated text tables with an index in the first column can be converted
without Python: `build/tdt convert -i table.tsv -o table.f32`.

## 6. Running benchmarks

The default benchmark compares three methods with five compressors
(Zstandard, LZ4, Snappy, zlib, bzip2):

| Method | Meaning |
|---|---|
| `base` | the original compressor, applied to the whole input |
| `block` | the input cut into blocks that are compressed in parallel, without TDT |
| `tdt` | the TDT transformation with parallel compression of blocks and byte groups |

```bash
scripts/run_benchmarks.sh -d /path/to/datasets -o results/run1
```

| Option | Meaning | Default |
|---|---|---|
| `-i FILE` / `-d DIR` | one file / all `.f16`, `.f32`, `.f64` files of a directory | synthetic data |
| `-T TYPE` | only this precision (with `-d`); precision of a file with another extension (with `-i`) | all / from extension |
| `-c LIST` | compressors, e.g. `-c zstd,lz4` | the five above |
| `-m LIST` | methods | `base,block,tdt` |
| `-t N` | threads | all cores |
| `-k N` | block size in KiB | 256 |
| `-l N` | compression level (with a single compressor) | compressor default |
| `-r N` / `-w N` | timed repetitions / warm-up runs | 5 / 1 |
| `-o DIR` | output directory | `results` |
| `-R` | resume an interrupted run in the output directory | off |

```bash
scripts/run_benchmarks.sh -d /path/to/datasets -o results/run1 -R    # continue after an interruption
scripts/run_benchmarks.sh -d /path/to/datasets -T f32 -c zstd -t 8 -o results/zstd_f32
scripts/run_benchmarks.sh -h                                         # all options
```

Every repetition is checked for bit-exact reconstruction. Optional comparison
methods (ByteShuffle, TDT-single, TDT-value) and additional compressors are
described in [`docs/ABLATION.md`](docs/ABLATION.md). To benchmark the datasets
of the paper, see [`datasets/README.md`](datasets/README.md).

## 7. Understanding the results

The summary is written automatically; to create it again, or for several
result files:

```bash
python3 scripts/summarize_results.py results/run1/benchmark_*.csv
```

* **Compression ratio (CR)** = original size / compressed size; larger is
  better. The compressed size includes all metadata.
* **Compression / decompression throughput (CT / DT)** = original size /
  wall-clock time, in GB/s; larger is better. The benchmark measures in
  memory, without file I/O. `base` times the compressor call only; `block`
  and `tdt` are timed end to end, including TDT's analysis of the data.
* **CR improvement / CT speedup / DT speedup** = TDT divided by the baseline.
  A value above 1 means TDT is better. The summary reports geometric means
  over matched dataset–compressor pairs, per compressor, per precision and
  overall, relative to both `base` and `block`.
* The CSV file holds one row per dataset, compressor and method with all
  sizes, times, the selected grouping, the analysis overhead and the
  verification status. Columns and timing boundaries are defined in
  [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md).

## 8. Documentation and dataset sources

| | |
|---|---|
| [`datasets/README.md`](datasets/README.md) | sources and preparation of the paper's datasets (FCBench, SDRBench, ALP, Llama weights) |
| [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) | what is measured, result columns, resuming, mapping of the paper's figures to commands |
| [`docs/ABLATION.md`](docs/ABLATION.md) | optional comparison methods, additional compressors, sweeps |
| [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md) | advanced options: clustering metric, features, sampling, packing, legacy presets |
| [`docs/API.md`](docs/API.md) | C++ library and command-line reference |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | repository layout, build variants, tests |
| [`docs/PAPER_IMPLEMENTATION_MAPPING.md`](docs/PAPER_IMPLEMENTATION_MAPPING.md) | how each step of the paper maps to the code |
| [`docs/FORMAT.md`](docs/FORMAT.md) | compressed file format |
| [`docs/OPTIMIZATIONS.md`](docs/OPTIMIZATIONS.md) | performance engineering and its measured effect |
| [`gpu/README.md`](gpu/README.md) | GPU (nvCOMP) benchmark, not part of the default build |

## 9. Limitations, citation and license

**Limitations.** Linux/x86-64 only has been tested; blocks are limited to
1 GiB; input files must be raw binary. This repository implements the method
of the paper but does not claim to reproduce its reported numbers: some
experimental settings (per-compressor block sizes, the singleton stopping
rule) are not specified in the paper, and the GPU results and external
baselines are not covered. Details:
[`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

**Citation.** If you use TDT, please cite the paper *Floating-Point Data
Transformation for General-Purpose Lossless Compression*. The full reference
will be added here when it is published.

**License.** A license for this repository has not been published yet.
Third-party software keeps its own license; see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
