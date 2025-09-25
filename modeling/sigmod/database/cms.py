#!/usr/bin/env python3
# cms_export_full_fix.py
# Export CMS/15, CMS/95, CMS/255 from CMSprovider_[1|2].csv.bz2 to .bin (float64 LE) and one-column .csv

import argparse, bz2, csv
from pathlib import Path
import numpy as np
import pandas as pd

EXPECTED_NON_NULL = 18_575_752
DT = np.dtype("<f8")  # float64 little-endian

def open_text(path: Path):
    return bz2.open(path, "rt", encoding="utf-8", errors="replace")

def sniff_sep_and_nf(path: Path):
    with open_text(path) as f:
        first = f.readline()
    if not first:
        raise ValueError(f"Empty/unreadable file: {path}")
    try:
        sep = csv.Sniffer().sniff(first, delimiters=[",","|","\t",";"]).delimiter
    except Exception:
        sep = max([",","|","\t",";"], key=first.count)
    nf = len(first.rstrip("\n").split(sep))
    return sep, nf

def pick_input(dir_path: Path) -> Path:
    p2 = dir_path / "CMSprovider_2.csv.bz2"
    p1 = dir_path / "CMSprovider_1.csv.bz2"
    if p2.exists():
        print(f"[info] using {p2.name}")
        return p2
    if p1.exists():
        print(f"[info] using {p1.name} (fallback)")
        return p1
    raise FileNotFoundError("Neither CMSprovider_2.csv.bz2 nor CMSprovider_1.csv.bz2 found.")

def export_positional(label: str, src: Path, sep: str, col_1based: int, out_dir: Path, chunksize: int):
    """Export positional column (1-based) as <label>_full.bin and <label>_full.csv"""
    col0 = col_1based - 1
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = out_dir / f"{label}_full.bin"
    csv_path = out_dir / f"{label}_full.csv"

    total = 0
    with open(bin_path, "wb") as bout, open(csv_path, "w", encoding="utf-8", newline="") as cout:
        cout.write("value\n")
        with open_text(src) as f:
            it = pd.read_csv(
                f, sep=sep, header=None, usecols=[col0],
                chunksize=chunksize, engine="python",
                na_values=["null","NULL"], on_bad_lines="skip"
            )
            for ch in it:
                s = pd.to_numeric(ch.iloc[:, 0], errors="coerce").dropna()
                if s.empty:
                    continue
                s.to_csv(cout, index=False, header=False)
                arr = s.to_numpy(dtype=DT, copy=False)
                bout.write(arr.tobytes())
                total += arr.size

    ok = (total == EXPECTED_NON_NULL)
    print(("[ok]" if ok else "[warn]"),
          f"{label}: values={total:,} -> {bin_path.name}, {csv_path.name}")
    if not ok:
        print(f"       Expected {EXPECTED_NON_NULL:,}. "
              f"If it differs, your file may not be the wide CMS extract ALP used.")
    return total

def main():
    ap = argparse.ArgumentParser(description="Export CMS/1, CMS/9, CMS/25 to .bin and .csv from CMSprovider_[1|2].csv.bz2")
    ap.add_argument("--dir", required=True, help="Folder with CMSprovider_2.csv.bz2 and/or CMSprovider_1.csv.bz2")
    ap.add_argument("--out-dir", required=True, help="Output folder")
    ap.add_argument("--chunksize", type=int, default=1_000_000)
    args = ap.parse_args()

    src = pick_input(Path(args.dir))
    sep, nf = sniff_sep_and_nf(src)
    print(f"[info] sep={repr(sep)} NF(first line)={nf}")

    out_dir = Path(args.out_dir)

    # CMS/15 (needs >=15 columns)
    if nf >= 1:
        export_positional("cms1", src, sep, 1, out_dir, args.chunksize)
    else:
        print("[skip] cms15: need >=1 columns")

    # CMS/9 (needs >=9 columns)
    if nf >= 9:
        export_positional("cms9", src, sep, 9, out_dir, args.chunksize)
    else:
        print(f"[skip] cms95: need >=9 columns — your file has NF={nf}")

    # CMS/25 (needs >=25 columns)
    if nf >= 25:
        export_positional("cms25", src, sep, 25, out_dir, args.chunksize)
    else:
        print(f"[skip] cms255: need >=25 columns — your file has NF={nf}")

if __name__ == "__main__":
    main()
