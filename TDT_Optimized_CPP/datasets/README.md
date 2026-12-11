# Datasets

No dataset is stored in this repository. This page says where the datasets of
the paper come from, how to prepare them, and how to use your own data.
[`manifest.csv`](manifest.csv) lists all 34 datasets of Table 3 with
precision, source, expected file name and what has been verified.

To try TDT you need none of this: see the Quick Start in the main README.

## File format

`tdt` and the benchmark read **raw binary arrays**: the values one after
another, little-endian IEEE 754, no header.

| Precision | Extension | Bytes per value |
|---|---|---|
| half (FP16) | `.f16` | 2 |
| single (FP32) | `.f32` | 4 |
| double (FP64) | `.f64` | 8 |

The precision is taken from the extension; for other file names pass it
explicitly (`-t f32` for `tdt`, `-T f32` for `scripts/run_benchmarks.sh`).
Put the prepared files into one directory, for example `datasets/data/`
(ignored by git), named as in the `expected_file` column of the manifest.

## Sources

| Datasets | Source | Link |
|---|---|---|
| D1–D24 | FCBench | <https://github.com/hpdps-group/FCBench> |
| D25 | Llama 2 7B model weights (FP16) | <https://huggingface.co/meta-llama/Llama-2-7b> (gated) |
| D26 (CMS9) | ALP | <https://github.com/cwida/ALP> |
| D27–D34 | SDRBench | <https://sdrbench.github.io/datasets.html> |

### FCBench (D1–D24)

The FCBench README gives a Google Drive file id for every dataset and
downloads them with [`gdown`](https://github.com/wkentaro/gdown)
(`pip install gdown`); follow the instructions there. The `name_in_source`
column of the manifest is the dataset name used in that README.

* If a downloaded file is already raw binary, rename it to the expected name,
  e.g. `citytemp.f32`.
* If it is a text table with an index column and a value column separated by
  a tab (the form the authors' copies have), convert it:

  ```bash
  build/tdt convert -i citytemp_f32.tsv -o datasets/data/citytemp.f32
  ```

  `tdt convert` skips the first column of every line and writes all other
  columns as FP32 or FP64 values (precision from the output extension).

### SDRBench (D27–D34)

The files are raw little-endian binary and need no conversion; download the
archives from the SDRBench page, unpack them and give the files the extension
of their precision. Several entries (HACC, CESM-ATM, EXAALT, Hurricane ISABEL,
EXAFEL) are offered as more than one archive or as many field files. Which
archive, fields and time steps make up the sizes in Table 3, and whether
fields were concatenated, is not recorded in this repository (see the `status`
column).

### CMS9 (D26)

Taken from the ALP benchmark collection; see the reproducibility guide in the
ALP repository for how its datasets are obtained. The file format of that
distribution and the conversion used for the paper are not recorded here. The
authors list a prepared copy in the manuscript:
<https://drive.google.com/file/d/1-S7NJHIu9V8qPYnIUO3JIwie_2BLRt6N/view>.

### Llama 2 7B weights (D25, FP16)

* **Source.** The weights are those of Meta's Llama 2 7B model, original
  checkpoint `llama-2-7b/consolidated.00.pth`.
* **Access.** The model is gated: you must accept Meta's Llama 2 Community
  License (on Hugging Face or Meta's download page) before downloading. The
  weights and anything extracted from them remain subject to that licence;
  check it before redistributing extracted tensors.
* **Extraction.** The authors' script loads the checkpoint with PyTorch, skips
  one-dimensional tensors, and exports every remaining FP16 tensor (weights
  and attention matrices) with its bit patterns unchanged (it views the
  tensor as 16-bit words and writes one text table per tensor). How those
  tables were turned into the benchmark input is not recorded. A FP16 tensor
  can be written directly in the raw format TDT reads with
  `tensor.numpy().astype("<f2").tofile("name.f16")`.
* **Not recorded.** Which tensors make up the 48G entry of Table 3 and whether
  they were evaluated separately or concatenated.
* The authors list their extracted copy in the manuscript:
  <https://mcmasteru365-my.sharepoint.com/:f:/g/personal/cheshmik_mcmaster_ca/IgBsuDpwNvjWSb8JKgXATGUFAW6aGMZeelqq0MK9KyrXVsQ?e=fokSZ7>.

## What is verified

* The four source links above were checked and exist. The two author-provided
  links (CMS9, Llama) are reproduced from the manuscript and were not checked.
* `expected_bytes` is filled in only where the size was confirmed on a copy of
  the data (six FP32 datasets so far). All other sizes are the rounded values
  printed in Table 3 (`size_in_table3`). For `hdr-night` the confirmed size
  (496,979,112 bytes) differs from the 537M printed in Table 3.
* Each collection and each underlying dataset has its own terms of use (for
  example WESAD, the TPC benchmark data, the Llama weights). Read them before
  downloading or redistributing. This repository redistributes no data.

## Check and run

```bash
python3 scripts/prepare_datasets.py check datasets/data   # name, precision, size, SHA-256
scripts/run_benchmarks.sh -d datasets/data -o results/paper_datasets
```

Record the SHA-256 values next to your results so that the exact bytes behind
every number are identified.

## Your own data

Any raw binary FP16/FP32/FP64 file works; nothing has to be registered. See
"Using TDT on your own data" in the main README for conversion examples from
NumPy arrays and CSV files.
