# Optimisations and their measured effect

Every optimisation in this repository was measured before it was kept; two
candidates that did not pay off were removed again (see "Rejected"). None of
them changes the grouping decision, the packed layout or the compressed bytes
(`docs/PAPER_IMPLEMENTATION_MAPPING.md`, Section 4).

## Where the numbers come from

| Label | Machine | Notes |
|---|---|---|
| **U** | Intel Core i9-13900HX, Linux VM exposing 4 logical CPUs (2 cores × 2 threads) and 3.9 GiB RAM; GCC 11.4, `-O3`, no `-march` | laptop; raw data in `results/laptop_4cpu/` |
| **C** | Intel Xeon @ 2.3 GHz, cloud VM, 2 vCPUs, 7 GiB RAM; GCC 13.3, `-O3` | development machine; raw data in `results/dev_2cpu/` |

Neither is the 16-core machine of the paper, so absolute throughput is **not
comparable with the paper's figures**; ratios between methods measured in the
same run are. All data are synthetic (see `docs/LIMITATIONS.md`): the paper's
datasets were not available. "Kernel" numbers come from
`benchmarks/microbench.cpp` (single thread, data in cache, no backend);
"end-to-end" numbers from `benchmarks/tdt_bench.cpp` (in memory; inspection,
packing, backend and container assembly included; no file I/O). Throughput is
in GB/s = 1e9 bytes/s of original data, median of the timed runs.

## Summary against the earlier implementations

Zstandard level 3, 256 KiB blocks, 4 threads, 12 synthetic datasets
(6 kinds × float32/float64, 64–128 MiB each), machine **U**. The legacy rows
run the original code unchanged (`benchmarks/legacy/`) with the grouping chosen
by the new inspection stage.

| Comparison (geometric mean over 12 datasets) | Compression | Decompression | Ratio |
|---|---:|---:|---:|
| new, same packing as legacy (`tdt-value`) vs `new_tdt` | **1.43×** faster | **1.94×** faster | identical (0.9999×) |
| new, same packing as legacy (`tdt-value`) vs `tdt-taco` | **1.68×** faster | **1.30×** faster | identical (1.0001×) |
| new, paper default (`tdt`, same-component) vs `new_tdt` | 1.73× faster | 2.39× faster | 0.922× (see mapping B5) |
| new, paper default (`tdt`, same-component) vs `tdt-taco` | 2.04× faster | 1.60× faster | 0.922× (see mapping B5) |

On a 256 MiB synthetic float64 scalability file (`synthetic_256MiB_f64.bin` of the earlier `tdt-taco` tree,
machine **U**, Zstandard level 3, grouping `(1,2,3,4,5)|(6)|(7)|(8)`, ratio 1.3513 for all three):

| Threads | CT new | CT new_tdt | CT tdt-taco | DT new | DT new_tdt | DT tdt-taco |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1.66 | 1.07 | 1.00 | 7.66 | 2.25 | 3.62 |
| 2 | 3.31 | 2.07 | 1.94 | 14.39 | 4.35 | 6.94 |
| 4 | 6.27 | 3.95 | 3.54 | 22.14 | 8.65 | 12.80 |

The legacy timers exclude inspection (the grouping is handed to them) and
exclude building a contiguous output; the new numbers include both.

Inspection (sampling + features + clustering + selection) took 0.28 ms on
average and at most 0.81 ms on machine **U** for 64–128 MiB inputs, about 1%
of the Zstandard compression time; the paper reports 7.04 ms. The earlier C++
picker (`clustering_cpp`, which implements a different methodology) needed
1.3–1.6 ms (float32) and 4.0–5.7 ms (float64) on machine **C**, where the new
inspection takes 0.16–0.26 ms and 0.40–0.57 ms.

## Retained optimisations

### 1. One-pass packing of a whole block

