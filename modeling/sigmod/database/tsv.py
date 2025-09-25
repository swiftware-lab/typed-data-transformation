#!/usr/bin/env python3
# csv_to_tsv_with_index.py  (no pyarrow required)
import argparse, csv
from pathlib import Path
import pandas as pd

def sniff_sep(path: Path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        head = f.readline()
    if not head:
        raise ValueError(f"Empty/unreadable file: {path}")
    try:
        return csv.Sniffer().sniff(head, delimiters=[",","|",";","\t"]).delimiter
    except Exception:
        return max([",","|",";","\t"], key=head.count)

def process_one_file(in_path: Path, out_path: Path, index_name: str, start: int, chunksize: int, no_header: bool):
    in_sep = sniff_sep(in_path)
    header = None if no_header else 0

    running_idx = start
    first_chunk = True
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "w", encoding="utf-8", newline="") as fo:
        for chunk in pd.read_csv(
            in_path,
            sep=in_sep,
            engine="python",
            header=header,
            chunksize=chunksize,
            on_bad_lines="skip",   # robust to occasional bad lines
        ):
            n = len(chunk)
            if n == 0:
                continue
            chunk.insert(0, index_name, range(running_idx, running_idx + n))
            running_idx += n
            chunk.to_csv(fo, sep="\t", index=False, header=first_chunk, lineterminator="\n")
            first_chunk = False

    print(f"[ok] {in_path.name} -> {out_path.name}  rows={running_idx - start}")

def main():
    ap = argparse.ArgumentParser(description="Convert CSV to TSV and add an index as the first column.")
    ap.add_argument("--in", dest="inp", required=True, help="Input CSV file or directory of .csv files")
    ap.add_argument("--out-dir", required=True, help="Directory for .tsv outputs")
    ap.add_argument("--index-name", default="idx", help="Name of the new index column (default: idx)")
    ap.add_argument("--start", type=int, default=0, help="Starting index value (default: 0)")
    ap.add_argument("--chunksize", type=int, default=500_000, help="Rows per chunk (default: 500k)")
    ap.add_argument("--no-header", action="store_true", help="Treat inputs as headerless (first row is data)")
    args = ap.parse_args()

    src = Path(args.inp)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if src.is_file():
        if src.suffix.lower() != ".csv":
            raise SystemExit(f"Input file must be .csv: {src}")
        process_one_file(src, out_dir / (src.stem + ".tsv"), args.index_name, args.start, args.chunksize, args.no_header)
    else:
        files = sorted(p for p in src.glob("*.csv") if p.is_file())
        if not files:
            raise SystemExit(f"No .csv files found in: {src}")
        for f in files:
            process_one_file(f, out_dir / (f.stem + ".tsv"), args.index_name, args.start, args.chunksize, args.no_header)

if __name__ == "__main__":
    main()
