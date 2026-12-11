# How TDT works

TDT is a preprocessing transformation, not a compressor. It rearranges the
bytes of a floating-point array so that a general-purpose compressor finds
more redundancy, and it splits the work into independent pieces that are
compressed in parallel. This page summarises the method of the paper and
shows where each step lives in the code.

## Byte components

An array of n-byte values (n = 2, 4 or 8 for FP16, FP32, FP64) is viewed as n
*byte components*: component i is byte i of every value. Sign, exponent and
mantissa bytes have very different statistics; some components are almost
constant, some look random, and some behave alike.

## Step 1 — Feature extraction

1% of the blocks (at least one) are sampled at regular intervals. For every
component the Shannon entropy of its bytes is computed in each sampled block.
A component is described by a 260-dimensional feature vector:

* the mean, standard deviation, maximum and minimum of its block entropies;
* its normalised 256-bin byte-frequency distribution over the sample.

All features are standardised across the components.

Code: `src/features/features.cpp` (`extract_features`).

## Step 2 — Clustering

The n feature vectors are clustered with complete-linkage agglomerative
clustering on Euclidean distances. The hierarchy is built once. Every cut
with k clusters, 2 ≤ k < n, is a candidate grouping; the one with the highest
Calinski–Harabasz index is selected.

For FP16 there are only two components and therefore no candidate with
2 ≤ k < n. Each byte forms its own group and no clustering is run.

Code: `src/clustering/linkage.cpp`, `metrics.cpp`, `select.cpp`
(`select_grouping`).

## Step 3 — Packing

The grouping is decided once per input and applied to every block. Inside a
block, the bytes of the components of a group are stored contiguously, group
after group. With the default *same-component* packing a group holds all
bytes of its first component, then all bytes of its second component, and so
on. The original element order is restored exactly on decompression.

Code: `src/transform/pack.cpp` (`pack_block`, `unpack_block`).

## Fused parallel compression

```
input ──► inspect 1% of the blocks ──► grouping, e.g. (1,2)|(3)|(4)
  │
  └─► for every block, in parallel:
        pack the block by group ──► compress each group ──► write at its final position
```

Packing and compression are fused: a worker packs one block into a
cache-resident buffer and compresses its groups immediately, so the
transformed dataset is never materialised in memory. Each group of each block
is an independent compressed stream. This gives two levels of parallelism —
across blocks and across the groups of a block — for both compression and
decompression, and allows random access to single blocks or groups.
Decompression mirrors compression: decompress the groups of a block, then
unpack them into the output.

Code: `src/parallel/pipeline.cpp`; file layout in [`FORMAT.md`](FORMAT.md).

## Implementation notes

* **Lossless by construction.** Values are never interpreted as numbers; only
  bytes are moved. NaN payloads, signed zeros, infinities and subnormals are
  preserved bit for bit, and so are trailing bytes of files whose size is not
  a multiple of the element size.
* **Deterministic.** The compressed output does not depend on the number of
  threads. The build never uses `-ffast-math` and disables floating-point
  contraction, so the selected grouping is the same across compilers and
  machines.
* **SIMD.** Packing and unpacking have scalar, SSSE3 and AVX2 kernels; the
  best available one is selected at run time, so one binary runs on any
  x86-64 CPU.
* **Ordered parallel output.** Workers compress into thread-local buffers and
  copy each finished unit directly to its final position in the output, which
  keeps the output identical to a sequential run without a separate
  gathering pass. Large outputs are written with non-temporal stores.
* **Incompressible streams** are stored raw (flagged in the stream index), so
  the output never exceeds the input by more than the metadata.
* **Small inspection cost.** Only 1% of the blocks are read and clustering
  works on at most eight feature vectors. The benchmark reports the
  inspection time of every run (`inspection_s`, `inspection_pct_of_comp`).

## Options

The steps above are the default configuration. Alternative metrics, feature
sets, sampling rates and packing layouts are available for experiments; see
[`CONFIGURATION.md`](CONFIGURATION.md) and [`ABLATION.md`](ABLATION.md).
