# Paper-to-code mapping and consistency audit

Paper: *Floating-Point Data Transformation for General-Purpose Lossless
Compression* (`compression.pdf`). This document maps every algorithmic step of
the paper to the code in this repository, states whether the implementation
matches, and records every place where the paper, the original Python script,
the earlier C++ code and this repository differ.

Sources that were audited:

| Short name | Location | Role |
|---|---|---|
| **paper** | `compression.pdf` | authoritative specification |
| **py-ref** | `typed-data-transformation/modeling/clustering-p.py` | original Python clustering analysis |
| **cpp-cluster** | `typed-data-transformation/clustering_cpp/` (`clustering_pick.cpp`) | earlier C++ clustering |
| **new_tdt** | `typed-data-transformation/new_tdt/` | earlier C++ TDT benchmark |
| **taco** | `tdt-taco/external_tools/` | earlier optimized C++ TDT |
| **this repo** | this repository | integrated implementation |

Status legend: **match** = implements the paper as written; **interpretation**
= the paper leaves a detail open and a documented choice was made;
**deviation** = intentionally differs, with the reason; **n/a** = outside the
CPU library.

---

## 1. Step-by-step mapping

### Algorithm 1, line 1 — feature extraction (Section 3.2)

| Paper | Code | Status |
|---|---|---|
| Blocks of `BlockSize` values | `Config::block_bytes` → `FeatureConfig::block_values`; `tdt::inspect` in `src/parallel/pipeline.cpp` passes the compression block size | match |
| "interval-based uniform sampling to select 1% of the blocks (at least one for small datasets)" | `select_sample_blocks()` in `src/features/features.cpp` | interpretation (A1) |
| Block entropy `H = -Σ p log2 p` over byte values of component i in block j | `histogram_block<W>()` + `entropy_from_histogram()` | match |
| Mean, standard deviation, max, min of the block entropies | `extract_features()`, rows 0–3 of the feature vector; population standard deviation (`numpy.std`) | match |
| 256-bin byte-frequency distribution over the sampled blocks, normalised | `extract_features()`, rows 4–259 (sum of the block histograms / sampled values) | match |
| 260-dimensional vector `x_i` (Equation 1), same for every precision | `kFeatureDim = 260`, `FeatureSet::Paper260` | match |
| "All representations are standardized before clustering" (Section 3.2.2) | `standardize_features()`: column-wise z-score with population standard deviation, constant columns mapped to 0 (scikit-learn `StandardScaler` semantics, including its near-constant test) | interpretation (A2) |
| "TDT iterates over the sampled dataset only once" | one pass per sampled block builds all W histograms; entropies and the global histogram are derived from them | match |

### Algorithm 1, lines 2–9 — clustering (Section 3.3)

| Paper | Code | Status |
|---|---|---|
| Euclidean distance `d(x_i, x_j) = ‖x_i − x_j‖₂` | `pairwise_distances()` in `src/clustering/linkage.cpp` | match |
| Complete-linkage agglomerative clustering, hierarchy built in a single run (line 2) | `complete_linkage()`: Lance–Williams update `d(A∪B,K) = max(d(A,K), d(B,K))` on an 8×8 stack matrix; output in SciPy `linkage` convention | match |
| Candidate partition for each k (line 5) | `cut_linkage(linkage, k)`: state after `n − k` merges | match (tie behaviour: A5) |
| Candidates `2 ≤ k < n` scored with an internal validation metric (line 6) | loop in `select_grouping()`, `src/clustering/select.cpp` | match |
| Calinski–Harabasz index as the selection metric | `calinski_harabasz_score()` in `src/clustering/metrics.cpp`, `Metric::CalinskiHarabasz` (default) | match (zero-dispersion convention: A3) |
| argmax over candidates (lines 8–9) | strict `>` while k ascends: ties resolve to the smaller k | match, deterministic |
| Silhouette, Davies–Bouldin, Gap statistic as alternatives (Table 2) | `silhouette_score()`, `davies_bouldin_score()`, `gap_statistic()`; `--metric` | match for the first two; Gap: deviation (B6) |
| "The all-singleton case (k = n) is handled separately using a distance-based stopping criterion [36]" | optional rule in `select_grouping()` (`SingletonCriterion`), **disabled by default** | not specified by the paper (A4) |
| float16: "each cluster contains only one byte", "TDT does not perform clustering" (Sections 5.2, 5.4) | `SelectionRule::TooFewComponents` → `Grouping::singletons(2)`, decided before any sampling or clustering (`inspect()` in `src/parallel/pipeline.cpp`); same fixed grouping `[[0],[1]]` as *new_tdt* | match |
| (not specified) all components identical | `SelectionRule::Degenerate` → one group | interpretation (A6) |
| Worked example of Section 3.3.1 (`x = 5, 6, 8, 3`) | unit test `paper_example_section_3_3_1` | reproduced |

