#!/usr/bin/env python3
# medicare_export.py
# Export Medicare/1 (Monetary Avg USD) and Medicare/9 (Discrete Count)
# from Medicare1_2.csv.bz2 (or fallback Medicare1_1.csv.bz2) to:
#   - .bin (float64, little-endian, values only)
#   - one-column .tsv (optionally without header)
#
# Expected non-null count for ALP Medicare/15/95: 9,287,876

import argparse, bz2, csv
from pathlib import Path
import numpy as np
import pandas as pd

DT = np.dtype("<f8")  # float64 little-endian
EXPECTED_NON_NULL = 9_287_876

# Medicare1 schema (26 columns; order matters for headerless files)
MCARE1_SCHEMA = [
    "BENE_COUNT","BENE_COUNT_GE65","BENE_COUNT_GE65_REDACT_FLAG",
    "Calculation_3170826185336909","Calculation_3170826185505725",
    "Calculation_7130826185400024","Calculation_9030826185528129",
    "DESCRIPTION_FLAG","DRUG_NAME","GE65_REDACT_FLAG","GENERIC_NAME","NPI",
    "NPPES_PROVIDER_CITY","NPPES_PROVIDER_FIRST_NAME","NPPES_PROVIDER_LAST_ORG_NAME",
    "NPPES_PROVIDER_STATE","Number of Records","SPECIALTY_DESC",
    "TOTAL_CLAIM_COUNT","TOTAL_CLAIM_COUNT_GE65","TOTAL_DAY_SUPPLY","TOTAL_DAY_SUPPLY_GE65",
    "TOTAL_DRUG_COST","TOTAL_DRUG_COST_GE65","Calculation_6710826185428006",
    "Avg Day Supply/Bene (bin)"
]

COL_MONETARY = "Calculation_3170826185505725"  # Medicare/1
COL_COUNT    = "Number of Records"            # Medicare/9

def open_text(p: Path):
    return bz2.open(p, "rt", encoding="utf-8", errors="replace") if str(p).endswith(".bz2") \
           else open(p, "rt", encoding="utf-8", errors="replace")

def sniff_sep(path: Path) -> str:
    with open_text(path) as f:
        first = f.readline()
    if not first:
        raise ValueError(f"Empty/unreadable file: {path}")
    try:
        return csv.Sniffer().sniff(first, delimiters=[",","|","\t",";"]).delimiter
    except Exception:
        return max([",","|","\t",";"], key=first.count)

def pick_input(dir_or_csv: Path) -> Path:
    if dir_or_csv.is_file():
        return dir_or_csv
    d = dir_or_csv
    for name in ("Medicare1_2.csv.bz2","Medicare1_2.csv","Medicare1_1.csv.bz2","Medicare1_1.csv"):
        p = d / name
        if p.exists():
            print(f"[info] using {p.name}")
            return p
    raise FileNotFoundError("Could not find Medicare1_2.csv(.bz2) or Medicare1_1.csv(.bz2).")

def export_one(label: str, src: Path, sep: str, colname: str, out_dir: Path,
               chunksize: int, write_tsv: bool, tsv_header: bool, verify: bool):
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = out_dir / f"{label}.bin"
    tsv_path = out_dir / f"{label}.tsv" if write_tsv else None

    total = 0

    with open(bin_path, "wb") as bout, open_text(src) as f:
        # Peek first line to decide header presence
        first = f.readline()
        if not first:
            raise RuntimeError("Empty file.")
        tokens = next(csv.reader([first], delimiter=sep))
        has_header = (colname in tokens)

        # set up streaming reader
        f2 = open_text(src)  # reopen from start for pandas
        it = pd.read_csv(
            f2, sep=sep,
            header=0 if has_header else None,
            names=None if has_header else MCARE1_SCHEMA,
            usecols=[colname],
            chunksize=chunksize, engine="python",
            na_values=["null","NULL"], on_bad_lines="skip"
        )

        tsv_f = open(tsv_path, "w", encoding="utf-8", newline="") if write_tsv else None
        if tsv_f and tsv_header:
            tsv_f.write("value\n")

        for ch in it:
            s = pd.to_numeric(ch[colname], errors="coerce").dropna()
            if s.empty:
                continue
            if tsv_f:
                s.to_csv(tsv_f, index=False, header=False, sep="\t")
            arr = s.to_numpy(dtype=DT, copy=False)
            bout.write(arr.tobytes())
            total += arr.size

        if tsv_f:
            tsv_f.close()

    print(f"[ok] {label}: values={total:,} -> {bin_path.name}"
          + (f", {tsv_path.name}" if write_tsv else ""))

    if verify and abs(total - EXPECTED_NON_NULL) > 5_000:
        print(f"[warn] {label}: non-null {total:,} != expected {EXPECTED_NON_NULL:,} "
              f"(are you using Medicare1_2.csv.bz2?)")

    # sidecar count
    (out_dir / f"{label}.count.txt").write_text(f"{total}\n", encoding="utf-8")
    return total

def main():
    ap = argparse.ArgumentParser(description="Export Medicare/1 and Medicare/9 to .bin (+ .tsv).")
    ap.add_argument("--csv-or-dir", required=True, help="Path to Medicare1_2.csv(.bz2) or its directory.")
    ap.add_argument("--out-dir", required=True, help="Output folder.")
    ap.add_argument("--chunksize", type=int, default=1_000_000)
    ap.add_argument("--no-tsv", action="store_true", help="Do not write TSV sidecar files.")
    ap.add_argument("--no-tsv-header", action="store_true", help="TSV without header.")
    ap.add_argument("--verify", action="store_true", help=f"Check non-null count ~= {EXPECTED_NON_NULL:,}.")
    args = ap.parse_args()

    src = pick_input(Path(args.csv_or_dir))
    sep = sniff_sep(src)
    print(f"[info] sep={repr(sep)} | source={src}")

    out_dir = Path(args.out_dir)
    write_tsv = not args.no_tsv
    tsv_header = not args.no_tsv_header

    # Medicare/1 — Monetary Avg. (USD)
    export_one("medicare1", src, sep, COL_MONETARY, out_dir, args.chunksize, write_tsv, tsv_header, args.verify)

    # Medicare/9 — Discrete Count
    export_one("medicare9", src, sep, COL_COUNT, out_dir, args.chunksize, write_tsv, tsv_header, args.verify)

if __name__ == "__main__":
    main()
