#!/usr/bin/env python3
"""
Filter to best thread per dataset by (De)CompressionThroughput.
Writes a CSV with the SAME columns as the input, but only rows whose thread
matches the best thread for that dataset.

Usage:
  python best_threads_filter.py --csv /path/to/file.csv --metric decomp
  python best_threads_filter.py --csv /path/to/file.csv --metric comp --out /path/to/out.csv
"""

import argparse
from pathlib import Path
import pandas as pd

def pick_col(cols, patterns):
    scores = {}
    for c in cols:
        low = c.lower()
        s = sum(p in low for p in patterns)
        if s:
            scores[c] = s
    if not scores:
        return None
    return sorted(scores.items(), key=lambda x: (-x[1], len(x[0])))[0][0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="Input CSV file (will NOT be modified)")
    ap.add_argument("--metric", choices=["decomp", "comp"], default="decomp",
                    help="Optimize by DecompressionThroughput (decomp) or CompressionThroughput (comp)")
    ap.add_argument("--dataset-col", type=str, default=None, help="Override dataset column")
    ap.add_argument("--threads-col", type=str, default=None, help="Override threads column")
    ap.add_argument("--dt-col", type=str, default=None, help="Override DecompressionThroughput column")
    ap.add_argument("--ct-col", type=str, default=None, help="Override CompressionThroughput column")
    ap.add_argument("--out", type=str, default=None, help="Output CSV path (default: input.stem.best_<metric>_thread.csv)")
    args = ap.parse_args()

    df = pd.read_csv(args.csv)
    cols = list(df.columns)

    dataset_col = args.dataset_col or pick_col(cols, ["dataset", "file", "name", "ds", "filename"])
    threads_col = args.threads_col or pick_col(cols, ["thread", "threads", "nthreads", "num_threads", "workers", "jobs", "omp"])
    dt_col = args.dt_col or pick_col(cols, ["decompressionthroughput", "decompthroughput", "decompress", "dt"])
    ct_col = args.ct_col or pick_col(cols, ["compressionthroughput", "compthroughput", "ct"])

    metric_col = dt_col if args.metric == "decomp" else ct_col

    missing = []
    if not dataset_col: missing.append("dataset column")
    if not threads_col: missing.append("threads column")
    if not metric_col:  missing.append(f"{'De' if args.metric=='decomp' else 'Com'}compressionThroughput column")
    if missing:
        raise SystemExit("Could not detect: " + ", ".join(missing) + ". Use the override flags to specify them.")

    # Build (dataset, thread) -> max(metric) table
    work = df[[dataset_col, threads_col, metric_col]].copy()
    work[threads_col] = pd.to_numeric(work[threads_col], errors="coerce")
    work[metric_col]  = pd.to_numeric(work[metric_col],  errors="coerce")
    work = work.dropna(subset=[dataset_col, threads_col, metric_col])

    agg = (work
           .groupby([dataset_col, threads_col], as_index=False)[metric_col]
           .max()
           .rename(columns={metric_col: "MetricMax"}))

    # For each dataset, choose the thread with highest MetricMax; tie-break by smaller thread count
    best = (agg.sort_values([dataset_col, "MetricMax", threads_col],
                            ascending=[True, False, True])
               .groupby(dataset_col, as_index=False)
               .first())

    # Map dataset -> chosen thread
    best_map = dict(zip(best[dataset_col], best[threads_col]))

    # Filter original rows to those whose thread equals the best for that dataset
    threads_num = pd.to_numeric(df[threads_col], errors="coerce")
    keep = df[dataset_col].map(best_map).notna() & (threads_num == df[dataset_col].map(best_map))
    filtered = df[keep].copy()

    # Write output with SAME columns as input
    in_path = Path(args.csv)
    out_path = Path(args.out) if args.out else in_path.with_suffix("").with_name(in_path.stem + f".best_{args.metric}_thread.csv")
    filtered.to_csv(out_path, index=False)

if __name__ == "__main__":
    main()
