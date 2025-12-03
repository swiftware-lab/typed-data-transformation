#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # headless
import matplotlib.pyplot as plt
import re

# ------------------------------------
# 1) Load & concatenate all CSV files
# ------------------------------------
directories = ['/home/jamalids/Documents/Sep 6/zstd/all-dataset-zstd/all-dataset-zstd']
#directories = ['/home/jamalids/Documents/all-dataset-zstd-avx12']
dataframes = []

for directory_path in directories:
    for file in os.listdir(directory_path):
        if file.endswith('.csv'):
            file_path = os.path.join(directory_path, file)
            try:
                # Many Zstd CSVs are ';'-separated
                df = pd.read_csv(file_path, sep=';')
                df.fillna(0, inplace=True)

                # Ensure DatasetName exists
                if 'DatasetName' not in df.columns and 'dataset' in df.columns:
                    df.rename(columns={'dataset': 'DatasetName'}, inplace=True)
                if 'DatasetName' not in df.columns:
                    df['DatasetName'] = os.path.basename(file_path).replace('.csv', '')

                dataframes.append(df)
            except Exception as e:
                print(f"Error reading {file_path}: {e}")

if not dataframes:
    print("No CSV files were processed. Please check the directories.")
    raise SystemExit(1)

combined_df = pd.concat(dataframes, ignore_index=True)
combined_df.fillna(0, inplace=True)
if 'Index' in combined_df.columns:
    combined_df.drop(columns=['Index'], inplace=True)

print("Columns in combined_df:", combined_df.columns.tolist())

all_data_output_path = '/home/jamalids/Documents/Sep 6/avx/combined_all_data.csv'
combined_df.to_csv(all_data_output_path, index=False)
print(f'Combined CSV with all data saved to {all_data_output_path}')

# ------------------------------------
# 2) Median aggregation
# ------------------------------------
required_cols = [
    'DatasetName', 'Threads', 'RunType', 'BlockSize', 'ConfigString',
    'TotalTimeCompressed', 'TotalTimeDecompressed',
    'CompressionThroughput', 'DecompressionThroughput', 'CompressionRatio'
]
missing_cols = [col for col in required_cols if col not in combined_df.columns]
if missing_cols:
    print("Missing columns in combined_df:", missing_cols)
    raise SystemExit(1)

group_columns = ['DatasetName', 'Threads', 'RunType', 'BlockSize', 'ConfigString']
median_df = combined_df.groupby(group_columns, as_index=False).median(numeric_only=True)

median_output_path = '/home/jamalids/Documents/Sep 6/avx/combined_median_rows.csv'
median_df.to_csv(median_output_path, index=False)
print(f'Combined CSV with median-based values saved to {median_output_path}')

# ------------------------------------
# 3) Pick best rows per (DatasetName, Threads, BlockSize)
#    - take best Chunked_* (by CompressionRatio then CompressionThroughput)
#    - also take Full / Standard(Non-blocking)
# ------------------------------------
def tp_col(fr):
    for c in ('DecompressionThroughput', 'CompressionThroughput', 'Throughput'):
        if c in fr.columns:
            return c
    return None

# selected_pairs = []
#
# for (dataset, threads, blockSize), group in median_df.groupby(['DatasetName', 'Threads', 'BlockSize']):
#     # Prefer chunked types (either naming)
#     decompose_rows = group[group['RunType'].isin(['Chunked_TDT_Parallel', 'Chunk_Decompose_Parallel'])]
#     if not decompose_rows.empty:
#         sorted_decompose = decompose_rows.sort_values(
#             by=['CompressionRatio', 'CompressionThroughput'],
#             ascending=False
#         )
#         chosen_decompose = sorted_decompose.iloc[0]
#         selected_pairs.append(chosen_decompose)
#
#     # Also pick a standard/full row; choose the best by throughput for stability
#     full_rows = group[group['RunType'].isin(['Standard(Non-blocking)', 'Full'])]
#     if not full_rows.empty:
#         # pick by max DecompressionThroughput -> CompressionThroughput -> Throughput
#         def tp_col(fr):
#             for c in ('DecompressionThroughput', 'CompressionThroughput', 'Throughput'):
#                 if c in fr.columns:
#                     return c
#             return None
#         _col = tp_col(full_rows)
#         if _col is not None:
#             corresponding_full = full_rows.loc[full_rows[_col].idxmax()]
#         else:
#             corresponding_full = full_rows.iloc[0]
#         selected_pairs.append(corresponding_full)
selected_pairs = []

