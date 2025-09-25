#!/usr/bin/env python3
import argparse
import numpy as np
import pandas as pd
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(description="Convert CSV with tile_id,idx,value to raw BIN of values")
    ap.add_argument("--csv", required=True, help="Input CSV (with value column)")
    ap.add_argument("--bin-out", required=True, help="Output .bin file")
    ap.add_argument("--dtype", choices=["float64","float32"], default="float64",
                    help="Float type for BIN (default float64)")
    ap.add_argument("--endian", choices=["little","big"], default="little",
                    help="Endianness for BIN (default little)")
    ap.add_argument("--chunksize", type=int, default=1_000_000,
                    help="Rows per chunk to process (default 1e6)")
    args = ap.parse_args()

    csv_path = Path(args.csv)
    bin_path = Path(args.bin_out)
    bin_path.parent.mkdir(parents=True, exist_ok=True)

    # Resolve dtype + endian
    code = "f8" if args.dtype == "float64" else "f4"
    byteorder = "<" if args.endian == "little" else ">"
    dtype = np.dtype(byteorder + code)

    total = 0
    with open(bin_path, "wb") as fout:
        for chunk in pd.read_csv(csv_path, usecols=["value"], chunksize=args.chunksize):
            arr = pd.to_numeric(chunk["value"], errors="coerce").dropna().to_numpy(dtype=dtype)
            fout.write(arr.tobytes())
            total += arr.size

    print(f"[done] wrote {total} values to {bin_path} "
          f"(~{(total*dtype.itemsize)/(1024**2):.2f} MiB, {args.dtype}, {args.endian}-endian)")

if __name__ == "__main__":
    main()
