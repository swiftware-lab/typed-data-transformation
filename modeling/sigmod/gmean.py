# # # Compute geometric means for specific metrics by RunType & compression_tool.
# # import pandas as pd
# # import numpy as np
# # from pathlib import Path
# #
# # csv_path = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
# # df = pd.read_csv(csv_path)
# #
# # # --- Detect grouping columns ---
# # run_type_candidates = ["RunType", "runtype", "run_type", "Run_Type"]
# # tool_candidates     = ["compression_tool", "CompressionTool", "compressionTool", "codec", "tool"]
# #
# # group_cols = []
# #
# # run_col = next((c for c in run_type_candidates if c in df.columns), None)
# # tool_col = next((c for c in tool_candidates if c in df.columns), None)
# #
# # if run_col: group_cols.append(run_col)
# # if tool_col: group_cols.append(tool_col)
# #
# # # --- Metric columns (common variants handled) ---
# # metric_candidates = {
# #     "gmean_compression_ratio": [
# #         "compression_ratio","CompressionRatio","CR","cr","ratio","comp_ratio"
# #     ],
# #     "gmean_compression_throughput": [
# #         "compression_throughput","CompressionThroughput","CT","ct","comp_throughput","compression_speed","c_throughput","comp_tp"
# #     ],
# #     "gmean_decompression_throughput": [
# #         "decompression_throughput","DecompressionThroughput","DT","dt","decomp_throughput","decompression_speed","d_throughput","decomp_tp"
# #     ],
# # }
# #
# # chosen_cols = {}
# # missing_metrics = []
# #
# # for metric_name, candidates in metric_candidates.items():
# #     col = next((c for c in candidates if c in df.columns), None)
# #     if col is None:
# #         chosen_cols[metric_name] = None
# #         missing_metrics.append(metric_name)
# #     else:
# #         chosen_cols[metric_name] = col
# #
# # # --- Geometric mean helper ---
# # def geom_mean_safe(series: pd.Series) -> float:
# #     x = pd.to_numeric(series, errors="coerce")
# #     x = x[np.isfinite(x)]
# #     x = x[x > 0]
# #     if len(x) == 0:
# #         return np.nan
# #     return float(np.exp(np.log(x).mean()))
# #
# # # --- Compute grouped table ---
# # if group_cols:
# #     # Start with unique groups
# #     out = df[group_cols].drop_duplicates().reset_index(drop=True)
# #     # For each metric, compute gmean and merge
# #     for metric_name, col in chosen_cols.items():
# #         if col is not None:
# #             g = (
# #                 df.groupby(group_cols, dropna=False)[col]
# #                   .apply(geom_mean_safe)
# #                   .reset_index(name=metric_name)
# #             )
# #             out = out.merge(g, on=group_cols, how="left")
# #         else:
# #             out[metric_name] = np.nan
# # else:
# #     # No grouping columns found; compute overall
# #     out = pd.DataFrame({"Note": ["No RunType/compression_tool columns found"]})
# #     for metric_name, col in chosen_cols.items():
# #         out[metric_name] = geom_mean_safe(df[col]) if col is not None else np.nan
# #
# # # Order columns nicely
# # ordered_cols = group_cols + [c for c in out.columns if c not in group_cols]
# # out = out[ordered_cols]
# #
# # # Save
# # out_path = Path("/home/jamalids/Documents/Sep 6/all/gmean_CR_CT_DT_by_RunType_and_tool.csv")
# # out.to_csv(out_path, index=False)
# #
# #
# #
# # Compute CRI per (DatasetName, compression_tool): ratio (TDT / standard) for CR, CT, DT.
# import pandas as pd
# import numpy as np
# from pathlib import Path
#
# # ---- Load CSV ----
# csv_path = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
# df = pd.read_csv(csv_path)
#
# # ---- Column detection ----
# dataset_candidates = ["DatasetName","datasetname","Dataset","dataset","Name","DataSetName"]
# dataset_col = next((c for c in dataset_candidates if c in df.columns), None)
#
# comp_tool_candidates = ["compression_tool","CompressionTool","compressionTool","codec","tool"]
# comp_tool_col = next((c for c in comp_tool_candidates if c in df.columns), None)
#
# runtype_candidates = ["RunType","Mode","mode","runtype","Run_Type"]
# runtype_col = next((c for c in runtype_candidates if c in df.columns), None)
#
# if dataset_col is None:
#     raise ValueError("Could not find dataset column (e.g., DatasetName).")
# if comp_tool_col is None:
#     raise ValueError("Could not find compression tool column (e.g., compression_tool).")
# if runtype_col is None:
#     raise ValueError("Could not find run type column (e.g., RunType with TDT/standard).")
#
# # normalize run type to lowercase for matching
# df[runtype_col] = df[runtype_col].astype(str).str.strip().str.lower()
#
# # ---- Metric columns ----
# metric_map = {
#     "CR": ["Ratio","CompressionRatio","CR","cr","ratio","comp_ratio"],
#     "CT": ["CompThroughput","CompressionThroughput","CT","ct","comp_throughput","compression_speed","c_throughput","comp_tp"],
#     "DT": ["DecompThroughput","DecompressionThroughput","DT","dt","decomp_throughput","decompression_speed","d_throughput","decomp_tp"],
# }
# chosen_cols = {k: next((c for c in v if c in df.columns), None) for k,v in metric_map.items()}
# missing = [k for k,v in chosen_cols.items() if v is None]
# if missing:
#     raise ValueError(f"Missing metric columns for: {missing}")
#
# # ---- Helpers ----
# def _pos_finite(x: pd.Series) -> pd.Series:
#     x = pd.to_numeric(x, errors="coerce")
#     x = x[np.isfinite(x)]
#     return x[x > 0]
#
# def gmean(x: pd.Series) -> float:
#     x = _pos_finite(x)
#     if len(x) == 0:
#         return np.nan
#     return float(np.exp(np.log(x).mean()))
#
# # ---- Compute gmeans by (dataset, tool, runtype) ----
# group_cols = [dataset_col, comp_tool_col, runtype_col]
# g_frames = []
# for key, col in chosen_cols.items():
#     g = (df.groupby(group_cols, dropna=False)[col]
#            .apply(gmean)
#            .reset_index(name=f"{key}_gmean"))
#     g_frames.append(g)
#
# from functools import reduce
# gmeans = reduce(lambda a,b: pd.merge(a,b,on=group_cols,how="outer"), g_frames)
#
# # ---- Split into TDT and standard, then compute ratios TDT/standard ----
# g_tdt = gmeans[gmeans[runtype_col] == "tdt"].drop(columns=[runtype_col]).rename(
#     columns={f"{k}_gmean": f"{k}_TDT" for k in chosen_cols.keys()})
# g_std = gmeans[gmeans[runtype_col] == "standard"].drop(columns=[runtype_col]).rename(
#     columns={f"{k}_gmean": f"{k}_STD" for k in chosen_cols.keys()})
#
# merged = pd.merge(g_tdt, g_std, on=[dataset_col, comp_tool_col], how="outer")
#
# # Compute CRI ratios (TDT / standard)
# for k in ["CR","CT","DT"]:
#     num = merged.get(f"{k}_TDT")
#     den = merged.get(f"{k}_STD")
#     merged[f"CRI_{k}"] = (num / den).astype(float)
#
# # ---- Dataset-level CRI table ----
# result = merged[[dataset_col, comp_tool_col, "CRI_CR", "CRI_CT", "CRI_DT"]].copy()
# result = result.rename(columns={dataset_col: "DatasetName", comp_tool_col: "compression_tool"})
# result.replace([np.inf, -np.inf], np.nan, inplace=True)
#
# out_path = Path("/home/jamalids/Documents/Sep 6/all/CRI_ratio_by_Dataset_and_compression_tool.csv")
# result.to_csv(out_path, index=False)
#
# # ---- NEW: per-compression_tool summary (MAX & MIN across datasets) ----
# summary = (
#     result.groupby("compression_tool", dropna=False)[["CRI_CR","CRI_CT","CRI_DT"]]
#           .agg(CRI_CR_max=("CRI_CR","max"),
#                CRI_CR_min=("CRI_CR","min"),
#                CRI_CT_max=("CRI_CT","max"),
#                CRI_CT_min=("CRI_CT","min"),
#                CRI_DT_max=("CRI_DT","max"),
#                CRI_DT_min=("CRI_DT","min"))
#           .reset_index()
# )
#
# out_summary = Path("/home/jamalids/Documents/Sep 6/all/CRI_max_min_by_compression_tool.csv")
# summary.to_csv(out_summary, index=False)
#
# print(f"Saved per-dataset CRI: {out_path}")
# print(f"Saved per-tool summary (max & min): {out_summary}")
#!/usr/bin/env python3
import pandas as pd
import numpy as np
from pathlib import Path
import argparse

