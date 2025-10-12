# Build an Overleaf-ready LaTeX table from your CSV
# - Grouped headers (per-codec TDT/Standard)
# - Uses a master dataset list to include rows even when data is missing
# - Rows ordered by master list (within domains), FP domain shown last
# - Alternating row colors (lightgray)
# - "ID" column from master (or auto D1..Dn if missing)
#
# Output:
#   /home/jamalids/Documents/Sep 6/all/compression_table_formatted.tex

import pandas as pd
import numpy as np
import re
from pathlib import Path

# ---------- Config ----------
input_path  = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")             # your data
master_path = Path("/home/jamalids/Documents/Sep 6/DatasetId.csv")            # master list (change if needed)
output_path = Path("/home/jamalids/Documents/Sep 6/all/compression_table_formatted.tex")

# Domain mapping and preferred domain order (FP last)
domain_mapping = {
    "msg_bt": "HPC", "num_brain": "HPC", "num_control": "HPC", "rsim": "HPC",
    "astro_mhd": "HPC", "astro_pt": "HPC", "miranda3d": "HPC", "turbulence": "HPC",
    "wave": "HPC",
    "citytemp": "TS", "wesad_chest": "TS", "solar_wind": "TS",
    "acs_wht": "OBS", "hdr_night": "OBS", "hdr_palermo": "OBS", "hst_wfc3_uvis": "OBS",
    "hst_wfc3_ir": "OBS", "spitzer_irac": "OBS", "g24_78_usb": "OBS", "jw_mirimage": "OBS",
    "tpcH_order": "DB", "tpcxbb_store": "DB", "tpcxbb_web": "DB", "tpcds_catalog": "DB",
    "tpcds_store": "DB", "tpch_order": "DB", "tpcds_web": "DB",
    "LLama": "ML",
    "gov30_tw": "FP", "gov40_tw": "FP", "cms1_tw": "FP", "cms9_tw": "FP",
    "poi_lat_tw": "FP", "poi_lon_tw": "FP",
}
domain_order = ["HPC", "TS", "OBS", "DB", "ML", "FP", "OTHER"]  # OTHER for anything unmapped (stays last unless moved)

# Column groups to show in this order (each with TDT & Standard; no nvCOMP)
codec_groups = ["zstd", "snappy", "lz4", "zlib", "bzip"]

# --------- Helpers ---------
def remove_trailing_pattern(s: str) -> str:
    if not isinstance(s, str): return s
    # remove suffixes like _f32, f64, _F16, etc.
    return re.sub(r'(_?[fF]\d*)$', '', s)

# Canonicalize dataset names (make all llama variants identical)
CANON = {"llama": "LLama"}  # change to "LLaMA" if you prefer that display form
def canonicalize_dataset_name(s: str) -> str:
    if not isinstance(s, str): return s
    base = remove_trailing_pattern(s).strip()
    base = re.sub(r"\s+", "_", base)   # spaces -> underscore
    base = re.sub(r"_+", "_", base)    # collapse multiple underscores
    low = base.lower()
    return CANON.get(low, base)