### Algorithm 1, lines 10–15 — packing and decomposition (Section 3.4)

| Paper | Code | Status |
|---|---|---|
| Grouping decided once in the inspection stage, applied to every block | `make_plan()` in `src/parallel/pipeline.cpp`; grouping stored once in the container header | match |
| Block first, then clusters inside the block (line 10–13) | `encode_all()`: `pack_block()` per block | match |
| Same-component packing as the default | `Packing::SameComponent` (default); kernels in `src/transform/pack.cpp` | match — but see B5 |
| Same-value packing as the alternative | `Packing::SameValue` (`--packing value`) | match |
| Clusters stored contiguously; clusters decomposed and compressed independently | each group is one contiguous range of the packed block and one independent backend stream (`Mode::Tdt`) | match |
| Blocks independent of each other | every block is self-contained; no backend state or dictionary crosses a block | match |
| O(1) access to blocks, clusters and components | `tdt::Reader::read_block / read_group / read_component`; block offsets by prefix sum over the index at open time | match |
| Metadata limited to the clusters; `|C| + 2` integers per block (Section 4.5) | `|C|` 32-bit stream sizes per block (+ one optional 32-bit checksum) and one 88-byte header per file | deviation, smaller (B7) |
| Incomplete final block (`min(j·BlockSize, d)`) | `Layout::values_in()`; additionally a sub-element tail of `size mod width` bytes is kept verbatim | match |

### Section 4 — parallel TDT-based compression

| Paper | Code | Status |
|---|---|---|
| Fuse packing with compression: compress right after a block is transformed, keep it in cache, never materialise D′ (4.3) | `encode_all()`: a worker packs one block into a thread-local buffer and compresses its groups immediately | match |
| Fuse decompression with unpacking | `decode_all()`: groups are decoded into the thread-local buffer and unpacked straight into the destination | match |
| Block-level data parallelism | workers claim runs of consecutive blocks (`OrderedLayout`, units of ≈1 MiB) | match |
| Component-group-level parallelism in addition to blocking (3.4, item ②) | `Plan::group_tasks`: when there are fewer than `2 × threads` blocks, every (block, group) pair is a task | match (scheduling policy: B9) |
| "assigning contiguous blocks to the same thread" (4.4) | a unit is a run of consecutive blocks handled by one thread | match |
| Block size chosen per compressor from cache sizes (4.4) | configurable (`--block-kb`); default 256 KiB (the plateau of Figure 4) | interpretation (A7) |
| Backends: zstd, snappy, lz4, zlib, bzip2; FastLZ (LZ77); in-house Huffman | `src/compression/{zstd,snappy,lz4,zlib,bzip2,fastlz,huffman}.cpp` | match; Huffman re-implemented (B10) |
| "All tools run with default configurations, except LZ4, which uses LZ4HC at level 3" (5.1.3) | default levels: zstd 3, zlib 6, bzip2 9, lz4 = HC 3 | match |
| nvCOMP (GPU) | `gpu/nvcomp_benchmark/` (original code, unmodified, not built here) | n/a (B11) |
| OpenZL-SDDL integration (5.2, item 5) | not present in either source tree | not available (B11) |

### Section 5 — measurements

