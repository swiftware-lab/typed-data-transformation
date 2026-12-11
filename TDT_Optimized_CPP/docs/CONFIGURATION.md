# Configuration reference

**You do not need this page to use TDT.** Without any option the `default`
configuration is used: the TDT methodology of the paper. Everything else here
is optional — legacy configurations for reproducing earlier experiments and
experimental alternatives.

There is one pipeline. Every method variant is a setting of the same
`tdt::Config`, executed by the same code. This page lists every option, its
default, and where the value comes from.

**Provenance labels**

| Label | Meaning |
|---|---|
| **PAPER** | stated in the paper; this is the value in the `default` configuration |
| **LEGACY** | behaviour of an earlier implementation, kept to reproduce earlier experiments |
| **EXPERIMENTAL** | alternative that is neither in the paper nor in the earlier code |
| **IMPLEMENTATION** | the paper needs a value but does not state it (or it is an engineering setting); the default is a choice of this repository and **is not part of the published methodology** |
| **UNSPECIFIED** | the paper names a mechanism without defining it; it is **off by default** and must be configured explicitly |

## How options are set

| Interface | Form |
|---|---|
| C++ fields | `cfg.features.feature_set = tdt::FeatureSet::Legacy5;` |
| C++ by name | `tdt::set_option(cfg, "metric", "db");` (`include/tdt/options.hpp`) |
| C++ preset | `tdt::apply_preset(cfg, tdt::Preset::LegacyCpp);` |
| Command line | `tdt compress ... --metric db`, `--preset legacy-cpp`; `tdt options` lists all |
| Benchmark | `tdt_bench ... --preset legacy-cpp --set metric=db` |

The command line, the benchmark and `set_option` share one parser
(`src/util/options.cpp`), so names and values are identical everywhere. A
preset is applied first and overwrites the method options; individual options
given with it then override the preset. `tdt compress -v` and `tdt inspect`
print the effective configuration.

## Presets

| Preset | `default` | `legacy-python` | `legacy-cpp` |
|---|---|---|---|
| Reproduces | the paper | `modeling/clustering-p.py` ("All_Features") + `scripts/tdt_compression.py` | `clustering_cpp/clustering_pick.cpp` + `new_tdt` / `tdt-taco` |
| `features` | `paper` (260-d) | `legacy5` | float32: `frequency`; float64: `legacy5` |
| `standardize` | on | off | off |
| `sample-percent` | 1 | 100 | 1 |
| `sampling` | `blocks` | `blocks` | `row-chunks`, `chunk-values` 16384 |
| `entropy-window` | the compression block | 65536 | 65536 |
| `metric` | `ch` | unchanged (the script scores every k but selects none; choose one) | float32: `db`; float64: `gap` |
| `singleton` | `none` | `none` | `none` |
| `packing` | `component` | `value` | `value` |
| float16 | supported | supported | rejected (the legacy picker supports float32/float64 only) |

A default-constructed `tdt::Config` equals the `default` preset (test
`presets_and_options`).

How exactly the legacy presets reproduce the earlier code:

* `legacy-python`: raw features, pairwise distances, linkage and every
  well-separated k-partition agree with the original script's functions on the
  14 float32/float64 validation datasets (`scripts/validate_against_python.py`).
* `legacy-cpp`: selects the same grouping as the original `pick_clustering()`
  on all 6 float32 and 5 of 6 float64 synthetic datasets
  (`results/dev_2cpu/legacy_cpp_preset_vs_original_picker.txt`). Exact
  agreement is not possible for float64: the original Gap statistic clusters
  its random reference sets with mlpack K-means, whereas this repository uses
  a fixed-seed generator and complete linkage (mapping B6).
* Compressed sizes with `packing = value` equal those of `new_tdt` and
  `tdt-taco` to within 0.01% for the same grouping (`results/laptop_4cpu/bench.csv`).

## Step I — feature extraction (`Config::features`, `tdt::FeatureConfig`)

