# TDT container format (version 1)

A TDT container is self-describing: it can be decompressed without any
side information. All integers are little-endian.

```
+----------------------+  offset 0
| header (88 bytes)    |
+----------------------+  88
| stream sizes         |  num_blocks * S * 4 bytes
| block checksums      |  num_blocks * 4 bytes   (only if flag bit 0 is set)
+----------------------+
| payload              |  payload_bytes
+----------------------+
```

`S` (streams per block) is the number of component groups in mode 0 and 1
otherwise.

## Header

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | magic | `"TDTF"` |
| 4 | 1 | version | 1 |
| 5 | 1 | width | element width in bytes: 2, 4 or 8 |
| 6 | 1 | codec | 0 store, 1 zstd, 2 lz4, 3 snappy, 4 zlib, 5 bzip2, 6 fastlz, 7 huffman |
| 7 | 1 | mode | 0 TDT (one stream per group), 1 TDT packing with one stream per block, 2 blocked without transform |
| 8 | 1 | packing | 0 same-component, 1 same-value |
| 9 | 1 | flags | bit 0: per-block checksums present; other bits must be 0 |
| 10 | 1 | num_groups | number of component groups, 1..width |
| 11 | 1 | tail_len | `total_bytes mod width` |
| 12 | 8 | order | component indices (0-based), group after group; unused entries 0 |
| 20 | 8 | group_size | number of components in each group; unused entries 0 |
| 28 | 4 | level | backend level used (informational; signed) |
| 32 | 8 | total_bytes | size of the original data |
| 40 | 8 | block_bytes | uncompressed block size; multiple of width, ≤ 2^30 |
| 48 | 8 | num_blocks | `ceil((total_bytes / width) / (block_bytes / width))` |
| 56 | 8 | payload_bytes | size of the payload |
| 64 | 8 | tail | the last `tail_len` bytes of the input, verbatim |
| 72 | 8 | hash | XXH64(header[0..72)) used as seed of XXH64 over the whole index |
| 80 | 8 | reserved | 0 |

The component grouping is the only transform metadata: `order` and
`group_size` occupy 16 bytes for the whole file, independent of its size.

## Index

For block `b` and stream `s`, a 32-bit size field at
`88 + (b * S + s) * 4`:

* bits 0–30: number of payload bytes of the stream;
* bit 31: the stream is **stored** (raw bytes, used whenever the backend would
  not make it smaller).

Streams are laid out in the payload in increasing `(b, s)` order without gaps,
so the offset of any stream is a prefix sum. A reader computes the per-block
prefix sums once when it opens the container; afterwards every block, group
and component is reachable in O(1).

If the checksum flag is set, `num_blocks` 32-bit values follow: the low 32
bits of XXH64 over the *original* (unpacked) bytes of each block.

## Payload

Block `b` holds `n_b` values (`block_bytes / width`, fewer in the last block).
Its packed form with grouping `G`:

* group `g` covers packed bytes `[n_b * begin(g), n_b * (begin(g) + size(g)))`,
  where `begin(g)` is the number of components in the groups before it;
* same-component packing: component `order[p]` occupies `[n_b * p, n_b * (p + 1))`;
* same-value packing: byte `j * size(g) + i` of group `g` is component
  `order[begin(g) + i]` of value `j`.

Mode 0 compresses each group range as its own backend stream; mode 1
compresses the whole packed block as one stream; mode 2 compresses the
original block bytes. Backend streams are the raw formats of the respective
library (a Zstandard frame, an LZ4 block, a Snappy raw buffer, a zlib stream,
a bzip2 stream, a FastLZ buffer) or the Huffman layout described in
`src/compression/huffman.cpp`.

## Validation on read

`parse_container()` (`src/parallel/container.cpp`) rejects, before any backend
is invoked: wrong magic or version, unknown codec/mode/packing/flags, an
invalid grouping, inconsistent tail length, block size or block count, an
index that does not fit in the file, a payload size that does not equal the
remaining file size, a header/index hash mismatch, empty streams, stored
streams of the wrong size, and stream sizes that do not sum to the payload
size. All size arithmetic on untrusted fields is overflow-checked. Backends are
called only through their bounds-checked entry points and must reproduce the
exact expected length; with checksums enabled every reconstructed block is
verified. The test `corrupted_and_truncated_containers_are_rejected` flips
every header bit and thousands of index/payload bits for every backend.
