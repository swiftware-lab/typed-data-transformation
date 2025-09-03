# # -*- coding: utf-8 -*-
# # BEFORE (Chunked):  CompressionThroughput from csv1 (RunType = Chunked_TDT_Parallel)
# # AFTER  (Chunked):  (CompressedSize from csv1) / (TotalTimeCompressed from csv1 + Final_time from csv2)
# # STANDARD line:     CompressionThroughput from csv1 (RunType = Standard(Non-blocking))
#
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# from pathlib import Path
#
# # ------------------ INPUTS ------------------
# csv1_path = Path("/home/jamalids/Documents/level3/zstd_level3.csv")
# csv2_path = Path("/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/tdt_selection_timing.csv")
# out_dir = csv2_path.parent
#
# # ------------------ LOAD --------------------
# df1_all = pd.read_csv(csv1_path)
# df2      = pd.read_csv(csv2_path)
#
# # ------------------ DETECT DATASET KEYS -----
# def pick_dataset_col(df, prefs=("Dataset", "DatasetName", "File", "FileName", "Name")):
#     for p in prefs:
#         if p in df.columns:
#             return p
#     cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("dataset", "file", "name"))]
#     return cands[0] if cands else None
#
# left_key  = pick_dataset_col(df1_all)
# right_key = pick_dataset_col(df2)
# if left_key is None or right_key is None:
#     raise ValueError(f"Missing dataset-like key.\n"
#                      f"df1 cols: {list(df1_all.columns)}\n"
#                      f"df2 cols: {list(df2.columns)}")
#
# # ------------------ FIND RUNTYPE COLUMN -----
# run_col = next((c for c in df1_all.columns if "runtype" in c.lower()), None)
# if run_col is None:
#     raise ValueError("csv1 must have a 'RunType' column (any casing). Found: " + ", ".join(map(str, df1_all.columns)))
#
# # Normalize runtype (remove spaces, dashes, underscores, parentheses)
# run_norm = df1_all[run_col].astype(str).str.lower().str.replace(r"[\s\-_()]", "", regex=True)
#
# # Masks
# mask_chunk    = run_norm.eq("chunkedtdtparallel")
# mask_standard = run_norm.eq("standardnonblocking") | (
#     run_norm.str.contains("standard") & run_norm.str.contains("nonblocking")
# )
#
# df1_chunk = df1_all[mask_chunk].copy()
# df1_std   = df1_all[mask_standard].copy()
#
# if df1_chunk.empty:
#     raise ValueError("No rows in csv1 with RunType=Chunked_TDT_Parallel.")
# if df1_std.empty:
#     print("Warning: No rows in csv1 with RunType=Standard(Non-blocking). The 'Standard' line will be empty.")
#
# # ------------------ REQUIRED COLUMNS (csv1) --
# # Common names for compressed size in csv1
# def find_compressed_size_col(df):
#     exacts = ["CompressedSize(B)", "CompressedSize", "CompressedBytes", "Compressed_Bytes"]
#     for e in exacts:
#         if e in df.columns:
#             return e
#     for c in df.columns:
#         cl = c.lower()
#         if "compress" in cl and any(tok in cl for tok in ["size", "byte", "(b)"]):
#             return c
#     return None
#
# # Check chunked subset has needed cols
# if "CompressionThroughput" not in df1_chunk.columns:
#     raise ValueError("csv1 (chunked subset) must contain 'CompressionThroughput'.")
# if "TotalTimeCompressed" not in df1_chunk.columns:
#     raise ValueError("csv1 (chunked subset) must contain 'TotalTimeCompressed'.")
# compressed_size_col = find_compressed_size_col(df1_chunk)
# if compressed_size_col is None:
#     raise ValueError("csv1 (chunked subset) must contain a compressed size column (e.g., 'CompressedSize(B)').")
#
# # Standard throughput column
# if not df1_std.empty and "CompressionThroughput" not in df1_std.columns:
#     raise ValueError("csv1 (standard subset) must contain 'CompressionThroughput'.")
#
# # ------------------ REQUIRED COLUMNS (csv2) --
# final_time_col_df2 = "Final_time" if "Final_time" in df2.columns else \
#     next((c for c in df2.columns if "final" in c.lower() and "time" in c.lower()), None)
# if final_time_col_df2 is None:
#     raise ValueError("csv2 must contain 'Final_time' (or a column containing both 'final' and 'time').")
#
# # ------------------ NORMALIZE KEYS ----------
# for _df, key in ((df1_chunk, left_key), (df1_std, left_key), (df2, right_key)):
#     _df[key] = _df[key].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
#
# # ------------------ BUILD CHUNKED FRAME -----
# df1_chunk_sub = df1_chunk[[left_key, "CompressionThroughput", "TotalTimeCompressed", compressed_size_col]].rename(
#     columns={
#         "CompressionThroughput": "CompressionThroughput_Chunked",
#         "TotalTimeCompressed":   "TotalTimeCompressed",
#         compressed_size_col:     "CompressedSize"
#     }
# )
#
# df2_right = df2[[right_key, final_time_col_df2]].drop_duplicates(subset=[right_key])
#
# # Merge chunked with df2 to get Final_time
# df_chunk = df1_chunk_sub.merge(df2_right, left_on=left_key, right_on=right_key, how="left", suffixes=("", "_df2"))
# if right_key != left_key and right_key in df_chunk.columns:
#     df_chunk = df_chunk.drop(columns=[right_key])
#
# # Numeric + units
# for c in ("CompressionThroughput_Chunked", "TotalTimeCompressed", "CompressedSize", final_time_col_df2):
#     df_chunk[c] = pd.to_numeric(df_chunk[c], errors="coerce")
#
# def is_ms(name: str) -> bool:
#     return "ms" in (name or "").lower()
#
# t_comp_s  = df_chunk["TotalTimeCompressed"]                    # assume already seconds
# t_final_s = df_chunk[final_time_col_df2] / 1000.0 if is_ms(final_time_col_df2) else df_chunk[final_time_col_df2]
# t_after_s = t_comp_s + t_final_s
#
# # Throughputs (Chunked)
# throughput_before_chunked = df_chunk["CompressionThroughput_Chunked"]
# throughput_after_chunked  = (df_chunk["CompressedSize"] / t_after_s).replace([np.inf, -np.inf], np.nan)
#
# df_chunk["Throughput_Before_Chunked"] = throughput_before_chunked
# df_chunk["Throughput_After_Chunked"]  = throughput_after_chunked
#
# # ------------------ STANDARD LINE -----------
# if not df1_std.empty:
#     df_std = (
#         df1_std[[left_key, "CompressionThroughput"]]
#         .rename(columns={"CompressionThroughput": "CompressionThroughput_Standard"})
#         .drop_duplicates(subset=[left_key])
#     )
# else:
#     df_std = pd.DataFrame(columns=[left_key, "CompressionThroughput_Standard"])
#
# # ------------------ COMBINE (outer) ---------
# df_final = pd.merge(df_chunk[[left_key, "Throughput_Before_Chunked", "Throughput_After_Chunked"]],
#                     df_std, on=left_key, how="outer")
#
# # ------------------ PLOT --------------------
# labels = df_final[left_key].astype(str).values
# order = np.argsort(labels)
# labels_sorted = labels[order]
# before_sorted  = df_final["Throughput_Before_Chunked"].values[order]
# after_sorted   = df_final["Throughput_After_Chunked"].values[order]
# standard_sorted= df_final["CompressionThroughput_Standard"].values[order]
#
# plt.figure(figsize=(14, 7))
# x = np.arange(len(labels_sorted))
# plt.plot(x, before_sorted,   label="CompressionThroughput (Chunked_TDT_Parallel)")
# plt.plot(x, after_sorted,    label="After (+ Final_time) = CompressedSize / (TotalTime + Final_time)")
# plt.plot(x, standard_sorted, label="CompressionThroughput (Standard Non-blocking)")
# plt.title("Compression Throughput by Dataset (native units)")
# plt.xlabel(left_key)
# plt.ylabel("Throughput (native units from csv1)")
# plt.xticks(x, labels_sorted, rotation=70, ha="right")
# plt.legend()
# plt.tight_layout()
#
# plot_path = out_dir / "throughput_by_dataset_3lines.png"
# csv_out   = out_dir / "throughput_by_dataset_3lines.csv"
# plt.savefig(plot_path)
#
# # Save combined table
# df_final.to_csv(csv_out, index=False)
#
# print("Saved plot to:", plot_path)
# print("Saved table to:", csv_out)
# print("Columns used:", {
#     "left_key(df1)": left_key,
#     "right_key(df2)": right_key,
#     "Final_time (csv2)": final_time_col_df2,
#     "CompressedSize (csv1)": compressed_size_col
# })


