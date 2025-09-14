# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# from pathlib import Path
#
# # ------------------ INPUTS ------------------
# csv1_path   = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\zstd\zstd.csv")                 # has RunType, TotalTimeCompressed
# timing_path = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\time\tdt_selection_timing.csv")  # has Final_time
# out_dir     = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\plot")
# out_dir.mkdir(parents=True, exist_ok=True)
#
# # ------------------ LOAD --------------------
# df1_all = pd.read_csv(csv1_path)      # zstd.csv
# df2     = pd.read_csv(timing_path)    # tdt_selection_timing.csv
#
# # ------------------ HELPERS -----------------
# def pick_dataset_col(df, prefs=("Dataset", "DatasetName", "File", "FileName", "Name")):
#     for p in prefs:
#         if p in df.columns:
#             return p
#     cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("dataset", "file", "name"))]
#     return cands[0] if cands else None
#
# def find_final_time_col(df):
#     if "Final_time" in df.columns:
#         return "Final_time"
#     for c in df.columns:
#         cl = str(c).lower()
#         if "final" in cl and "time" in cl:
#             return c
#     return None
#
# def is_ms_colname(name: str) -> bool:
#     return "ms" in (name or "").lower()
#
# # ------------------ DATASET KEYS -----------
# left_key  = pick_dataset_col(df1_all)
# time_key  = pick_dataset_col(df2)
# if not left_key or not time_key:
#     raise ValueError(f"Missing dataset key.\n"
#                      f"zstd cols: {list(df1_all.columns)}\n"
#                      f"timing cols: {list(df2.columns)}")
#
# # Normalize names (strip & remove trailing .0)
# for _df, key in ((df1_all, left_key), (df2, time_key)):
#     _df[key] = _df[key].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
#
# # ------------------ SPLIT RUNTYPE -----------
# run_col = next((c for c in df1_all.columns if "runtype" in c.lower()), None)
# if run_col is None:
#     raise ValueError("zstd.csv must have a 'RunType' column (any casing).")
#
# run_norm = df1_all[run_col].astype(str).str.lower().str.replace(r"[\s\-_()]", "", regex=True)
# mask_chunk    = run_norm.eq("chunkedtdtparallel")
# mask_standard = run_norm.eq("standardnonblocking") | (
#     run_norm.str.contains("standard") & run_norm.str.contains("nonblocking")
# )
#
# df1_chunk = df1_all[mask_chunk].copy()
# df1_std   = df1_all[mask_standard].copy()
# if df1_chunk.empty:
#     raise ValueError("No rows with RunType=Chunked_TDT_Parallel.")
# if df1_std.empty:
#     print("Warning: no rows with RunType=Standard(Non-blocking).")
#
# # ------------------ REQUIRED COLS -----------
# if "TotalTimeCompressed" not in df1_chunk.columns:
#     raise ValueError("zstd.csv (chunked) missing 'TotalTimeCompressed'.")
# if not df1_std.empty and "TotalTimeCompressed" not in df1_std.columns:
#     raise ValueError("zstd.csv (standard) missing 'TotalTimeCompressed'.")
#
# final_time_col_df2 = find_final_time_col(df2)
# if final_time_col_df2 is None:
#     raise ValueError("tdt_selection_timing.csv needs 'Final_time' (or a column containing 'final' and 'time').")
#
# # ------------------ BUILD TABLES ------------
# chunk_sub = (
#     df1_chunk[[left_key, "TotalTimeCompressed"]]
#     .rename(columns={"TotalTimeCompressed": "Chunked_CompressOnly_s"})
#     .drop_duplicates(subset=[left_key])
# )
#
# std_sub = (
#     df1_std[[left_key, "TotalTimeCompressed"]]
#     .rename(columns={"TotalTimeCompressed": "Standard_CompressOnly_s"})
#     .drop_duplicates(subset=[left_key])
# )
#
# timing_sub = df2[[time_key, final_time_col_df2]].drop_duplicates(subset=[time_key])
#
# # Merge: chunk ⨝ timing (for after-clustering)
# df_ct = chunk_sub.merge(timing_sub, left_on=left_key, right_on=time_key, how="inner")
# if time_key != left_key and time_key in df_ct.columns:
#     df_ct = df_ct.drop(columns=[time_key])
#
# # Convert to numeric and seconds
# df_ct["Chunked_CompressOnly_s"] = pd.to_numeric(df_ct["Chunked_CompressOnly_s"], errors="coerce")
# df_ct[final_time_col_df2]       = pd.to_numeric(df_ct[final_time_col_df2], errors="coerce")
# t_final_s = df_ct[final_time_col_df2] / 1000.0 if is_ms_colname(final_time_col_df2) else df_ct[final_time_col_df2]
# df_ct["Chunked_AfterClustering_s"] = df_ct["Chunked_CompressOnly_s"] + t_final_s
# df_ct["Clustering_Time_Component_s"] = t_final_s
#
# # Merge in Standard times (inner across all three so we compare same datasets)
# df_final = df_ct.merge(std_sub, on=left_key, how="inner")
# if df_final.empty:
#     raise ValueError("Inner join produced no rows across chunked, timing, and standard. "
#                      "Check dataset-name alignment across files.")
#
# # ------------------ OUTPUT CSV --------------
# cols_out = [
#     left_key,
#     "Standard_CompressOnly_s",
#     "Chunked_CompressOnly_s",
#     "Clustering_Time_Component_s",
#     "Chunked_AfterClustering_s",
# ]
# df_final_out = df_final[cols_out].copy()
#
# # Optional: overhead metrics
# df_final_out["Overhead_vs_ChunkedOnly_%"] = (
#     100.0 * (df_final_out["Chunked_AfterClustering_s"] - df_final_out["Chunked_CompressOnly_s"])
#     / df_final_out["Chunked_CompressOnly_s"]
# )
#
# # ------------------ PLOT --------------------
# labels = df_final_out[left_key].astype(str).values
# order = np.argsort(labels)
# labels_sorted   = labels[order]
# std_time        = df_final_out["Standard_CompressOnly_s"].values[order]
# chunk_before    = df_final_out["Chunked_CompressOnly_s"].values[order]
# chunk_after     = df_final_out["Chunked_AfterClustering_s"].values[order]
#
# plt.figure(figsize=(14, 7))
# x = np.arange(len(labels_sorted))
# plt.plot(x, std_time,     label="Standard (compression only)")
# plt.plot(x, chunk_before, label="Chunked_TDT_Parallel (compression only)")
# plt.plot(x, chunk_after,  label="Chunked_TDT_Parallel (after clustering)")
# plt.title("Time by Dataset")
# plt.xlabel(left_key)
# plt.ylabel("Seconds")
# plt.xticks(x, labels_sorted, rotation=70, ha="right")
# plt.legend()
# plt.tight_layout()
#
# plot_path = out_dir / "time_standard_vs_chunked_before_after.png"
# csv_out   = out_dir / "time_standard_vs_chunked_before_after.csv"
# plt.savefig(plot_path, dpi=160)
# df_final_out.to_csv(csv_out, index=False)
#
# print("Saved plot to:", plot_path)
# print("Saved table to:", csv_out)
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
from io import StringIO
import re