for (dataset, threads, blockSize), group in median_df.groupby(['DatasetName', 'Threads', 'BlockSize']):
    # Prefer chunked types (either naming)
    decompose_rows = group[group['RunType'].isin(['Chunked_TDT_Parallel', 'Chunk_Decompose_Parallel'])]
    if not decompose_rows.empty:
        sorted_decompose = decompose_rows.sort_values(
            by=['CompressionRatio', 'CompressionThroughput'],
            ascending=False
        )
        chosen_decompose = sorted_decompose.iloc[0]
        selected_pairs.append(chosen_decompose)

    # Also pick a standard/full row; choose the best by throughput for stability
    full_rows = group[group['RunType'].isin(['Standard(Non-blocking)', 'Full'])]
    if not full_rows.empty:
        _col = tp_col(full_rows)
        if _col is not None:
            corresponding_full = full_rows.loc[full_rows[_col].idxmax()]
        else:
            corresponding_full = full_rows.iloc[0]
        selected_pairs.append(corresponding_full)

    # 🔹 NEW: also keep best Standard_Chunked_parallel for this (dataset, threads, blockSize)
    std_chunk_rows = group[group['RunType'] == 'Standard_Chunked_parallel']
    if not std_chunk_rows.empty:
        _col2 = tp_col(std_chunk_rows)
        if _col2 is not None:
            best_std_chunk = std_chunk_rows.loc[std_chunk_rows[_col2].idxmax()]
        else:
            best_std_chunk = std_chunk_rows.iloc[0]
        selected_pairs.append(best_std_chunk)

selected_df = pd.DataFrame(selected_pairs)

# ------------------------------------
# 4) FINAL LABEL MAPPING
#    Full -> Standard(Non-blocking)
#    Chunked_Decompose_Parallel -> Chunked_TDT_Parallel
#    IMPORTANT: keep an unrounded CR for selection logic (CR_raw)
# ------------------------------------
if 'RunType' in selected_df.columns:
    selected_df['RunType'] = selected_df['RunType'].replace({
        'Full': 'Standard(Non-blocking)',
        'Chunked_Decompose_Parallel': 'Chunked_TDT_Parallel'
    })

# Keep raw (unrounded) CR for tie-break logic; round only for display later
selected_df['CR_raw'] = pd.to_numeric(selected_df['CompressionRatio'], errors='coerce')
# Do NOT overwrite CompressionRatio yet; we'll round right before writing outputs

selected_pairs_out = '/home/jamalids/Documents/Sep 6/avx/selected_pairs.csv'
# For readability in this file, we can include a rounded copy without losing CR_raw
_to_write = selected_df.copy()
_to_write['CompressionRatio'] = _to_write['CR_raw'].round(3)
_to_write.to_csv(selected_pairs_out, index=False)
print(f"Done. CSV with selected pairs saved to {selected_pairs_out}")

# ------------------------------------
# 5) Build final pairs per (Dataset[, tool], Threads)
#    Rule:
#      - bestCR = row with max CR_raw
#      - bestTP = row with max Throughput
#                 preference: DecompressionThroughput -> CompressionThroughput -> Throughput
#      - if abs(bestCR.CR_raw - bestTP.CR_raw) < 0.05: pick bestTP else pick bestCR
#    Then add the matching 'Standard(Non-blocking)' row if present.
#    Matching strategy:
#       * try same Dataset + Threads (and same compression_tool if exists)
#       * if none, fall back to best standard by throughput within Dataset (and tool)
# ------------------------------------
THRESH = 0.05