| Paper | Code | Status |
|---|---|---|
| `CR = original / compressed`, metadata included | `Stats::ratio()` uses the full container size | match |
| CT "accounts for the entire pipeline, including the TDT algorithm and compression" | `tdt_bench` times `compress_into()` end to end (inspection included) | match |
| DT "includes decompression and reconstruction of the original data layout" | `tdt_bench` times `decompress_into()` | match |
| Stage breakdown of Figure 18 | CSV columns `sample_s, feature_s, linkage_s, selection_s` | match |
| "thread affinity is set to bind each thread to a physical core" | not set by the library; use `OMP_PROC_BIND=close OMP_PLACES=cores` | see README |
| Base / Block / TDT comparison (Figure 9) | `tdt_bench` methods `base`, `block`, `tdt` | match |
| Transform-only comparison with ByteShuffle (Figure 7) | methods `tdt-single`, `byteshuffle` | match; BitShuffle not available (B11) |

---

## 2. Ambiguities in the paper (A) — choices made here

Each of these is a place where the text does not fix a detail. The choice is
the default; where a knob exists it is named.

**A1 — Sampling rule.** The paper fixes the fraction (1% of the blocks, at
least one) and the style ("interval-based uniform"), not the positions.
Implemented: `m = max(1, ⌊0.01·B⌋)` blocks at indices `⌊i·(B−1)/(m−1)⌋`
(first and last block included, a single sample takes the middle block). `B`
counts complete blocks; the incomplete final block is sampled only if the
input has no complete block, so that a short tail block cannot distort the
min/max entropy features. This is the placement rule of *cpp-cluster*
(`interval_sample_byte_groups`) applied to whole blocks instead of rows.
Knob: `Config::sample_fraction` (`--sample-fraction`).

**A2 — Standardisation.** The paper states only that representations are
standardised. Implemented as scikit-learn's `StandardScaler` (zero mean, unit
population variance per feature column across the n components; constant and
numerically-constant columns scaled by 1). Neither *py-ref* nor *cpp-cluster*
standardises anything, so "consistent with the original implementation" could
not be honoured literally; the paper was followed. Knob: `--no-standardize`.

**A3 — Calinski–Harabasz with zero within-cluster dispersion.** When the
merged components of a candidate have identical feature vectors, `W = 0` and
the index is undefined. scikit-learn returns `1.0`, which makes such a
partition *lose* against any ordinary candidate even though it is, in the
limit, the best one. The default reproduces scikit-learn (the library the
reference experiments were scored with). Knob (experimental):
`--ch-zero infinite` / `ChZeroDispersion::Infinite`. Inputs with exactly
duplicated components (e.g. integer-valued doubles, whose low mantissa bytes
are all zero) are where the two conventions select different groupings.

**A4 — Singleton stopping rule (unspecified; off by default).** The paper
names a "distance-based stopping criterion [36]" for k = n but gives neither
statistic nor threshold, and none of the earlier implementations contains one
(they restrict k to 2 … n − 1). Because any concrete rule would be an
invention, the default configuration applies **none**: for float32/float64
the selected k is always in 2 … n − 1, as in all earlier code. Three
criteria are available as experimental options — `absolute` (`h1 > τ`),
`rms-ratio` (`h1 / d_rms ≥ τ`) and `max-ratio` (`h1 / d_max ≥ τ`), with `h1`
the smallest pairwise distance — and each requires an explicit threshold;
there is no default threshold. Reference [36] of the paper (Murtagh and Contreras,
"Algorithms for hierarchical clustering: an overview") is a survey and does
not fix a statistic or a threshold either. **The authors' actual criterion is
needed to complete the default configuration.** (float16 is unaffected: the
paper states its result directly.)

**A5 — Ties.** With exactly equal merge heights the dendrogram is not unique.
Rule here: the pair whose smallest members are lexicographically first is
merged first; `cut_linkage(k)` always returns exactly k clusters. SciPy's
nearest-neighbour-chain construction and `fcluster(criterion="maxclust")` may
order tied merges differently and return fewer than k clusters on ties. Ties
only arise for duplicated or equidistant components.

