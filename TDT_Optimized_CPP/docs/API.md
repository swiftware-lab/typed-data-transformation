# Using TDT as a C++ library

Include `tdt/tdt.hpp` and link the `TDT::tdt` CMake target. A
default-constructed `tdt::Config` is the standard TDT configuration; only the
element type has to be set. All optional settings are described in
[`CONFIGURATION.md`](CONFIGURATION.md).

```cpp
#include "tdt/tdt.hpp"

tdt::Config cfg;
cfg.dtype = tdt::DataType::Float32;
cfg.codec = tdt::CodecId::Zstd;          // level, block_bytes, threads, ... are optional

tdt::Stats stats;
tdt::Bytes packed = tdt::compress(values.data(), values.size() * sizeof(float), cfg, &stats);
tdt::Bytes restored = tdt::decompress(packed.data(), packed.size());

tdt::Reader reader(packed.data(), packed.size());   // random access
reader.read_block(7, out);                           // one block
reader.read_group(7, 0, out);                        // one component group of it
```

`compress_into` / `decompress_into` write into caller-owned buffers;
`compress_file` / `decompress_file` work file to file with bounded memory;
`inspect` runs only Steps I–II. The steps are also available separately
(`extract_features`, `select_grouping`, `pack_block`, `get_codec`). Errors are
reported as `tdt::Error`; invalid or corrupted input as `tdt::FormatError`.
See `examples/roundtrip.cpp`. The simplest way to consume the library is
`add_subdirectory(<path to this repository>)` and `target_link_libraries(app PRIVATE TDT::tdt)`;
when linking an installed static `libtdt.a` by hand, add the backend libraries
it was built with (`-lzstd -llz4 -lsnappy -lz -lbz2`) and OpenMP.

Compression is lossless for any byte content: values are never interpreted as
numbers, so NaN payloads, signed zeros, infinities and subnormals are
preserved bit for bit.

## Command-line tool

| Command | Purpose |
|---|---|
| `tdt compress -i IN -o OUT [options]` | compress a raw binary file of floating-point values (`-v`: sizes, ratio, timings; `-f`: overwrite OUT) |
| `tdt decompress -i IN -o OUT [-j threads]` | restore the original file (`-v`, `-f` as above) |
| `tdt inspect -i IN [options] [--json FILE]` | show the grouping TDT would choose, without compressing |
| `tdt info -i FILE` | show the header of a compressed file |
| `tdt sample -o OUT.f16\|.f32\|.f64 [--values N] [--kind K]` | write a small synthetic example file |
| `tdt convert -i IN.tsv -o OUT.f32\|.f64` | text table (index column, then tab-separated values) to raw binary |
| `tdt codecs`, `tdt options`, `tdt version` | list backends, list all options, print the version |

Exit status: 0 success, 1 error, 2 usage error, 3 corrupted or invalid input.

The tool never overwrites its input, and overwrites an existing output file
only with `-f`. Files whose extension marks another format (`.csv`, `.tsv`,
`.txt`, `.npy`, `.h5`, …) are refused; a file size that is not a multiple of
the element size produces a warning. `-v` timings cover the whole
file-to-file operation including I/O (the in-memory benchmark is described in
`docs/BENCHMARKS.md`).

## Backend levels

| Backend | Levels | Default | Notes |
|---|---|---|---|
| zstd | library range (negative … 22) | 3 | |
| lz4 | ≤ 0: fast mode with acceleration `1 − level`; 1–12: LZ4HC | 3 (LZ4HC 3, as in the paper) | |
| zlib | 0–9 | 6 | |
| bzip2 | 1–9 (block size in 100 kB) | 9 | |
| fastlz | 0 (automatic), 1, 2 | 0 | the paper's "LZ77" |
| snappy, huffman, store | none | – | |
