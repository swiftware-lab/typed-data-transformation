# Recorded results

Everything here was produced by the tools in this repository. Nothing was
edited by hand. **All data are synthetic** — the datasets of the paper were
not available — so these files document throughput behaviour and correctness,
not the paper's compression ratios.

| File | Produced by | Machine |
|---|---|---|
| `laptop_4cpu/environment.txt` | `uname`, `lscpu`, compiler version | i9-13900HX laptop, Linux VM, 4 logical CPUs |
| `laptop_4cpu/bench.csv` | `tdt_bench`, 12 synthetic datasets × 7 backends, 4 threads | same |
| `laptop_4cpu/summary.md` | `scripts/summarize_results.py` | same |
| `laptop_4cpu/scaling.csv` | `tdt_bench` on a 256 MiB synthetic float64 file, 1/2/4 threads | same |
| `laptop_4cpu/ablation.csv` | `tdt_bench` with `--no-streaming` and `--scalar` | same |
| `laptop_4cpu/microbench.csv` | `tdt_microbench` | same |
| `dev_2cpu/microbench.csv` | `tdt_microbench` | Xeon 2.3 GHz VM, 2 vCPUs, GCC 13.3 |
| `dev_2cpu/legacy_clustering_comparison.txt` | `tdt_bench --methods legacy-clustering,tdt` (default configuration vs. the original picker) | same |
| `dev_2cpu/legacy_cpp_preset_vs_original_picker.txt` | `tdt_bench --methods legacy-clustering,tdt --preset legacy-cpp` | same |
| `dev_2cpu/large_file_test.txt` | `tests/tdt_large_test` (4.3 GB file round trip) | same |
| `python_validation.csv` | `scripts/validate_against_python.py` | same |

Run conditions for `bench.csv`: 2^24 values per dataset
(64 MiB float32, 128 MiB float64), 256 KiB blocks, 4 threads, checksums off.
zstd, lz4, snappy, fastlz, huffman: 1 warm-up + 3 timed runs, all methods.
zlib and bzip2: methods base/block/tdt only, no warm-up, 2 timed runs for
float32 and 1 for float64 (see the `repeats` and `warmups` columns). The
legacy rows exist for Zstandard only.

`laptop_4cpu/microbench.csv` was recorded one revision before
the final code: at that point the AVX2 level still used AVX2 de-interleave
kernels for float16 and float32. Its `component/avx2` pack rows for those two
types (16.8 and 17.1 GB/s, slower than `ssse3`) are the measurements that led
to those kernels being removed; in the final code the AVX2 level uses the
SSSE3 kernels there. All other files were produced with the final code.

**Singleton rule in the recorded runs.** The files under `laptop_4cpu/` were
measured when the experimental rule `--singleton rms-ratio
--singleton-threshold 0.9` was still enabled by default. The default is now
`none`, because the paper does not specify the rule. This affects exactly the
rows whose `selected_by` column says `singleton-rule` (the two uniform-noise
datasets, where every ratio is ≈ 1.0 with any grouping); all other rows are
identical under the current default. To reproduce those files exactly, add
`--set singleton=rms-ratio --set singleton-threshold=0.9` to `tdt_bench`.
`python_validation.csv` and `dev_2cpu/legacy_cpp_preset_vs_original_picker.txt`
were produced with the final defaults.

**Format.** These files were written before the benchmark gained the
`run_threads` and `config` columns, before every repetition was verified
individually, and when all methods and seven compressors ran by default.
`scripts/summarize_results.py` still reads them; `tdt_bench --append/--resume`
refuses to add rows to files with the old column layout.

To regenerate on another machine:

```bash
scripts/run_benchmarks.sh -o results/my_machine
python3 scripts/validate_against_python.py --tdt build/tdt --out results/python_validation.csv
```
