# # Load the CSV, infer columns, and plot:
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# from pathlib import Path
# import re
#
# CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/zstd-Iee2.csv")
#
# # Read CSV
# df = pd.read_csv(CSV_PATH)
#
# # Helper to normalize column names for matching
# def norm(s: str) -> str:
#     return re.sub(r'[^a-z0-9]', '', s.lower())
#
# cols = {norm(c): c for c in df.columns}
#
# # Try to find dataset column
# dataset_candidates = ['datasetname','dataset','name','dataset_id','datasetcol','datasetnames']
# dataset_col = None
# for key in dataset_candidates:
#     if key in cols:
#         dataset_col = cols[key]
#         break
# # As a fallback, try to guess by looking for a column containing 'dataset' substring
# if dataset_col is None:
#     for c in df.columns:
#         if 'dataset' in c.lower():
#             dataset_col = c
#             break
#
# # Try to find compression ratio column
# cr_candidates = ['compressionratio','compratio','cr','ratio','comp_ratio','compression_ratio']
# comp_col = None
# for key in cr_candidates:
#     if key in cols:
#         comp_col = cols[key]
#         break
# if comp_col is None:
#     # Heuristic: numeric column with 'ratio' in name
#     for c in df.columns:
#         if 'ratio' in c.lower():
#             comp_col = c
#             break
# # If still None, try to pick first numeric column
# if comp_col is None:
#     num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
#     comp_col = num_cols[0] if num_cols else None
#
# # Try to find series columns (base and/or runtype)
# base_col = None
# runtype_col = None
# for pattern in ['base','baseline']:
#     if pattern in cols:
#         base_col = cols[pattern]
#         break
# for pattern in ['runtype','runtype','run_type','type']:
#     if pattern in cols:
#         runtype_col = cols[pattern]
#         break
# # If not found, try substring search
# if base_col is None:
#     for c in df.columns:
#         if re.search(r'\bbase\b', c.lower()) or 'baseline' in c.lower():
#             base_col = c
#             break
# if runtype_col is None:
#     for c in df.columns:
#         if 'runtype' in c.lower() or re.search(r'\brun\s*type\b', c.lower()) or c.lower()=='type':
#             runtype_col = c
#             break
#
# # Build series label
# if base_col and runtype_col:
#     df['_series'] = df[base_col].astype(str) + " / " + df[runtype_col].astype(str)
# elif runtype_col:
#     df['_series'] = df[runtype_col].astype(str)
# elif base_col:
#     df['_series'] = df[base_col].astype(str)
# else:
#     # Fallback: try to pick any categorical column with few unique values
#     cat_cols = [c for c in df.columns if df[c].dtype == 'object' and c != dataset_col]
#     fallback = None
#     for c in cat_cols:
#         if df[c].nunique() <= 6:
#             fallback = c
#             break
#     df['_series'] = df[fallback].astype(str) if fallback else 'Series'
#
# # Ensure dataset column exists
# if dataset_col is None:
#     # Create a synthetic dataset index if missing
#     df['_dataset'] = np.arange(len(df))
#     dataset_col = '_dataset'
#
# # Ensure comp_col exists
# if comp_col is None:
#     raise ValueError("Could not infer compression ratio column.")
#
# # Create a pivot: rows = dataset, cols = series, values = comp ratio
# pivot = df.pivot_table(index=dataset_col, columns='_series', values=comp_col, aggfunc='mean')
#
# # Sort datasets by their appearance/order in the original df
# # Use a categorical type to preserve order
# order = df[dataset_col].drop_duplicates().tolist()
# pivot = pivot.reindex(order)
#
# # Plot
# plt.figure(figsize=(12, 6))
# for col in pivot.columns:
#     plt.plot(pivot.index.astype(str), pivot[col], marker='o', label=str(col))
# plt.xlabel(dataset_col)
# plt.yscale('log')
# plt.ylabel(comp_col + " (compression ratio)")
# plt.title("Compression Ratio vs Dataset (one line per base/runtype)")
# plt.xticks(rotation=60, ha='right')
# plt.legend(title="Series", loc='best')
# plt.tight_layout()
#
# png_path = "/home/jamalids/Documents/Sep 6/all/compression_ratio_lines.png"
# pdf_path = "/home/jamalids/Documents/Sep 6/all/compression_ratio_lines.pdf"
# plt.savefig(png_path, dpi=200, bbox_inches='tight')
# plt.savefig(pdf_path, bbox_inches='tight')
#
#
# # Also show the inferred columns and head for transparency
# inferred = {
#     "dataset_col": dataset_col,
#     "comp_ratio_col": comp_col,
#     "base_col": base_col,
#     "runtype_col": runtype_col,
#     "n_series": int(pivot.shape[1]),
#     "series_labels": list(map(str, pivot.columns.values.tolist()))[:10]
# }
# inferred, pivot.head().reset_index().to_dict(orient='list'), png_path, pdf_path
# Load the CSV, infer columns, map dataset name -> ID, and plot:
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
import re

# ---- Style ----
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 20,
    "axes.labelsize": 28,
    "xtick.labelsize": 20,
    "ytick.labelsize": 20,
    "legend.fontsize": 20,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# === Your results CSV ===
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/zstd-Iee2.csv")

