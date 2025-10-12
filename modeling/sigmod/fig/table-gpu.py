# Build an Overleaf-ready LaTeX table from your GPU CSV + master list
# - Headers per codec (TDT/Standard) discovered in the data
# - All master datasets included (blank cells if missing)
# - Domain order: HPC, TS, OBS, DB, ML, FP (FP last), then master order
# - Alternating row colors
# - ID from master if present; else D1..Dn

import pandas as pd
import numpy as np
import re
from pathlib import Path

# ---------- Config ----------
input_path  = Path("/home/jamalids/Documents/Sep 6/gpu-f/nwrge.csv")          # GPU data
master_path = Path("/home/jamalids/Documents/Sep 6/gpu-f/DatasetId.csv")      # master list (fixed path)
output_path = Path("/home/jamalids/Documents/Sep 6/gpu-f/compression_table_formatted.tex")

# Domain mapping and preferred domain order (FP last)
domain_mapping = {
    "msg_bt": "HPC", "num_brain": "HPC", "num_control": "HPC", "rsim": "HPC",
    "astro_mhd": "HPC", "astro_pt": "HPC", "miranda3d": "HPC", "turbulence": "HPC", "wave": "HPC",
    "citytemp": "TS", "wesad_chest": "TS", "solar_wind": "TS",
    "acs_wht": "OBS", "hdr_night": "OBS", "hdr_palermo": "OBS", "hst_wfc3_uvis": "OBS",
    "hst_wfc3_ir": "OBS", "spitzer_irac": "OBS", "g24_78_usb": "OBS", "jw_mirimage": "OBS",
    "tpcH_order": "DB", "tpcxbb_store": "DB", "tpcxbb_web": "DB", "tpcds_catalog": "DB",
    "tpcds_store": "DB", "tpch_order": "DB", "tpcds_web": "DB",
    "LLama": "ML",
    "gov30_tw": "FP", "gov40_tw": "FP", "cms1_tw": "FP", "cms9_tw": "FP",
    "poi_lat_tw": "FP", "poi_lon_tw": "FP",
}
domain_order = ["HPC", "TS", "OBS", "DB", "ML", "FP", "OTHER"]

# --------- Helpers ---------
def remove_trailing_pattern(s: str) -> str:
    if not isinstance(s, str): return s
    return re.sub(r'(_?[fF]\d*)$', '', s)

# Canonicalize dataset names (treat all llama variants as one)
CANON = {"llama": "LLama"}  # change to "LLaMA" if you prefer
def canonicalize_dataset_name(s: str) -> str:
    if not isinstance(s, str): return s
    base = remove_trailing_pattern(s).strip()
    base = re.sub(r"\s+", "_", base)
    base = re.sub(r"_+", "_", base)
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

def pick_col(df: pd.DataFrame, candidates):
    for c in candidates:
        if c in df.columns:
            return c
    return None

# ---------- Load data ----------
df_data   = read_csv_auto(input_path)
df_master = read_csv_auto(master_path)

# Detect key columns in data
dataset_col = pick_col(df_data, ['Dataset', 'DatasetName', 'dataset', 'name'])
tool_col    = pick_col(df_data, ['codec','Codec','tool','Tool','compression_tool','Method','Algo','algorithm'])
runtype_col = pick_col(df_data, ['RunType','run_type','mode','Mode','variant','Variant','pipeline'])
# Value column: try CR/ratio first, then throughput/CT as fallback
value_col   = pick_col(df_data, ['CompressionRatio','CR','ratio','Ratio','Throughput','throughput','CT','ct','Value','value'])

if not dataset_col:
    raise ValueError(f"GPU CSV must have a dataset column (one of Dataset/DatasetName). Found: {list(df_data.columns)}")
if not tool_col:
    raise ValueError(f"GPU CSV must have a tool/codec column (e.g., codec/tool). Found: {list(df_data.columns)}")
if not value_col:
    raise ValueError(f"GPU CSV must have a numeric value column (CR/ratio/Throughput/CT). Found: {list(df_data.columns)}")

# Normalize dataset names
df_data['NormalizedDatasetName'] = df_data[dataset_col].astype(str).apply(canonicalize_dataset_name)

# Normalize RunType → 'TDT' or 'standard' (assume 'standard' if missing)
def norm_rt(x):
    s = str(x).strip().lower()
    if s == 'tdt': return 'TDT'
    if s in ('standard','std','baseline','base'): return 'standard'
    return 'standard'
df_data['__RunType__'] = df_data[runtype_col].apply(norm_rt) if runtype_col else 'standard'

# Use codecs exactly as they appear (unique, in-file order)
codec_groups = []
for v in df_data[tool_col].astype(str):
    vv = v.strip()
    if vv and vv not in codec_groups:
        codec_groups.append(vv)

# Domain (from mapping)
domain_ci = {k.lower(): v for k, v in domain_mapping.items()}
df_data['Domain'] = df_data['NormalizedDatasetName'].str.lower().map(domain_ci).fillna("OTHER")