*Observation.* Both earlier implementations extract each group with its own
strided pass over the block (and, in `tdt-taco`, allocate a `std::vector` per
group per block).
*Change.* Same-component packing of any grouping is a byte de-interleave whose
W output streams are laid out in grouping order, so one kernel per element
width packs the block in a single sequential pass (`pack_block`).
*Kernel measurement (U, float64, 256 KiB block):* per-group strided
3.2 GB/s → one pass 19.3 GB/s (6×). float32: 3.2 → 21.1 GB/s.

### 2. SIMD kernels with run-time dispatch

Scalar, SSSE3 and AVX2 kernels are compiled into every build with target
attributes and selected once at start-up; the library itself needs no
`-march` flag. At each level the fastest measured kernel is used.

| Kernel (U, GB/s, in cache) | scalar | SSSE3 | AVX2 | used |
|---|---:|---:|---:|---|
| de-interleave float64 | 2.8 | 19.1 | 19.3 | AVX2 |
| de-interleave float32 | 23.2 (auto-vectorised) | 21.1 | 17.1 | SSSE3 |
| de-interleave float16 | 21.3 (auto-vectorised) | 19.0 | 16.8 | SSSE3 |
| interleave float64 | 24.6 | – | 40.1 | AVX2 |
| interleave float16 | 17.9 | – | 34.9 | AVX2 |
| interleave float32 | 42.0 | – | 41.8 | AVX2 (no loss) |
| same-value pack, `(1,2)\|(3)\|(4)` | 1.9 | 6.2 | – | SSSE3 |
| same-value unpack, `(1,2)\|(3)\|(4)` | 1.7 | 8.5 | – | SSSE3 |

For float16/float32 de-interleaving the compiler's own vectorisation of the
scalar loop is as fast as the hand-written kernels on both machines; the
SSSE3 kernel is still preferred there because it does not depend on the
compiler succeeding — for float64 the same compilers leave the scalar loop at
2.8–3.5 GB/s.
*End-to-end effect (U, walk float64, 4 threads; the scalar setting also
disables optimisation 4):* Zstandard CT 5.61 → 8.03 GB/s, DT 16.2 → 22.0;
Snappy CT 9.34 → 17.96, DT 12.3 → 15.8.

### 3. Ordered placement instead of arena + gather

*Observation.* The first version of the pipeline let every thread append its
compressed blocks to a private arena and copied all arenas into the final
buffer afterwards. For fast backends that second pass over the compressed
data cost 15–45% of the compression time, and the arenas held a full copy of
the output.
*Change.* Workers compress runs of consecutive blocks (≈1 MiB units) into a
small thread-local buffer. A unit's final offset is the sum of the sizes of
the earlier units, known as soon as those have *published their size*; the
worker then copies its unit to its final place while it is still in cache
(`OrderedLayout` in `src/parallel/pipeline.cpp`). Units are claimed in
increasing order, which makes the short wait for a free buffer deadlock-free.
The container stays byte-identical for any thread count, intermediate memory
is bounded by two units per thread, and file output uses positional writes at
final offsets with no extra buffering.
*End-to-end effect (C, walk float32 64 MB, 2 threads):* Zstandard TDT CT
1.96 → 2.26 GB/s (+15%); Snappy TDT 3.03 → 4.03 (+33%); Snappy blocked
4.6 → 8.7 (+89%).
*Memory (U):* peak resident-set growth during a TDT compress + decompress
run on a 64–128 MiB input, with input and output buffers allocated
beforehand, was 1–5 MiB.

### 4. Non-temporal stores for large outputs

*Observation.* Unpacking writes the reconstructed block to memory that is not
read again by the decompressor; with regular stores every output cache line is
first read from DRAM. The same holds for compressed units leaving a worker.
*Change.* For outputs of at least 64 MiB the AVX2 interleave kernels and the
unit copy use streaming stores (`unpack_block(..., streaming)`,
`copy_bytes`). Not used when block checksums are verified, because the
verification reads the block back immediately. Threshold adjustable with
`set_streaming_store_threshold()`; `tdt_bench --no-streaming` disables it.
*Kernel measurement (C):* interleave float32 into a 512 MiB destination:
9.9 → 23.2 GB/s on one thread.
*End-to-end effect (U, walk float64 128 MiB, 4 threads):*

