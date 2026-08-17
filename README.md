# TDT + Clustering

This document covers the **TDT compression benchmark** and the **C++ clustering pipeline** used for dynamic byte-lane selection.

---

## Overview

The project has two main tools:


| Tool                 | Binary                      | Purpose                                                                                                         |
| -------------------- | --------------------------- | --------------------------------------------------------------------------------------------------------------- |
| **Clustering sweep** | `clustering_cpp/clustering` | Offline analysis: feature scenarios, metrics, and compression ratios across all clusterings in a dataset folder |
| **TDT benchmark**    | `build_new_tdt/tdt_bench`   | Compression benchmark with static, enumerated, or **dynamic** clustering                                        |


The clustering logic lives in `clustering_cpp/` and is compiled directly into `tdt_bench`.

---

## Requirements

### System tools

- GCC with C++17 support (tested with GCC 13.x)
- CMake 3.18+
- OpenMP (`libomp-dev` on Debian/Ubuntu)

### Libraries

**Required**:

```bash
sudo apt install build-essential cmake libzstd-dev libomp-dev zlib1g-dev libmlpack-dev libarmadillo-dev
```

**Optional codecs** for `tdt_bench` (auto-detected at CMake configure time; methods are skipped if missing):

- bzip2 (`libbz2-dev`)
- LZ4 (`liblz4-dev`)
- Snappy (`libsnappy-dev`)
- Blosc, fpzip, zfp (if installed on the system)

---

## Build

### TDT benchmark (`tdt_bench`)

From the repo root:

```bash
cmake -S new_tdt -B build_new_tdt -DCMAKE_BUILD_TYPE=Release
cmake --build build_new_tdt
```

### Clustering folder sweep (`clustering`)

```bash
cd clustering_cpp
make
```

Clean:

```bash
cd clustering_cpp
make clean
```

---

## Running `tdt_bench`

Help:

```bash
./build_new_tdt/tdt_bench -h
```

### CLI reference


| Flag                    | Meaning                                                       | Default                                                        |
| ----------------------- | ------------------------------------------------------------- | -------------------------------------------------------------- |
| `-i, --input`           | Dataset path, or `RANDOM` for synthetic data                  | (required)                                                     |
| `-d, --data-type`       | `f32` / `f32byte` (byte lanes), `f32n` (8 nibble lanes), `f32auto` (byte vs nibble pick), or `f64` | Inferred from SDRBench filename; **required for `.tsv` files** |
| `-b, --block-size-kb`   | Block size in KB                                              | 256                                                            |
| `-t, --threads`         | OpenMP threads for compression and sampling                   | All cores                                                      |
| `-o, --csv-out`         | Output CSV basename (`.csv` appended)                         | `benchmark_results`                                            |
| `-m, --cluster-mode`    | `static` (you provide `-c`) or `dynamic` (auto-picked)        | `static`                                                       |
| `-c, --clustering`      | Clustering config for static mode: JSON-like string or `ENUM` | `[[0,1],[2],[3]]`                                              |
| `-r, --random-size-mib` | Size for `RANDOM` input (MiB)                                 | 512                                                            |


**Cluster mode notes:**

- `-m static` — **you** choose the clustering via `-c`. Pass a JSON-like config (e.g. `"[[0,1],[2],[3]]"`) or `ENUM` to sweep all predefined clusterings for the dtype width (15 for f32, 16 for f64). If `-c` is omitted, the default `[[0,1],[2],[3]]` is used.
- `-m dynamic` — clustering is chosen automatically by `pick_clustering()`; `-c` is ignored
- `-d f32auto` — use with `-m dynamic`. Runs `pick_clustering` at 4-byte and 8-nibble width, then `f32_auto_pick` on a 1% sample; nibble wins if its ratio is more than 5% better.

### Example: TSV dataset with dynamic clustering

```bash
./build_new_tdt/tdt_bench \
  -i /path/to/wave_f32.tsv \
  -d f32 \
  -m dynamic \
  -t 8 \
  -o wave_dynamic
```

Output: `wave_dynamic.csv`

### Example: SDRBench binary (`.f32` / `.f64`)

```bash
./build_new_tdt/tdt_bench \
  -i /path/to/sdr-bench.f32 \
  -m dynamic \
  -t 8 \
  -d f32 \
  -o cldhgh_dynamic
```