**A6 — Identical components.** If every pairwise distance is ≤ 1e-12 (e.g.
constant input) there is nothing to separate: one group holding all components
is used. This is the fallback of *cpp-cluster*.

**A7 — Block size.** The paper selects the block size per compressor after a
sweep on the evaluation machine; the selected values are not listed. A search
of the earlier source trees recovered the *candidates* but not the selected
values: *taco* derives its candidates from the cache sizes of the machine it
runs on (L1, (L1+L2)/2, L2, L3, and multiples of them in its cache-sweep
tool), and *new_tdt* uses a fixed default of 256 KiB (16 KiB in the GPU
benchmark). No file records which size was used for which compressor in the
paper. The default here is 256 KiB (the default of *new_tdt*, and where
Figure 4's ratio curve flattens); `--block-kb` / `-k` changes it.

---

## 3. Discrepancies between the paper and the earlier implementations (B)

**B1 — Feature vector.** Paper: 260 dimensions. *py-ref* sweeps seven
"scenarios", the richest (`All_Features`) having 5 dimensions (the four
entropy statistics plus the standard deviation of the byte frequencies).
*cpp-cluster* `pick_clustering()` uses 1 dimension (frequency standard
deviation only) for float32 and the 5-dimensional vector for float64. None of
them builds the 256-bin distribution of Equation 1. This repository implements
Equation 1 as the default and keeps every earlier feature set as an option of
the same extraction code (`--features legacy5|frequency|entropy|entropy-mean|
entropy-std|entropy-max|entropy-min`).

**B2 — Standardisation.** Absent from *py-ref* and *cpp-cluster*; see A2.

**B3 — Sampling and entropy windows.** *py-ref* uses no sampling: it reads the
whole component and computes entropies over fixed windows of 65 536 values.
*cpp-cluster* samples 1% of the *values* in evenly spaced chunks of 16 384
rows, concatenates them and then windows the concatenation by 65 536. The
paper samples 1% of the *blocks* and computes one entropy per sampled block;
that is the default. Both earlier schemes remain available
(`--sample-percent 100 --entropy-window 65536`; `--sampling row-chunks`), and
the presets `legacy-python` / `legacy-cpp` select them (`docs/CONFIGURATION.md`).

**B4 — Selection metric.** Paper: Calinski–Harabasz for all types.
*cpp-cluster*: Davies–Bouldin (minimised) for float32 and the Gap statistic
for float64. *py-ref* computes all four scores for every k but selects
nothing. Consequently the earlier C++ picker and this repository choose
different groupings on most inputs (`results/dev_2cpu/legacy_clustering_comparison.txt`).

**B5 — Packing order (affects compression ratio).** Paper, Section 3.4: "We
use same-component packing as the default"; Section 4.5: both options "achieve
comparable compression ratios". Both earlier implementations (*new_tdt*
`shuffle_block_cluster`, *taco* `zstdFusedDecomposedParallel`, and the Numba
reference `scripts/tdt_compression.py`) implement **same-value** packing only.
This repository implements both and defaults to same-component as the paper
states. On the synthetic suite the two are *not* always comparable
(Zstandard, 256 KiB blocks, same grouping):

| dataset | no transform | TDT same-component (paper default) | TDT same-value (earlier code) |
|---|---:|---:|---:|
| decimal f32 | 1.219 | **1.380** | 1.332 |
| mixed f32 | 1.700 | **2.095** | 1.878 |
| smooth / walk (f32, f64) | 1.07–1.23 | 1.33–1.84 | equal to same-component |
| decimal f64 | **2.454** | 1.697 | 2.450 |
| sparse f32 | **12.99** | 8.26 | 11.24 |
| sparse f64 | **15.52** | 8.12 | 12.72 |

Same-component packing separates the bytes of one value into different
regions of the stream, which removes whole-value repetitions that LZ matchers
exploit in highly repetitive data (few distinct values, long zero runs). If
the paper's ratios were produced with the earlier code they correspond to
`--packing value`. **Which packing the reported numbers used should be
confirmed against the real datasets**; both are one flag apart and stored in
the container header.

