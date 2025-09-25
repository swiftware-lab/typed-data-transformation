#!/usr/bin/env python3
import argparse, os, sys, math, pathlib
import numpy as np

# Map friendly dtype names to NumPy dtypes and byte sizes
DTYPES = {
    "f64": np.dtype("<f8"), "float64": np.dtype("<f8"), "double": np.dtype("<f8"),
    "f32": np.dtype("<f4"), "float32": np.dtype("<f4"),
    "i64": np.dtype("<i8"), "u64": np.dtype("<u8"),
    "i32": np.dtype("<i4"), "u32": np.dtype("<u4"),
    "i16": np.dtype("<i2"), "u16": np.dtype("<u2"),
    "i8" : np.dtype("<i1"), "u8" : np.dtype("<u1"),
}

def human(n):
    # simple human bytes
    for unit in ["B","KB","MB","GB","TB"]:
        if n < 1024 or unit == "TB": return f"{n:.2f} {unit}"
        n /= 1024

def count_values(path, itemsize, cols):
    size = os.path.getsize(path)
    total_items = size / itemsize
    if cols <= 0:
        raise ValueError("--cols must be >= 1")
    n_records = total_items / cols
    # return ints if exact, else both the floor and remainder
    rem = size % (itemsize * cols)
    return size, int(total_items), int(n_records), rem

def auto_suggest(path, cols):
    """Heuristic: try f64 (8B) and f32 (4B); report which divides perfectly."""
    size = os.path.getsize(path)
    suggestions = []
    for name, dt in [("float64", np.dtype("<f8")), ("float32", np.dtype("<f4"))]:
        rem = size % (dt.itemsize * cols)
        ok = (rem == 0)
        nrec = size // (dt.itemsize * cols)
        suggestions.append((name, dt.itemsize, ok, int(nrec), rem))
    return suggestions

def sample_values(path, dtype, cols, n=5):
    """Memory-map first few records (little-endian). Only for sanity checking."""
    try:
        mm = np.memmap(path, dtype=dtype, mode="r")
        if cols == 1:
            arr = np.asarray(mm)
        else:
            # reshape to records if exact multiple
            nrec = (mm.size // cols)
            arr = np.asarray(mm[:nrec*cols]).reshape(nrec, cols)
        head = arr[:n]
        return np.array(head)
    except Exception as e:
        return f"(sample failed: {e})"

def main():
    ap = argparse.ArgumentParser(
        description="Count number of values (and records) in raw .bin files."
    )
    ap.add_argument("--paths", nargs="+", help="File(s) or directory(ies) to scan for .bin")
    ap.add_argument("--dtype", default=None,
                    help="Data type, e.g. f64/float64/double or f32/float32. "
                         "If omitted, the script will show suggestions for float64 vs float32.")
    ap.add_argument("--cols", type=int, default=1,
                    help="Number of components per record (e.g., 2 for (lat,lon)). Default: 1.")
    ap.add_argument("--sample", type=int, default=0,
                    help="Show first N record(s) as a sanity check (0 = off).")
    args = ap.parse_args()

    # collect files
    files = []
    for p in args.paths:
        pp = pathlib.Path(p)
        if pp.is_dir():
            files += [str(f) for f in pp.glob("**/*.bin")]
        elif pp.is_file():
            files.append(str(pp))
        else:
            print(f"warning: not found -> {p}", file=sys.stderr)

    if not files:
        print("No files found.", file=sys.stderr)
        sys.exit(1)

    # resolve dtype (if provided)
    dtype = None
    if args.dtype:
        key = args.dtype.strip().lower()
        if key not in DTYPES:
            print(f"Unknown dtype '{args.dtype}'. Try one of: {', '.join(sorted(DTYPES))}", file=sys.stderr)
            sys.exit(2)
        dtype = DTYPES[key]

    print(f"# cols per record: {args.cols}")
    if dtype is None:
        print("# dtype: (auto) will suggest float64 vs float32\n")
    else:
        print(f"# dtype: {dtype} (itemsize={dtype.itemsize} bytes)\n")

    # header
    print(f"{'File':<40} {'Size':>12}  {'Records':>12}  {'Values':>12}  {'Remainder':>10}  {'Note'}")
    print("-"*100)

    for f in files:
        try:
            size, values, records, rem = count_values(f, dtype.itemsize if dtype else 1, args.cols) \
                                         if dtype else (os.path.getsize(f), 0, 0, 0)

            note = ""
            if dtype is None:
                # no dtype specified: provide suggestions
                sugg = auto_suggest(f, args.cols)
                ok = [s for s in sugg if s[2]]
                if ok:
                    # list all perfect matches
                    variants = ", ".join([f"{name}={nrec} rec" for (name, _, _, nrec, _) in ok])
                    note = "perfect: " + variants
                    # pick first for display counts
                    name, itemsize, _, nrec, _ = ok[0]
                    records = nrec
                    values = nrec * args.cols
                    rem = 0
                else:
                    # show both with remainders
                    note = "; ".join([f"{name} rem={rem}" for (name, _, _, _, rem) in sugg])
            else:
                # specific dtype given
                if rem != 0:
                    note = "(!) not a whole number of records"
                else:
                    note = "ok"

            print(f"{pathlib.Path(f).name:<40} {human(size):>12}  {records:12d}  {values:12d}  {rem:10d}  {note}")

            # optional sample
            if args.sample and dtype is not None and rem == 0:
                smp = sample_values(f, dtype, args.cols, n=args.sample)
                print("   sample:", smp)
        except Exception as e:
            print(f"{pathlib.Path(f).name:<40} {'ERR':>12}  {'-':>12}  {'-':>12}  {'-':>10}  {e}")

if __name__ == "__main__":
    main()
