#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Decimal-ish vs ALP-RD breakdown (per-scale, mutually exclusive), repeated-value stats,
consecutive runs, and top-K frequent values for .tsv/.bin files (or directories).

Adds:
- Exact per-scale EXCLUSIVE buckets: integers (k=0), 1dp (k=1), 2dp (k=2), >=3dp (k>=3).
  These four buckets sum to the overall decimal-ish percentage.
- 'decimalish_best_count' = union over all 10^k scales (values exact at ANY tested scale)
- 'alp_rd_exact_count' = total - decimalish_best_count
- Heuristic 'likely_bad_alp_dec_speed' (low decimal-ish + low repeats)

CSV columns are extended accordingly.
"""

import os
import argparse
import json
import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple, Iterable, List

# ======= Heuristic thresholds (tweak as needed) =======
BAD_DECIMALISH_PCT = 20.0   # %
BAD_REP_BLOCKS_PCT = 15.0   # %
BAD_CONSEC_PCT     = 15.0   # %

# ======= Decimal-ish helpers =======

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

def classify_block_hist(block_f32: np.ndarray, max_power: int = 10) -> Tuple[int, int, np.ndarray]:
    """
    Return (union_decimalish_count, block_size, per_k_exclusive_counts)

    - union_decimalish_count: #values exact at ANY 10^k, k in [0..max_power]
    - per_k_exclusive_counts: length (max_power+1) EXCLUSIVE buckets:
        k=0: exact at 10^0 (ints)
        k=1: exact at 10^1 but NOT at k=0
        k=2: exact at 10^2 but NOT at k=0/1
        k>=3: we keep separate here and collapse to one bucket in finalize
    """
    n = block_f32.size
    if n == 0:
        return 0, 0, np.zeros(max_power + 1, dtype=np.int64)

    masks = []
    for k in range(max_power + 1):
        scale = 10.0 ** k
        masks.append(_exact_after_scaling_float32(block_f32, scale))

    # Union over all k
    union_mask = np.zeros(n, dtype=bool)
    for m in masks:
        union_mask |= m
    union_count = int(union_mask.sum())

    # Build EXCLUSIVE buckets by greedy assignment from small k to large k
    exclusive = np.zeros(max_power + 1, dtype=np.int64)
    used = np.zeros(n, dtype=bool)

    # k=0
    m0 = masks[0]
    exclusive[0] = int((m0 & ~used).sum())
    used |= m0

    # k=1
    if max_power >= 1:
        m1 = masks[1]
        exclusive[1] = int((m1 & ~used).sum())
        used |= m1

    # k=2
    if max_power >= 2:
        m2 = masks[2]
        exclusive[2] = int((m2 & ~used).sum())
        used |= m2

    # k>=3
    for k in range(3, max_power + 1):
        mk = masks[k]
        exclusive[k] = int((mk & ~used).sum())
        used |= mk

    return union_count, n, exclusive

# ======= repeated-value metrics (block-local) =======

def repeated_within_block_count(block_f32: np.ndarray) -> int:
    """
    Duplicates inside this block: n - (#unique in block).
    NumPy counts NaNs as unique; this is fine for our signal.
    """
    if block_f32.size == 0:
        return 0
    uniques = np.unique(block_f32).size
    return int(block_f32.size - uniques)

# ======= consecutive-run metrics (streaming) =======

def _nan_equal(a: float, b: float) -> bool:
    return (a == b) or (np.isnan(a) and np.isnan(b))

def init_consec_state():
    return {"has_last": False, "last_val": np.float32(0.0), "run_len": 0, "count": 0}

def update_consecutive_state(state: Dict, v: np.ndarray):
    n = v.size
    if n == 0:
        return
    if n == 1:
        first = v[0]
        if state["has_last"] and _nan_equal(first, state["last_val"]):
            state["run_len"] += 1
        else:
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
    run_lengths = np.diff(np.append(idx, n))

    L1 = int(run_lengths[0])
    Lm = int(run_lengths[-1])
    first_val = v[0]
    last_val = v[-1]
    m = len(run_lengths)

    if m > 2:
        mids = run_lengths[1:-1]
        state["count"] += int(np.sum(mids[mids >= 2]))

    if state["has_last"] and _nan_equal(first_val, state["last_val"]):
        merged = state["run_len"] + L1
        if m >= 2:
            if merged >= 2:
                state["count"] += merged
            state["last_val"] = np.float32(last_val)
            state["run_len"] = Lm
            state["has_last"] = True
        else:
            state["run_len"] = merged
            state["has_last"] = True
    else:
        if state["run_len"] >= 2:
            state["count"] += state["run_len"]
        if m >= 2:
            if L1 >= 2:
                state["count"] += L1
            state["last_val"] = np.float32(last_val)
            state["run_len"] = Lm
            state["has_last"] = True
        else:
            state["last_val"] = np.float32(first_val)
            state["run_len"] = L1
            state["has_last"] = True

def flush_open_run(state: Dict):
    if state["run_len"] >= 2:
        state["count"] += state["run_len"]
    state["has_last"] = False
    state["run_len"] = 0

# ======= top-K frequent (approx) =======

class SpaceSavingTopK:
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
                to_del = []
                for key in list(self.counts.keys()):
                    self.counts[key] -= int(c)
                    if self.counts[key] <= 0:
                        to_del.append(key)
                for key in to_del:
                    del self.counts[key]

    def topk(self):
        return sorted([(float(k), int(v)) for k, v in self.counts.items()], key=lambda x: -x[1])

# ======= TSV path (streamed) =======

def tsv_stats(path: str, usecols: Optional[str], block_size: int, max_power: int,
              chunksize: int, topk: int) -> Dict[str, object]:
    total_values = 0
    decimalish_best = 0
    repeated_blocks_sum = 0

    # per-scale EXCLUSIVE totals across all blocks
    per_k_total = np.zeros(max_power + 1, dtype=np.int64)

    buffers: Dict[str, List[float]] = {}
    ss = SpaceSavingTopK(k=topk)
    consec_states: Dict[str, Dict] = {}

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
                    return _empty_stats(max_power)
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
            if v.size:
                ss.add_many(v)
            update_consecutive_state(consec_states[c], v)

            start = 0
            while start < v.size:
                need = block_size - len(buffers[c])
                take = int(min(need, v.size - start))
                if take > 0:
                    buffers[c].extend(v[start:start+take])
                start += take
                if len(buffers[c]) == block_size:
                    blk = np.asarray(buffers[c], dtype=np.float32)
                    best_cnt, n_cnt, per_k_exc = classify_block_hist(blk, max_power=max_power)
                    decimalish_best += best_cnt
                    total_values += n_cnt
                    per_k_total += per_k_exc
                    repeated_blocks_sum += repeated_within_block_count(blk)
                    buffers[c].clear()

    # flush tails and open runs
    consecutive_count_total = 0
    for c, buf in buffers.items():
        if buf:
            blk = np.asarray(buf, dtype=np.float32)
            best_cnt, n_cnt, per_k_exc = classify_block_hist(blk, max_power=max_power)
            decimalish_best += best_cnt
            total_values += n_cnt
            per_k_total += per_k_exc
            repeated_blocks_sum += repeated_within_block_count(blk)

    for c, st in consec_states.items():
        flush_open_run(st)
        consecutive_count_total += st["count"]

    return _finalize_stats(total_values, decimalish_best, per_k_total,
                           repeated_blocks_sum, consecutive_count_total, ss)

# ======= BIN path (memmap) =======

def bin_stats(path: str, dtype: str, block_size: int, max_power: int, topk: int) -> Dict[str, object]:
    np_dtype = np.float32 if dtype == "f32" else np.float64
    arr = np.memmap(path, dtype=np_dtype, mode="r")

    total_values = 0
    decimalish_best = 0
    repeated_blocks_sum = 0
    per_k_total = np.zeros(max_power + 1, dtype=np.int64)

    ss = SpaceSavingTopK(k=topk)
    consec_state = init_consec_state()

    step = block_size * 1024
    for i in range(0, arr.size, step):
        sl = arr[i:i+step]
        if sl.dtype == np.float64:
            sl = sl.astype(np.float32, copy=False)
        if sl.size:
            ss.add_many(sl)
        update_consecutive_state(consec_state, sl)

        N = sl.size
        full = (N // block_size) * block_size
        if full:
            view = sl[:full].reshape(-1, block_size)
            for row in view:
                best_cnt, n_cnt, per_k_exc = classify_block_hist(row, max_power=max_power)
                decimalish_best += best_cnt
                total_values += n_cnt
                per_k_total += per_k_exc
                repeated_blocks_sum += repeated_within_block_count(row)
        if N > full:
            tail = sl[full:].astype(np.float32, copy=False)
            best_cnt, n_cnt, per_k_exc = classify_block_hist(tail, max_power=max_power)
            decimalish_best += best_cnt
            total_values += n_cnt
            per_k_total += per_k_exc
            repeated_blocks_sum += repeated_within_block_count(tail)

    flush_open_run(consec_state)
    consecutive_count_total = consec_state["count"]

    return _finalize_stats(total_values, decimalish_best, per_k_total,
                           repeated_blocks_sum, consecutive_count_total, ss)

# ======= helpers =======

def _empty_stats(max_power: int) -> Dict[str, object]:
    return {
        "total_values": 0,
        "decimalish_best_count": 0,
        "alp_rd_exact_count": 0,
        "decimalish_best_pct": 0.0,
        "alp_rd_exact_pct": 0.0,
        "k0_int_count": 0, "k0_int_pct": 0.0,
        "k1_1dp_count": 0, "k1_1dp_pct": 0.0,
        "k2_2dp_count": 0, "k2_2dp_pct": 0.0,
        "k3p_ge3dp_count": 0, "k3p_ge3dp_pct": 0.0,
        "repeated_within_blocks_count": 0,
        "repeated_within_blocks_pct": 0.0,
        "consecutive_repeat_value_count": 0,
        "consecutive_repeat_value_pct": 0.0,
        "likely_bad_alp_dec_speed": False,
        "topk_values": [],
    }

def _finalize_stats(total_values: int,
                    decimalish_best: int,
                    per_k_exclusive: np.ndarray,
                    repeated_blocks_sum: int,
                    consecutive_count_total: int,
                    ss: SpaceSavingTopK) -> Dict[str, object]:
    if total_values <= 0:
        return _empty_stats(len(per_k_exclusive) - 1)

    # Collapse k>=3 into one bucket (EXCLUSIVE totals)
    k0 = int(per_k_exclusive[0]) if per_k_exclusive.size >= 1 else 0
    k1 = int(per_k_exclusive[1]) if per_k_exclusive.size >= 2 else 0
    k2 = int(per_k_exclusive[2]) if per_k_exclusive.size >= 3 else 0
    k3p = int(per_k_exclusive[3:].sum()) if per_k_exclusive.size >= 4 else 0

    # By construction, k0+k1+k2+k3p == decimalish_best
    dec_best_pct = 100.0 * decimalish_best / total_values
    alp_rd_exact = total_values - decimalish_best
    alp_rd_pct = 100.0 - dec_best_pct

    rep_pct = 100.0 * repeated_blocks_sum / total_values
    consec_pct = 100.0 * consecutive_count_total / total_values

    likely_bad = (dec_best_pct < BAD_DECIMALISH_PCT and
                  rep_pct < BAD_REP_BLOCKS_PCT and
                  consec_pct < BAD_CONSEC_PCT)

    def pct(x): return 100.0 * x / total_values

    return {
        "total_values": int(total_values),

        # Overall (union across all k)
        "decimalish_best_count": int(decimalish_best),
        "decimalish_best_pct": float(dec_best_pct),
        "alp_rd_exact_count": int(alp_rd_exact),
        "alp_rd_exact_pct": float(alp_rd_pct),

        # Per-scale EXCLUSIVE breakdown (these sum to decimalish_best)
        "k0_int_count": k0,               "k0_int_pct": float(pct(k0)),
        "k1_1dp_count": k1,               "k1_1dp_pct": float(pct(k1)),
        "k2_2dp_count": k2,               "k2_2dp_pct": float(pct(k2)),
        "k3p_ge3dp_count": k3p,           "k3p_ge3dp_pct": float(pct(k3p)),

        # Repeat metrics
        "repeated_within_blocks_count": int(repeated_blocks_sum),
        "repeated_within_blocks_pct": float(rep_pct),
        "consecutive_repeat_value_count": int(consecutive_count_total),
        "consecutive_repeat_value_pct": float(consec_pct),

        # Heuristic flag
        "likely_bad_alp_dec_speed": bool(likely_bad),

        # Top-K approx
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

# ======= CLI =======

def main():
    ap = argparse.ArgumentParser(description="Decimal-ish vs ALP-RD breakdown + repeats for a file or folder.")
    ap.add_argument("--path", required=True, help="Input .tsv/.bin file OR a directory.")
    ap.add_argument("--dtype", choices=["f32", "f64"], default="f32",
                    help="For .bin: element dtype (default f32). f64 is downcast to f32 for the test.")
    ap.add_argument("--usecols", type=str, default=None,
                    help="For .tsv: comma-separated column names to analyze. Default: all numeric.")
    ap.add_argument("--block_size", type=int, default=1024, help="Block size (default 1024).")
    ap.add_argument("--max_power", type=int, default=10, help="Max power-of-10 to test (0..k, default 10).")
    ap.add_argument("--chunksize", type=int, default=1_000_000, help="TSV rows per chunk (default 1e6).")
    ap.add_argument("--recursive", action="store_true", help="Recurse into subdirectories (if --path is a dir).")
    ap.add_argument("--exts", type=str, default=".tsv,.bin", help="Extensions to include.")
    ap.add_argument("--topk", type=int, default=10, help="How many most-frequent values to keep.")
    ap.add_argument("--out", type=str, default="/home/jamalids/Documents/all32n.csv",
                    help="CSV path for summary (file => one row; dir => combined).")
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

            "decimalish_best_count": res["decimalish_best_count"],
            "decimalish_best_pct": res["decimalish_best_pct"],
            "alp_rd_exact_count": res["alp_rd_exact_count"],
            "alp_rd_exact_pct": res["alp_rd_exact_pct"],

            "k0_int_count": res["k0_int_count"],       "k0_int_pct": res["k0_int_pct"],
            "k1_1dp_count": res["k1_1dp_count"],       "k1_1dp_pct": res["k1_1dp_pct"],
            "k2_2dp_count": res["k2_2dp_count"],       "k2_2dp_pct": res["k2_2dp_pct"],
            "k3p_ge3dp_count": res["k3p_ge3dp_count"], "k3p_ge3dp_pct": res["k3p_ge3dp_pct"],

            "repeated_within_blocks_count": res["repeated_within_blocks_count"],
            "repeated_within_blocks_pct": res["repeated_within_blocks_pct"],
            "consecutive_repeat_value_count": res["consecutive_repeat_value_count"],
            "consecutive_repeat_value_pct": res["consecutive_repeat_value_pct"],

            "likely_bad_alp_dec_speed": res["likely_bad_alp_dec_speed"],
            "block_size": args.block_size,
            "max_power": args.max_power,
            "topk_values": json.dumps(res["topk_values"]),
        }

        print(f"[OK] {fpath}")
        print(f"     total={row['total_values']:,} | dec_best={row['decimalish_best_count']:,} ({row['decimalish_best_pct']:.4f}%) | "
              f"ALP-RD(exact)={row['alp_rd_exact_count']:,} ({row['alp_rd_exact_pct']:.4f}%)")
        print(f"     k0(int)={row['k0_int_pct']:.2f}% | k1(1dp)={row['k1_1dp_pct']:.2f}% | k2(2dp)={row['k2_2dp_pct']:.2f}% | k>=3={row['k3p_ge3dp_pct']:.2f}%")
        print(f"     repeats_in_blocks={row['repeated_within_blocks_count']:,} ({row['repeated_within_blocks_pct']:.4f}%) | "
              f"consecutive_repeats={row['consecutive_repeat_value_count']:,} ({row['consecutive_repeat_value_pct']:.4f}%) | "
              f"likely_bad_alp_dec_speed={row['likely_bad_alp_dec_speed']}")
        if json.loads(row["topk_values"]):
            print(f"     top{args.topk}≈ {json.loads(row['topk_values'])[:args.topk]}")
        return row

    if os.path.isfile(args.path):
        row = summarize_file(args.path)
        if args.out:
            pd.DataFrame([row]).to_csv(args.out, index=False)
            print(f"\nSaved summary CSV → {args.out}")
        return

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
