# Configuration reference

**No option is required.** Without options TDT uses its default
configuration, the method of the paper. This page documents the optional
settings for experiments.

## Setting options

| Interface | Form |
|---|---|
| Command line | `tdt compress ... --metric db`; `tdt options` lists everything |
| Benchmark | `tdt_bench ... --set metric=db` |
| C++ by name | `tdt::set_option(cfg, "metric", "db");` |
| C++ fields | `cfg.selection.metric = tdt::Metric::DaviesBouldin;` |

All interfaces share one parser, so names and values are the same everywhere.
`tdt compress -v` and `tdt inspect` print the configuration in effect.

## Compression settings

| Option | Values | Default |
|---|---|---|
| `-t`, `--type` | `f16`, `f32`, `f64` | from the file extension |
| `-c`, `--codec` | `zstd`, `lz4`, `snappy`, `zlib`, `bzip2`, `fastlz`, `huffman`, `store` | `zstd` |
| `-l`, `--level` | compressor level | zstd 3, zlib 6, bzip2 9, lz4 = LZ4HC 3 |
| `-b`, `--block-kb` | block size in KiB | 256 |
| `-j`, `--threads` | worker threads | all cores |
| `--checksum` | `on`, `off` — per-block checksums | `on` |

## Analysis: features and sampling

| Option | Values | Default |
|---|---|---|
| `--features` | `paper`: 4 entropy statistics + 256-bin byte-frequency distribution (260-d) | ✔ |
| | `stats5`: 4 entropy statistics + standard deviation of the byte frequencies | |
| | `frequency`, `entropy`, `entropy-mean`, `entropy-std`, `entropy-max`, `entropy-min`: a single feature | |
| `--standardize` | `on`, `off` — z-score the features across components | `on` |
| `--sample-percent` (or `--sample-fraction`) | percentage of the data inspected; `100` inspects everything | `1` |
| `--sampling` | `blocks`: whole blocks at regular intervals | ✔ |
| | `row-chunks`: evenly spaced chunks of `--chunk-values` values (default 16384) | |
| `--entropy-window` | values per entropy window; `0` = one window per block | `0` |

## Analysis: clustering and selection

Euclidean distance and complete-linkage clustering are fixed.

| Option | Values | Default |
|---|---|---|
| `--metric` | `ch` (Calinski–Harabasz), `db` (Davies–Bouldin), `silhouette`, `gap` (Gap statistic) | `ch` |
| `--gap-refs`, `--gap-seed` | reference sets and seed of the Gap statistic | 10, 42 |
| `--singleton` | `none`, `absolute`, `rms-ratio`, `max-ratio` — rule that selects one group per byte | `none` |
| `--singleton-threshold` | threshold of that rule; required with a rule, no default | – |
| `--ch-zero` | `sklearn` (1.0) or `infinite`: Calinski–Harabasz value at zero dispersion | `sklearn` |
| `--grouping` | fixed grouping, e.g. `"(1,2)|(3)|(4)"`; skips the analysis | unset |

The singleton rules compare h1, the smallest distance between two component
feature vectors, with a threshold: `absolute` selects one group per byte if
h1 > threshold; `rms-ratio` if h1 divided by the root-mean-square pairwise
distance is at least the threshold; `max-ratio` if h1 divided by the largest
pairwise distance is at least the threshold. They are experimental and off
by default.

FP16 inputs always use one group per byte: with two byte components there is
no candidate grouping to select from, whatever the options.

## Packing and streams

| Option | Values | Default |
|---|---|---|
| `--packing` | `component`: within a group, all bytes of one byte position, then the next | ✔ |
| | `value`: within a group, the bytes of one value stay together | |
| `--mode` | `tdt`: every group of every block is an independent stream | ✔ |
| | `single`: TDT packing, one stream per block | |
| | `blocked`: no transformation, blocks only | |

## Cost of the options

All options are resolved once before the block loop. Analysis options affect
only the inspection of the 1% sample; packing and mode select between
separate kernels per block. Decompression reads everything it needs from the
file header and has no analysis stage.

## Examples

```bash
tdt compress -i data.f32 -o data.tdt                                   # default
tdt compress -i data.f32 -o data.tdt --metric silhouette --sample-percent 5
tdt compress -i data.f32 -o data.tdt --packing value
tdt compress -i data.f32 -o data.tdt --singleton rms-ratio --singleton-threshold 0.9
tdt inspect  -i data.f64 --features stats5 --metric db
```

```cpp
tdt::Config cfg;                                  // default configuration
cfg.dtype = tdt::DataType::Float64;
cfg.features.sample_fraction = 1.0;               // inspect all data
cfg.selection.metric = tdt::Metric::Silhouette;
cfg.packing = tdt::Packing::SameValue;
```
