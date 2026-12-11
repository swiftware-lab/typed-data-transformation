# Building, testing and repository layout

The README covers the standard build. This page lists the build variants, the
test suite and where things are in the source tree.

## Repository layout

```
include/tdt/          public headers (tdt.hpp includes everything)
src/features/         Step I   sampling, histograms, entropy statistics, standardisation
src/clustering/       Step II  distances, complete linkage, validation metrics, selection
src/transform/        Step III packing/unpacking kernels (scalar, SSSE3, AVX2; run-time dispatch)
src/compression/      backends: zstd, lz4, snappy, zlib, bzip2, fastlz, huffman, store
src/parallel/         fused parallel pipeline, container format, random-access reader
src/util/             checksums, file mapping, helpers
tools/tdt_cli.cpp     the `tdt` command
tests/                unit, round-trip, corruption, CLI and >4 GiB tests
benchmarks/           tdt_bench (end-to-end), tdt_microbench (kernels), legacy adapters
scripts/              benchmark runner, summary, Python cross-validation, dataset preparation
datasets/             manifest of the paper's datasets (no data)
docs/                 paper-to-code mapping, format, optimisations, limitations
examples/             minimal library usage
gpu/                  original nvCOMP benchmark, preserved, not built by default
third_party/fastlz/   FastLZ (MIT)
results/              recorded measurements
```

## Build configurations

| Configuration | Command |
|---|---|
| Release (default) | `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTDT_FETCH_MISSING=ON` |
| Debug | `cmake -S . -B build-debug -DCMAKE_BUILD_TYPE=Debug` |
| AddressSanitizer + UBSan | `cmake -S . -B build-asan -DCMAKE_BUILD_TYPE=Debug "-DTDT_SANITIZE=address;undefined"` |
| Warnings as errors | add `-DTDT_WERROR=ON` |
| Tuned for this CPU | add `-DTDT_NATIVE=ON` (not needed for the SIMD kernels, which dispatch at run time) |
| Without OpenMP | add `-DTDT_USE_OPENMP=OFF` |
| Disable a backend | `-DTDT_WITH_ZSTD=OFF`, `-DTDT_WITH_LZ4=OFF`, `-DTDT_WITH_SNAPPY=OFF`, `-DTDT_WITH_ZLIB=OFF`, `-DTDT_WITH_BZIP2=OFF` |
| Library only | `-DTDT_BUILD_TOOLS=OFF -DTDT_BUILD_TESTS=OFF -DTDT_BUILD_BENCHMARKS=OFF -DTDT_BUILD_EXAMPLES=OFF` |

Floating-point safety: the build never uses `-ffast-math` and disables FMA
contraction (`-ffp-contract=off`), because the grouping decision depends on
feature arithmetic and must be identical across compilers and machines.

Install with `cmake --install build --prefix <dir>` (headers, `libtdt`, `tdt`).

`-DTDT_FETCH_MISSING=ON` downloads and builds any backend library that is not
installed (Zstandard 1.5.6, LZ4 1.9.4, Snappy 1.1.10, bzip2 1.0.8); installed
libraries are always preferred. Without it, backends whose library is missing
are left out of the build (`build/tdt codecs` lists what is available).

## Tests

```bash
(cd build && ctest --output-on-failure)          # unit, round-trip, corruption, CLI
build/tests/tdt_tests roundtrip                 # run a subset by name
```

The suite checks, on raw bytes with `memcmp` plus an independent checksum:
special values (±0, ±∞, quiet/signalling NaNs with payloads, subnormals);
constant, random, smooth, sparse and mixed data; empty input, single
elements, exact blocks, incomplete final blocks and non-multiple-of-element
tails; every backend × mode × packing; block sizes from 8 bytes to 1 GiB;
1–16 threads (with identical output for every thread count); all packing
kernels against the definition for every float32 grouping; truncated and
bit-flipped containers; and the worked example of Section 3.3.1. The
command-line test round-trips generated FP16, FP32 and FP64 files (with a
space in the path), and checks that existing outputs are not overwritten
without `-f`, that the input is never overwritten, and that text files,
unknown precisions and missing files are refused.

The > 4 GiB file test needs about 9 GiB of disk:

```bash
TDT_RUN_LARGE_TESTS=1 cmake -S . -B build && cmake --build build
(cd build && ctest -L large --output-on-failure)
```

Known sanitizer notes are in `docs/LIMITATIONS.md`.
