# Benchmarks: methods, measurements and reproduction

The README shows the common commands. This page defines exactly what is run,
what is timed, what the result files contain, and how the paper's experiments
map to commands.

## Tools

| Tool | Purpose |
|---|---|
| `build/benchmarks/tdt_bench` | benchmarks one dataset in memory and appends rows to a CSV (`--help` lists all options) |
| `scripts/run_benchmarks.sh` | runs `tdt_bench` on one file, a directory of files or the synthetic suite; records the configuration and the machine; can resume; writes a summary (`-h`) |
| `scripts/summarize_results.py` | turns one or more CSV files into a Markdown summary |
| `build/benchmarks/tdt_microbench` | kernel-level measurements (packing, histograms; single thread, no compressor) |

## Methods

| Method | Default | What it is |
|---|---|---|
| `base` | yes | the compressor applied once to the whole buffer on one thread (paper "Base") |
| `block` | yes | the input cut into blocks, blocks compressed in parallel, no transformation (paper "Block") |
| `tdt` | yes | TDT with the default configuration (paper "TDT") |
| `tdt-single`, `tdt-value`, `byteshuffle` | no | optional comparisons, see [`ABLATION.md`](ABLATION.md) |
| `legacy-newtdt`, `legacy-taco`, `legacy-clustering` | no | earlier implementations, see below |

Default compressors: `zstd`, `lz4`, `snappy`, `zlib`, `bzip2` at their default
levels (LZ4 = LZ4HC level 3, as in the paper). `fastlz` and `huffman` are
optional. `block` and `tdt` always use the same block size, thread count,
compressor and level, so the two differ only by the transformation.

## What is timed

All benchmark timings are **wall-clock** times of in-memory operations.

| | `base` | `block` | `tdt` |
|---|---|---|---|
| Inspection (sampling, features, clustering, selection) | – | – | **included** in compression |
| Packing / unpacking | – | – | **included** |
| Compressor calls | **included** | **included** | **included** |
| Container metadata: header and stream index written (compression), parsed and validated (decompression) | – (no container) | **included** | **included** |
| Per-block checksums | – | only with `--checksum` (then included) | only with `--checksum` (then included) |
| Threads | 1 | all (or `--threads`) | all (or `--threads`) |
| Allocation of the output buffers | excluded | excluded | excluded |
| File reading and writing | excluded | excluded | excluded |
| Bit-exact verification | excluded | excluded | excluded |

* `base` is the plain library call. Inputs larger than a compressor's
  single-call limit are split into the largest pieces it accepts (noted in the
  `note` column).
* Worker-local scratch buffers of the pipeline are allocated on first use;
  the warm-up run absorbs that cost.
* Every repetition, warm-up runs included, is verified bit for bit **after**
  its timed interval; the destination buffer is cleared before each
  repetition. A mismatch marks the row `NO`, is reported by the summary and
  makes the tools exit with status 1; the row is kept, not dropped.
* The reported time is the median of the timed repetitions; throughput is
  original bytes / seconds in GB/s (1 GB = 10^9 bytes). The best repetition
  is reported as well.

**Wall-clock versus CPU time.** Columns ending in `_cpu_s` are CPU seconds
summed over all threads; with T threads they can be up to T times the wall
time. They come from one extra profiled run after the timed repetitions, so
that reading clocks in the block loop does not disturb the timed runs. Sizes,
ratios and metadata are always those of the timed runs; the profiled run must
reproduce the same compressed size, otherwise the row is marked as failed.

**File-based timings are separate.** `tdt compress -v` and `tdt decompress -v`
report the time of the whole file-to-file operation, *including* reading the
input and writing the output. Those numbers describe the tool on your storage
and are not comparable with the in-memory benchmark.

## Result columns

| Column | Meaning |
|---|---|
| `dataset`, `dtype`, `original_bytes` | dataset name, precision (`f16`/`f32`/`f64`), input size |
| `codec`, `level`, `method` | compressor, level actually used, method |
| `threads`, `run_threads` | threads used by this row (1 for `base`); thread count of the run |
| `block_bytes`, `checksum`, `simd` | block size, checksums on/off (1/0), SIMD level in use |
| `grouping`, `k`, `selected_by` | selected byte-component grouping (1-based byte positions), number of groups, how it was selected |
| `compressed_bytes`, `ratio` | output size including all metadata; `original_bytes / compressed_bytes` |
| `metadata_bytes`, `metadata_pct` | header + stream index (+ checksums); share of the compressed size in % |
| `comp_s_median`, `decomp_s_median` | wall seconds, median of the timed repetitions |
| `comp_gbps_median`, `comp_gbps_best`, `decomp_gbps_median`, `decomp_gbps_best` | throughput in GB/s |
| `sample_s`, `feature_s`, `linkage_s`, `selection_s`, `inspection_s` | wall seconds of the inspection stages and their sum |
| `inspection_pct_of_comp` | inspection as % of the median compression time |
| `comp_loop_wall_s`, `comp_finalize_s` | wall seconds of the block loop and of writing header and index (profiled run) |
| `comp_pack_cpu_s`, `comp_codec_cpu_s`, `comp_checksum_cpu_s`, `comp_flush_cpu_s`, `decomp_unpack_cpu_s`, `decomp_codec_cpu_s`, `decomp_checksum_cpu_s` | CPU seconds summed over threads (profiled run) |
| `peak_rss_delta_mib` | growth of the resident set during the method (Linux) |
| `bitwise_identical` | `yes` if every repetition reconstructed the input exactly, else `NO` |
| `repeats`, `warmups` | timed repetitions and warm-up runs |
| `config` | the TDT configuration of the row (feature set, sampling, metric, packing, mode, …) |
| `timing_scope`, `note` | what the row's timers include; remarks |