def read_csv_auto(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except Exception:
        for sep in [",", ";", "\t", "|"]:
            try:
                return pd.read_csv(path, sep=sep)
            except Exception:
                continue
    raise RuntimeError(f"Could not read CSV at {path}")

def ensure_wide_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Return a wide table with columns:
    ['DatasetName','NormalizedDatasetName','Domain',
     'TDT_bzip','TDT_lz4','TDT_snappy','TDT_zlib','TDT_zstd',
     'standard_bzip','standard_lz4','standard_snappy','standard_zlib','standard_zstd']
    (missing ones are created as empty)
    """
    # Normalize dataset column name
    if 'DatasetName' not in df.columns:
        for cand in ['dataset', 'name']:
            if cand in df.columns:
                df = df.rename(columns={cand: 'DatasetName'})
                break
    if 'DatasetName' not in df.columns:
        raise ValueError("CSV must contain a 'DatasetName' column (or 'dataset').")

    # Canonical dataset names
    df['NormalizedDatasetName'] = df['DatasetName'].astype(str).apply(canonicalize_dataset_name)

    # Domain mapping (case-insensitive keys; preserve display case)
    domain_mapping_ci = {k.lower(): v for k, v in domain_mapping.items()}
    df['Domain'] = df['NormalizedDatasetName'].str.lower().map(domain_mapping_ci).fillna("OTHER")

    # If already wide (columns like TDT_bzip), use them
    tdt_cols = [c for c in df.columns if c.startswith("TDT_")]
    std_cols = [c for c in df.columns if c.startswith("standard_")]
    if tdt_cols or std_cols:
        keep_cols = ['DatasetName', 'NormalizedDatasetName', 'Domain'] + tdt_cols + std_cols
        dfw = (df[keep_cols]
               .groupby(['DatasetName','NormalizedDatasetName','Domain'], as_index=False)
               .first())
        return dfw

    # Otherwise pivot from long format
    needed = {'RunType', 'compression_tool', 'CompressionRatio'}
    if needed.issubset(set(df.columns)):
        # Lowercase only tool and runtype (NOT dataset names)
        df['RunType'] = df['RunType'].astype(str).str.strip().str.lower() \
            .replace({'tdt': 'TDT', 'standard': 'standard', 'std': 'standard'})
        df['compression_tool'] = df['compression_tool'].astype(str).str.strip().str.lower()

        # Normalize tool names
        tool_alias = {
            'bzip2': 'bzip', 'bzip': 'bzip',
            'lz4': 'lz4',
            'snappy': 'snappy',
            'zlib': 'zlib',
            'zstd': 'zstd',
        }
        df['tool_norm'] = df['compression_tool'].map(tool_alias).fillna(df['compression_tool'])
        df['col_name'] = df['RunType'] + "_" + df['tool_norm']

        dfp = (df.pivot_table(index=['DatasetName','NormalizedDatasetName','Domain'],
                              columns='col_name',
                              values='CompressionRatio',
                              aggfunc='first')
               .reset_index())
        # Ensure expected columns exist for consistent output
        expected = [f"TDT_{g}" for g in ["bzip","lz4","snappy","zlib","zstd"]] + \
                   [f"standard_{g}" for g in ["bzip","lz4","snappy","zlib","zstd"]]
        for c in expected:
            if c not in dfp.columns:
                dfp[c] = np.nan
        return dfp

    raise ValueError("CSV must have either wide columns (e.g., TDT_bzip) or long-format RunType/compression_tool/CompressionRatio.")

# ---------- Load data ----------
df_raw    = read_csv_auto(input_path)
df_master = read_csv_auto(master_path)

# Master normalization & canonicalization
if 'DatasetName' not in df_master.columns:
    for cand in ['dataset', 'name']:
        if cand in df_master.columns:
            df_master = df_master.rename(columns={cand: 'DatasetName'})
            break
if 'DatasetName' not in df_master.columns:
    raise ValueError("Master file must contain 'DatasetName' column.")

df_master['NormalizedDatasetName'] = df_master['DatasetName'].astype(str).apply(canonicalize_dataset_name)

# If master has Domain column, use it; otherwise map it
if 'Domain' in df_master.columns:
    df_master['Domain'] = df_master['Domain'].fillna("OTHER")
else:
    domain_mapping_ci = {k.lower(): v for k, v in domain_mapping.items()}
    df_master['Domain'] = df_master['NormalizedDatasetName'].str.lower().map(domain_mapping_ci).fillna("OTHER")

# Keep master order via an ordinal column
df_master['__master_order__'] = np.arange(len(df_master))

# Wide table from data file
dfw = ensure_wide_table(df_raw).copy()

# --- Outer join to include ALL master datasets, even if missing in data ---
# Prefer master’s Domain if present; otherwise fall back to dfw
cols_metrics = [f"TDT_{g}" for g in ["bzip","lz4","snappy","zlib","zstd"]] + \
               [f"standard_{g}" for g in ["bzip","lz4","snappy","zlib","zstd"]]

merged = (df_master[['DatasetName','NormalizedDatasetName','Domain','__master_order__']]
          .merge(dfw[['NormalizedDatasetName','Domain'] + cols_metrics],
                 on='NormalizedDatasetName', how='left', suffixes=('_m','_d')))

# Choose Domain: prefer master if it exists, else from data
merged['Domain_final'] = np.where(merged['Domain_m'].notna(), merged['Domain_m'], merged['Domain_d'])
merged['Domain_final'] = merged['Domain_final'].fillna("OTHER")

# Sorting: by Domain order (FP last), then by master order
merged['Domain_final'] = pd.Categorical(merged['Domain_final'], categories=domain_order, ordered=True)
merged = merged.sort_values(['Domain_final','__master_order__']).reset_index(drop=True)

# Build IDs: use master ID if available, else auto D1..Dn
if 'ID' in df_master.columns:
    # align on master order
    id_map = dict(zip(df_master['NormalizedDatasetName'], df_master['ID']))
    merged['ID'] = merged['NormalizedDatasetName'].map(id_map)
else:
    merged['ID'] = [f"D{i+1}" for i in range(len(merged))]

# Final display frame
display_cols = (['ID', 'NormalizedDatasetName', 'Domain_final'] + cols_metrics)
df_disp = merged[display_cols].copy()
df_disp = df_disp.rename(columns={'Domain_final': 'Domain'})

# Format numbers to 3 decimals; leave missing as empty
num_cols = cols_metrics
for c in num_cols:
    df_disp[c] = df_disp[c].apply(lambda x: "" if pd.isna(x) else f"{float(x):.3f}")

# ---------- Build LaTeX ----------
# Needed in preamble:
# \usepackage{booktabs}
# \usepackage{multirow}
# \usepackage[table]{xcolor}
# \usepackage{graphicx}

n_groups = len(codec_groups)
col_spec = "l l l " + " ".join(["c c"] * n_groups)

# Header line 1
hdr1_parts = [
    r"\multirow{2}{*}{\textbf{ID}}",
    r"\multirow{2}{*}{\textbf{Dataset}}",
    r"\multirow{2}{*}{\textbf{Domain}}",
]
for g in codec_groups:
    hdr1_parts.append(rf"\multicolumn{{2}}{{c}}{{\textbf{{{g}}}}}")
hdr1 = "  & ".join(hdr1_parts) + r" \\"

# Header line 2
hdr2_parts = ["", "", ""]
for _ in codec_groups:
    hdr2_parts.extend([r"\textbf{TDT}", r"\textbf{Standard}"])
hdr2 = "  & ".join(hdr2_parts) + r" \\"

# cmidrules
cmid_lines = []
start_col = 4  # first 3 are ID, Dataset, Domain
for _ in range(n_groups):
    cmid_lines.append(rf"\cmidrule(lr){{{start_col}-{start_col+1}}}")
    start_col += 2
cmid = " ".join(cmid_lines)

def row_to_tex(idx: int, row: pd.Series) -> str:
    prefix = r"\rowcolor{lightgray}" if (idx % 2 == 0) else ""
    ds = str(row["NormalizedDatasetName"]).replace("_", r"\_")
    parts = [str(row["ID"]), ds, str(row["Domain"])]
    # add grouped numeric columns (already "" if missing)
    for tool in codec_groups:
        parts.append(row[f"TDT_{tool}"])
        parts.append(row[f"standard_{tool}"])
    return (prefix + "\n" if prefix else "") + " & ".join(parts) + r" \\"

lines = []
lines.append(r"\begin{table*}[!ht]")
lines.append(r"\centering")
lines.append(r"\resizebox{\linewidth}{!}{%")
lines.append(rf"\begin{{tabular}}{{{col_spec}}}")
lines.append(r"\toprule")
lines.append(hdr1)
lines.append(cmid)
lines.append(hdr2)
lines.append(r"\midrule")

for i, row in df_disp.iterrows():
    lines.append(row_to_tex(i, row))

lines.append(r"\bottomrule")
lines.append(r"\end{tabular}%")
lines.append(r"}")
lines.append(r"\caption{Compression ratio comparison (TDT vs.\ standard).}")
lines.append(r"\label{tab:CompressionRatio}")
lines.append(r"\end{table*}")

output_path.write_text("\n".join(lines), encoding="utf-8")
print(output_path.as_posix())