# -------------------------
# Helpers
# -------------------------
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

def normalize_runtype(val: str) -> str | None:
    s = str(val).strip().lower()
    s_compact = s.replace(" ", "").replace("_", "").replace("-", "").replace("(", "").replace(")", "")
    if "tdt" in s_compact:
        return "tdt"
    if "standard" in s and ("non-block" in s or "nonblock" in s or "nonblocking" in s or "non blocking" in s):
        return "standard_nonblocking"
    if "standard" in s_compact and ("nonblocking" in s_compact or "nonblock" in s_compact):
        return "standard_nonblocking"
    return None

def add_metric_ratio(out_df: pd.DataFrame,
                     df: pd.DataFrame,
                     dataset_col: str,
                     label: str,
                     metric_col: str,
                     agg_fn) -> pd.DataFrame:
    """Aggregate metric by (dataset, run-type), pivot to TDT/StdNB, compute ratio, merge into out_df."""
    g = (df.groupby([dataset_col, "_RunTypeNorm"], dropna=False)[metric_col]
            .apply(agg_fn)
            .reset_index(name=f"{label}_agg"))

    piv = (g.pivot_table(index=dataset_col,
                         columns="_RunTypeNorm",
                         values=f"{label}_agg",
                         aggfunc="first")
             .reset_index())

    if "tdt" not in piv.columns:
        piv["tdt"] = np.nan
    if "standard_nonblocking" not in piv.columns:
        piv["standard_nonblocking"] = np.nan

    # Keep original dataset key name; compute ratio
    piv[f"{label}_TDT"]   = piv["tdt"]
    piv[f"{label}_StdNB"] = piv["standard_nonblocking"]
    piv[f"CRI_{label}_ratio"] = (piv[f"{label}_TDT"] / piv[f"{label}_StdNB"]).astype(float)

    piv = piv[[dataset_col, f"{label}_TDT", f"{label}_StdNB", f"CRI_{label}_ratio"]]
    out_df = out_df.merge(piv, on=dataset_col, how="left")
    return out_df