# === Match Overleaf font and style ===
mpl.rcParams.update({
    "text.usetex": False,  # set True only if you want full LaTeX rendering
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,     # embed TrueType fonts (Overleaf friendly)
    "ps.fonttype": 42,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.01,
})

# ------------------ PATHS ------------------
csv1_path   = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\zstd\zstd.csv")
timing_path = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\time\tdt_selection_timing.csv")
out_dir     = Path(r"C:\Users\jamalids\Downloads\figs\6-sep\Sep 6\plot")
out_dir.mkdir(parents=True, exist_ok=True)

# ------------------ META LIST (D1..D41) -----------------
meta_txt = """ID,Application,Type,Size,Entropy,Domain
D1,astro-mhd,D,548M,0.97,HPC
D2,rsim,S,94M,18.5,HPC
D3,turbulence,S,67M,23.73,HPC
D4,wave,S,537M,25.27,HPC
D5,num-brain,D,142M,23.97,HPC
D6,num-control,D,160M,24.14,HPC
D7,astro-pt,D,671M,26.32,HPC
D8,msg-bt,D,266M,23.67,HPC
D9,citytemp,S,12M,9.43,TS
D10,wesad-chest,D,272M,13.85,TS
D11,solar-wind,S,424M,14.06,TS
D12,hdr-night,S,537M,9.03,OBS
D13,hdr-palermo,S,843M,9.34,OBS
D14,hst-wfc3-ir,S,24M,15.04,OBS
D15,hst-wfc3-uvis,S,109M,15.61,OBS
D16,acs-wht,S,225M,20.13,OBS
D17,spitzer-irac,S,165M,20.54,OBS
D18,g24-78-usb,S,1.3G,26.02,OBS
D19,jws-mirimage,S,169M,23.16,OBS
D20,tpcxBB-store,D,790M,16.73,DB
D21,tpcxBB-web,D,987M,17.64,DB
D22,tpcH-order,D,120M,23.4,DB
D23,tpcDS-catalog,S,173M,17.34,DB
D24,tpcDS-store,S,277M,15.17,DB
D25,tpcDS-web,S,86M,17.33,DB
D26,Llama [38],H,48G,4.88,ML
D27,bitcoin_f_f_tw,D,2.129993,11.391195,TS
D28,cms1_tw,D,1.76167,13.350709,TS
D29,cms9_tw,D,1.422529,7.333079,TS
D30,gov30_tw,D,1.347008,3.418913,TS
D31,gov40_tw,D,1.309226,1.230159,TS
D32,medicare1_tw,D,1.741656,13.628731,TS
D33,medicare9_tw,D,1.425268,7.486938,TS
D34,neon_bio_temp_c_tw,D,1.416523,10.695901,TS
D35,neon_pm10_dust_tw,D,1.500757,5.874703,TS
D36,nyc29_tw,D,3.005434,14.594199,TS
D37,poi_lat_tw,D,3.151327,15.833522,TS
D38,poi_lon_tw,D,3.196602,16.261003,TS
D39,stocks_de_tw,D,1.560572,11.543539,TS
D40,stocks_uk_tw,D,1.629977,12.187972,TS
D41,stocks_usa_c_tw,D,1.550088,10.249688,TS
"""
meta = pd.read_csv(StringIO(meta_txt))

