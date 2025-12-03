#
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import matplotlib as mpl
# from pathlib import Path
# from io import StringIO
# import re
#
# # === Match Overleaf font and style ===
# mpl.rcParams.update({
#     "text.usetex": False,  # set True only if you want full LaTeX rendering
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 11,
#     "axes.labelsize": 10,
#     "xtick.labelsize": 10,
#     "ytick.labelsize": 10,
#     "legend.fontsize": 10,
#     "pdf.fonttype": 42,     # embed TrueType fonts (Overleaf friendly)
#     "ps.fonttype": 42,
#     "savefig.bbox": "tight",
#     "savefig.pad_inches": 0.01,
# })
#
# # ------------------ PATHS ------------------
# csv1_path   = Path("/home/jamalids/Documents/Sep 6/all/zstd.csv")
# timing_path = Path("/home/jamalids/Documents/Sep 6/time/tdt_selection_timing.csv")
# out_dir     = Path("/home/jamalids/Documents/Sep 6/time/plot")
# out_dir.mkdir(parents=True, exist_ok=True)
#
#
# # ------------------ META LIST (from CSV) ------------------
# # Point this to your DatasetId.csv
# meta_csv_path = Path("/home/jamalids/Documents/Sep 6/DatasetId.csv")
#
# # Load CSV
# meta = pd.read_csv(meta_csv_path)
#
# # Pick the column that holds the dataset/application names to canonicalize
# def pick_meta_name_col(df, prefs=( "DatasetName", "Name")):
#     for p in prefs:
#         if p in df.columns:
#             return p
#     # fallback: any column that looks like a name
#     cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("app", "dataset", "name"))]
#     if not cands:
#         raise ValueError(
#             "Could not find a name column in meta CSV. Expected one of: Application, DatasetName, Name."
#         )
#     return cands[0]
#
# meta_name_col = pick_meta_name_col(meta)
#
# # Ensure we have ID for ordering/mapping (your CSV should already have this)
# if "ID" not in meta.columns:
#     # create a fallback ID if missing (D1..D_N), but your file likely has ID already
#     meta = meta.copy()
#     meta["ID"] = [f"D{i+1}" for i in range(len(meta))]
#
# # Canonicalize the chosen name column (same canonical() you defined earlier)
# #meta["canon"] = meta[meta_name_col].map(canonical)
#
# # ------------------ LOAD --------------------
# df1_all = pd.read_csv(csv1_path)
# df2     = pd.read_csv(timing_path)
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
# def canonical(name: str) -> str:
#     s = str(name).strip()
#     s = re.sub(r"\.(csv|tsv|txt|bin|gz|bz2|lz4|zst)$", "", s, flags=re.I)
#     s = re.sub(r"\s*\((?:32|64)(?:-?bit)?\)\s*$", "", s, flags=re.I)
#     s = re.sub(r"[_\-]?(?:fp)?(?:f)?(?:32|64)$", "", s, flags=re.I)
#     s = re.sub(r"[_\-]?(?:fp32|fp64|f32|f64)$", "", s, flags=re.I)
#     s = s.replace("\\", "/").split("/")[-1]
#     s = s.replace("_", "-").replace(" ", "-")
#     s = re.sub(r"-+", "-", s)
#     return s.lower()
#
# # ------------------ DETECT KEYS -------------
# left_key  = pick_dataset_col(df1_all)
# time_key  = pick_dataset_col(df2)
# final_time_col_df2 = find_final_time_col(df2)
# if not left_key or not time_key or not final_time_col_df2:
#     raise ValueError("Missing dataset key(s) or Final_time column.")
#
# # Canonicalize keys
# df1_all[left_key] = df1_all[left_key].map(canonical)
# df2[time_key]     = df2[time_key].map(canonical)
# meta["canon"]     = meta["DatasetName"].map(canonical)
#
# # ------------------ RUNTYPE SPLIT -----------
# run_col = next((c for c in df1_all.columns if "runtype" in c.lower()), None)
# run_norm = df1_all[run_col].astype(str).str.lower().str.replace(r"[\s\-_()]", "", regex=True)
# mask_chunk    = run_norm.eq("chunkedtdtparallel")
# mask_standard = run_norm.eq("standardnonblocking") | (
#     run_norm.str.contains("standard") & run_norm.str.contains("nonblocking")
# )
#
# df1_chunk = df1_all[mask_chunk].copy()
# df1_std   = df1_all[mask_standard].copy()
#
# # ------------------ SUBSETS -----------------
# chunk_sub = df1_chunk[[left_key, "TotalTimeCompressed"]].rename(
#     columns={left_key:"canon", "TotalTimeCompressed":"Chunked_CompressOnly_s"}).drop_duplicates("canon")
# std_sub   = df1_std[[left_key, "TotalTimeCompressed"]].rename(
#     columns={left_key:"canon", "TotalTimeCompressed":"Standard_CompressOnly_s"}).drop_duplicates("canon")
# timing_sub= df2[[time_key, final_time_col_df2]].rename(columns={time_key:"canon"}).drop_duplicates("canon")
#
# # Merge: chunk ⨝ timing
# df_ct = chunk_sub.merge(timing_sub, on="canon", how="inner")
#
# # Convert units & compute after-clustering
# df_ct["Chunked_CompressOnly_s"] = pd.to_numeric(df_ct["Chunked_CompressOnly_s"], errors="coerce")
# df_ct[final_time_col_df2]       = pd.to_numeric(df_ct[final_time_col_df2], errors="coerce")
# t_final_s = df_ct[final_time_col_df2] / 1000.0 if is_ms_colname(final_time_col_df2) else df_ct[final_time_col_df2]
# df_ct["Clustering_Time_Component_s"] = t_final_s
# df_ct["Chunked_AfterClustering_s"]   = df_ct["Chunked_CompressOnly_s"] + t_final_s
#
# # Merge in Standard
# df_final = df_ct.merge(std_sub, on="canon", how="inner")
# APP2ID = dict(zip(meta["canon"], meta["ID"]))
# df_final = df_final[df_final["canon"].isin(meta["canon"])].copy()
# df_final["ID"] = df_final["canon"].map(APP2ID)
#
# # ------------------ ORDER ------------------
# present_ids = [i for i in meta["ID"] if i in set(df_final["ID"].dropna())]
# value_cols = ["Standard_CompressOnly_s", "Chunked_CompressOnly_s", "Chunked_AfterClustering_s"]
# df_final = df_final.dropna(subset=value_cols, how="all")
# df_final = df_final.set_index("ID").loc[present_ids].reset_index()
#
# # ------------------ OUTPUTS -----------------
# cols_out = ["ID", "Standard_CompressOnly_s",
#             "Chunked_CompressOnly_s", "Clustering_Time_Component_s",
#             "Chunked_AfterClustering_s"]
# csv_out = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.csv"
# df_final[cols_out].to_csv(csv_out, index=False)
# print(f"Saved table to: {csv_out}")
#
# # Plot (x-axis = present IDs only) → PDF
# labels_sorted = df_final["ID"].values
# std_time      = df_final["Standard_CompressOnly_s"].values
# chunk_before  = df_final["Chunked_CompressOnly_s"].values
# chunk_after   = df_final["Chunked_AfterClustering_s"].values
#
# plt.figure(figsize=(6.5, 3))  # fits VLDB column
# x = np.arange(len(labels_sorted))
#
# # plt.plot(x, std_time,     label="Standard zstd")
# # plt.plot(x, chunk_before, label="TDT +zstd (Static Mode)")
# # plt.plot(x, chunk_after,  label="TDT+ zstd(Dynamic Mode )")
#
# #plt.xlabel("Dataset ID")
# #plt.ylabel("Time (s)")
# #plt.xticks(x, labels_sorted, rotation=0)
#
# # --- replace your three plt.plot(...) lines with these ---
# plt.plot(x, std_time,     label="Zstd",           color="#2ca02c", linewidth=1.6)  # green
# plt.plot(x, chunk_before, label="TDT+Zstd (Static Mode)",  color="#1f77b4", linewidth=1.6)  # blue
# plt.plot(x, chunk_after,  label="TDT+Zstd (Dynamic Mode)", color="#ff7f0e", linewidth=1.8)  # orange
#
# # (optional niceties)
# plt.ylabel("Time (s)")  # short unit
# plt.legend(frameon=False, ncol=3)  # single row if space allows
#
#
# plt.yscale("log")
# plt.ylabel("Time (second)")
# plt.xticks(x, labels_sorted, rotation=90, ha="center")
#
# plt.legend(frameon=False)
# #plt.legend(loc='upper right', frameon=False)
# plt.tight_layout()
#
# plot_path = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.pdf"
# plot_path1 = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.png"
# plt.savefig(plot_path, format="pdf")
# plt.savefig(plot_path1, format="png")
# print(f"Saved plot to: {plot_path}")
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
csv1_path   = Path("/home/jamalids/Documents/Sep 6/all/zstd.csv")
timing_path = Path("/home/jamalids/Documents/Sep 6/time/tdt_selection_timing.csv")
out_dir     = Path("/home/jamalids/Documents/Sep 6/time/plot")
out_dir.mkdir(parents=True, exist_ok=True)

