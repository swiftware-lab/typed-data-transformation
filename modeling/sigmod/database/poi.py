#!/usr/bin/env python3
import argparse, csv, math, struct, bz2
from pathlib import Path
from typing import TextIO, Iterable, List, Optional

# ---- helpers ----
def open_text(path: Path) -> TextIO:
    p = str(path)
    if p.endswith(".bz2"):
        return bz2.open(p, "rt", encoding="utf-8", errors="replace")
    return open(p, "rt", encoding="utf-8", errors="replace")

def sniff_sep(sample_line: str) -> str:
    # Try Sniffer, fall back to max-count heuristic
    try:
        return csv.Sniffer().sniff(sample_line, delimiters=[",","|","\t",";"]).delimiter
    except Exception:
        counts = {d: sample_line.count(d) for d in [",","|","\t",";"]}
        return max(counts, key=counts.get)

def csv_iter_lines(fin: TextIO, sep: str) -> Iterable[List[str]]:
    reader = csv.reader(fin, delimiter=sep, quotechar='"', escapechar='\\', doublequote=True, strict=False)
    for row in reader:
        yield row

def parse_float(cell: str) -> Optional[float]:
    s = cell.strip()
    if not s or s.lower() == "null":
        return None
    # remove thousands separators if present
    s = s.replace(",", "")
    try:
        x = float(s)
        if math.isnan(x) or math.isinf(x):
            return None
        return x
    except Exception:
        return None

def find_col_indices(header: List[str], want_a: str, want_b: str) -> (int,int):
    # case-insensitive match
    lower = [h.strip().lower() for h in header]
    try:
        ia = lower.index(want_a.lower())
        ib = lower.index(want_b.lower())
        return ia, ib
    except ValueError:
        raise SystemExit(f"Could not find both columns in header.\n"
                         f"Header fields: {header}\n"
                         f"Needed: '{want_a}', '{want_b}'")

# ---- main export ----
def export_lat_lon(
    src_csv: Path,
    out_lat_bin: Path, out_lon_bin: Path,
    out_lat_tsv: Path, out_lon_tsv: Path,
    lat_name="latitude_radian", lon_name="longitude_radian",
    skip_header=True,
):
    with open_text(src_csv) as f:
        first = f.readline()
        if not first:
            raise SystemExit("Empty input.")
        sep = sniff_sep(first)

        # If there is a header, get indices from it; else assume first line is header-like and bail
        header = next(csv.reader([first], delimiter=sep))
        if (lat_name not in header) and (lon_name not in header):
            # Try case-insensitive
            h_lower = [h.strip().lower() for h in header]
            if (lat_name.lower() not in h_lower) or (lon_name.lower() not in h_lower):
                raise SystemExit("First row doesn't look like a header with the requested columns.\n"
                                 f"First row: {header}")

        ilat, ilon = find_col_indices(header, lat_name, lon_name)

        lat_bin_f = open(out_lat_bin, "wb")
        lon_bin_f = open(out_lon_bin, "wb")
        lat_tsv_f = open(out_lat_tsv, "w", encoding="utf-8", newline="")
        lon_tsv_f = open(out_lon_tsv, "w", encoding="utf-8", newline="")

        # stream the rest
        lat_count = lon_count = 0
        for row in csv_iter_lines(f, sep):
            if not row:
                continue
            # guard short rows
            if ilat >= len(row) and ilon >= len(row):
                continue

            # latitude
            if ilat < len(row):
                xv = parse_float(row[ilat])
                if xv is not None:
                    lat_bin_f.write(struct.pack("<d", xv))
                    lat_tsv_f.write(f"{xv:.17g}\n")
                    lat_count += 1

            # longitude
            if ilon < len(row):
                yv = parse_float(row[ilon])
                if yv is not None:
                    lon_bin_f.write(struct.pack("<d", yv))
                    lon_tsv_f.write(f"{yv:.17g}\n")
                    lon_count += 1

        lat_bin_f.close(); lon_bin_f.close()
        lat_tsv_f.close(); lon_tsv_f.close()

    print(f"[ok] {src_csv.name} -> {out_lat_bin.name} ({lat_count:,} vals), {out_lat_tsv.name} (no header)")
    print(f"[ok] {src_csv.name} -> {out_lon_bin.name} ({lon_count:,} vals), {out_lon_tsv.name} (no header)")

def main():
    ap = argparse.ArgumentParser(description="Extract latitude_radian and longitude_radian to ALP-style .bin and one-column .tsv (no header).")
    ap.add_argument("--csv", required=True, help="Input CSV (supports .bz2 as well).")
    ap.add_argument("--out-dir", required=True, help="Output directory.")
    ap.add_argument("--lat-name", default="latitude_radian", help="Latitude column name (default: latitude_radian)")
    ap.add_argument("--lon-name", default="longitude_radian", help="Longitude column name (default: longitude_radian)")
    ap.add_argument("--lat-bin", default="poi_lat_tw.bin", help="Output filename for latitude .bin")
    ap.add_argument("--lon-bin", default="poi_lon_tw.bin", help="Output filename for longitude .bin")
    ap.add_argument("--lat-tsv", default="poi_lat_tw.tsv", help="Output filename for latitude .tsv (no header)")
    ap.add_argument("--lon-tsv", default="poi_lon_tw.tsv", help="Output filename for longitude .tsv (no header)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    export_lat_lon(
        Path(args.csv),
        out_dir / args.lat_bin, out_dir / args.lon_bin,
        out_dir / args.lat_tsv, out_dir / args.lon_tsv,
        lat_name=args.lat_name, lon_name=args.lon_name,
    )

if __name__ == "__main__":
    main()