# -*- coding: utf-8 -*-
# THREE LINES:
# 1) Chunked BEFORE: CompressionThroughput (csv1, RunType=Chunked_TDT_Parallel)
# 2) Chunked AFTER : CompressedSize(csv1) / (TotalTimeCompressed(csv1) + Final_time(csv2))
# 3) STANDARD      : CompressionThroughput (csv1, RunType=Standard(Non-blocking))
# All merges are INNER on dataset name.

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# ------------------ INPUTS ------------------
csv1_path = Path("/home/jamalids/Documents/level3/zstd_level3.csv")
csv2_path = Path("/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/tdt_selection_timing.csv")
out_dir = csv2_path.parent

# ------------------ LOAD --------------------
df1_all = pd.read_csv(csv1_path)
df2     = pd.read_csv(csv2_path)

# ------------------ DETECT DATASET KEYS -----
def pick_dataset_col(df, prefs=("Dataset", "DatasetName", "File", "FileName", "Name")):
    for p in prefs:
        if p in df.columns:
            return p
    cands = [c for c in df.columns if any(tok in str(c).lower() for tok in ("dataset", "file", "name"))]
    return cands[0] if cands else None

left_key  = pick_dataset_col(df1_all)
right_key = pick_dataset_col(df2)
if left_key is None or right_key is None:
    raise ValueError(f"Missing dataset-like key.\n"
                     f"df1 cols: {list(df1_all.columns)}\n"
                     f"df2 cols: {list(df2.columns)}")