| Option (CLI / `set_option`) | C++ field | Values | Default | Provenance |
|---|---|---|---|---|
| `features` | `feature_set` | `paper` | ✔ | **PAPER** Eq. 1: mean, std, max, min of the window entropies + 256-bin byte-frequency distribution (260-d) |
| | | `legacy5` | | **LEGACY** `extract_all_features`: the 4 entropy statistics + std of the byte frequencies |
| | | `frequency` | | **LEGACY** `extract_frequency` (float32 path of the C++ picker): std of the byte frequencies |
| | | `entropy` | | **LEGACY** `extract_entropy`: entropy of the whole sampled component |
| | | `entropy-mean`, `entropy-std`, `entropy-max`, `entropy-min` | | **LEGACY** single-statistic scenarios of the Python script |
| `standardize` | `standardize` | `on` / `off` | `on` | **PAPER** ("all representations are standardized"); the form — z-score with population standard deviation, constant columns to 0, as scikit-learn `StandardScaler` — is **IMPLEMENTATION**. `off` is **LEGACY** |
| `sample-percent`, `sample-fraction` | `sample_fraction` | > 0; ≥ 100% = all data | 1% | **PAPER** (1% of the blocks, at least one). 100% is **LEGACY** (Python). Other values **EXPERIMENTAL** |
| `sampling` | `sampling` | `blocks` | ✔ | **PAPER** (interval-based sampling of blocks). The exact positions — `⌊i·(B−1)/(m−1)⌋` over complete blocks, middle block for a single sample — are **IMPLEMENTATION** |
| | | `row-chunks` | | **LEGACY** C++ picker: a fraction of the *values* in evenly spaced chunks, concatenated |
| `chunk-values` | `chunk_values` | ≥ 1 | 16384 | **LEGACY** (only used by `row-chunks`) |
| `entropy-window` | `block_values` | 0 or ≥ 1 values | 0 = the compression block | **PAPER** (entropy per block of `BlockSize` values). 65536 is **LEGACY** |
| `threads` | `threads` | | inherits `Config::threads` | engineering; never changes the result |

All feature sets come out of the same single traversal: per-window histograms
of every component are built once, and each feature set is a different
read-out of them. Selecting a legacy set does not run different sampling or
histogram code.

## Step II — clustering and selection (`Config::selection`, `tdt::SelectionConfig`)

Fixed by the paper and not configurable: Euclidean distance, complete-linkage
agglomerative clustering, candidates 2 ≤ k < n taken from one hierarchy.

| Option | C++ field | Values | Default | Provenance |
|---|---|---|---|---|
| `metric` | `metric` | `ch` (Calinski–Harabasz, maximised) | ✔ | **PAPER** |
| | | `db` (Davies–Bouldin, minimised) | | PAPER Table 2 alternative; **LEGACY** default of the C++ picker for float32 |
| | | `silhouette` (maximised) | | PAPER Table 2 alternative |
| | | `gap` (Gap statistic, maximised) | | PAPER Table 2 alternative; **LEGACY** default of the C++ picker for float64 |
| `gap-refs` | `gap_refs` | ≥ 1 | 10 | **LEGACY** (both earlier implementations) |
| `gap-seed` | `gap_seed` | integer | 42 | **LEGACY** (C++ picker); the generator itself differs, see mapping B6 |
| `singleton` | `singleton` | `none` | ✔ | **UNSPECIFIED** — see below |
| | | `absolute` | | **EXPERIMENTAL**: all singletons if `h1 > threshold` |
| | | `rms-ratio` | | **EXPERIMENTAL**: all singletons if `h1 / d_rms ≥ threshold` |
| | | `max-ratio` | | **EXPERIMENTAL**: all singletons if `h1 / d_max ≥ threshold` |
| `singleton-threshold` | `singleton_threshold` | number | **none** (required with a criterion) | **UNSPECIFIED** |
| `ch-zero` | `ch_zero_dispersion` | `sklearn` (index = 1.0 when the within-cluster dispersion is 0) | ✔ | **IMPLEMENTATION**: the paper does not define this case; scikit-learn is the library the reference scripts used |
| | | `infinite` | | **EXPERIMENTAL** |

`h1` is the smallest pairwise distance between component feature vectors (the
height of the first merge), `d_rms` the root-mean-square and `d_max` the
largest pairwise distance.

### The singleton stopping rule

The paper states that the all-singleton grouping (k = n) "is handled
separately using a distance-based stopping criterion [36]" and gives neither
the statistic nor a threshold; neither earlier implementation contains such a
rule (both restrict k to 2 … n − 1). Therefore:

* the default is `singleton = none`: k = n is never selected for float32 and
  float64, exactly as in all earlier code;
* three criteria are available for experiments, and choosing one **requires**
  an explicit `singleton-threshold` — there is deliberately no default
  threshold, and using a criterion without one is an error;
* none of the three is claimed to be the criterion of the paper. Once the
  authors' criterion is known it should be added (or mapped onto one of these)
  and made the `default` preset's value.

Two cases are decided without any rule and are not configurable:

