# Optional comparisons and ablation studies

The default benchmark runs three methods — `base`, `block` and `tdt` — with
five compressors (Zstandard, LZ4, Snappy, zlib, bzip2). Everything on this
page is optional and runs only when selected explicitly. None of it is needed
to use TDT.

## Optional methods

Select them with `--methods` (`tdt_bench`) or `-m` (`scripts/run_benchmarks.sh`).
Include `tdt` and the baselines you want next to them, so that the summary can
compare them on the same run.

| Method | What it does | Purpose |
|---|---|---|
| `tdt-single` | Same analysis, same byte grouping, same packing and the same block-level parallelism as `tdt`, but the packed block is compressed **as one stream** instead of compressing every component group as an independent stream. | Separates the effect of the transformation from the effect of independent group streams (the transform-only comparison of the paper, Section 5.2). Groups of one block cannot be compressed or decompressed in parallel in this mode. |
| `tdt-value` | TDT with **same-value packing**: inside a group, the bytes of one value stay together (`value0.byteA value0.byteB value1.byteA …`). The default `tdt` uses **same-component packing**: inside a group, all bytes of one byte position come first, then the next position (`byteA of all values, byteB of all values`). Analysis, grouping and independent group streams are the same as `tdt`. | Packing ablation (paper, Section 3.4). The two layouts are identical for groups with a single byte position. |
| `byteshuffle` | Every byte position is its own group (no analysis), and the packed block is compressed as one stream — the classic byte-shuffle filter followed by the compressor, block by block. | Baseline transformation. For FP16, `tdt-single` and `byteshuffle` coincide, because TDT also uses one group per byte there. |

```bash
# one file: default methods plus the three optional ones, Zstandard only
build/benchmarks/tdt_bench --input my_data.f32 --codecs zstd \
    --methods base,block,tdt,tdt-single,tdt-value,byteshuffle --csv ablation.csv
python3 scripts/summarize_results.py ablation.csv

# a directory
scripts/run_benchmarks.sh -d /path/to/datasets -o results/ablation \
    -m base,block,tdt,tdt-single,tdt-value,byteshuffle
```

In the summary every optional method appears as an additional "TDT vs" row:
the improvement of the default `tdt` over that method on matched
(dataset, compressor) pairs.

The same variants are available in the command-line tool:

```bash
build/tdt compress -i my_data.f32 -o single.tdt --mode single        # tdt-single
build/tdt compress -i my_data.f32 -o value.tdt  --packing value      # tdt-value
```

## Additional compressors

FastLZ (the "LZ77" of the paper's foundational experiments) and a Huffman
coder are always built. They are not part of the default benchmark:

```bash
build/benchmarks/tdt_bench --input my_data.f32 --codecs fastlz,huffman
scripts/run_benchmarks.sh -d /path/to/datasets -o results/foundational -c fastlz,huffman
```

`--codecs all` / `-c all` runs every compressor in the build.

## Analysis alternatives

The analysis stage itself can be varied for experiments: cluster-validation
metric, feature set, sampling percentage, standardisation, singleton stopping
rule, or a fixed grouping. In the benchmark these are passed with `--set`:

```bash
build/benchmarks/tdt_bench --input my_data.f32 --codecs zstd --set metric=silhouette
build/benchmarks/tdt_bench --input my_data.f32 --codecs zstd --grouping "(1,2)|(3)|(4)"
```

[`CONFIGURATION.md`](CONFIGURATION.md) lists every option with its default
and its relation to the paper, including the two presets that reproduce the
earlier implementations.

## Sweeps

```bash
# block size (paper Fig. 4): one run per size, separate output directories
for kb in 64 256 1024 4096; do
  scripts/run_benchmarks.sh -i my_data.f32 -k "$kb" -o "results/block_$kb"
done

# thread scaling (paper Fig. 12/13)
for t in 1 2 4 8 16; do
  scripts/run_benchmarks.sh -i my_data.f32 -t "$t" -o "results/threads_$t"
done

# compression level (one compressor at a time)
scripts/run_benchmarks.sh -i my_data.f32 -c zstd -l 9 -o results/zstd_l9
```

Runs with different thread counts, block sizes or levels are different
configurations; the summary never averages them together.

## Earlier implementations

`legacy-newtdt`, `legacy-taco` and `legacy-clustering` compile the earlier
implementations unchanged for regression comparisons. They exist only when
their source directories are given at configure time
([`BENCHMARKS.md`](BENCHMARKS.md)).