def choose_tp_column(df):
    for col in ('DecompressionThroughput', 'CompressionThroughput', 'Throughput'):
        if col in df.columns:
            return col
    raise ValueError("No throughput column found (expected one of: DecompressionThroughput, CompressionThroughput, Throughput).")

final_rows = []

# keep only chunked rows after relabeling
chunked_df = selected_df[selected_df['RunType'] == 'Chunked_TDT_Parallel'].copy()

# group keys: DatasetName + Threads (+ compression_tool if available)
group_keys = ['DatasetName', 'Threads']
if 'compression_tool' in chunked_df.columns:
    group_keys.append('compression_tool')

tp_col = choose_tp_column(selected_df)  # check on full set to know what's available

for gvals, g in chunked_df.groupby(group_keys, dropna=False):
    g = g.copy()
    # ensure numeric
    g['CR_raw'] = pd.to_numeric(g['CR_raw'], errors='coerce')
    if tp_col in g.columns:
        g[tp_col] = pd.to_numeric(g[tp_col], errors='coerce')

    # skip empty/NaN groups
    if g['CR_raw'].isna().all() or (tp_col not in g.columns) or g[tp_col].isna().all():
        continue

    # best by CR and best by TP
    best_cr = g.loc[g['CR_raw'].idxmax()]
    best_tp = g.loc[g[tp_col].idxmax()]

    # pick per rule
    if abs(float(best_cr['CR_raw']) - float(best_tp['CR_raw'])) < THRESH:
        chosen = best_tp
    else:
        chosen = best_cr

    final_rows.append(chosen)

    # ---- Add a matching Standard(Non-blocking) ----
    # 1) try exact match on Dataset, Threads (and compression_tool if present)
    std_mask = (
        (selected_df['DatasetName'] == chosen['DatasetName']) &
        (selected_df['RunType'] == 'Standard(Non-blocking)')
    )
    if 'Threads' in selected_df.columns:
        std_mask &= (selected_df['Threads'] == chosen['Threads'])
    if 'compression_tool' in selected_df.columns and 'compression_tool' in chunked_df.columns:
        std_mask &= (selected_df['compression_tool'] == chosen.get('compression_tool'))

    std_rows = selected_df.loc[std_mask].copy()

    # 2) if none with same Threads, fall back to best Standard within Dataset (and tool)
    if std_rows.empty:
        std_mask_fallback = (
            (selected_df['DatasetName'] == chosen['DatasetName']) &
            (selected_df['RunType'] == 'Standard(Non-blocking)')
        )
        if 'compression_tool' in selected_df.columns and 'compression_tool' in chunked_df.columns:
            std_mask_fallback &= (selected_df['compression_tool'] == chosen.get('compression_tool'))

        std_rows = selected_df.loc[std_mask_fallback].copy()

    if not std_rows.empty:
        if tp_col in std_rows.columns:
            std_rows[tp_col] = pd.to_numeric(std_rows[tp_col], errors='coerce')
            final_rows.append(std_rows.loc[std_rows[tp_col].idxmax()])
        else:
            final_rows.append(std_rows.iloc[0])

final_df_A = pd.DataFrame(final_rows)

# Enforce mapping again (harmless)
if 'RunType' in final_df_A.columns:
    final_df_A['RunType'] = final_df_A['RunType'].replace({
        'Full': 'Standard(Non-blocking)',
        'Chunk_Decompose_Parallel': 'Chunked_TDT_Parallel'
    })

# Round *after* selection for the output file
if 'CompressionRatio' in final_df_A.columns and 'CR_raw' in final_df_A.columns:
    final_df_A['CompressionRatio'] = pd.to_numeric(final_df_A['CR_raw'], errors='coerce').round(3)

final_output_path_A = '/home/jamalids/Documents/Sep 6/avx/max_compression_new.csv'
final_df_A.to_csv(final_output_path_A, index=False)
print(f'CSV with CR-vs-TP selected pairs saved to {final_output_path_A}')