**B6 — Gap statistic.** *py-ref* clusters the reference sets with scikit-learn
K-means and an unseeded `numpy.random`; *cpp-cluster* uses mlpack K-means with
seed 42. Neither is reproducible across runs or libraries. Here the reference
sets come from a fixed-seed SplitMix64 generator and are clustered with the
same complete-linkage procedure as the data (the original formulation of the
statistic), which removes the mlpack/Armadillo dependency and makes the score
deterministic. Gap values therefore differ numerically from both earlier
implementations. The dispersion definition (sum over clusters of the mean
member-to-centroid distance) follows *py-ref*.

**B7 — Metadata.** Paper: `|C| + 1` start offsets plus one block offset, i.e.
`|C| + 2` integers per block. *taco* accounts `(|C| + 1) × 4` bytes per block;
*new_tdt* accounts none. Here: `|C|` 32-bit sizes per block (offsets are their
prefix sums, computed once when a container is opened), optionally one 32-bit
checksum per block, and an 88-byte file header. Measured overhead on the
synthetic suite: 0.004%–0.05% of the compressed size (the upper end occurs
when the data compresses 8–15×). All reported ratios include it.

**B8 — Stored streams.** A group stream that the backend cannot shrink is kept
raw and flagged in its size field. This cannot increase the output and bounds
expansion on incompressible data to the metadata; neither the paper nor the
earlier code has it. Ratios on incompressible inputs are therefore ≥ 0.9999
instead of slightly below 1.

**B9 — Scheduling.** *taco* nests a parallel loop over groups inside the loop
over blocks and uses tasks for decompression; *new_tdt* flattens (block,
group) pairs with `schedule(dynamic, 1)`. Here whole blocks are the unit when
there are many (one packing pass per block, best locality) and (block, group)
pairs only when blocks are scarce. The compressed bytes are identical either
way.

**B10 — Huffman.** The paper's "in-house implementation of Huffman coding"
exists in the source trees only as a Python prototype
(`modeling/huffman_code.py`). `src/compression/huffman.cpp` is a new canonical
order-0 Huffman coder (12-bit length limit). Its ratios will be close to, but
not identical with, the implementation behind Figure 5a.

**B11 — Components that could not be carried over.**
OpenZL: no OpenZL/SDDL code exists in the two directories that were provided.
GPU/nvCOMP: preserved unmodified under `gpu/`, not built or run (no CUDA).
BitShuffle: the earlier code obtained it from the Blosc library, which is not
a dependency here; ByteShuffle is available natively (`byteshuffle`).
Chimp, ALP, Gorilla, ELF, fpzip, zfp comparisons (Figure 14): external tools,
not part of this repository.

**B12 — Incomplete final block.** *new_tdt* compresses `⌊values / block⌋`
blocks and silently drops the remainder; *taco* handles it. Handled here, and
tested for every size class.

**B13 — float16.** *cpp-cluster* rejects any width other than 4 and 8, and
*new_tdt* replaces the grouping by the fixed `[[0],[1]]` for float16. Here
float16 is supported end to end with that same grouping (one group per byte,
as the paper states), for every configuration and without running the
analysis: with two components no cut with 2 ≤ k < n exists, so there is
nothing a validation metric could select.

**B14 — Timing scope of the earlier benchmarks.** *new_tdt* reports
`cluster_seconds` separately and does not add it to the compression time, and
its decompression timer includes a `memcmp` verification of every block. The
paper defines CT as end-to-end. `tdt_bench` reports the legacy numbers as the
original code measures them and says so in the `timing_scope` column.

---

## 4. Optimisations and whether they change algorithmic behaviour

None of the optimisations below changes the selected grouping, the packed
layout or the compressed bytes. Measured effects are in
`docs/OPTIMIZATIONS.md`.