# ------------------ LOAD --------------------
df1_all = pd.read_csv(csv1_path)
df2     = pd.read_csv(timing_path)

# ------------------ HELPERS -----------------
def pick_dataset_col(df, prefs=("Dataset", "DatasetName", "File", "FileName", "Name")):
    for p in prefs:
        if p in df.columns:
            return p
    cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("dataset", "file", "name"))]
    return cands[0] if cands else None

def find_final_time_col(df):
    if "Final_time" in df.columns:
        return "Final_time"
    for c in df.columns:
        cl = str(c).lower()
        if "final" in cl and "time" in cl:
            return c
    return None

def is_ms_colname(name: str) -> bool:
    return "ms" in (name or "").lower()

def canonical(name: str) -> str:
    s = str(name).strip()
    s = re.sub(r"\.(csv|tsv|txt|bin|gz|bz2|lz4|zst)$", "", s, flags=re.I)
    s = re.sub(r"\s*\((?:32|64)(?:-?bit)?\)\s*$", "", s, flags=re.I)
    s = re.sub(r"[_\-]?(?:fp)?(?:f)?(?:32|64)$", "", s, flags=re.I)
    s = re.sub(r"[_\-]?(?:fp32|fp64|f32|f64)$", "", s, flags=re.I)
    s = s.replace("\\", "/").split("/")[-1]
    s = s.replace("_", "-").replace(" ", "-")
    s = re.sub(r"-+", "-", s)
    return s.lower()

# ------------------ DETECT KEYS -------------
left_key  = pick_dataset_col(df1_all)
time_key  = pick_dataset_col(df2)
final_time_col_df2 = find_final_time_col(df2)
if not left_key or not time_key or not final_time_col_df2:
    raise ValueError("Missing dataset key(s) or Final_time column.")

# Canonicalize keys
df1_all[left_key] = df1_all[left_key].map(canonical)
df2[time_key]     = df2[time_key].map(canonical)
meta["canon"]     = meta["Application"].map(canonical)