# === The uploaded mapping CSV (name->ID) ===
MAP_PATH = Path("/home/jamalids/Documents/Sep 6/DatasetId.csv")  # columns: ID, DatasetName

# Read CSVs
df = pd.read_csv(CSV_PATH)
map_df = pd.read_csv(MAP_PATH)

# Helper to normalize for robust matching
def norm(s: str) -> str:
    return re.sub(r'[^a-z0-9]', '', str(s).lower())

# Build lookup from mapping file: normalized DatasetName -> ID
if not {"ID", "DatasetName"}.issubset(set(map_df.columns)):
    raise ValueError("Mapping file must contain columns 'ID' and 'DatasetName'.")
map_df["_norm_name"] = map_df["DatasetName"].map(norm)
name_to_id = dict(zip(map_df["_norm_name"], map_df["ID"]))

# Infer dataset column in results
cols = {norm(c): c for c in df.columns}
dataset_candidates = ['datasetname','dataset','name','dataset_id','datasetcol','datasetnames']
dataset_col = None
for key in dataset_candidates:
    if key in cols:
        dataset_col = cols[key]
        break
if dataset_col is None:
    for c in df.columns:
        if 'dataset' in c.lower():
            dataset_col = c
            break
if dataset_col is None:
    df['_dataset'] = np.arange(len(df))
    dataset_col = '_dataset'

# Infer compression-ratio column
cr_candidates = ['compressionratio','compratio','cr','ratio','comp_ratio','compression_ratio']
comp_col = None
for key in cr_candidates:
    if key in cols:
        comp_col = cols[key]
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

# Infer optional series columns (base/runtype)
base_col = None
runtype_col = None
for pattern in ['base','baseline']:
    if pattern in cols:
        base_col = cols[pattern]
        break
for pattern in ['runtype','run_type','type']:
    if pattern in cols:
        runtype_col = cols[pattern]
        break
if base_col is None:
    for c in df.columns:
        if re.search(r'\bbase\b', c.lower()) or 'baseline' in c.lower():
            base_col = c
            break
if runtype_col is None:
    for c in df.columns:
        if 'runtype' in c.lower() or re.search(r'\brun\s*type\b', c.lower()) or c.lower()=='type':
            runtype_col = c
            break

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

# Map dataset name -> ID for x-axis
df['_norm_dataset'] = df[dataset_col].map(norm)
df['_dataset_id'] = df['_norm_dataset'].map(name_to_id)
unmatched_mask = df['_dataset_id'].isna()
df.loc[unmatched_mask, '_dataset_id'] = df.loc[unmatched_mask, dataset_col].astype(str)
df['_dataset_id'] = df['_dataset_id'].astype(str)

# Pivot: rows = dataset_id, cols = series, values = comp ratio
pivot = df.pivot_table(index='_dataset_id', columns='_series', values=comp_col, aggfunc='mean')

# Natural sort IDs: D1, D2, ..., D30
id_order = (
    df['_dataset_id'].astype(str)
      .drop_duplicates()
      .tolist()
)
id_order = sorted(
    id_order,
    key=lambda s: int(re.search(r'\d+', s).group()) if re.search(r'\d+', s) else float('inf')
)
pivot = pivot.reindex(id_order)

# Rename legend entries to desired method names and collapse duplicates
def map_method(label: str) -> str:
    s = str(label).lower()
    if 'tdt' in s:
        return 'TDT +zstd'
    if 'field' in s or 'ieee' in s or 's/e/m' in s:
        return 'IEEE754+zstd'
    if 'standard' in s or 'baseline' in s or 'raw' in s or 'whole' in s:
        return 'zstd'
    return label

pivot = pivot.rename(columns={c: map_method(c) for c in pivot.columns})
pivot = pivot.groupby(level=0, axis=1).mean()

#legend_title = "Method"

# Plot
plt.figure(figsize=(12, 6))
for col in pivot.columns:
    plt.plot(pivot.index.astype(str), pivot[col], marker='o', label=str(col))
#plt.xlabel("Dataset ID")
plt.yscale('log')
plt.ylabel("compression ratio")
#plt.title("Compression Ratio vs Dataset ID")
plt.xticks(rotation=60, ha='right')
plt.legend(loc='upper left')
plt.tight_layout()

png_path = "/home/jamalids/Documents/Sep 6/all/compression_ratio_by_id.png"
pdf_path = "/home/jamalids/Documents/Sep 6/all/IEEE-754.pdf"
plt.savefig(png_path, dpi=200, bbox_inches='tight')
plt.savefig(pdf_path, bbox_inches='tight')

print({
    "dataset_col_in_results": dataset_col,
    "comp_ratio_col": comp_col,
    "base_col": base_col,
    "runtype_col": runtype_col,
    "used_mapping_columns": ["DatasetName","ID"],
    "n_series": int(pivot.shape[1]),
    "series_labels": list(map(str, pivot.columns.values.tolist())),
    "unmatched_dataset_names_count": int(unmatched_mask.sum()),
    "png": png_path,
    "pdf": pdf_path
})
