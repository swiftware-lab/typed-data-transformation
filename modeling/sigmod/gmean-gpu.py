import pandas as pd
import numpy as np
from pathlib import Path

# =======================
# Config (update paths if needed)
# =======================
INPUT_CSV  = Path("/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv")
OUTPUT_CSV = Path("/home/jamalids/Documents/Sep 6/gpu-f/CRI_Component_over_Whole_by_Dataset.csv")
USE_GEOMETRIC_MEAN = True  # set False for arithmetic mean

# =======================
# Load
# =======================
df = pd.read_csv(INPUT_CSV)

# =======================
# Fixed columns for this file
# =======================
dataset_col = "Dataset"
mode_col    = "Mode"
CR_col      = "Ratio"
CT_col      = "CompThroughput"
DT_col      = "DecompThroughput"

# =======================
# Normalize Mode to 'component' / 'whole'
# =======================
def normalize_mode(val: str):
    s = str(val).strip().lower()
    s_compact = s.replace(" ", "").replace("_", "").replace("-", "").replace("(", "").replace(")", "")
    if "component" in s_compact:
        return "component"
    if "whole" in s_compact:
        return "whole"
    return None

df["_ModeNorm"] = df[mode_col].apply(normalize_mode)
df = df[df["_ModeNorm"].isin(["component", "whole"])].copy()
if df.empty:
    raise ValueError("No rows matched 'Component' or 'Whole' in the Mode column.")

# =======================
# Aggregation helpers
# =======================
def _pos_finite(x: pd.Series) -> pd.Series:
    x = pd.to_numeric(x, errors="coerce")
    x = x[np.isfinite(x)]
    return x[x > 0]

def gmean(series: pd.Series) -> float:
    x = _pos_finite(series)
    if len(x) == 0:
        return np.nan
    return float(np.exp(np.log(x).mean()))

def amean(series: pd.Series) -> float:
    x = pd.to_numeric(series, errors="coerce")
    x = x[np.isfinite(x)]
    return float(x.mean()) if len(x) else np.nan

agg_fn = gmean if USE_GEOMETRIC_MEAN else amean

# =======================
# Compute ratios (Component / Whole) per dataset
# =======================
metrics = [("CR", CR_col), ("CT", CT_col), ("DT", DT_col)]

out = pd.DataFrame({dataset_col: sorted(df[dataset_col].unique())})

def add_metric_ratio(out_df, label, col):
    if col not in df.columns:
        out_df[f"{label}_Component"] = np.nan
        out_df[f"{label}_Whole"]     = np.nan
        out_df[f"CRI_{label}_ratio"] = np.nan
        return out_df

    g = (df.groupby([dataset_col, "_ModeNorm"], dropna=False)[col]
            .apply(agg_fn)
            .reset_index(name=f"{label}_agg"))

    piv = (g.pivot_table(index=dataset_col, columns="_ModeNorm",
                         values=f"{label}_agg", aggfunc="first")
             .reset_index())

    if "component" not in piv.columns:
        piv["component"] = np.nan
    if "whole" not in piv.columns:
        piv["whole"] = np.nan

    piv[f"{label}_Component"] = piv["component"]
    piv[f"{label}_Whole"]     = piv["whole"]
    piv[f"CRI_{label}_ratio"] = (piv[f"{label}_Component"] / piv[f"{label}_Whole"]).astype(float)

    piv = piv[[dataset_col, f"{label}_Component", f"{label}_Whole", f"CRI_{label}_ratio"]]
    return out_df.merge(piv, on=dataset_col, how="left")

for label, col in metrics:
    out = add_metric_ratio(out, label, col)

# Finalize
out = out.rename(columns={dataset_col: "DatasetName"})
ordered = [
    "DatasetName",
    "CR_Component","CR_Whole","CRI_CR_ratio",
    "CT_Component","CT_Whole","CRI_CT_ratio",
    "DT_Component","DT_Whole","CRI_DT_ratio"
]
out = out[[c for c in ordered if c in out.columns]]
out.replace([np.inf, -np.inf], np.nan, inplace=True)

# Save
OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(OUTPUT_CSV, index=False)

print(f"Saved: {OUTPUT_CSV}")
print(out.head(12).to_string(index=False))
