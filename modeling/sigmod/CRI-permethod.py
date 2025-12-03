#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import numpy as np
import pandas as pd
from scipy.stats import gmean
from pathlib import Path

# ====== INPUT ======
PATH = '/home/jamalids/Documents/Sep 6/all/nwrge-all.csv'

# ====== LOAD ======
if not os.path.exists(PATH):
    raise FileNotFoundError(f"Missing file: {PATH}")
df = pd.read_csv(PATH)

# ====== NORMALIZE COLUMNS ======
df.columns = (
    df.columns
      .str.strip()
      .str.lower()
      .str.replace(r'[\s\-]+', '', regex=True)  # remove spaces/dashes
)

# Canonical aliases
alias_map = {
    'run_type': 'runtype',
    'run type': 'runtype',
    'compression_ratio': 'compressionratio',
    'compression ratio': 'compressionratio',
    'cr': 'compressionratio',
}
df = df.rename(columns={k: v for k, v in alias_map.items() if k in df.columns})

# ====== REQUIREMENTS ======
required = ['runtype', 'compressionratio']
missing = [c for c in required if c not in df.columns]
if missing:
    raise ValueError(f"CSV must contain {required}; missing after normalization: {missing}")

# ====== HELPERS ======
def _safe_pos(arrlike) -> np.ndarray:
    arr = pd.to_numeric(arrlike, errors='coerce').astype(float).values
    arr = arr[np.isfinite(arr) & (arr > 0.0)]
    return arr

def _safe_gmean(series: pd.Series) -> float:
    a = _safe_pos(series)
    return float(gmean(a)) if a.size else np.nan

def _norm_rt(s: str) -> str:
    s = str(s)
    if re.search(r'(component|chunk|tdt)', s, flags=re.I):
        return 'TDT'
    if re.search(r'(standard|whole|non-?blocking)', s, flags=re.I):
        return 'standard'
    return s  # leave as-is if unknown

def _find_col(candidates):
    """Return the first existing column from candidates (case-insensitive)."""
    lc_map = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand in df.columns:
            return cand
        if cand.lower() in lc_map:
            return lc_map[cand.lower()]
    return None

def _print_metric(title: str, col: str):
    if col is None or col not in df.columns:
        print(f"[skip] {title}: column not found.")
        return

    sub = df[[col, '_rt_norm']].copy()
    sub[col] = pd.to_numeric(sub[col], errors='coerce')
    sub = sub[np.isfinite(sub[col]) & (sub[col] > 0)]
    if sub.empty:
        print(f"[skip] {title}: no positive values.")
        return

    gm = (
        sub.groupby('_rt_norm')[col]
           .apply(_safe_gmean)
           .reset_index()
           .rename(columns={col: 'gmean'})
           .sort_values('gmean', ascending=False)
    )

    print(f"\n{title} — Geometric Mean by RunType")
    print(gm.to_string(index=False))

    # Improvement (TDT over standard)
    tdt = gm.loc[gm['_rt_norm'] == 'TDT', 'gmean']
    std = gm.loc[gm['_rt_norm'] == 'standard', 'gmean']
    if not tdt.empty and not std.empty and np.isfinite(tdt.iloc[0]) and np.isfinite(std.iloc[0]) and std.iloc[0] > 0:
        imp = tdt.iloc[0] / std.iloc[0]
        print(f"Improvement (TDT over standard): {imp:.4f}x")

# ====== RUNTYPE NORMALIZATION ======
df['_rt_norm'] = df['runtype'].map(_norm_rt)

# ====== COMPRESSION RATIO GMEAN + CRI ======
df['compressionratio'] = pd.to_numeric(df['compressionratio'], errors='coerce')
cr_sub = df[np.isfinite(df['compressionratio']) & (df['compressionratio'] > 0)]

gmean_by_runtype = (
    cr_sub.groupby('_rt_norm')['compressionratio']
          .apply(_safe_gmean)
          .reset_index()
          .sort_values('compressionratio', ascending=False)
)

print("Compression Ratio — Geometric Mean by RunType")
print(gmean_by_runtype.to_string(index=False))

# CRI (TDT over standard) using gmeans
tdt_cr = gmean_by_runtype.loc[gmean_by_runtype['_rt_norm'] == 'TDT', 'compressionratio']
std_cr = gmean_by_runtype.loc[gmean_by_runtype['_rt_norm'] == 'standard', 'compressionratio']
if not tdt_cr.empty and not std_cr.empty and np.isfinite(tdt_cr.iloc[0]) and np.isfinite(std_cr.iloc[0]) and std_cr.iloc[0] > 0:
    cri = tdt_cr.iloc[0] / std_cr.iloc[0]
    print(f"CRI (TDT over standard): {cri:.4f}x")