# Pivot to wide
df_data['__Tool__'] = df_data[tool_col].astype(str).str.strip()
df_data['__col__']  = df_data['__RunType__'] + "_" + df_data['__Tool__']
dfp = (df_data.pivot_table(index=['NormalizedDatasetName','Domain'],
                           columns='__col__',
                           values=value_col,
                           aggfunc='first')
       .reset_index())

# Master normalization
master_dataset_col = pick_col(df_master, ['Dataset','DatasetName','dataset','name'])
if not master_dataset_col:
    raise ValueError(f"Master file must contain 'Dataset' or 'DatasetName'. Found: {list(df_master.columns)}")

df_master = df_master.copy()
df_master['NormalizedDatasetName'] = df_master[master_dataset_col].astype(str).apply(canonicalize_dataset_name)
if 'Domain' in df_master.columns:
    df_master['Domain'] = df_master['Domain'].fillna("OTHER")
else:
    df_master['Domain'] = df_master['NormalizedDatasetName'].str.lower().map(domain_ci).fillna("OTHER")
df_master['__master_order__'] = np.arange(len(df_master))

# Ensure expected columns exist (all codec groups, both TDT and standard)
metric_cols = [f"TDT_{g}" for g in codec_groups] + [f"standard_{g}" for g in codec_groups]
for c in metric_cols:
    if c not in dfp.columns:
        dfp[c] = np.nan

# Outer-join so every master dataset appears (blank if missing)
merged = (df_master[['NormalizedDatasetName','Domain','__master_order__', *( ['ID'] if 'ID' in df_master.columns else [] )]]
          .merge(dfp[['NormalizedDatasetName','Domain'] + metric_cols],
                 on='NormalizedDatasetName', how='left', suffixes=('_m','_d')))

# Prefer domain from master
merged['Domain_final'] = np.where(merged['Domain_m'].notna(), merged['Domain_m'], merged['Domain_d'])
merged['Domain_final'] = merged['Domain_final'].fillna("OTHER")

# Sort by domain then master order
merged['Domain_final'] = pd.Categorical(merged['Domain_final'], categories=domain_order, ordered=True)
merged = merged.sort_values(['Domain_final','__master_order__']).reset_index(drop=True)

# IDs
if 'ID' in merged.columns:
    merged['ID'] = merged['ID'].fillna("")
else:
    merged['ID'] = [f"D{i+1}" for i in range(len(merged))]

# Display frame
df_disp = merged[['ID','NormalizedDatasetName','Domain_final'] + metric_cols].copy()
df_disp = df_disp.rename(columns={'Domain_final':'Domain'})

# Format numbers to 3 decimals; leave NaNs blank
for c in metric_cols:
    df_disp[c] = df_disp[c].apply(lambda x: "" if pd.isna(x) else f"{float(x):.3f}")

# ---------- LaTeX ----------
# Required in preamble:
# \usepackage{booktabs}
# \usepackage{multirow}
# \usepackage[table]{xcolor}
# \usepackage{graphicx}

n_groups = len(codec_groups)
col_spec = "l l l " + " ".join(["c c"] * n_groups)

# Header line 1 (escape underscores in codec names)
def tex_escape(s: str) -> str:
    return s.replace("_", r"\_").replace("%", r"\%")

hdr1_parts = [
    r"\multirow{2}{*}{\textbf{ID}}",
    r"\multirow{2}{*}{\textbf{Dataset}}",
    r"\multirow{2}{*}{\textbf{Domain}}",
]
for g in codec_groups:
    hdr1_parts.append(rf"\multicolumn{{2}}{{c}}{{\textbf{{{tex_escape(g)}}}}}")
hdr1 = "  & ".join(hdr1_parts) + r" \\"

# Header line 2
hdr2_parts = ["", "", ""]
for _ in codec_groups:
    hdr2_parts.extend([r"\textbf{TDT}", r"\textbf{Standard}"])
hdr2 = "  & ".join(hdr2_parts) + r" \\"

# cmidrules
cmid_lines = []
start_col = 4
for _ in range(n_groups):
    cmid_lines.append(rf"\cmidrule(lr){{{start_col}-{start_col+1}}}")
    start_col += 2
cmid = " ".join(cmid_lines)

def row_to_tex(idx: int, row: pd.Series) -> str:
    prefix = r"\rowcolor{lightgray}" if (idx % 2 == 0) else ""
    ds = str(row["NormalizedDatasetName"]).replace("_", r"\_")
    parts = [str(row["ID"]), ds, str(row["Domain"])]
    for g in codec_groups:
        parts.append(row.get(f"TDT_{g}", ""))
        parts.append(row.get(f"standard_{g}", ""))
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
lines.append(r"\caption{GPU compression comparison (TDT vs.\ standard).}")
lines.append(r"\label{tab:CompressionGPU}")
lines.append(r"\end{table*}")

output_path.write_text("\n".join(lines), encoding="utf-8")
print(f"Wrote: {output_path}")
