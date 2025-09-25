from pathlib import Path
import shutil
import kagglehub

# 1) Download (to kagglehub cache) and get the local path it returns
src_path = Path(kagglehub.dataset_download("ehallmar/points-of-interest-poi-database"))
print("Cached dataset at:", src_path)

# 2) Copy everything into your desired folder
dst_path = Path("/home/jamalids/Downloads/1")
dst_path.mkdir(parents=True, exist_ok=True)

# merges contents if the folder exists (Python 3.8+)
shutil.copytree(src_path, dst_path, dirs_exist_ok=True)

print(f"Copied dataset to: {dst_path}")
#!/usr/bin/env python3
# csv_onecol_to_tsv_bin.py
# import argparse
# from pathlib import Path
# import sys
# import numpy as np
# import pandas as pd
#
# def parse_args():
#     ap = argparse.ArgumentParser(
#         description="Convert a 1-column CSV to TSV and BIN (raw floats), streaming in chunks."
#     )
#     ap.add_argument("--csv", help="Path to input .csv")
#     ap.add_argument("--tsv-out", help="Output TSV path (default: same basename with .tsv)")
#     ap.add_argument("--bin-out", help="Output BIN path (default: same basename with .bin)")
#     ap.add_argument("--col-name", help="Column name to use (default: first column)")
#     ap.add_argument("--no-header", action="store_true",
#                     help="Treat CSV as having no header row (uses first column index 0).")
#     ap.add_argument("--sep", default=None,
#                     help="CSV delimiter (default: auto-detect). Examples: ',', ';', '\\t'")
#     ap.add_argument("--dtype", choices=["float64","float32"], default="float64",
#                     help="Binary float type for .bin (default: float64)")
#     ap.add_argument("--endian", choices=["little","big"], default="little",
#                     help="Endianness for .bin (default: little)")
#     ap.add_argument("--chunksize", type=int, default=200_000,
#                     help="Rows per chunk (default: 200k)")
#     ap.add_argument("--drop-na", action="store_true",
#                     help="Drop rows where the selected column is NaN before writing .bin")
#     return ap.parse_args()
#
# def resolve_dtype_endian(dtype_str, endian):
#     code = "f8" if dtype_str == "float64" else "f4"
#     byteorder = "<" if endian == "little" else ">"
#     return np.dtype(byteorder + code)
#
# def main():
#     args = parse_args()
#     src = Path(args.csv)
#     if not src.exists():
#         print(f"Input not found: {src}", file=sys.stderr)
#         sys.exit(1)
#
#     # Defaults for outputs
#     base = src.with_suffix("")
#     tsv_out = Path(args.tsv_out) if args.tsv_out else base.with_suffix(".tsv")
#     bin_out = Path(args.bin_out) if args.bin_out else base.with_suffix(".bin")
#
#     header = None if args.no_header else "infer"
#     dtype = resolve_dtype_endian(args.dtype, args.endian)
#
#     # Open writers
#     # TSV: write header iff CSV has one
#     tsv_mode = "w"
#     bin_f = open(bin_out, "wb")
#
#     # Read in chunks (auto-detect sep by default)
#     it = pd.read_csv(src, sep=args.sep, engine="python", header=header, chunksize=args.chunksize)
#
#     # First chunk to resolve column
#     try:
#         first = next(it)
#     except StopIteration:
#         print("CSV is empty.", file=sys.stderr)
#         sys.exit(1)
#
#     if args.col_name:
#         col = args.col_name
#         if col not in first.columns:
#             print(f"Column '{col}' not found. Available: {list(first.columns)}", file=sys.stderr)
#             sys.exit(2)
#     else:
#         # pick first column
#         col = first.columns[0]
#
#     # Write TSV header (if present)
#     first.to_csv(tsv_out, sep="\t", index=False, header=(header != None), mode=tsv_mode)
#
#     # Helper to append one chunk
#     total_vals = 0
#     def process_chunk(df):
#         nonlocal total_vals
#         # append to TSV (no header)
#         df.to_csv(tsv_out, sep="\t", index=False, header=False, mode="a")
#
#         # select column, coerce to numeric
#         s = pd.to_numeric(df[col], errors="coerce")
#         if args.drop_na:
#             s = s.dropna()
#
#         arr = np.asarray(s.to_numpy(), dtype=dtype)
#         bin_f.write(arr.tobytes())
#         total_vals += arr.size
#
#     # First chunk
#     process_chunk(first)
#     # Remaining chunks
#     for chunk in it:
#         process_chunk(chunk)
#
#     bin_f.close()
#
#     print("Done.")
#     print(f"  TSV: {tsv_out}")
#     print(f"  BIN: {bin_out}")
#     print(f"  Column used: {col!r}")
#     print(f"  Values written to BIN: {total_vals:,} "
#           f"(~{(total_vals * dtype.itemsize) / (1024**2):.2f} MiB, {args.dtype}, {args.endian}-endian)")
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
# make_poi_lat_lon_rad_bins.py
# pip install kagglehub duckdb pyarrow pandas numpy
#!/usr/bin/env python3
# database.py — convert a 1-column CSV to TSV and BIN (raw floats)
#
# import argparse
# from pathlib import Path
# import sys
# import numpy as np
# import pandas as pd
#
# def parse_args():
#     ap = argparse.ArgumentParser(
#         description="Convert a 1-column CSV to TSV and BIN (raw floats), streaming in chunks."
#     )
#     ap.add_argument("--csv", required=True, help="Path to input .csv")
#     ap.add_argument("--tsv-out", help="Output TSV path (default: same basename with .tsv)")
#     ap.add_argument("--bin-out", help="Output BIN path (default: same basename with .bin)")
#     ap.add_argument("--col-name", help="Column name to use (default: first column)")
#     ap.add_argument("--no-header", action="store_true",
#                     help="Treat CSV as having no header row; uses first column index 0.")
#     ap.add_argument("--sep", default=None,
#                     help="CSV delimiter (default: auto-detect). Examples: ',', ';', '\\t'")
#     ap.add_argument("--dtype", choices=["float64","float32"], default="float64",
#                     help="Binary float type for .bin (default: float64)")
#     ap.add_argument("--endian", choices=["little","big"], default="little",
#                     help="Endianness for .bin (default: little)")
#     ap.add_argument("--chunksize", type=int, default=200_000,
#                     help="Rows per chunk (default: 200k)")
#     ap.add_argument("--drop-na", action="store_true",
#                     help="Drop rows where the selected column is NaN before writing .bin")
#     return ap.parse_args()
#
# def resolve_dtype_endian(dtype_str, endian):
#     code = "f8" if dtype_str == "float64" else "f4"
#     byteorder = "<" if endian == "little" else ">"
#     return np.dtype(byteorder + code)
#
# def main():
#     args = parse_args()
#     src = Path(args.csv)
#     if not src.exists():
#         print(f"Input not found: {src}", file=sys.stderr)
#         sys.exit(1)
#
#     # Defaults for outputs
#     base = src.with_suffix("")
#     tsv_out = Path(args.tsv_out) if args.tsv_out else base.with_suffix(".tsv")
#     bin_out = Path(args.bin_out) if args.bin_out else base.with_suffix(".bin")
#     tsv_out.parent.mkdir(parents=True, exist_ok=True)
#     bin_out.parent.mkdir(parents=True, exist_ok=True)
#
#     header = None if args.no_header else "infer"
#     dtype = resolve_dtype_endian(args.dtype, args.endian)
#
#     # Open BIN writer
#     bin_f = open(bin_out, "wb")
#
#     # Stream read (auto-detect sep by default)
#     it = pd.read_csv(src, sep=args.sep, engine="python", header=header,
#                      chunksize=args.chunksize)
#
#     # First chunk decides the column to export
#     try:
#         first = next(it)
#     except StopIteration:
#         print("CSV is empty.", file=sys.stderr)
#         sys.exit(1)
#
#     if args.col_name:
#         col = args.col_name
#         if col not in first.columns:
#             print(f"Column '{col}' not found. Available: {list(first.columns)}", file=sys.stderr)
#             sys.exit(2)
#     else:
#         col = first.columns[0]
#
#     # Write the first chunk to TSV (include header only if CSV has one)
#     first.to_csv(tsv_out, sep="\t", index=False, header=(header != None), mode="w")
#
#     total_vals = 0
#
#     def process_chunk(df):
#         nonlocal total_vals
#         # Append TSV (no header)
#         df.to_csv(tsv_out, sep="\t", index=False, header=False, mode="a")
#         # Select column, coerce to numeric
#         s = pd.to_numeric(df[col], errors="coerce")
#         if args.drop_na:
#             s = s.dropna()
#         # Convert to target dtype + endianness
#         arr = np.asarray(s.to_numpy(), dtype=dtype)
#         bin_f.write(arr.tobytes())
#         total_vals += arr.size
#
#     # Process first + remaining chunks
#     process_chunk(first)
#     for chunk in it:
#         process_chunk(chunk)
#
#     bin_f.close()
#
#     print("Done.")
#     print(f"  Column used: {col!r}")
#     print(f"  TSV: {tsv_out}")
#     print(f"  BIN: {bin_out}")
#     print(f"  Values written to BIN: {total_vals:,} "
#           f"(~{(total_vals * dtype.itemsize) / (1024**2):.2f} MiB, {args.dtype}, {args.endian}-endian)")
#
# if __name__ == "__main__":
#     main()
# import os
# import kagglehub
#
# # Change cache directory to your desired path
# os.environ["KAGGLEHUB_CACHE"] = "/home/jamalids/Downloads"
#
# # Download latest version of the dataset
# path = kagglehub.dataset_download("alanjo/ssd-and-hdd-benchmarks")
#
# print("Path to dataset files:", path)
# medicare15_monetary_avg.py
# Reproduce ALP’s “Medicare/15 · Monetary Avg. (USD)” from the Public BI Benchmark
# Usage: python medicare15_monetary_avg.py
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#!/usr/bin/env python3
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

