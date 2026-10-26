#!/usr/bin/env python3
import argparse
from pathlib import Path
import numpy as np
import pandas as pd


def gmean(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x) & (x > 0)]
    return float(np.exp(np.mean(np.log(x)))) if len(x) else np.nan


def main():
    ap = argparse.ArgumentParser(description='Oracle-normalized analysis of cache-relative block sweep.')
    ap.add_argument('--results-dir', required=True)
    ap.add_argument('--run-type', default='TDT_Block_Parallel')
    ap.add_argument('--near', type=float, default=0.95, help='Near-oracle threshold, default 0.95')
    ap.add_argument('--select-metric', choices=['ct','dt','combined'], default='combined')
    args = ap.parse_args()

    root = Path(args.results_dir)
    frames = []
    for p in sorted(root.glob('synthetic_*.csv')):
        try:
            df = pd.read_csv(p, sep=';')
        except Exception as e:
            print(f'Skip {p}: {e}')
            continue
        # Some legacy scripts append non-CSV footer lines. Coerce numeric fields and drop them.
        for c in ['BlockSize','CompressionThroughput','DecompressionThroughput']:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors='coerce')
        df = df[df['RunType'].astype(str) == args.run_type].copy()
        df = df.dropna(subset=['BlockSize','CompressionThroughput','DecompressionThroughput'])
        frames.append(df)
    if not frames:
        raise SystemExit(f'No rows with RunType={args.run_type!r}')
    raw = pd.concat(frames, ignore_index=True)

    # 1) Median throughput over repeated runs for each dataset/block.
    med = (raw.groupby(['DatasetName','BlockSize'], as_index=False)
              .agg(CT=('CompressionThroughput','median'),
                   DT=('DecompressionThroughput','median'),
                   CR=('CompressionRatio','median'),
                   n=('CompressionThroughput','size')))

    # 2) Per-dataset oracle is the best block in the SAME candidate sweep.
    med['CT_oracle'] = med.groupby('DatasetName')['CT'].transform('max')
    med['DT_oracle'] = med.groupby('DatasetName')['DT'].transform('max')
    med['CT_norm'] = med['CT'] / med['CT_oracle']
    med['DT_norm'] = med['DT'] / med['DT_oracle']
    med['Combined_norm'] = np.sqrt(med['CT_norm'] * med['DT_norm'])
    med['CT_near'] = med['CT_norm'] >= args.near
    med['DT_near'] = med['DT_norm'] >= args.near
    med['Both_near'] = med['CT_near'] & med['DT_near']

    # 3) Cross-dataset summary per block.
    rows = []
    for bs, g in med.groupby('BlockSize'):
        rows.append({
            'BlockSize': int(bs),
            'BlockMiB': bs / 1024**2,
            'CT_gmean_oracle_norm': gmean(g['CT_norm']),
            'DT_gmean_oracle_norm': gmean(g['DT_norm']),
            'Combined_gmean_oracle_norm': gmean(g['Combined_norm']),
            'CT_near_oracle_pct': 100.0 * g['CT_near'].mean(),
            'DT_near_oracle_pct': 100.0 * g['DT_near'].mean(),
            'Both_near_oracle_pct': 100.0 * g['Both_near'].mean(),
            'datasets': g['DatasetName'].nunique(),
        })
    summary = pd.DataFrame(rows).sort_values('BlockSize')

    # 4) Default selection. Primary objective = chosen gmean. Tie-break = near-oracle coverage,
    # then smaller block (less cache/memory pressure).
    if args.select_metric == 'ct':
        score_col, near_col = 'CT_gmean_oracle_norm', 'CT_near_oracle_pct'
    elif args.select_metric == 'dt':
        score_col, near_col = 'DT_gmean_oracle_norm', 'DT_near_oracle_pct'
    else:
        score_col, near_col = 'Combined_gmean_oracle_norm', 'Both_near_oracle_pct'
    ranked = summary.sort_values([score_col, near_col, 'BlockSize'], ascending=[False, False, True])
    best = ranked.iloc[0]

    med.to_csv(root / 'oracle_normalized_per_dataset.csv', index=False)
    summary.to_csv(root / 'block_summary.csv', index=False)
    ranked.to_csv(root / 'block_ranking.csv', index=False)

    print('\n=== Cache-relative block summary ===')
    print(summary.to_string(index=False, float_format=lambda x: f'{x:.4f}'))
    print('\n=== Recommended default block ===')
    print(f"metric={args.select_metric}")
    print(f"BlockSize={int(best['BlockSize'])} bytes ({best['BlockMiB']:.3f} MiB)")
    print(f"{score_col}={best[score_col]:.4f}")
    print(f"{near_col}={best[near_col]:.1f}%")
    print(f"Outputs: {root/'oracle_normalized_per_dataset.csv'}, {root/'block_summary.csv'}, {root/'block_ranking.csv'}")


if __name__ == '__main__':
    main()
