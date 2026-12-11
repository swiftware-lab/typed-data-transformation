#!/usr/bin/env python3
"""Converts datasets to the raw binary layout used by `tdt` and `tdt_bench`.

The tools read headerless little-endian arrays of float16/float32/float64 and
take the element type from the extension (.f16, .f32, .f64).

  tsv   FCBench-style text tables as used by the original implementation
        (new_tdt/io_utils.h, loadTSVDataset): the first column is an id and is
        skipped; every other column is parsed as a number and cast to the
        requested type, row by row.
        NOTE: the cast changes nothing for the compression experiments only if
        the original numbers are exactly representable in the target type;
        this mirrors the preprocessing of the original benchmark code.
  raw   SDRBench-style binary files: verified (size multiple of the element
        size) and linked or copied under the canonical name.

  python3 scripts/prepare_datasets.py tsv  citytemp_f32.tsv  --type f32 --out datasets/data
  python3 scripts/prepare_datasets.py raw  CLDHGH_1_1800_3600.f32 --type f32 --out datasets/data
  python3 scripts/prepare_datasets.py check datasets/data          # sizes + SHA-256

Requires NumPy for the tsv mode only. No dataset is downloaded by this script:
see datasets/README.md for the sources and their licences.
"""
import argparse
import hashlib
import os
import shutil
import sys

WIDTH = {"f16": 2, "f32": 4, "f64": 8}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_tsv(args):
    import numpy as np
    dtype = {"f16": "<f2", "f32": "<f4", "f64": "<f8"}[args.type]
    name = os.path.splitext(os.path.basename(args.input))[0]
    out = os.path.join(args.out, f"{name}.{args.type}")
    os.makedirs(args.out, exist_ok=True)
    total = 0
    with open(args.input) as src, open(out, "wb") as dst:
        batch = []
        for line in src:
            fields = line.rstrip("\n").split("\t")[1:]  # first column skipped, as in loadTSVDataset
            batch.extend(float(x) for x in fields if x != "")
            if len(batch) >= 1 << 20:
                np.asarray(batch, dtype=np.float64).astype(dtype).tofile(dst)
                total += len(batch)
                batch = []
        if batch:
            np.asarray(batch, dtype=np.float64).astype(dtype).tofile(dst)
            total += len(batch)
    if total == 0:
        sys.exit(f"no values parsed from {args.input}")
    print(f"{out}: {total} values, {total * WIDTH[args.type]} bytes")


def cmd_raw(args):
    size = os.path.getsize(args.input)
    if size % WIDTH[args.type]:
        sys.exit(f"{args.input}: size {size} is not a multiple of {WIDTH[args.type]} bytes")
    name = os.path.basename(args.input)
    for ext in (".f32", ".f64", ".f16", ".d64", ".bin", ".dat", ".raw"):
        if name.endswith(ext):
            name = name[: -len(ext)]
    out = os.path.join(args.out, f"{name}.{args.type}")
    os.makedirs(args.out, exist_ok=True)
    if os.path.abspath(out) != os.path.abspath(args.input):
        try:
            os.symlink(os.path.abspath(args.input), out)
        except OSError:
            shutil.copyfile(args.input, out)
    print(f"{out}: {size // WIDTH[args.type]} values, {size} bytes")


def cmd_check(args):
    for name in sorted(os.listdir(args.input)):
        ext = name.rsplit(".", 1)[-1]
        if ext not in WIDTH:
            continue
        path = os.path.join(args.input, name)
        size = os.path.getsize(path)
        status = "ok" if size % WIDTH[ext] == 0 else "BAD SIZE"
        print(f"{name}\t{ext}\t{size}\t{sha256(path)}\t{status}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("tsv", cmd_tsv), ("raw", cmd_raw)):
        p = sub.add_parser(name)
        p.add_argument("input")
        p.add_argument("--type", required=True, choices=sorted(WIDTH))
        p.add_argument("--out", default="datasets/data")
        p.set_defaults(fn=fn)
    p = sub.add_parser("check")
    p.add_argument("input")
    p.set_defaults(fn=cmd_check)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