########################33333333333333
# import os, sys, bz2, csv, argparse
# from pathlib import Path
# import pandas as pd
#
# # Medicare1 schema (26 columns)
# MCARE1_SCHEMA = [
#     "BENE_COUNT","BENE_COUNT_GE65","BENE_COUNT_GE65_REDACT_FLAG",
#     "Calculation_3170826185336909","Calculation_3170826185505725",
#     "Calculation_7130826185400024","Calculation_9030826185528129",
#     "DESCRIPTION_FLAG","DRUG_NAME","GE65_REDACT_FLAG","GENERIC_NAME","NPI",
#     "NPPES_PROVIDER_CITY","NPPES_PROVIDER_FIRST_NAME","NPPES_PROVIDER_LAST_ORG_NAME",
#     "NPPES_PROVIDER_STATE","Number of Records","SPECIALTY_DESC",
#     "TOTAL_CLAIM_COUNT","TOTAL_CLAIM_COUNT_GE65","TOTAL_DAY_SUPPLY","TOTAL_DAY_SUPPLY_GE65",
#     "TOTAL_DRUG_COST","TOTAL_DRUG_COST_GE65","Calculation_6710826185428006",
#     "Avg Day Supply/Bene (bin)"
# ]
#
# # Targets
# COL_MEDICARE15 = "Calculation_3170826185505725"  # Monetary Avg. (USD)
# COL_MEDICARE95 = "Number of Records"             # Discrete Count
#
# def open_text(p):
#     return bz2.open(p, "rt", encoding="utf-8", errors="replace") if str(p).endswith(".bz2") \
#            else open(p, "rt", encoding="utf-8", errors="replace")
#
# def sniff_sep_and_firstline(path):
#     with open_text(path) as f:
#         first = f.readline()
#     if not first:
#         raise ValueError("Empty file or unreadable header")
#     try:
#         sep = csv.Sniffer().sniff(first, delimiters=[",","|","\t",";"]).delimiter
#     except Exception:
#         sep = max([",","|","\t",";"], key=first.count)
#     tokens = next(csv.reader([first], delimiter=sep))
#     return sep, tokens
#
# def stream_tiles(path, value_col, tile_size, chunksize):
#     sep, tokens = sniff_sep_and_firstline(path)
#     # Medicare1 files are often headerless; enforce schema if header not present
#     has_header = (value_col in tokens)
#     header = 0 if has_header else None
#     names  = None if has_header else MCARE1_SCHEMA
#
#     buf = []
#     with open_text(path) as f:
#         reader = pd.read_csv(
#             f, sep=sep, header=header, names=names, usecols=[value_col],
#             chunksize=chunksize, engine="python", on_bad_lines="skip",
#             na_values=["null","NULL"]
#         )
#         for chunk in reader:
#             s = pd.to_numeric(chunk[value_col], errors="coerce").dropna()
#             if s.empty:
#                 continue
#             buf.extend(s.tolist())
#             while len(buf) >= tile_size:
#                 yield buf[:tile_size]
#                 buf = buf[tile_size:]
#         # final partial tile (to keep ALL rows)
#         if buf:
#             yield buf
#
# def write_all_tiles_csv(src_csv, out_csv, value_col, tile_size, chunksize):
#     out = Path(out_csv); out.parent.mkdir(parents=True, exist_ok=True)
#     tile_id = 0
#     total_rows = 0
#     with open(out, "w", encoding="utf-8", newline="") as fo:
#         fo.write("tile_id,idx,value\n")
#         for tile in stream_tiles(src_csv, value_col, tile_size, chunksize):
#             for i, v in enumerate(tile):
#                 fo.write(f"{tile_id},{i},{v}\n")
#             total_rows += len(tile)
#             tile_id += 1
#     return tile_id, total_rows
#
# def main():
#     ap = argparse.ArgumentParser(description="Build combined tiles CSVs for Medicare/15 and Medicare/95 in one go.")
#     ap.add_argument("--csv", required=True, help="Path to Medicare1_2.csv.bz2 (or Medicare1_1.csv.bz2 if that's what you have)")
#     ap.add_argument("--out-dir", required=True, help="Directory to write outputs")
#     ap.add_argument("--prefix", default="medicare", help="Filename prefix (default: medicare)")
#     ap.add_argument("--tile-size", type=int, default=131072, help="Values per tile (default 131072)")
#     ap.add_argument("--chunksize", type=int, default=1_000_000, help="Rows per chunk when streaming (default 1e6)")
#     args = ap.parse_args()
#
#     out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
#
#     # Medicare/15 — Monetary Avg. (USD)
#     out15 = out_dir / f"{args.prefix}_15_all_tiles.csv"
#     tiles15, rows15 = write_all_tiles_csv(args.csv, out15, COL_MEDICARE15, args.tile_size, args.chunksize)
#     print(f"[Medicare/15] tiles={tiles15} total_rows={rows15} -> {out15}")
#
#     # Medicare/95 — Discrete Count
#     out95 = out_dir / f"{args.prefix}_95_all_tiles.csv"
#     tiles95, rows95 = write_all_tiles_csv(args.csv, out95, COL_MEDICARE95, args.tile_size, args.chunksize)
#     print(f"[Medicare/95] tiles={tiles95} total_rows={rows95} -> {out95}")
#
# if __name__ == "__main__":
#     main()
