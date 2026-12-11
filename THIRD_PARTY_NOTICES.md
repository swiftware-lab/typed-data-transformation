# Third-party software

## Bundled

**FastLZ 0.5.0** — `third_party/fastlz/` (`fastlz.c`, `fastlz.h`), unmodified.
Copyright (C) 2005-2020 Ariya Hidayat. MIT License; the full licence text is
at the top of both files.

## Linked, not bundled

Found on the system or, with `-DTDT_FETCH_MISSING=ON`, downloaded at configure
time from the upstream repositories named in `cmake/TdtDependencies.cmake`.
Consult each project for its licence:

| Library | Used for | Licence (as published by the project) |
|---|---|---|
| Zstandard | `zstd` backend | BSD-3-Clause or GPL-2.0 (dual) |
| LZ4 | `lz4` backend (library part) | BSD-2-Clause |
| Snappy | `snappy` backend | BSD-3-Clause |
| zlib | `zlib` backend | zlib licence |
| bzip2 | `bzip2` backend | bzip2 licence (BSD-style) |
| OpenMP runtime (libgomp / libomp) | threading | GCC runtime library exception / Apache-2.0 with LLVM exception |

## Algorithms implemented from public specifications

* XXH64 checksum (`src/util/xxh64.cpp`), written from the xxHash specification
  by Yann Collet.
* Canonical Huffman coding (`src/compression/huffman.cpp`).
* Definitions of the Calinski–Harabasz, Davies–Bouldin and Silhouette scores
  follow scikit-learn's documented behaviour so that values are comparable;
  no scikit-learn code is included.
