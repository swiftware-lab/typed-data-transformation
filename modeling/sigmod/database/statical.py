#!/usr/bin/env python3
import argparse, csv, json, math, os
from pathlib import Path
from typing import Optional, Dict, Any

import numpy as np

# ---------- helpers for streaming stats (Welford) ----------
class RunningStats:
    def __init__(self):
        self.n = 0
        self.mean = 0.0
        self.M2 = 0.0
        self.min = None
        self.max = None

    def push(self, x: float):
        # update min/max
        if self.min is None or x < self.min:
            self.min = x
        if self.max is None or x > self.max:
            self.max = x
        # Welford
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        delta2 = x - self.mean
        self.M2 += delta * delta2

    def to_dict(self) -> Dict[str, Any]:
        var = self.M2 / (self.n - 1) if self.n > 1 else 0.0
        std = math.sqrt(var)
        return {
            "count": self.n,
            "min": self.min,
            "max": self.max,
            "mean": self.mean,
            "std": std,
        }

# ---------- BIN (float64 LE) ----------
def analyze_bin(bin_path: Path) -> Dict[str, Any]:
    if not bin_path.exists():
        raise FileNotFoundError(f"BIN not found: {bin_path}")

    # memory-map for low RAM usage
    arr = np.memmap(bin_path, dtype="<f8", mode="r")
    total = int(arr.size)
    if total == 0:
        return {"file": str(bin_path), "type": "bin", "total": 0}

    is_nan = np.isnan(arr)
    is_posinf = np.isposinf(arr)
    is_neginf = np.isneginf(arr)
    is_inf = is_posinf | is_neginf
    is_finite = ~(is_nan | is_inf)
    finite = arr[is_finite]

    zeros = int(np.count_nonzero(finite == 0.0))
    positives = int(np.count_nonzero(finite > 0.0))
    negatives = int(np.count_nonzero(finite < 0.0))

    stats = {}
    if finite.size > 0:
        stats = {
            "min": float(np.min(finite)),
            "max": float(np.max(finite)),
            "mean": float(np.mean(finite)),
            "std": float(np.std(finite, ddof=1)) if finite.size > 1 else 0.0,
        }

    return {
        "file": str(bin_path),
        "type": "bin",
        "total": total,
        "nan": int(is_nan.sum()),
        "pos_inf": int(is_posinf.sum()),
        "neg_inf": int(is_neginf.sum()),
        "finite": int(is_finite.sum()),
        "zeros": zeros,
        "positives": positives,
        "negatives": negatives,
        **stats,
    }

# ---------- TSV (one numeric column; optional header) ----------
def parse_tsv_value(line: str) -> Optional[float]:
    # expect either "value\n" (header) or a single numeric field
    s = line.strip()
    if not s:
        return None
    # skip header-like strings
    low = s.lower()
    if low in ("value", "values"):
        return None
    # split on tab; take first cell
    cell = s.split("\t", 1)[0]
    if cell.lower() == "value":
        return None
    # drop thousands separators just in case
    cell = cell.replace(",", "")
    try:
        x = float(cell)
        if math.isnan(x) or math.isinf(x):
            return x  # we'll count NaN/Inf upstream
        return x
    except Exception:
        return None

def analyze_tsv(tsv_path: Path) -> Dict[str, Any]:
    if not tsv_path.exists():
        raise FileNotFoundError(f"TSV not found: {tsv_path}")

    total = 0
    n_nan = 0
    n_posinf = 0
    n_neginf = 0
    n_finite = 0
    n_zero = 0
    n_pos = 0
    n_neg = 0

    rs = RunningStats()

    with open(tsv_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line or line == "\n" or line == "\r\n":
                continue
            total += 1
            x = parse_tsv_value(line)
            # If parse failed (None) because it was header or bad, don't count as a row
            if x is None:
                total -= 1
                continue
            if isinstance(x, float) and math.isnan(x):
                n_nan += 1
                continue
            if isinstance(x, float) and math.isinf(x):
                if x > 0:
                    n_posinf += 1
                else:
                    n_neginf += 1
                continue

            # finite
            n_finite += 1
            if x == 0.0:
                n_zero += 1
            elif x > 0.0:
                n_pos += 1
            else:
                n_neg += 1
            rs.push(x)

    out = {
        "file": str(tsv_path),
        "type": "tsv",
        "total": total,
        "nan": n_nan,
        "pos_inf": n_posinf,
        "neg_inf": n_neginf,
        "finite": n_finite,
        "zeros": n_zero,
        "positives": n_pos,
        "negatives": n_neg,
    }
    if rs.n > 0:
        out.update(rs.to_dict())  # adds count/min/max/mean/std (count == n_finite)
    return out

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(
        description="Statistical analysis for ALP-style .bin (float64 LE) and one-column .tsv files."
    )
    ap.add_argument("--bin", help="Path to .bin file (float64 LE, values only).")
    ap.add_argument("--tsv", help="Path to one-column .tsv (optional header 'value').")
    ap.add_argument("--out-json", help="Write JSON report to this path.")
    args = ap.parse_args()

    if not args.bin and not args.tsv:
        raise SystemExit("Please provide --bin and/or --tsv.")

    reports = []
    if args.bin:
        reports.append(analyze_bin(Path(args.bin)))
    if args.tsv:
        reports.append(analyze_tsv(Path(args.tsv)))

    # Print human-readable summary
    for r in reports:
        print(f"\n=== {r['type'].upper()} :: {r['file']} ===")
        print(f"Total:     {r.get('total', 0):,}")
        print(f"Finite:    {r.get('finite', 0):,}")
        print(f"NaN:       {r.get('nan', 0):,}  | +Inf: {r.get('pos_inf', 0):,}  | -Inf: {r.get('neg_inf', 0):,}")
        print(f"Zeros:     {r.get('zeros', 0):,}  | +: {r.get('positives', 0):,}  | -: {r.get('negatives', 0):,}")
        if "mean" in r:
            print(f"Min:       {r['min']}")
            print(f"Max:       {r['max']}")
            print(f"Mean:      {r['mean']}")
            print(f"Std (N-1): {r['std']}")

    # Optional JSON
    if args.out_json:
        outp = Path(args.out_json)
        outp.parent.mkdir(parents=True, exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fo:
            json.dump(reports, fo, indent=2)
        print(f"\nSaved JSON report -> {outp}")

if __name__ == "__main__":
    main()
