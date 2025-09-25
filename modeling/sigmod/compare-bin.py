#!/usr/bin/env python3
# compare_bins.py
import argparse, os, sys
import numpy as np

DTYPES = {
    "f64": "f8", "float64": "f8", "double": "f8",
    "f32": "f4", "float32": "f4", "single": "f4",
    # (add ints if you ever need them)
}

def np_dtype(code: str, endian: str):
    base = DTYPES.get(code.lower(), code)
    if base not in ("f8","f4"):
        raise ValueError(f"Unsupported dtype: {code}")
    prefix = "<" if endian == "little" else ">"
    return np.dtype(prefix + base)

def load_memmap(path, dtype, offset_bytes=0):
    size = os.path.getsize(path)
    if size < offset_bytes:
        raise ValueError(f"{path}: offset {offset_bytes} > file size {size}")
    return np.memmap(path, dtype=dtype, mode="r", offset=offset_bytes)

def ulp_diff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """ULP distance for float32/64 arrays."""
    if a.dtype == np.dtype('<f8') or a.dtype == np.dtype('>f8'):
        i1 = a.view(np.int64).copy()
        i2 = b.view(np.int64).copy()
        # order negatives before positives
        i1 ^= (i1 >> 63) & 0x7fffffffffffffff
        i2 ^= (i2 >> 63) & 0x7fffffffffffffff
        return np.abs(i1 - i2).astype(np.uint64)
    else:
        i1 = a.view(np.int32).copy()
        i2 = b.view(np.int32).copy()
        i1 ^= (i1 >> 31) & 0x7fffffff
        i2 ^= (i2 >> 31) & 0x7fffffff
        return np.abs(i1 - i2).astype(np.uint32)