## Resuming and configurations

`scripts/run_benchmarks.sh` writes four files per run into the output
directory: `benchmark_<time>.csv`, `.config.txt` (the options of the run),
`.env.txt` (date, CPU, memory, compiler, library build) and `.summary.md`.

`-R` continues the most recent run of an output directory: every measurement
already in its CSV (same dataset, size, compressor, level, method, threads,
block size, repetitions and configuration) is skipped, an incomplete last line
left by the interruption is removed, and the script refuses to continue if the
options differ from those of the interrupted run. Start a new run (another
`-o` directory or no `-R`) for a different configuration.

`summarize_results.py` computes geometric means over **matched
(dataset, compressor) pairs** — pairs measured for both TDT and the baseline
under the same configuration — and reports the number of pairs and datasets
behind every figure. Different configurations (threads, block size,
repetitions, SIMD level, checksums, TDT configuration) are summarised in
separate sections. Failed rows are listed and excluded; repeated measurements
of the same experiment are reported.

For paper-style measurements pin the threads
(`OMP_PROC_BIND=close OMP_PLACES=cores`) and keep the machine otherwise idle.

## Reproducing the paper's experiments

1. Obtain and prepare the datasets ([`datasets/README.md`](../datasets/README.md)).
2. Build in Release mode with all backends; note compiler and library versions
   (`scripts/run_benchmarks.sh` records the environment next to the results).
3. Run `scripts/run_benchmarks.sh -d datasets/data -o results/paper -t 16`.
   Add `-k <KiB>` to set the block size: the paper selects it per compressor
   and machine and does not list the values (`LIMITATIONS.md`).
4. The summary is written next to the CSV; `python3 scripts/summarize_results.py
   results/paper/benchmark_*.csv` regenerates it.

| Paper item | How to obtain it here |
|---|---|
| Fig. 5a/5b, Fig. 9 (CR, CT, DT; Base/Block/TDT) | `tdt_bench` methods `base`, `block`, `tdt` per backend |
| Fig. 7 (TDT vs ByteShuffle as transforms) | methods `tdt-single`, `byteshuffle` ([`ABLATION.md`](ABLATION.md)) |
| Packing ablation (Section 3.4) | method `tdt-value` |
| Foundational compressors | `--codecs fastlz,huffman` |
| Table 2 (validation metric) | `tdt_bench --set metric=ch|db|silhouette|gap` per dataset |
| Earlier experiments | `--preset legacy-cpp` or `--preset legacy-python` |
| Fig. 4 (block size) | `tdt_bench --block-kb` sweep |
| Fig. 12/13 (threads) | `tdt_bench --threads` sweep |
| Fig. 17 (oracle) | `tdt compress --grouping <spec>` over all partitions |
| Fig. 18 (overhead breakdown) | CSV stage columns |
| Section 5.4 item 14 (metadata) | CSV `metadata_pct` |
| Section 5.4 item 16 (levels) | `tdt_bench --codecs zstd --level N` |
| GPU results | `gpu/` (original code; requires CUDA + nvCOMP) |

Not reproducible from this repository: OpenZL, BitShuffle and the comparison
with dedicated floating-point compressors (`docs/LIMITATIONS.md`).

**This repository does not claim to reproduce the paper's numbers.** Read
[`LIMITATIONS.md`](LIMITATIONS.md) before comparing with published figures:
it lists the settings of the original experiments that could not be recovered
(per-compressor block sizes, the singleton stopping rule, dataset
preparation), and what has not been re-measured.

## Earlier implementations as baselines

The `legacy-*` methods compile the earlier implementations in place, unchanged.
They need the original source trees at configure time:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DTDT_LEGACY_NEWTDT_DIR=/path/to/new_tdt \
  -DTDT_LEGACY_TACO_DIR=/path/to/tdt-taco/external_tools \
  -DTDT_LEGACY_CLUSTERING_DIR=/path/to/clustering_cpp   # needs mlpack
```

Their rows report the timers of the original code (`timing_scope` column).

## Validation against the Python reference

Python 3 with NumPy, SciPy and scikit-learn is needed for this script only;
`--original-script` is optional and additionally checks the transcription
against the original analysis script.

```bash
python3 scripts/validate_against_python.py --tdt build/tdt \
    --original-script /path/to/clustering-p.py
```

compares feature vectors, pairwise distances, linkage, validation scores,
selected groupings, compression ratios and run time between the C++ code and
NumPy/SciPy/scikit-learn references, for both the paper's methodology and the
feature set of the original script. Results and the numerical effects that
were found are in `docs/PAPER_IMPLEMENTATION_MAPPING.md`, Section 5.

## Recorded results

`results/` holds measurements recorded during development, with the machine
and run conditions of each file ([`results/README.md`](../results/README.md)).
They were taken on synthetic data on 2- and 4-thread machines and are **not**
the paper's results.
