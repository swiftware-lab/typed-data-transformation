# import pandas as pd
# from scipy.stats import gmean
#
# # Replace 'your_file.csv' with the path to your CSV file.
# df = pd.read_csv('/home/jamalids/Documents/Sep 6/all/nwrge-all.csv')
#
# # Check that the required columns exist
# if 'RunType' not in df.columns or 'CompressionRatio' not in df.columns:
#     raise ValueError("CSV must contain 'runtype' and 'CompressionRatio' columns.")
#
# # Group by 'runtype' and calculate the geometric mean of 'CompressionRatio'
# gmean_by_runtype = df.groupby('RunType')['CompressionRatio'].apply(lambda x: gmean(x)).reset_index()
#
# print(gmean_by_runtype)
##########################zstd
# import pandas as pd
# from scipy.stats import gmean
#
# # Replace 'your_file.csv' with the path to your CSV file.
# df = pd.read_csv('/home/jamalids/Documents/Sep 6/all/zstd.csv')
#
# # Check that the required columns exist
# if 'RunType' not in df.columns or 'CompressionRatio' not in df.columns:
#     raise ValueError("CSV must contain 'runtype' and 'CompressionRatio' columns.")
#
# # Group by 'runtype' and calculate the geometric mean of 'CompressionRatio'
# gmean_by_runtype = df.groupby('RunType')['CompressionRatio'].apply(lambda x: gmean(x)).reset_index()
#
# print(gmean_by_runtype)

###############################
# import pandas as pd
# from scipy.stats import gmean
#
# path = '/home/jamalids/Documents/Sep 6/all/nvcomp-zstd1.csv'
# df = pd.read_csv(path)
#
# # 1) Normalize column names: strip, lowercase, remove spaces/dashes
# df.columns = (
#     df.columns
#       .str.strip()
#       .str.lower()
#       .str.replace(r'[\s\-]+', '', regex=True)
# )
#
# # 2) Canonicalize expected names (support common aliases)
# alias_map = {
#     'run_type': 'runtype',
#     'run type': 'runtype',
#     'compression_ratio': 'compressionratio',
#     'compression ratio': 'compressionratio',
#     'cr': 'compressionratio',
# }
# df = df.rename(columns={k: v for k, v in alias_map.items() if k in df.columns})
#
# required = ['runtype', 'compressionratio']
# missing = [c for c in required if c not in df.columns]
# if missing:
#     raise ValueError(f"CSV must contain {required}; missing after normalization: {missing}")
#
# # 3) Coerce to numeric and keep strictly-positive ratios for gmean
# df['compressionratio'] = pd.to_numeric(df['compressionratio'], errors='coerce')
# valid = df['compressionratio'] > 0
#
# gmean_by_runtype = (
#     df.loc[valid]
#       .groupby('runtype')['compressionratio']
#       .apply(lambda x: gmean(x))
#       .reset_index()
#       .sort_values('compressionratio', ascending=False)
# )
#
# print(gmean_by_runtype.to_string(index=False))
###############################
#!/usr/bin/env python3
import os
import re
import numpy as np
import pandas as pd
from scipy.stats import gmean

# ====== INPUT ======
PATH = '/home/jamalids/Documents/Sep 6/all/zstd.csv'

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