# ------------------ META LIST (from CSV) ------------------
# Point this to your DatasetId.csv
meta_csv_path = Path("/home/jamalids/Documents/Sep 6/DatasetId.csv")

# Load CSV
meta = pd.read_csv(meta_csv_path)

# Pick the column that holds the dataset/application names to canonicalize
def pick_meta_name_col(df, prefs=("DatasetName", "Name")):
    for p in prefs:
        if p in df.columns:
            return p
    # fallback: any column that looks like a name
    cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("app", "dataset", "name"))]
    if not cands:
        raise ValueError(
            "Could not find a name column in meta CSV. Expected one of: Application, DatasetName, Name."
        )
    return cands[0]

meta_name_col = pick_meta_name_col(meta)

# Ensure we have ID for ordering/mapping (your CSV should already have this)
if "ID" not in meta.columns:
    # create a fallback ID if missing (D1..D_N), but your file likely has ID already
    meta = meta.copy()
    meta["ID"] = [f"D{i+1}" for i in range(len(meta))]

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
meta["canon"]     = meta["DatasetName"].map(canonical)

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

# ------------------ PLOT -----------------
labels_sorted = df_final["ID"].values
std_time      = df_final["Standard_CompressOnly_s"].values
chunk_before  = df_final["Chunked_CompressOnly_s"].values
chunk_after   = df_final["Chunked_AfterClustering_s"].values