# ====== THROUGHPUT GMEANs + IMPROVEMENTS ======
# Add/adjust aliases here to match your CSV header names
ct_candidates = [
    'compressionthroughput', 'compthroughput', 'compression_gibs', 'compressiongbps',
    'compressionspeed', 'compressionspeedgibs', 'ct', 'comp_gibs'
]
dt_candidates = [
    'decompressionthroughput', 'decompthroughput', 'decompression_gibs', 'decompressiongbps',
    'decompressionspeed', 'decompressionspeedgibs', 'dt', 'decomp_gibs'
]

ct_col = _find_col(ct_candidates)
dt_col = _find_col(dt_candidates)

_print_metric("Compression Throughput", ct_col)
_print_metric("Decompression Throughput", dt_col)

# ====== BY-TOOL CSV SUMMARIES ======
# 1) Normalize compression_tool values (lowercase, strip)
if 'compression_tool' not in df.columns:
    raise ValueError("CSV must contain a 'compression_tool' column to build per-tool summaries.")
df['compression_tool'] = df['compression_tool'].astype(str).str.strip().str.lower()

# 2) Keep rows with positive CR/CT/DT where present
def _pos_col(df_in, col):
    if col is None or col not in df_in.columns:
        return pd.Series([np.nan] * len(df_in), index=df_in.index)
    v = pd.to_numeric(df_in[col], errors='coerce')
    return v.where(np.isfinite(v) & (v > 0))

df['_CR_pos'] = _pos_col(df, 'compressionratio')
df['_CT_pos'] = _pos_col(df, ct_col)
df['_DT_pos'] = _pos_col(df, dt_col)

# 3) Long-format gmeans per (tool, run type)
grp = (
    df.groupby(['compression_tool', '_rt_norm'], dropna=False)
      .agg(
          n_rows=('compressionratio', 'size'),
          CR_gmean=('_CR_pos', _safe_gmean),
          CT_gmean=('_CT_pos', _safe_gmean),
          DT_gmean=('_DT_pos', _safe_gmean),
      )
      .reset_index()
      .sort_values(['compression_tool', '_rt_norm'])
)

# 4) Wide-format with improvements: pivot run types across columns
pivot = (
    grp.pivot(index='compression_tool', columns='_rt_norm',
              values=['CR_gmean', 'CT_gmean', 'DT_gmean'])
)

# Make flat column names like CR_gmean[TDT] -> CR_gmean_TDT
if pivot.columns.nlevels == 2:
    pivot.columns = [f"{m}_{rt}" for (m, rt) in pivot.columns]
else:
    pivot.columns = [str(c) for c in pivot.columns]
pivot = pivot.reset_index()

# Helper to compute safe ratio (TDT over standard)
def _ratio(df_in, num_col, den_col, out_col):
    df_in[out_col] = np.where(
        df_in.get(den_col).notna() & (df_in.get(den_col) > 0) & df_in.get(num_col).notna(),
        df_in[num_col] / df_in[den_col],
        np.nan
    )

# Compute improvement ratios if both columns exist
for metric in ['CR_gmean', 'CT_gmean', 'DT_gmean']:
    num = f"{metric}_TDT"
    den = f"{metric}_standard"
    if num in pivot.columns and den in pivot.columns:
        _ratio(pivot, num, den, f"{metric}_improvement_TDT_over_standard")

# 5) Write CSVs next to your input file
_out_dir = Path(PATH).parent
base     = Path(PATH).stem
long_csv = _out_dir / f"{base}__bytool_long.csv"
wide_csv = _out_dir / f"{base}__bytool_wide.csv"

grp_round   = grp.copy()
pivot_round = pivot.copy()

# round numeric columns for readability
for c in ['CR_gmean','CT_gmean','DT_gmean']:
    if c in grp_round.columns:
        grp_round[c] = grp_round[c].round(6)
for c in pivot_round.columns:
    if any(c.startswith(p) for p in ['CR_gmean','CT_gmean','DT_gmean']):
        pivot_round[c] = pivot_round[c].round(6)

grp_round.to_csv(long_csv, index=False)
pivot_round.to_csv(wide_csv, index=False)

print(f"\n[write] Per-tool LONG CSV  → {long_csv}")
print(f"[write] Per-tool WIDE CSV  → {wide_csv}")

# 6) Optional: print a quick top-line of improvements for a sanity check
impr_cols = [c for c in pivot_round.columns if c.endswith('_improvement_TDT_over_standard')]
if impr_cols:
    preview = pivot_round[['compression_tool'] + impr_cols].copy().sort_values('compression_tool')
    print("\nTDT over standard — improvements by compression_tool (ratios):")
    print(preview.to_string(index=False))