| | CT off → on | DT off → on |
|---|---:|---:|
| Zstandard, TDT | 6.09 → 8.03 (+32%) | 13.9 → 22.0 (+58%) |
| Snappy, TDT | 16.2 → 18.0 (+11%) | 13.8 → 15.8 (+14%) |
| Snappy, blocked | 17.2 → 22.4 (+31%) | not affected (no unpack step) |

### 5. Reused backend contexts and buffers

One `ZSTD_CCtx`/`ZSTD_DCtx`, one LZ4/LZ4HC state, one pair of `z_stream`s
(recycled with `deflateReset`/`inflateReset`) and one set of scratch buffers
per thread, held in thread-local storage so they also survive across calls.
The block loop performs no allocation. The earlier code called the one-shot
APIs and allocated vectors per block and per group. Not measured in isolation;
it is part of the end-to-end comparison above.

### 6. Feature extraction

* **Single traversal.** One pass over each sampled block fills the histograms
  of all W components; block entropies and the global 256-bin distribution are
  derived from them. The earlier C++ code copied the sample into per-component
  vectors and then traversed each of them twice (and copied every window).
* **Two alternating histogram tables** remove the store-to-load dependency
  when consecutive bytes are equal, which is the norm for sign/exponent bytes.
  *Kernel (U, float32, 64 Ki values):* random-walk data 1.70 → 3.05 GB/s,
  sparse data 1.69 → 2.45, uniform noise 3.03 → 3.09.
* **Parallel over sampled blocks**, with integer histogram merging and
  entropies stored in block order, so the result is bit-identical for any
  thread count. *256 MiB float32 input (U):* 0.96 ms on one thread, 0.29 ms
  on four.

### 7. Clustering specialised for n ≤ 8

Distance matrix, linkage, cuts and scores live in fixed-size stack arrays; no
heap allocation, no clustering library (the earlier clustering directory
carried the 1 800-line fastcluster source for its analysis tool and needed
mlpack + Armadillo for the Gap statistic).
*Measured (U):* complete linkage 60 ns (n = 4) and 156 ns (n = 8); distances +
linkage + Calinski–Harabasz selection over all candidates 4.7 µs (float32) and
19 µs (float64) — the 260-dimensional score evaluations dominate and are
already negligible next to the 0.3 ms of sampling.

### 8. Same-component versus same-value packing (throughput)

Besides being the paper's default, same-component packing is faster because it
uses the de-interleave kernels (optimisation 2). *End-to-end (U, 12 datasets,
Zstandard, 4 threads, geometric mean):* CT 3.79 vs 3.12 GB/s, DT 10.86 vs
8.79 GB/s. Its effect on the **ratio** is data-dependent and can be negative;
see mapping B5.

## Rejected after measurement

* **AVX2 de-interleave for float16 and float32.** Implemented with lane-crossing
  permutes; slower than the SSSE3 kernel on both machines (table above) and
  removed from the code.
* **Static OpenMP scheduling / `schedule(dynamic, chunk)` over blocks with
  per-thread arenas.** Superseded by optimisation 3.

## Not done (and why)

* **`-march=native` by default.** Would make binaries non-portable and is not
  needed: the hot kernels dispatch at run time and the backends dominate the
  rest. Available as `-DTDT_NATIVE=ON`.
* **`-ffast-math`.** Never: it could change feature values and therefore the
  selected grouping.
* **AVX-512, NEON kernels.** No hardware to measure on; the scalar code is the
  fallback on such targets.
* **Unit-size and block-size tuning per backend.** The 1 MiB unit target and
  the 256 KiB default block were not swept on a 16-core machine.