plt.figure(figsize=(6.5, 3))  # fits VLDB column
x = np.arange(len(labels_sorted))

# Lines
plt.plot(x, std_time,     label="Zstd",                       color="#2ca02c", linewidth=1.6)  # green
plt.plot(x, chunk_before, label="TDT+Zstd (Static Mode)",     color="#1f77b4", linewidth=1.6)  # blue
plt.plot(x, chunk_after,  label="TDT+Zstd (Dynamic Mode)",    color="#ff7f0e", linewidth=1.8)  # orange

# Horizontal legend at the top (centered), single row
ax = plt.gca()
ax.legend(
    loc="upper center",
    bbox_to_anchor=(0.5, 0.98),  # inside the axes (0–1 coords); tweak to 0.96/0.94 if needed
    ncol=3,
    frameon=False,
    columnspacing=1.2,
    handlelength=2.2,
)

# Standard tight_layout now (no rect needed since legend is inside)
plt.tight_layout()


plt.yscale("log")
plt.ylabel("Time (s)")
plt.xticks(x, labels_sorted, rotation=90, ha="center")

# Reserve space for top legend
plt.tight_layout(rect=(0, 0, 1, 0.92))

plot_path = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.pdf"
plot_path1 = out_dir / "time_standard_vs_chunked_PRESENT_ONLY.png"
plt.savefig(plot_path, format="pdf")
plt.savefig(plot_path1, format="png")
print(f"Saved plot to: {plot_path}")
print(f"Saved plot to: {plot_path1}")
