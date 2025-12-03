#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Load the CSV, infer columns, map dataset name -> ID, and plot a boxplot by method.
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
import re
import sys

# ---- Style ----
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 16,
    "axes.labelsize": 16,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "legend.fontsize": 16,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# === Your results CSV ===
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/zstd-Iee-f.csv")

# === The mapping CSV (name->ID) ===
MAP_PATH = Path("/home/jamalids/Documents/Sep 6/DatasetId.csv")  # columns: ID, DatasetName

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def norm(s: str) -> str:
    """Normalize strings for robust matching: lowercase, strip non-alnum."""
    return re.sub(r'[^a-z0-9]', '', str(s).lower())

def infer_columns(df: pd.DataFrame):
    cols_norm = {norm(c): c for c in df.columns}

    # Dataset column
    dataset_candidates = ['datasetname','dataset','name','dataset_id','datasetcol','datasetnames']
    dataset_col = None
    for key in dataset_candidates:
        if key in cols_norm:
            dataset_col = cols_norm[key]
            break
    if dataset_col is None:
        for c in df.columns:
            if 'dataset' in c.lower():
                dataset_col = c
                break
    if dataset_col is None:
        df['_dataset'] = np.arange(len(df))
        dataset_col = '_dataset'

    # Compression ratio column
    cr_candidates = ['compressionratio','compratio','cr','ratio','comp_ratio','compression_ratio']
    comp_col = None
    for key in cr_candidates:
        if key in cols_norm:
            comp_col = cols_norm[key]
            break
    if comp_col is None:
        for c in df.columns:
            if 'ratio' in c.lower():
                comp_col = c
                break
    if comp_col is None:
        num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        comp_col = num_cols[0] if num_cols else None
    if comp_col is None:
        raise ValueError("Could not infer compression ratio column.")

    # Optional series columns (base/runtype)
    base_col = None
    runtype_col = None
    for pattern in ['base','baseline']:
        if pattern in cols_norm:
            base_col = cols_norm[pattern]
            break
    for pattern in ['runtype','run_type','type']:
        if pattern in cols_norm:
            runtype_col = cols_norm[pattern]
            break
    if base_col is None:
        for c in df.columns:
            if re.search(r'\bbase\b', c.lower()) or 'baseline' in c.lower():
                base_col = c
                break
    if runtype_col is None:
        for c in df.columns:
            if 'runtype' in c.lower() or re.search(r'\brun\s*type\b', c.lower()) or c.lower() == 'type':
                runtype_col = c
                break

    return dataset_col, comp_col, base_col, runtype_col

def map_method(label: str) -> str:
    """Normalize method labels for legend consistency."""
    s = str(label).lower()
    if 'tdt' in s:
        return 'TDT'
    if 'field' in s or 'ieee' in s or 's/e/m' in s:
        return 'IEEE-754'
    if 'standard' in s or 'baseline' in s or 'raw' in s or 'whole' in s:
        return 'standard'
    return str(label)

# -----------------------------------------------------------------------------
# Load
# -----------------------------------------------------------------------------
try:
    df = pd.read_csv(CSV_PATH)
except Exception as e:
    print(f"ERROR: Failed to read results CSV at {CSV_PATH}: {e}", file=sys.stderr)
    sys.exit(1)

try:
    map_df = pd.read_csv(MAP_PATH)
except Exception as e:
    print(f"ERROR: Failed to read mapping CSV at {MAP_PATH}: {e}", file=sys.stderr)
    sys.exit(1)

if not {"ID", "DatasetName"}.issubset(set(map_df.columns)):
    raise ValueError("Mapping file must contain columns 'ID' and 'DatasetName'.")

# -----------------------------------------------------------------------------
# Infer columns
# -----------------------------------------------------------------------------
dataset_col, comp_col, base_col, runtype_col = infer_columns(df)

# Build series label
if base_col and runtype_col:
    df['_series'] = df[base_col].astype(str) + " / " + df[runtype_col].astype(str)
elif runtype_col:
    df['_series'] = df[runtype_col].astype(str)
elif base_col:
    df['_series'] = df[base_col].astype(str)
else:
    cat_cols = [c for c in df.columns if df[c].dtype == 'object' and c != dataset_col]
    fallback = None
    for c in cat_cols:
        if df[c].nunique() <= 6:
            fallback = c
            break
    df['_series'] = df[fallback].astype(str) if fallback else 'Series'

