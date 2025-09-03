#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Compute Decimal-ish vs ALP-RD counts/percentages, repeated-value stats, and
consecutive-run repeats for:
 - a single .tsv/.bin file, or
 - all .tsv/.bin files in a directory (optionally recursively)

TSV is streamed in chunks (low RAM). BIN is memmapped. Float64 BINs are
downcast to float32 for the test (matching ALP f32 path).

Outputs (printed and CSV via --out):
- total_values
- decimalish_value_count / decimalish_value_pct
- alprd_value_count / alprd_value_pct
- repeated_within_blocks_count / repeated_within_blocks_pct      (duplicates inside each 1024-block)
- consecutive_repeat_value_count / consecutive_repeat_value_pct  (values in runs of length >=2)
- topk_values: JSON list of [value, approx_count] (Space-Saving algorithm)
"""

import os
import argparse
import json
import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple, Iterable, List

# ---------- ALP decimal-ish feasibility ----------

def _exact_after_scaling_float32(x_f32: np.ndarray, scale: float) -> np.ndarray:
    """
    True where x == round(x*scale)/scale under float32 representation.
    NaNs/Infs -> False.
    """
    finite = np.isfinite(x_f32)
    if not finite.any():
        return np.zeros_like(x_f32, dtype=bool)
    scaled = (x_f32.astype(np.float64) * scale)
    rounded_int = np.rint(scaled)
    recovered = (rounded_int / scale).astype(np.float32)
    exact = recovered == x_f32
    exact[~finite] = False
    return exact

def classify_block_counts(block_f32: np.ndarray, max_power: int = 10) -> Tuple[int, int]:
    """Return (best_decimalish_count, block_size) for one float32 block."""
    n = block_f32.size
    if n == 0:
        return 0, 0
    best = 0
    for k in range(max_power + 1):
        scale = 10.0 ** k
        exact_mask = _exact_after_scaling_float32(block_f32, scale)
        c = int(exact_mask.sum())
        if c > best:
            best = c
    return best, n

# ---------- repeated-value metrics (block-local) ----------

def repeated_within_block_count(block_f32: np.ndarray) -> int:
    """
    Duplicates inside this block: n - (#unique in block).
    Uses exact float32 equality (NumPy treats NaNs as equal for unique).
    """
    if block_f32.size == 0:
        return 0
    uniques = np.unique(block_f32).size
    return int(block_f32.size - uniques)

# ---------- consecutive-run metrics (streaming, cross-chunk safe) ----------

def _nan_equal(a: float, b: float) -> bool:
    # Treat NaN==NaN; inf and -inf compare with ==
    return (a == b) or (np.isnan(a) and np.isnan(b))

def init_consec_state():
    return {"has_last": False, "last_val": np.float32(0.0), "run_len": 0, "count": 0}

def update_consecutive_state(state: Dict, v: np.ndarray):
    """
    Update streaming consecutive-run counter for one column’s chunk.
    - state keeps open run across chunks.
    - When a run closes (value changes), if run_len >= 2 we add it to 'count'.
    - At end of file, caller must flush_open_run(state).
    """
    n = v.size
    if n == 0:
        return

    # Compute run-lengths inside this chunk (vectorized), with NaN==NaN
    if n == 1:
        # Degenerate, handle by extending/cutting open run
        first = v[0]
        if state["has_last"] and _nan_equal(first, state["last_val"]):
            state["run_len"] += 1
        else:
            # close previous run if needed
            if state["run_len"] >= 2:
                state["count"] += state["run_len"]
            state["has_last"] = True
            state["last_val"] = np.float32(first)
            state["run_len"] = 1
        return

    eq_intern = (v[1:] == v[:-1]) | (np.isnan(v[1:]) & np.isnan(v[:-1]))
    changes = np.empty(n, dtype=bool)
    changes[0] = True
    changes[1:] = ~eq_intern
    idx = np.flatnonzero(changes)
    run_lengths = np.diff(np.append(idx, n))  # lengths of runs inside v

    # Get first/last run lengths and values
    L1 = int(run_lengths[0])
    Lm = int(run_lengths[-1])
    first_val = v[0]
    last_val = v[-1]
    m = len(run_lengths)

    # Middle runs are fully closed within this chunk
    if m > 2:
        mids = run_lengths[1:-1]
        # Add all middle runs with length >= 2
        state["count"] += int(np.sum(mids[mids >= 2]))

    # Handle first run (may merge with previous chunk’s open run)
    if state["has_last"] and _nan_equal(first_val, state["last_val"]):
        merged = state["run_len"] + L1
        # If this chunk has more than one run, the merged first run closes here
        if m >= 2:
            if merged >= 2:
                state["count"] += merged
            # New open run is the last run of this chunk
            state["last_val"] = np.float32(last_val)
            state["run_len"] = Lm
            state["has_last"] = True
        else:
            # Single run fills the chunk; keep it open
            state["run_len"] = merged
            state["has_last"] = True
    else:
        # Previous open run (if any) closes before this chunk’s first run
        if state["run_len"] >= 2:
            state["count"] += state["run_len"]
        # Now the first run in this chunk:
        if m >= 2:
            if L1 >= 2:
                state["count"] += L1
            state["last_val"] = np.float32(last_val)
            state["run_len"] = Lm
            state["has_last"] = True
        else:
            # Only one run in this chunk; keep it open
            state["last_val"] = np.float32(first_val)
            state["run_len"] = L1
            state["has_last"] = True

def flush_open_run(state: Dict):
    """Call at end of file/column to close any open run."""
    if state["run_len"] >= 2:
        state["count"] += state["run_len"]
    state["has_last"] = False
    state["run_len"] = 0

# ---------- top-K frequent (approx) ----------

class SpaceSavingTopK:
    """
    Memory-bounded frequent-item tracker (Space-Saving / Misra-Gries).
    Maintains approximate top-K float32 values across a huge stream.
    """
    def __init__(self, k: int = 10):
        assert k > 0
        self.k = k
        self.counts: Dict[np.float32, int] = {}

    def add_many(self, arr: np.ndarray):
        vals, cnts = np.unique(arr, return_counts=True)
        for v, c in zip(vals, cnts):
            v = np.float32(v)
            if v in self.counts:
                self.counts[v] += int(c)
            elif len(self.counts) < self.k:
                self.counts[v] = int(c)
            else:
                # decrement everyone by c
                to_del = []
                for key in list(self.counts.keys()):
                    self.counts[key] -= int(c)
                    if self.counts[key] <= 0:
                        to_del.append(key)
                for key in to_del:
                    del self.counts[key]

    def topk(self) -> List[Tuple[float, int]]:
        return sorted([(float(k), int(v)) for k, v in self.counts.items()], key=lambda x: -x[1])

# ---------- TSV streaming path ----------

def tsv_stats(path: str, usecols: Optional[str], block_size: int, max_power: int,
              chunksize: int, topk: int) -> Dict[str, object]:
    """
    Stream TSV in chunks and compute global stats across ALL selected numeric columns combined.
    """
    total_values = 0
    decimalish_values = 0
    repeated_blocks_sum = 0

    buffers: Dict[str, List[float]] = {}
    ss = SpaceSavingTopK(k=topk)
    consec_states: Dict[str, Dict] = {}  # per-column consecutive run state

    reader_kwargs = dict(sep="\t", engine="python", dtype="float32", chunksize=chunksize)
    first = True
    cols = None
    if usecols:
        cols = [c.strip() for c in usecols.split(",") if c.strip()]
        reader_kwargs["usecols"] = cols

    for chunk in pd.read_csv(path, **reader_kwargs):
        if first:
            if cols is None:
                num_cols = chunk.select_dtypes(include=[np.number]).columns.tolist()
                if not num_cols:
                    return _empty_stats()
                if set(num_cols) != set(chunk.columns):
                    reader_kwargs["usecols"] = num_cols
                    buffers = {c: [] for c in num_cols}
                    consec_states = {c: init_consec_state() for c in num_cols}
                    first = False
                    chunk = chunk[num_cols]
                else:
                    buffers = {c: [] for c in chunk.columns}
                    consec_states = {c: init_consec_state() for c in chunk.columns}
            else:
                buffers = {c: [] for c in cols}
                consec_states = {c: init_consec_state() for c in cols}
            first = False

        for c in list(buffers.keys()):
            v = chunk[c].to_numpy(dtype=np.float32, copy=False)

            # top-K frequent
            if v.size:
                ss.add_many(v)

            # consecutive runs (per column, summed later)
            update_consecutive_state(consec_states[c], v)

            # decimal-ish & repeated-within-blocks via 1024-blocking
            start = 0
            while start < v.size:
                need = block_size - len(buffers[c])
                take = int(min(need, v.size - start))
                if take > 0:
                    buffers[c].extend(v[start:start+take])
                start += take
                if len(buffers[c]) == block_size:
                    blk = np.asarray(buffers[c], dtype=np.float32)
                    dec_cnt, n_cnt = classify_block_counts(blk, max_power=max_power)
                    decimalish_values += dec_cnt
                    total_values += n_cnt
                    repeated_blocks_sum += repeated_within_block_count(blk)
                    buffers[c].clear()

    # flush partial blocks and open runs
    consecutive_count_total = 0
    for c, buf in buffers.items():
        if buf:
            blk = np.asarray(buf, dtype=np.float32)
            dec_cnt, n_cnt = classify_block_counts(blk, max_power=max_power)
            decimalish_values += dec_cnt
            total_values += n_cnt
            repeated_blocks_sum += repeated_within_block_count(blk)

    for c, st in consec_states.items():
        flush_open_run(st)
        consecutive_count_total += st["count"]

    return _finalize_stats(total_values, decimalish_values, repeated_blocks_sum,
                           consecutive_count_total, ss)

# ---------- BIN memmap path ----------

def bin_stats(path: str, dtype: str, block_size: int, max_power: int, topk: int) -> Dict[str, object]:
    np_dtype = np.float32 if dtype == "f32" else np.float64
    arr = np.memmap(path, dtype=np_dtype, mode="r")

    total_values = 0
    decimalish_values = 0
    repeated_blocks_sum = 0

    ss = SpaceSavingTopK(k=topk)
    consec_state = init_consec_state()

    step = block_size * 1024  # slice size
    for i in range(0, arr.size, step):
        sl = arr[i:i+step]
        if sl.dtype == np.float64:
            sl = sl.astype(np.float32, copy=False)
        if sl.size:
            ss.add_many(sl)

        # consecutive runs on this slice
        update_consecutive_state(consec_state, sl)

        N = sl.size
        full = (N // block_size) * block_size
        if full:
            view = sl[:full].reshape(-1, block_size)
            for row in view:
                dec_cnt, n_cnt = classify_block_counts(row, max_power=max_power)
                decimalish_values += dec_cnt
                total_values += n_cnt
                repeated_blocks_sum += repeated_within_block_count(row)
        if N > full:
            tail = sl[full:].astype(np.float32, copy=False)
            dec_cnt, n_cnt = classify_block_counts(tail, max_power=max_power)
            decimalish_values += dec_cnt
            total_values += n_cnt
            repeated_blocks_sum += repeated_within_block_count(tail)

    # flush last open run
    flush_open_run(consec_state)
    consecutive_count_total = consec_state["count"]

    return _finalize_stats(total_values, decimalish_values, repeated_blocks_sum,
                           consecutive_count_total, ss)

# ---------- helpers ----------

def _empty_stats() -> Dict[str, object]:
    return {
        "total_values": 0,
        "decimalish_value_count": 0,
        "alprd_value_count": 0,
        "decimalish_value_pct": 0.0,
        "alprd_value_pct": 0.0,
        "repeated_within_blocks_count": 0,
        "repeated_within_blocks_pct": 0.0,
        "consecutive_repeat_value_count": 0,
        "consecutive_repeat_value_pct": 0.0,
        "topk_values": [],
    }

def _finalize_stats(total_values: int, decimalish_values: int, repeated_blocks_sum: int,
                    consecutive_count_total: int, ss: SpaceSavingTopK) -> Dict[str, object]:
    if total_values <= 0:
        return _empty_stats()
    dec_pct = 100.0 * decimalish_values / total_values
    rep_pct = 100.0 * repeated_blocks_sum / total_values
    consec_pct = 100.0 * consecutive_count_total / total_values
    return {
        "total_values": int(total_values),
        "decimalish_value_count": int(decimalish_values),
        "alprd_value_count": int(total_values - decimalish_values),
        "decimalish_value_pct": float(dec_pct),
        "alprd_value_pct": float(100.0 - dec_pct),
        "repeated_within_blocks_count": int(repeated_blocks_sum),
        "repeated_within_blocks_pct": float(rep_pct),
        "consecutive_repeat_value_count": int(consecutive_count_total),
        "consecutive_repeat_value_pct": float(consec_pct),
        "topk_values": ss.topk(),
    }

def iter_files(path: str, recursive: bool, exts: Iterable[str]) -> Iterable[str]:
    exts = tuple(e.lower() for e in exts)
    if os.path.isfile(path):
        yield path
        return
    if recursive:
        for root, _, files in os.walk(path):
            for f in files:
                if f.lower().endswith(exts):
                    yield os.path.join(root, f)
    else:
        for f in sorted(os.listdir(path)):
            p = os.path.join(path, f)
            if os.path.isfile(p) and f.lower().endswith(exts):
                yield p

# ---------- CLI ----------

def main():
    ap = argparse.ArgumentParser(description="Decimal-ish vs ALP-RD + repeats (block & consecutive) for a file or a folder.")
    ap.add_argument("--path", help="Path to input .tsv/.bin file OR a directory containing such files.")
    ap.add_argument("--dtype", choices=["f32", "f64"], default="f32",
                    help="For .bin only: element dtype (default f32). f64 is downcast to f32 for the test.")
    ap.add_argument("--usecols", type=str, default=None,
                    help="For .tsv: comma-separated column names to analyze. Default: all numeric columns.")
    ap.add_argument("--block_size", type=int, default=1024, help="Block size (default 1024).")
    ap.add_argument("--max_power", type=int, default=10, help="Max 10^k to try (default 10).")
    ap.add_argument("--chunksize", type=int, default=1_000_000, help="TSV rows per chunk (default 1,000,000).")
    ap.add_argument("--recursive", action="store_true", help="Recurse into subdirectories when path is a directory.")
    ap.add_argument("--exts", type=str, default=".tsv,.bin", help="Comma-separated extensions to include (default: .tsv,.bin)")
    ap.add_argument("--topk", type=int, default=10, help="How many most-frequent values to keep (Space-Saving).")
    ap.add_argument("--out", type=str, default="/home/jamalids/Documents/all64.csv", help="CSV path for combined summary (directory) or one-row summary (single file).")
    args = ap.parse_args()

    def summarize_file(fpath: str) -> Dict[str, object]:
        if fpath.lower().endswith(".tsv"):
            res = tsv_stats(fpath, args.usecols, args.block_size, args.max_power, args.chunksize, args.topk)
        elif fpath.lower().endswith(".bin"):
            res = bin_stats(fpath, args.dtype, args.block_size, args.max_power, args.topk)
        else:
            raise ValueError("Unsupported extension. Use .tsv or .bin")
        row = {
            "file": fpath,
            "total_values": res["total_values"],
            "decimalish_value_count": res["decimalish_value_count"],
            "alprd_value_count": res["alprd_value_count"],
            "decimalish_value_pct": res["decimalish_value_pct"],
            "alprd_value_pct": res["alprd_value_pct"],
            "repeated_within_blocks_count": res["repeated_within_blocks_count"],
            "repeated_within_blocks_pct": res["repeated_within_blocks_pct"],
            "consecutive_repeat_value_count": res["consecutive_repeat_value_count"],
            "consecutive_repeat_value_pct": res["consecutive_repeat_value_pct"],
            "block_size": args.block_size,
            "max_power": args.max_power,
            "topk_values": json.dumps(res["topk_values"]),
        }
        # Console print
        print(f"[OK] {fpath}")
        print(f"     total={row['total_values']:,} | dec={row['decimalish_value_count']:,} ({row['decimalish_value_pct']:.4f}%) | "
              f"alprd={row['alprd_value_count']:,} ({row['alprd_value_pct']:.4f}%)")
        print(f"     repeats_in_blocks={row['repeated_within_blocks_count']:,} ({row['repeated_within_blocks_pct']:.4f}%) | "
              f"consecutive_repeats={row['consecutive_repeat_value_count']:,} ({row['consecutive_repeat_value_pct']:.4f}%)")
        top = json.loads(row["topk_values"])
        if top:
            print(f"     top{args.topk}≈ {top[:args.topk]}")
        return row

    # Single file
    if os.path.isfile(args.path):
        row = summarize_file(args.path)
        if args.out:
            pd.DataFrame([row]).to_csv(args.out, index=False)
            print(f"\nSaved summary CSV → {args.out}")
        return

    # Directory
    if not os.path.isdir(args.path):
        raise ValueError("Path is neither a file nor a directory.")

    exts = [e.strip() for e in args.exts.split(",") if e.strip()]
    rows = []
    for fpath in iter_files(args.path, recursive=args.recursive, exts=exts):
        try:
            rows.append(summarize_file(fpath))
        except Exception as e:
            print(f"[SKIP] {fpath} ({e})")

    if not rows:
        print("No matching files found.")
        return

    df = pd.DataFrame(rows).sort_values("file")
    if args.out:
        df.to_csv(args.out, index=False)
        print(f"\nSaved combined summary CSV → {args.out}")
    else:
        print("\n=== COMBINED SUMMARY ===")
        with pd.option_context("display.max_colwidth", 120):
            print(df.to_string(index=False))

if __name__ == "__main__":
    main()