def main():
    ap = argparse.ArgumentParser(description="Compare two raw .bin float arrays.")
    ap.add_argument("--a", help="first .bin path")
    ap.add_argument("--b", help="second .bin path")
    ap.add_argument("--dtype", default="float64", choices=list(DTYPES.keys()),
                    help="element type (default: float64)")
    ap.add_argument("--endian", default="little", choices=["little","big"],
                    help="endianness (default: little)")
    ap.add_argument("--offset-a", type=int, default=0, help="byte offset in A (default 0)")
    ap.add_argument("--offset-b", type=int, default=0, help="byte offset in B (default 0)")
    ap.add_argument("--rtol", type=float, default=1e-9, help="relative tolerance for 'close' (default 1e-9)")
    ap.add_argument("--atol", type=float, default=0.0,  help="absolute tolerance for 'close' (default 0)")
    ap.add_argument("--show", type=int, default=5, help="show first N mismatches (default 5)")
    args = ap.parse_args()

    dtype = np_dtype(args.dtype, args.endian)

    A = load_memmap(args.a, dtype, args.offset_a)
    B = load_memmap(args.b, dtype, args.offset_b)

    nA, nB = A.size, B.size
    n = min(nA, nB)

    print(f"A: {args.a}  size={nA} {args.dtype} ({args.endian}-endian)")
    print(f"B: {args.b}  size={nB} {args.dtype} ({args.endian}-endian)")
    if nA != nB:
        print(f"NOTE: different lengths (min compare length = {n})")

    if n == 0:
        print("Nothing to compare.")
        return

    a = np.asarray(A[:n])
    b = np.asarray(B[:n])

    # Basic masks
    finite_ab = np.isfinite(a) & np.isfinite(b)
    both_nan = np.isnan(a) & np.isnan(b)
    one_nan  = np.isnan(a) ^ np.isnan(b)
    both_inf = np.isinf(a) & np.isinf(b)
    one_inf  = np.isinf(a) ^ np.isinf(b)

    # Exact bitwise equality (finite only)
    exact_equal = (a.view(dtype.newbyteorder('=').newbyteorder(dtype.byteorder).type) ==
                   b.view(dtype.newbyteorder('=').newbyteorder(dtype.byteorder).type))

    # Close within tolerances (finite only)
    close = np.zeros_like(finite_ab, dtype=bool)
    close[finite_ab] = np.isclose(a[finite_ab], b[finite_ab], rtol=args.rtol, atol=args.atol, equal_nan=False)

    # Diff stats on finite pairs
    absdiff = np.full(n, np.nan)
    reldiff = np.full(n, np.nan)
    ulps    = np.full(n, np.nan)
    if finite_ab.any():
        da = np.abs(a[finite_ab] - b[finite_ab])
        absdiff[finite_ab] = da
        denom = np.maximum(np.abs(a[finite_ab]), np.abs(b[finite_ab]))
        denom[denom == 0] = 1.0
        reldiff[finite_ab] = da / denom
        ulps[finite_ab] = ulp_diff(a[finite_ab], b[finite_ab])

    # Counts
    n_equal_bits = int(np.count_nonzero(exact_equal))
    n_close = int(np.count_nonzero(close))
    n_mismatch = int(n) - n_equal_bits - int(np.count_nonzero(both_nan)) - int(np.count_nonzero(both_inf)) - (n_close - n_equal_bits)

    print("\n=== Summary ===")
    print(f"Compared values: {n}")
    print(f"  Exact equal (bitwise): {n_equal_bits}")
    print(f"  Close within tol (rtol={args.rtol}, atol={args.atol}): {n_close}")
    print(f"  Both NaN: {int(np.count_nonzero(both_nan))}")
    print(f"  One NaN : {int(np.count_nonzero(one_nan))}")
    print(f"  Both Inf: {int(np.count_nonzero(both_inf))}")
    print(f"  One Inf : {int(np.count_nonzero(one_inf))}")

    if finite_ab.any():
        fin = np.flatnonzero(finite_ab)
        ad = absdiff[finite_ab]
        rd = reldiff[finite_ab]
        uu = ulps[finite_ab]
        print("\nFinite-pair error stats:")
        print(f"  abs diff: min={np.nanmin(ad):.3e}  med={np.nanmedian(ad):.3e}  mean={np.nanmean(ad):.3e}  max={np.nanmax(ad):.3e}")
        print(f"  rel diff: min={np.nanmin(rd):.3e}  med={np.nanmedian(rd):.3e}  mean={np.nanmean(rd):.3e}  max={np.nanmax(rd):.3e}")
        print(f"  ULPs    : min={np.nanmin(uu):.0f}   med={np.nanmedian(uu):.0f}   mean={np.nanmean(uu):.1f}   max={np.nanmax(uu):.0f}")

    # Show first N mismatches (priority: non-close finite, then NaN/Inf mismatches)
    non_close = ~(close | exact_equal | both_nan | both_inf)
    idxs = np.flatnonzero(non_close)[:args.show]

    if idxs.size == 0:
        print("\nNo mismatches beyond tolerance in the first", n, "values.")
    else:
        print(f"\nFirst {len(idxs)} mismatches (index: A -> B):")
        for i in idxs:
            ai, bi = a[i], b[i]
            ad = absdiff[i] if np.isfinite(absdiff[i]) else np.nan
            rd = reldiff[i] if np.isfinite(reldiff[i]) else np.nan
            uu = int(ulps[i]) if np.isfinite(ulps[i]) else -1
            print(f"  [{i}]  {ai!r}  ->  {bi!r}   | abs={ad:.3e}  rel={rd:.3e}  ulp={uu}")

    # Extra hints
    if nA != nB:
        print(f"\nLength difference: A has {nA-n} extra, B has {nB-n} extra.")
    # Byte-swap check (endian mismatch detection)
    try:
        if n >= 1:
            if np.array_equal(a.byteswap().newbyteorder(), b):
                print("\nNOTE: B matches A if A’s bytes are swapped -> possible endianness mismatch.")
    except Exception:
        pass

if __name__ == "__main__":
    main()