# -----------------------------------------------------------------------------
# Map dataset name -> ID for x-axis
# -----------------------------------------------------------------------------
map_df["_norm_name"] = map_df["DatasetName"].map(norm)
name_to_id = dict(zip(map_df["_norm_name"], map_df["ID"]))

df['_norm_dataset'] = df[dataset_col].map(norm)
df['_dataset_id'] = df['_norm_dataset'].map(name_to_id)

# Keep original name where mapping failed (so you can spot issues)
unmatched_mask = df['_dataset_id'].isna()
df.loc[unmatched_mask, '_dataset_id'] = df.loc[unmatched_mask, dataset_col].astype(str)
df['_dataset_id'] = df['_dataset_id'].astype(str)

# -----------------------------------------------------------------------------
# Pivot to datasets × series (still needed to collect per-method values)
# -----------------------------------------------------------------------------
pivot = df.pivot_table(index='_dataset_id', columns='_series', values=comp_col, aggfunc='mean')

# Normalize method labels and collapse duplicates (mean across duplicates)
pivot = pivot.rename(columns={c: map_method(c) for c in pivot.columns})
# (Fix deprecation) groupby on columns: do it on the transpose
pivot = pivot.T.groupby(level=0).mean().T

# -----------------------------------------------------------------------------
# Boxplot by method (each box = distribution across datasets)
# -----------------------------------------------------------------------------
# Clean up values for log-scale (drop non-positive and ±inf)
pivot = pivot.replace([np.inf, -np.inf], np.nan)
pivot = pivot.where(pivot > 0)

# Preferred order if present
method_order = [m for m in ["standard", "IEEE-754", "TDT"] if m in pivot.columns]
# Add any remaining methods
method_order += [m for m in pivot.columns if m not in method_order]

# Assemble and filter data (drop empty methods to avoid errors)
pairs = [(m, pivot[m].dropna().values) for m in method_order]
pairs = [(m, d) for (m, d) in pairs if len(d) > 0]
if not pairs:
    raise ValueError("No valid (positive, finite) compression-ratio values to plot.")

method_order, data = zip(*pairs)

plt.figure(figsize=(10, 6))
bp = plt.boxplot(
    data,
    tick_labels=list(method_order),  # Matplotlib >=3.9 uses tick_labels
    showmeans=True,
    whis=1.5,                        # Tukey whiskers; or e.g. whis=[5, 95]
    notch=False,
    patch_artist=False
)
plt.yscale('log')
plt.ylabel("compression ratio")
plt.tight_layout()

png_path = "/home/jamalids/Documents/Sep 6/all/compression_ratio_boxplot.png"
pdf_path = "/home/jamalids/Documents/Sep 6/all/IEEE-754-boxplot.pdf"
plt.savefig(png_path, dpi=200, bbox_inches='tight')
plt.savefig(pdf_path, bbox_inches='tight')

# -----------------------------------------------------------------------------
# Transparency printout
# -----------------------------------------------------------------------------
print({
    "dataset_col_in_results": dataset_col,
    "comp_ratio_col": comp_col,
    "base_col": base_col,
    "runtype_col": runtype_col,
    "used_mapping_columns": ["DatasetName","ID"],
    "n_methods": int(len(method_order)),
    "methods": list(method_order),
    "values_per_method": [int(len(d)) for d in data],
    "unmatched_dataset_names_count": int(unmatched_mask.sum()),
    "png": str(png_path),
    "pdf": str(pdf_path)
})

# ---- Geometric means for IEEE-754 and standard (print only) ----
# ---- Geometric means in fixed order: ["standard", "IEEE-754", "TDT"] ----
def gmean_positive(arr: np.ndarray) -> float:
    arr = np.asarray(arr, dtype=float)
    arr = arr[np.isfinite(arr) & (arr > 0)]
    return float(np.exp(np.mean(np.log(arr)))) if arr.size else float("nan")

method_order = ["standard", "IEE", "TDT"]
present = [m for m in method_order if m in pivot.columns]

gmeans = {m: gmean_positive(pivot[m].values) for m in present}

# Print only these gmeans, in the requested order
for m in method_order:
    if m in gmeans:
        print(f"{m} gmean: {gmeans[m]:.6f}")