`-d` can be omitted when the file extension is `.f32` or `.f64`.

### Example: static clustering

```bash
./build_new_tdt/tdt_bench \
  -i /path/to/num_brain_f64.tsv \
  -d f64 \
  -m static \
  -c "[[0,1,2,3],[4,5,6,7]]" \
  -t 8 \
  -o numbrain_static
```

### Example: f32 nibble lanes (`f32n`)

```bash
./build_new_tdt/tdt_bench \
  -i /path/to/wave_f32.tsv \
  -d f32n \
  -c ENUM \
  -t 8 \
  -o wave_f32n
```

### Example: f32auto (byte vs nibble pick)

```bash
./build_new_tdt/tdt_bench \
  -i /path/to/file.f32 \
  -d f32auto \
  -m dynamic \
  -t 8 \
  -o wave_f32auto
```

---

## Running the clustering folder sweep

The standalone `clustering` tool sweeps **all feature scenarios** and **all k values** for every `.tsv` or raw file in a dataset folder. This is the offline analysis counterpart to the fast `pick_clustering()` path used by `tdt_bench`.

```bash
cd clustering_cpp
./clustering -f /path/to/folder -i tsv -d f32 -c 1
```


| Flag               | Meaning                    | Default |
| ------------------ | -------------------------- | ------- |
| `-f, --folder`     | Dataset folder (required)  | —       |
| `-i, --input_mode` | `tsv` or `raw`             | `tsv`   |
| `-d, --dtype`      | `f32` or `f64`             | `f32`   |
| `-c, --column_idx` | TSV column index (0-based) | `1`     |


**Output:** `clustering_compression_results_cpp.csv` inside the dataset folder.

---

## Download Datasets

You can download example datasets from the following link:

**[Dataset Download Link](https://mcmasteru365-my.sharepoint.com/:u:/g/personal/cheshmik_mcmaster_ca/EZXo7SSbRtJNtZbo8nWvQNMB9uy6dsueRU1TdCETRCp7sg?e=8LXJ08)**

Datasets are not included in the repo — download them and store them wherever you like. Pass the path on the command line:

- `tdt_bench` — `-i /path/to/your/file.tsv` (or `.f32`, `.f64`)
- `clustering` — `-f /path/to/your/folder` (folder should contain the `.tsv` or raw file(s) to analyze)

For `.tsv` files with `tdt_bench`, you must also pass `-d f32` or `-d f64`.

---

## Output CSV (`tdt_bench`)

Each run writes `<csv-out>.csv` with one row per compression method. Key columns:


| Column                                   | Description                                                           |
| ---------------------------------------- | --------------------------------------------------------------------- |
| `benchmark`                              | Dataset name or path                                                  |
| `method`                                 | e.g. `Zstd Standalone`, `TDT + Zstd Blocked`, `TDT + Zlib NoBlock MT` |
| `cluster_mode`                           | `static` or `dynamic`                                                 |
| `cluster_seconds`                        | Total time in `pick_clustering` (0 for static)                          |
| `sample_seconds`                         | Row sampling time (dynamic mode)                                      |
| `feature_seconds`                        | Feature extraction time (dynamic mode)                                |
| `hierarchical_seconds`                   | Hierarchical clustering time (dynamic mode)                           |
| `metric_seconds`                         | Metric evaluation time (dynamic mode)                                 |
| `cluster_metric`                         | `davies_bouldin`, `gap`, or empty                                     |
| `cluster_k`                              | Chosen number of clusters (dynamic mode)                              |
| `cluster_score`                          | Metric value at chosen k                                              |
| `clustering`                             | JSON-like clustering used, e.g. `"[[0,1],[2],[3]]"`                   |
| `ratio`                                  | Compression ratio (input MB / compressed MB)                          |
| `comp_mb_s`, `decomp_mb_s`               | Throughput                                                            |
| `compress_seconds`, `decompress_seconds` | Timing                                                                |
| `verify`                                 | `OK` or `FAIL` (round-trip check)                                     |


### Compression methods reported

Always:

- Zstd Standalone, Zstd Native MT, Zstd Blocked
- TDT + Zstd Blocked, TDT + Zstd NoBlock, TDT + Zstd NoBlock MT

Plus optional codecs if found at build time: Bzip2, LZ4, Snappy, Zlib, Blosc, fpzip, zfp (each with standalone, native-MT, and TDT variants where applicable).