| Optimisation | Where | Changes results? |
|---|---|---|
| One pass over sampled data builds all per-block and global histograms | `extract_features()` | no |
| Two alternating histogram tables (breaks store-forwarding chains) | `histogram_block<W>()` | no (integer counts) |
| Block entropies kept in block order; integer histogram merge | `extract_features()` | no — bit-identical for any thread count (test `features_independent_of_thread_count`) |
| Stack-allocated O(n³) complete linkage instead of fastcluster + per-k rebuild | `complete_linkage()` | no for distinct heights; ties: A5 |
| Any grouping packed in one pass as a permuted byte de-interleave | `pack_block()` | no |
| SSSE3 / AVX2 kernels with run-time dispatch, scalar fallback | `src/transform/pack.cpp` | no (tested against the definition for all 15 float32 groupings, 60 sampled float64 groupings, all sizes) |
| Thread-local backend contexts and buffers reused across blocks and calls | `Worker` in `pipeline.cpp`, codec contexts | no |
| Ordered placement: compressed units copied once, in parallel, to their final offset | `OrderedLayout`, `encode_all()` | no — container is byte-identical for any thread count (test `roundtrip_block_sizes_threads_and_group_tasks`) |
| Non-temporal stores for outputs ≥ 64 MiB | `copy_bytes()`, `unpack_block(..., streaming)` | no (test `streaming_stores_do_not_change_the_result`) |
| No `-ffast-math`, `-ffp-contract=off` | `CMakeLists.txt` | guarantees identical feature arithmetic across builds |

Options that *do* change behaviour (legacy feature sets, sampling schemes,
metrics, packing, the singleton criteria, `ch-zero`, a fixed grouping) are
opt-in and never the default; `docs/CONFIGURATION.md` lists each with its
default and whether it is the paper's, a legacy or an experimental setting.
They are settings of one pipeline, not separate code paths.

---

## 5. Validation against Python

`scripts/validate_against_python.py` compares the C++ inspection stage with
two Python references on identical bytes (`results/python_validation.csv`,
21 synthetic datasets, float16/32/64):

* **Paper methodology** (NumPy + `StandardScaler` + SciPy `linkage(method="complete")`
  + `fcluster` + scikit-learn scores): sampled block indices identical; raw
  features agree to ≤ 1.5e-14; standardised features to ≤ 2.5e-11, pairwise
  distances and linkage heights to ≤ 7.2e-12; merge order, every k-partition
  and the selected grouping identical on all 21 datasets; the three validation
  scores agree to a relative error below 3e-8. Compression ratios with Zstandard agree to
  within 0.12% (the Python side has no container metadata and a different
  libzstd version).
* **Original script features** (`extract_all_features` of *py-ref*,
  transcribed and checked against the functions loaded from the original
  file): raw features agree to ≤ 8.9e-15, linkage heights to ≤ 1e-14, and
  every well-separated k-partition is identical (14 float32/float64
  datasets; 3 of them contain near-duplicate components, see below).

Observed numerical effects, all documented in the script:

1. *Near-duplicate components.* When two components have mathematically equal
   features, their computed difference is rounding noise (≈1e-15) that depends
   on summation order. Merge order among them, and any score that divides by
   their dispersion (values up to 1e37 were observed in Python), are then
   arbitrary in **both** implementations. The script flags such inputs
   (`ill_conditioned`) and compares only well-defined quantities.
2. *scikit-learn distance precision.* scikit-learn evaluates Silhouette and
   Davies–Bouldin distances as `‖x‖² + ‖y‖² − 2x·y`, which loses up to five
   digits on the unstandardised legacy features (norms ≈ 8, distances ≈ 1e-4).
   The C++ code subtracts first and is the more accurate of the two; the
   comparison tolerance for that configuration is 1e-3.
3. *Group order.* `fcluster` labels follow dendrogram order; here groups are
   ordered by their smallest component. The partitions are equal; group order
   does not affect the compressed size because groups are compressed
   independently.

Timing on the same machine (2 vCPUs, 2 M values per dataset): Python
reference 2.0–20 ms versus 0.10–0.33 ms for the C++ inspection (paper
methodology, 12–145× faster); original-script features 0.40–0.97 s versus
1.7–5.6 ms (77–281× faster).