| Case | Result | Provenance |
|---|---|---|
| FP16 (two byte components): no candidate with 2 ≤ k < n exists, so no validation metric can be evaluated | one group per byte, for every configuration; no sampling, feature extraction or clustering is run | **PAPER** (Sections 5.2 and 5.4); the earlier C++ benchmark used the same fixed grouping |
| FP32/FP64 with all component feature vectors identical (e.g. constant data) | one group, natural order | **LEGACY** fallback of the C++ picker; the paper is silent |

Ties: equal scores resolve to the smaller k; equal merge distances to the
lexicographically first pair (**IMPLEMENTATION**, for determinism).

## Step III — packing and streams

| Option | C++ field | Values | Default | Provenance |
|---|---|---|---|---|
| `packing` | `Config::packing` | `component` (same-component) | ✔ | **PAPER** (Section 3.4 default) |
| | | `value` (same-value) | | PAPER alternative; **LEGACY**: the only layout of both earlier implementations |
| `mode` | `Config::mode` | `tdt`: every group is an independent stream | ✔ | **PAPER** (decomposition) |
| | | `single`: TDT packing, one stream per block | | PAPER, transform-only comparison of Section 5.2 item 4 |
| | | `blocked`: no transform | | PAPER "Block" baseline |
| `grouping` | `Config::grouping` | explicit grouping | unset (decided by inspection) | **EXPERIMENTAL** / oracle and static-layout experiments |

## Compression settings

| Option | C++ field | Default | Provenance |
|---|---|---|---|
| `type` | `dtype` | from the file extension (CLI); `Float32` (C++) | input property |
| `codec` | `codec` | `zstd` | PAPER evaluates all listed backends; zstd is its primary one |
| `level` | `level` | backend default: zstd 3, zlib 6, bzip2 9; lz4 = LZ4HC 3 | **PAPER** ("default configurations, except LZ4, which uses LZ4HC at level 3"); fastlz automatic level is **LEGACY** |
| `block-kb` | `block_bytes` | 256 KiB | **IMPLEMENTATION**: the paper selects a block size per compressor and does not list the values; 256 KiB is the default of `new_tdt` |
| `threads` | `threads` | all | engineering |
| `checksum` | `checksum` | on | **IMPLEMENTATION** (not in the paper; adds 4 bytes per block; `tdt_bench` times with it off unless `--checksum`) |
| – | `profile` | off | engineering (per-stage CPU timing) |

Not configurable, engineering only, never change the output bytes: SIMD level
(`set_simd_level`), non-temporal store threshold
(`set_streaming_store_threshold`), unit size of the ordered output placement.
Streams that a backend cannot shrink are stored raw (**IMPLEMENTATION**).

## Cost of configurability

All options are resolved before the block loop starts:

* Feature set, sampling, standardisation, metric and singleton rule affect only
  the inspection stage, which runs once per input (0.1–0.7 ms). Each is one
  `switch` outside any per-byte loop.
* `packing` and `mode` are read once per block (a few hundred kilobytes of
  work per branch); the per-byte kernels are separate functions selected by
  that branch, not parameterised inner loops.
* The decompressor reads packing, mode and grouping from the container header
  once; it has no inspection stage and none of the inspection options exist
  on that path.

A re-run after the options were added (4 threads, Zstandard level 3,
`synthetic_walk_f32`) gave the same grouping and compressed size as the
recorded run in `results/laptop_4cpu/bench.csv`, with throughput not lower.

## Examples

```bash
# Default configuration
tdt compress -i d.f32 -o d.tdt

# Earlier C++ pipeline: legacy picker + same-value packing
tdt compress -i d.f32 -o d.tdt --preset legacy-cpp

# Original Python feature set on the full data, choosing Davies-Bouldin
tdt inspect -i d.f64 --preset legacy-python --metric db

# Default features, but inspect 5% of the blocks and use the Silhouette score
tdt compress -i d.f32 -o d.tdt --sample-percent 5 --metric silhouette

# Default configuration plus an explicit singleton rule
tdt compress -i d.f32 -o d.tdt --singleton rms-ratio --singleton-threshold 0.9

# Default inspection with the packing of the earlier implementations
tdt compress -i d.f32 -o d.tdt --packing value
```

```cpp
tdt::Config cfg;                                  // default configuration
cfg.dtype = tdt::DataType::Float64;
tdt::apply_preset(cfg, tdt::Preset::LegacyCpp);   // or set fields individually:
cfg.features.sample_fraction = 1.0;               // full-data inspection
cfg.selection.metric = tdt::Metric::Silhouette;
cfg.selection.singleton = tdt::SingletonCriterion::MaxRatio;
cfg.selection.singleton_threshold = 0.95;         // required with a criterion
cfg.packing = tdt::Packing::SameValue;
```