# -------------------------
# Main
# -------------------------
def main():
    ap = argparse.ArgumentParser(description="Compute TDT/Standard(Non-blocking) ratios per dataset for CR/CT/DT.")
    ap.add_argument("--in", dest="input_csv", required=True, help="Input CSV path")
    ap.add_argument("--out", dest="output_csv", required=True, help="Output CSV path")
    ap.add_argument("--arith", action="store_true",
                    help="Use arithmetic mean (default: geometric mean over positive finite values)")
    args = ap.parse_args()

    INPUT_CSV = Path(args.input_csv)
    OUTPUT_CSV = Path(args.output_csv)
    USE_GEOMETRIC_MEAN = not args.arith

    df = pd.read_csv(INPUT_CSV)

    # Column detection
    dataset_candidates = ["DatasetName","datasetname","Dataset","dataset","Name","DataSetName"]
    runtype_candidates = ["RunType","Mode","mode","runtype","Run_Type"]

    cr_candidates = ["Ratio","CompressionRatio","CR","cr","ratio","comp_ratio"]
    ct_candidates = ["CompThroughput","CompressionThroughput","CT","ct",
                     "comp_throughput","compression_speed","c_throughput","comp_tp"]
    dt_candidates = ["DecompThroughput","DecompressionThroughput","DT","dt",
                     "decomp_throughput","decompression_speed","d_throughput","decomp_tp"]

    dataset_col = next((c for c in dataset_candidates if c in df.columns), None)
    runtype_col = next((c for c in runtype_candidates if c in df.columns), None)
    CR_col      = next((c for c in cr_candidates if c in df.columns), None)
    CT_col      = next((c for c in ct_candidates if c in df.columns), None)
    DT_col      = next((c for c in dt_candidates if c in df.columns), None)

    if dataset_col is None:
        raise ValueError("Could not find dataset column (e.g., 'DatasetName').")
    if runtype_col is None:
        raise ValueError("Could not find run type column (e.g., 'RunType'/'Mode').")
    if CR_col is None:
        raise ValueError("Could not find compression ratio column (e.g., 'CompressionRatio'/'Ratio').")
    # CT/DT are optional; ratios will be NaN if absent.

    # Normalize run types to tdt / standard_nonblocking
    df["_RunTypeNorm"] = df[runtype_col].apply(normalize_runtype)
    df = df[df["_RunTypeNorm"].isin(["tdt", "standard_nonblocking"])].copy()
    if df.empty:
        raise ValueError("No rows matched TDT or Standard(Non-blocking) in the run-type column.")

    agg_fn = gmean if USE_GEOMETRIC_MEAN else amean

    # Start with unique datasets using ORIGINAL dataset key name
    out = pd.DataFrame({dataset_col: sorted(df[dataset_col].unique())})

    # Add CR (required)
    out = add_metric_ratio(out, df, dataset_col, "CR", CR_col, agg_fn)

    # Add CT (optional)
    if CT_col is not None:
        out = add_metric_ratio(out, df, dataset_col, "CT", CT_col, agg_fn)
    else:
        out["CT_TDT"] = np.nan
        out["CT_StdNB"] = np.nan
        out["CRI_CT_ratio"] = np.nan

    # Add DT (optional)
    if DT_col is not None:
        out = add_metric_ratio(out, df, dataset_col, "DT", DT_col, agg_fn)
    else:
        out["DT_TDT"] = np.nan
        out["DT_StdNB"] = np.nan
        out["CRI_DT_ratio"] = np.nan

    # Final formatting
    out = out.rename(columns={dataset_col: "DatasetName"})
    # order columns if they exist
    desired = ["DatasetName",
               "CR_TDT","CR_StdNB","CRI_CR_ratio",
               "CT_TDT","CT_StdNB","CRI_CT_ratio",
               "DT_TDT","DT_StdNB","CRI_DT_ratio"]
    existing = [c for c in desired if c in out.columns]
    out = out[existing]

    # Clean infinities
    out.replace([np.inf, -np.inf], np.nan, inplace=True)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved: {OUTPUT_CSV}")
    print(out.head(15).to_string(index=False))

if __name__ == "__main__":
    main()
# --in
# "/home/jamalids/Documents/Sep 6/all/zstd.csv"
# --out
# "/home/jamalids/Documents/Sep 6/all/throughput.csv"