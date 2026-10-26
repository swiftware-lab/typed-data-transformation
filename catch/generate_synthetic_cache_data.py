#!/usr/bin/env python3
import argparse
from pathlib import Path
import numpy as np


def write_dataset(path: Path, kind: str, n_values: int, seed: int, chunk_values: int = 2_000_000):
    rng = np.random.default_rng(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    phase = 0.0
    with path.open('wb') as f:
        while written < n_values:
            n = min(chunk_values, n_values - written)
            if kind == 'constant':
                x = np.full(n, 1.23456789, dtype=np.float64)
            elif kind == 'low_entropy':
                # Small value alphabet: highly compressible but not constant.
                x = rng.integers(0, 16, size=n, dtype=np.int64).astype(np.float64)
            elif kind == 'smooth':
                # Correlated scientific-like signal with local structure.
                idx = np.arange(n, dtype=np.float64) + written
                x = (np.sin(idx * 1e-4 + phase) + 0.1 * np.sin(idx * 7e-4)).astype(np.float64)
            elif kind == 'mixed':
                # Piecewise distribution: repeated plateaus plus noisy regions.
                x = rng.normal(0.0, 1.0, size=n).astype(np.float64)
                mask = ((np.arange(n) + written) // 4096) % 4 != 0
                x[mask] = np.round(x[mask] * 8.0) / 8.0
            elif kind == 'high_entropy':
                # Random FP64 values. Exponent/sign still follow valid FP structure,
                # but mantissas are difficult to compress.
                x = rng.uniform(-1.0e12, 1.0e12, size=n).astype(np.float64)
            else:
                raise ValueError(kind)
            x.tofile(f)
            written += n
            phase += 0.01
    return path.stat().st_size


def main():
    ap = argparse.ArgumentParser(description='Generate raw FP64 synthetic datasets for cache/block-size sweeps.')
    ap.add_argument('--out-dir', default='synthetic_cache_data')
    ap.add_argument('--size-mib', type=int, default=256,
                    help='Raw binary size of EACH dataset in MiB (default: 256).')
    ap.add_argument('--seed', type=int, default=42)
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bytes_per_dataset = args.size_mib * 1024 * 1024
    n_values = bytes_per_dataset // 8
    kinds = ['constant', 'low_entropy', 'smooth', 'mixed', 'high_entropy']

    print(f'Generating {len(kinds)} FP64 datasets, {args.size_mib} MiB each')
    for i, kind in enumerate(kinds):
        p = out / f'synthetic_{kind}.bin'
        size = write_dataset(p, kind, n_values, args.seed + i)
        print(f'  {p}: {size / (1024**2):.1f} MiB')

    # Same byte grouping for all FP64 datasets. This is only the TDT grouping input;
    # the block-size experiment varies the cache-relative block size, not the grouping.
    cfg = out / 'synthetic_configs.csv'
    with cfg.open('w') as f:
        f.write('dataset,config\n')
        for kind in kinds:
            f.write(f'synthetic_{kind},{{1,2,3,4}}{{5,6,7,8}}\n')
    print(f'Config: {cfg}')


if __name__ == '__main__':
    main()