# ------------------ FIND RUNTYPE COLUMN -----
run_col = next((c for c in df1_all.columns if "runtype" in c.lower()), None)
if run_col is None:
    raise ValueError("csv1 must have a 'RunType' column (any casing).")

# Normalize runtype tokens
run_norm = df1_all[run_col].astype(str).str.lower().str.replace(r"[\s\-_()]", "", regex=True)
mask_chunk    = run_norm.eq("chunkedtdtparallel")
mask_standard = run_norm.eq("standardnonblocking") | (
    run_norm.str.contains("standard") & run_norm.str.contains("nonblocking")
)

df1_chunk = df1_all[mask_chunk].copy()
df1_std   = df1_all[mask_standard].copy()
if df1_chunk.empty:
    raise ValueError("No rows with RunType=Chunked_TDT_Parallel.")
if df1_std.empty:
    print("Warning: no rows with RunType=Standard(Non-blocking). Inner join will drop all if no overlap.")

# ------------------ REQUIRED COLUMNS (csv1) --
def find_compressed_size_col(df):
    for e in ["CompressedSize(B)", "CompressedSize", "CompressedBytes", "Compressed_Bytes"]:
        if e in df.columns:
            return e
    for c in df.columns:
        cl = c.lower()
        if "compress" in cl and any(tok in cl for tok in ["size", "byte", "(b)"]):
            return c
    return None

for req in ["CompressionThroughput", "TotalTimeCompressed"]:
    if req not in df1_chunk.columns:
        raise ValueError(f"csv1 (chunked) missing '{req}'.")

compressed_size_col = find_compressed_size_col(df1_chunk)
if compressed_size_col is None:
    raise ValueError("csv1 (chunked) needs a compressed size column (e.g., 'CompressedSize(B)').")

if not df1_std.empty and "CompressionThroughput" not in df1_std.columns:
    raise ValueError("csv1 (standard) missing 'CompressionThroughput'.")

# ------------------ REQUIRED COLUMNS (csv2) --
final_time_col_df2 = "Final_time" if "Final_time" in df2.columns else \
    next((c for c in df2.columns if "final" in c.lower() and "time" in c.lower()), None)
if final_time_col_df2 is None:
    raise ValueError("csv2 needs 'Final_time' (or a column containing 'final' and 'time').")

