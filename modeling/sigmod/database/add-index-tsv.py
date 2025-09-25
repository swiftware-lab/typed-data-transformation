#!/usr/bin/env python3
# Add an index column as the FIRST column to every .tsv / .tsv.bz2 in a folder.

import argparse, bz2, os
from pathlib import Path
from typing import TextIO

def open_in(path: Path) -> TextIO:
    p = str(path)
    if p.endswith(".bz2"):
        return bz2.open(p, "rt", encoding="utf-8", errors="replace")
    return open(p, "rt", encoding="utf-8", errors="replace")

def open_out(path: Path) -> TextIO:
    # always write plain .tsv (not compressed)
    path.parent.mkdir(parents=True, exist_ok=True)
    return open(path, "w", encoding="utf-8", newline="")

def process_file(src: Path, dst: Path, index_name: str, start: int, no_header: bool):
    with open_in(src) as fin, open_out(dst) as fout:
        first = True
        idx = start
        for line in fin:
            if not line:
                continue
            line = line.rstrip("\r\n")  # keep tabs intact
            if first:
                first = False
                if not no_header:
                    # Prepend index header
                    fout.write(f"{index_name}\t{line}\n")
                    continue  # next lines are data
                # no_header -> treat first line as data and fall through
            fout.write(f"{idx}\t{line}\n")
            idx += 1
    print(f"[ok] {src.name} -> {dst.name}")

def main():
    ap = argparse.ArgumentParser(description="Add an index column as the first column to all TSVs in a folder.")
    ap.add_argument("--src", required=True, help="Source folder containing .tsv / .tsv.bz2 files.")
    ap.add_argument("--dst", required=False, help="Destination folder for corrected files. If omitted with --in-place, overwrites.")
    ap.add_argument("--recursive", action="store_true", help="Recurse into subdirectories.")
    ap.add_argument("--in-place", action="store_true", help="Overwrite files in place (writes plain .tsv).")
    ap.add_argument("--index-name", default="row_id", help="Header name for the index column (default: row_id).")
    ap.add_argument("--start", type=int, default=1, help="Starting index value (default: 1).")
    ap.add_argument("--no-header", action="store_true", help="Treat input files as having NO header row.")
    args = ap.parse_args()

    src_dir = Path(args.src)
    if not src_dir.is_dir():
        raise SystemExit(f"Source is not a directory: {src_dir}")

    if not args.in_place and not args.dst:
        raise SystemExit("Provide --dst or use --in-place.")

    dst_root = src_dir if args.in_place else Path(args.dst)
    if not args.in_place:
        dst_root.mkdir(parents=True, exist_ok=True)

    patterns = ["*.tsv", "*.tsv.bz2"]
    files = []
    if args.recursive:
        for pat in patterns:
            files.extend(src_dir.rglob(pat))
    else:
        for pat in patterns:
            files.extend(src_dir.glob(pat))

    if not files:
        print("[info] No .tsv or .tsv.bz2 files found.")
        return

    for src in sorted(files):
        # Build destination path
        if args.in_place:
            # Write alongside original: same relative path/name but force .tsv extension
            dst = src.with_suffix("")     # drop last suffix
            if dst.suffix:                # handle double suffix .tsv.bz2 -> .tsv
                dst = dst.with_suffix(".tsv")
            else:
                dst = src.with_suffix(".tsv")
        else:
            rel = src.relative_to(src_dir)
            # mirror subfolders in dst; force .tsv extension
            base = rel.name
            if base.endswith(".tsv.bz2"):
                base = base[:-8] + ".tsv"
            elif base.endswith(".tsv"):
                base = base[:-4] + ".tsv"
            else:
                base = base + ".tsv"
            dst = dst_root / rel.parent / base

        process_file(src, dst, args.index_name, args.start, args.no_header)

if __name__ == "__main__":
    main()
