# Limitations and reproducibility

This repository implements the TDT methodology of the paper. It does **not**
claim to reproduce the paper's reported numbers: some settings of the original
experiments could not be recovered, and the paper's datasets, GPU results and
external baselines have not been re-measured with this code.

## Differences from the original paper experiments

1. **Singleton stopping rule** (mapping A4). The paper handles the
   all-singleton grouping (k = n) with "a distance-based stopping criterion"
   but defines neither the statistic nor a threshold; the cited reference is
   a survey, and none of the earlier implementations contains such a rule.
   The default configuration therefore applies none: for FP32 and FP64 the
   selected number of groups is always between 2 and n − 1. Three criteria
   exist as experimental options (`docs/CONFIGURATION.md`). The criterion
   used for the paper is needed to complete the default configuration.
2. **Per-compressor block sizes** (mapping A7). The paper selects the block
   size per compressor and machine and does not list the values. The earlier
   source trees contain the cache-derived candidates but no record of the
   selected values. The default is 256 KiB for every compressor; set it with
   `--block-kb` / `-k`.
3. **Packing default versus the earlier code** (mapping B5). The paper
   declares same-component packing the default; all earlier code implements
   same-value packing. The default follows the paper; `--packing value`
   (benchmark method `tdt-value`) gives the earlier layout. Which layout the
   published numbers correspond to has not been confirmed.
4. **Calinski–Harabasz at zero dispersion** (mapping A3). The paper does not
   define the index when the within-cluster dispersion is zero; the default
   keeps scikit-learn's convention.
5. **FP16.** With two byte components there is no candidate grouping for the
   validation metric. As stated in the paper and done in the earlier code,
   each byte is its own group; no clustering is run.
6. **Dataset preparation.** For several datasets the exact files, fields and
   conversion steps behind Table 3 are not recorded (`datasets/README.md`).
   For `hdr-night` the size of the available copy differs from Table 3.
7. **Earlier analysis code.** Neither earlier implementation computes the
   260-dimensional features of the paper; both are available as presets for
   regression purposes only (mapping B1–B4).

## Not reproduced / not available

* **The paper's datasets have not been benchmarked with this code.** All
  results under `results/` use deterministic synthetic data and say nothing
  about the compression ratios of the real datasets.
* **Hardware.** The recorded runs used 2- and 4-thread virtual machines, not
  the 16- and 32-core systems of the paper. Scaling beyond 4 threads, the
  block-size sweep of Figure 4 and the results of Figures 12–13 were not
  re-measured.
* **GPU / nvCOMP**: the original code is preserved in `gpu/`; it was neither
  built nor run here and still uses the earlier packing.
* **OpenZL**: no OpenZL integration exists in this repository.
* **BitShuffle, Blosc, fpzip, zfp, Chimp, ALP, Gorilla, ELF**: external
  compressors compared in the paper; not included.
* **Huffman**: re-implemented; the coder used for the paper was not available.
* **Legacy baselines** in `tdt_bench` cover Zstandard only.
* **Feature ablation (Table 1), exhaustive oracle (Figure 17), bit-level
  clustering, integer datasets**: the library exposes what is needed
  (`--features`, `--grouping`), but no driver script is provided. Table 1's
  "raw components" and "correlation only" feature baselines are not
  implemented.
* **Legacy Gap statistic**: the `legacy-cpp` preset cannot reproduce the
  original FP64 picker exactly (it used K-means on random references); it
  matched on 5 of 6 synthetic FP64 inputs and on all 6 FP32 inputs.
* **Recorded results predate the final benchmark format and defaults**: see
  `results/README.md`.

## Technical limitations

* Block size ≤ 1 GiB (32-bit stream sizes; also the single-call limit of LZ4,
  zlib and bzip2).
* Little-endian hosts only (compile-time check). Byte component `i` is byte
  `i` of the in-memory element, as in the earlier implementations.
* The whole input must be addressable: `compress()` takes a buffer,
  `compress_file()` memory-maps the input (POSIX). On non-POSIX systems the
  file API falls back to reading the whole file into memory.
* Windows/MSVC builds use the scalar kernels (the SIMD dispatch relies on
  GCC/Clang target attributes) and were not tested. The repository was built
  and tested with GCC 11.4, GCC 13.3 and Clang 18 on Linux x86-64.
* AVX-512 and NEON kernels do not exist.
* Sanitizers. The test suite passes under AddressSanitizer and
  UndefinedBehaviorSanitizer with no report from this repository's code;
  UBSan does report unaligned 32-bit loads/stores inside the bundled
  third-party FastLZ (`third_party/fastlz/fastlz.c`), which are harmless on
  x86 but formally undefined. ThreadSanitizer cannot be used with GCC's
  uninstrumented libgomp: it reports false positives on OpenMP-synchronised
  data, so no thread-sanitised run is claimed.
* The library does not pin threads. For measurements comparable to the paper
  set `OMP_PROC_BIND=close OMP_PLACES=cores`.
* Non-temporal stores are used for outputs ≥ 64 MiB without checksums; if the
  decompressed data is consumed immediately by the same core this can be
  slower than regular stores. `set_streaming_store_threshold(SIZE_MAX)`
  disables them.
* The Huffman backend stores no symbol count of its own; stream lengths come
  from the (hashed) container index.
* `tdt inspect` reads the whole file into memory even though only 1% of the
  blocks are examined.

## Test coverage that is not part of the default `ctest` run

* The > 4 GiB file round trip (`tests/test_large.cpp`) needs ≈ 9 GiB of disk
  and is enabled with `TDT_RUN_LARGE_TESTS=1` at configure time. It was run
  once on the development machine (`results/dev_2cpu/large_file_test.txt`).