# ------------------ NORMALIZE KEYS ----------
for _df, key in ((df1_chunk, left_key), (df1_std, left_key), (df2, right_key)):
    _df[key] = _df[key].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)

# ------------------ CHUNKED ⨝ csv2 (INNER) --
df1_chunk_sub = df1_chunk[[left_key, "CompressionThroughput", "TotalTimeCompressed", compressed_size_col]].rename(
    columns={
        "CompressionThroughput": "CompressionThroughput_Chunked",
        compressed_size_col:     "CompressedSize"
    }
)
df2_right = df2[[right_key, final_time_col_df2]].drop_duplicates(subset=[right_key])

# INNER join on dataset name
df_chunk = df1_chunk_sub.merge(df2_right, left_on=left_key, right_on=right_key, how="inner", suffixes=("", "_df2"))
if right_key != left_key and right_key in df_chunk.columns:
    df_chunk = df_chunk.drop(columns=[right_key])

# ------------------ STANDARD subset ---------
df_std = (
    df1_std[[left_key, "CompressionThroughput"]]
    .rename(columns={"CompressionThroughput": "CompressionThroughput_Standard"})
    .drop_duplicates(subset=[left_key])
)

# ------------------ INNER: Chunked ⨝ Standard
df_final = pd.merge(
    df_chunk[[left_key, "CompressionThroughput_Chunked", "CompressedSize", "TotalTimeCompressed", final_time_col_df2]],
    df_std,
    on=left_key,
    how="inner"
)

if df_final.empty:
    raise ValueError("Inner join on dataset name produced no rows. "
                     "No dataset appears in both (Chunked ∩ Standard) and in csv2.")

# ------------------ NUMERIC & UNITS ---------
for c in ["CompressionThroughput_Chunked", "CompressionThroughput_Standard",
          "CompressedSize", "TotalTimeCompressed", final_time_col_df2]:
    df_final[c] = pd.to_numeric(df_final[c], errors="coerce")

def is_ms(name: str) -> bool:
    return "ms" in (name or "").lower()

t_comp_s  = df_final["TotalTimeCompressed"]                  # assumed seconds already
t_final_s = df_final[final_time_col_df2] / 1000.0 if is_ms(final_time_col_df2) else df_final[final_time_col_df2]
t_after_s = t_comp_s + t_final_s

# Throughputs
throughput_before_chunked = df_final["CompressionThroughput_Chunked"]
throughput_after_chunked  = (df_final["CompressedSize"] / t_after_s).replace([np.inf, -np.inf], np.nan)
throughput_standard       = df_final["CompressionThroughput_Standard"]

df_final["Throughput_Before_Chunked"] = throughput_before_chunked
df_final["Throughput_After_Chunked"]  = throughput_after_chunked

# ------------------ PLOT --------------------
labels = df_final[left_key].astype(str).values
order = np.argsort(labels)
labels_sorted   = labels[order]
before_sorted   = throughput_before_chunked.values[order]
after_sorted    = throughput_after_chunked.values[order]
standard_sorted = throughput_standard.values[order]

plt.figure(figsize=(14, 7))
x = np.arange(len(labels_sorted))
plt.plot(x, before_sorted,   label="CompressionThroughput (without clustering)")
plt.plot(x, after_sorted,    label="CompressionThroughput (with Clustering )")
plt.plot(x, standard_sorted, label="CompressionThroughput (Standard )")
plt.title("Compression Throughput by Dataset ")
plt.xlabel(left_key)
plt.ylabel("Throughput ")
plt.xticks(x, labels_sorted, rotation=70, ha="right")
plt.legend()
plt.tight_layout()

plot_path = out_dir / "throughput_by_dataset_3lines_inner.png"
csv_out   = out_dir / "throughput_by_dataset_3lines_inner.csv"
plt.savefig(plot_path)
df_final[[left_key, "Throughput_Before_Chunked", "Throughput_After_Chunked",
          "CompressionThroughput_Standard", "CompressedSize",
          "TotalTimeCompressed", final_time_col_df2]].to_csv(csv_out, index=False)

print("Saved plot to:", plot_path)
print("Saved table to:", csv_out)