# ------------------ RUNTYPE SPLIT -----------
run_col = next((c for c in df1_all.columns if "runtype" in c.lower()), None)
run_norm = df1_all[run_col].astype(str).str.lower().str.replace(r"[\s\-_()]", "", regex=True)
mask_chunk    = run_norm.eq("chunkedtdtparallel")
mask_standard = run_norm.eq("standardnonblocking") | (
    run_norm.str.contains("standard") & run_norm.str.contains("nonblocking")
)

df1_chunk = df1_all[mask_chunk].copy()
df1_std   = df1_all[mask_standard].copy()

# ------------------ SUBSETS -----------------
chunk_sub = df1_chunk[[left_key, "TotalTimeCompressed"]].rename(
    columns={left_key:"canon", "TotalTimeCompressed":"Chunked_CompressOnly_s"}).drop_duplicates("canon")
std_sub   = df1_std[[left_key, "TotalTimeCompressed"]].rename(
    columns={left_key:"canon", "TotalTimeCompressed":"Standard_CompressOnly_s"}).drop_duplicates("canon")
timing_sub= df2[[time_key, final_time_col_df2]].rename(columns={time_key:"canon"}).drop_duplicates("canon")

# Merge: chunk ⨝ timing
df_ct = chunk_sub.merge(timing_sub, on="canon", how="inner")

# Convert units & compute after-clustering
df_ct["Chunked_CompressOnly_s"] = pd.to_numeric(df_ct["Chunked_CompressOnly_s"], errors="coerce")
df_ct[final_time_col_df2]       = pd.to_numeric(df_ct[final_time_col_df2], errors="coerce")
t_final_s = df_ct[final_time_col_df2] / 1000.0 if is_ms_colname(final_time_col_df2) else df_ct[final_time_col_df2]
df_ct["Clustering_Time_Component_s"] = t_final_s
df_ct["Chunked_AfterClustering_s"]   = df_ct["Chunked_CompressOnly_s"] + t_final_s

# Merge in Standard
df_final = df_ct.merge(std_sub, on="canon", how="inner")
APP2ID = dict(zip(meta["canon"], meta["ID"]))
df_final = df_final[df_final["canon"].isin(meta["canon"])].copy()
df_final["ID"] = df_final["canon"].map(APP2ID)

# ------------------ ORDER ------------------
present_ids = [i for i in meta["ID"] if i in set(df_final["ID"].dropna())]
value_cols = ["Standard_CompressOnly_s", "Chunked_CompressOnly_s", "Chunked_AfterClustering_s"]
df_final = df_final.dropna(subset=value_cols, how="all")
df_final = df_final.set_index("ID").loc[present_ids].reset_index()

# ------------------ OUTPUTS -----------------
cols_out = ["ID", "Standard_CompressOnly_s",
            "Chunked_CompressOnly_s", "Clustering_Time_Component_s",
            "Chunked_AfterClustering_s"]
csv_out = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.csv"
df_final[cols_out].to_csv(csv_out, index=False)
print(f"Saved table to: {csv_out}")

# Plot (x-axis = present IDs only) → PDF
labels_sorted = df_final["ID"].values
std_time      = df_final["Standard_CompressOnly_s"].values
chunk_before  = df_final["Chunked_CompressOnly_s"].values
chunk_after   = df_final["Chunked_AfterClustering_s"].values

plt.figure(figsize=(6.5, 3))  # fits VLDB column
x = np.arange(len(labels_sorted))
plt.plot(x, std_time,     label="Standard")
plt.plot(x, chunk_before, label="TDT(without clustering)")
plt.plot(x, chunk_after,  label="TDT( with clustering)")
#plt.xlabel("Dataset ID")
#plt.ylabel("Time (s)")
#plt.xticks(x, labels_sorted, rotation=0)
plt.yscale("log")
plt.ylabel("Time (s, log scale)")
plt.xticks(x, labels_sorted, rotation=90, ha="center")

plt.legend(frameon=False)
plt.tight_layout()

plot_path = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.pdf"
plot_path1 = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.png"
plt.savefig(plot_path, format="pdf")
plt.savefig(plot_path1, format="png")
print(f"Saved plot to: {plot_path}")
