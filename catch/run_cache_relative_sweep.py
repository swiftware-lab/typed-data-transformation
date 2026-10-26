#!/usr/bin/env python3
import argparse
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def parse_size(s: str) -> int:
    s = s.strip().upper()
    m = re.fullmatch(r'(\d+)([KMG]?)', s)
    if not m:
        raise ValueError(f'Unrecognized cache size: {s}')
    n = int(m.group(1))
    return n * {'':1, 'K':1024, 'M':1024**2, 'G':1024**3}[m.group(2)]


def detect_cache_sizes():
    root = Path('/sys/devices/system/cpu/cpu0/cache')
    found = {}
    if root.exists():
        for idx in root.glob('index*'):
            try:
                level = (idx / 'level').read_text().strip()
                typ = (idx / 'type').read_text().strip().lower()
                size = parse_size((idx / 'size').read_text().strip())
            except Exception:
                continue
            if level == '1' and typ in ('data', 'unified'):
                found['L1d'] = max(found.get('L1d', 0), size)
            elif level == '2':
                found['L2'] = max(found.get('L2', 0), size)
            elif level == '3':
                found['L3'] = max(found.get('L3', 0), size)
    return found


def align4k(x):
    return max(4096, int(round(x / 4096.0)) * 4096)


def make_candidates(cache):
    # We deliberately sample both private-cache and LLC boundaries.
    # This makes the experiment portable across systems without hard-coded MB values.
    cands = set()
    labels = {}
    def add(v, label):
        v = align4k(v)
        cands.add(v)
        labels.setdefault(v, []).append(label)

    if cache.get('L1d'):
        add(4 * cache['L1d'], '4xL1d')
        add(8 * cache['L1d'], '8xL1d')
    if cache.get('L2'):
        add(0.5 * cache['L2'], '0.5xL2')
        add(1.0 * cache['L2'], '1xL2')
        add(2.0 * cache['L2'], '2xL2')
    if cache.get('L3'):
        add(0.25 * cache['L3'], '0.25xL3')
        add(0.5 * cache['L3'], '0.5xL3')
        add(1.0 * cache['L3'], '1xL3')
        add(2.0 * cache['L3'], '2xL3')

    if not cands:
        # Portable fallback if sysfs is unavailable.
        for v, label in [(256*1024,'256KiB'), (512*1024,'512KiB'), (1024*1024,'1MiB'),
                         (4*1024*1024,'4MiB'), (8*1024*1024,'8MiB'),
                         (16*1024*1024,'16MiB'), (32*1024*1024,'32MiB')]:
            add(v, label)
    return sorted(cands), labels


def main():
    ap = argparse.ArgumentParser(description='Run cache-relative TDT block-size sweep.')
    ap.add_argument('--exe', required=True, help='parallel-test executable')
    ap.add_argument('--data-dir', required=True)
    ap.add_argument('--config', required=True)
    ap.add_argument('--out-dir', default='cache_sweep_results')
    ap.add_argument('--threads', type=int, default=16)
    ap.add_argument('--runs', type=int, default=5)
    ap.add_argument('--method', default='zstd')
    ap.add_argument('--bits', type=int, default=64)
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cache = detect_cache_sizes()
    candidates, labels = make_candidates(cache)

    info = {
        'cache_bytes': cache,
        'threads': args.threads,
        'runs': args.runs,
        'method': args.method,
        'block_sizes_bytes': candidates,
        'block_labels': {str(k): labels[k] for k in candidates},
    }
    (out / 'cache_sweep_info.json').write_text(json.dumps(info, indent=2))
    with (out / 'block_candidates.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['BlockSize', 'MiB', 'CacheRelativeLabel'])
        for b in candidates:
            w.writerow([b, b/1024**2, '+'.join(labels[b])])

    print('Detected cache:', {k: f'{v/1024**2:.3f} MiB' for k,v in cache.items()})
    print('Candidate blocks:', ', '.join(f'{b/1024**2:.3f} MiB' for b in candidates))
    block_arg = ','.join(str(x) for x in candidates)

    datasets = sorted(Path(args.data_dir).glob('synthetic_*.bin'))
    if not datasets:
        sys.exit('No synthetic_*.bin datasets found')

    for ds in datasets:
        outcsv = out / f'{ds.stem}.csv'
        cmd = [
            args.exe,
            '--dataset', str(ds),
            '--outcsv', str(outcsv),
            '--threads', str(args.threads),
            '--bits', str(args.bits),
            '--method', args.method,
            '--config', args.config,
            '--block-sizes', block_arg,
            '--runs', str(args.runs),
            '--input-format', 'raw',
        ]
        print('\nRUN:', ' '.join(cmd))
        subprocess.run(cmd, check=True)


if __name__ == '__main__':
    main()
