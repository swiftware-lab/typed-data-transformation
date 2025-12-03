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
# directories = ['/home/jamalids/Documents/all-dataset-zstd-avx12']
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

# Normalize RunType strings (strip spaces)
median_df['RunType'] = median_df['RunType'].astype(str).str.strip()

print("Unique RunType values in median_df:")
print(sorted(median_df['RunType'].unique()))

median_output_path = '/home/jamalids/Documents/Sep 6/avx/combined_median_rows.csv'
median_df.to_csv(median_output_path, index=False)
print(f'Combined CSV with median-based values saved to {median_output_path}')

# ------------------------------------
# Helper: choose throughput column
# ------------------------------------
def get_tp_col(df: pd.DataFrame):
    for c in ('DecompressionThroughput', 'CompressionThroughput', 'Throughput'):
        if c in df.columns:
            return c
    return None

# ------------------------------------
# 3) Pick best rows per (DatasetName, Threads, BlockSize)
#    - best Chunked_TDT_Parallel / Chunk_Decompose_Parallel
#    - best Standard(Non-blocking) / Full
#    - best Standard_Chunked_parallel
# ------------------------------------
selected_pairs = []

for (dataset, threads, blockSize), group in median_df.groupby(['DatasetName', 'Threads', 'BlockSize']):
    # 3a) Prefer chunked TDT types
    decompose_rows = group[group['RunType'].isin(['Chunked_TDT_Parallel', 'Chunk_Decompose_Parallel'])]
    if not decompose_rows.empty:
        sorted_decompose = decompose_rows.sort_values(
            by=['CompressionRatio', 'CompressionThroughput'],
            ascending=False
        )
        chosen_decompose = sorted_decompose.iloc[0]
        selected_pairs.append(chosen_decompose)

    # 3b) Standard(Non-blocking) / Full
    full_rows = group[group['RunType'].isin(['Standard(Non-blocking)', 'Full'])]
    if not full_rows.empty:
        col = get_tp_col(full_rows)
        if col is not None:
            corresponding_full = full_rows.loc[full_rows[col].idxmax()]
        else:
            corresponding_full = full_rows.iloc[0]
        selected_pairs.append(corresponding_full)

    # 3c) Standard_Chunked_parallel (one best per Dataset+Threads+BlockSize)
    std_chunk_rows = group[group['RunType'] == 'Standard_Chunked_parallel']
    if not std_chunk_rows.empty:
        col2 = get_tp_col(std_chunk_rows)
        if col2 is not None:
            best_std_chunk = std_chunk_rows.loc[std_chunk_rows[col2].idxmax()]
        else:
            best_std_chunk = std_chunk_rows.iloc[0]
        selected_pairs.append(best_std_chunk)

selected_df = pd.DataFrame(selected_pairs)

# ------------------------------------
# 4) FINAL LABEL MAPPING
#    Full -> Standard(Non-blocking)
#    Chunked_Decompose_Parallel -> Chunked_TDT_Parallel
#    Keep CR_raw for selection in step 5
# ------------------------------------
if 'RunType' in selected_df.columns:
    selected_df['RunType'] = selected_df['RunType'].replace({
        'Full': 'Standard(Non-blocking)',
        'Chunked_Decompose_Parallel': 'Chunked_TDT_Parallel'
    })

selected_df['CR_raw'] = pd.to_numeric(selected_df['CompressionRatio'], errors='coerce')

print("Count of Standard_Chunked_parallel in selected_df:",
      (selected_df['RunType'] == 'Standard_Chunked_parallel').sum())

selected_pairs_out = '/home/jamalids/Documents/Sep 6/avx/selected_pairs.csv'
_to_write = selected_df.copy()
_to_write['CompressionRatio'] = _to_write['CR_raw'].round(3)
_to_write.to_csv(selected_pairs_out, index=False)
print(f"Done. CSV with selected pairs saved to {selected_pairs_out}")

# ------------------------------------
# 5) Build final pairs per (Dataset[, tool], Threads)
#    Rule:
#      - bestCR = row with max CR_raw among chunked TDT
#      - bestTP = row with max throughput among chunked TDT
#      - if abs(bestCR.CR_raw - bestTP.CR_raw) < 0.05: pick bestTP else bestCR
#    Then add:
#      - best Standard(Non-blocking) for same Dataset+Threads
#      - best Standard_Chunked_parallel with SAME BlockSize as chosen chunked row
# ------------------------------------
THRESH = 0.05

def choose_tp_column(df: pd.DataFrame):
    for col in ('DecompressionThroughput', 'CompressionThroughput', 'Throughput'):
        if col in df.columns:
            return col
    raise ValueError(
        "No throughput column found (expected one of: "
        "DecompressionThroughput, CompressionThroughput, Throughput)."
    )

final_rows = []

tp_col = choose_tp_column(selected_df)

# use only chunked rows as the "TDT side"
chunked_df = selected_df[selected_df['RunType'] == 'Chunked_TDT_Parallel'].copy()

# group keys: DatasetName + Threads (+ compression_tool if present)
group_keys = ['DatasetName', 'Threads']
if 'compression_tool' in chunked_df.columns:
    group_keys.append('compression_tool')

for gvals, g in chunked_df.groupby(group_keys, dropna=False):
    g = g.copy()
    g['CR_raw'] = pd.to_numeric(g['CR_raw'], errors='coerce')
    if tp_col in g.columns:
        g[tp_col] = pd.to_numeric(g[tp_col], errors='coerce')

    if g['CR_raw'].isna().all() or (tp_col not in g.columns) or g[tp_col].isna().all():
        continue

    # best by CR and best by TP within chunked
    best_cr = g.loc[g['CR_raw'].idxmax()]
    best_tp = g.loc[g[tp_col].idxmax()]

    # select according to threshold rule
    if abs(float(best_cr['CR_raw']) - float(best_tp['CR_raw'])) < THRESH:
        chosen = best_tp
    else:
        chosen = best_cr

    final_rows.append(chosen)

    # ---- Add Standard(Non-blocking) for same Dataset + Threads (+tool) ----
    std_mask = (
        (selected_df['DatasetName'] == chosen['DatasetName']) &
        (selected_df['RunType'] == 'Standard(Non-blocking)')
    )
    if 'Threads' in selected_df.columns:
        std_mask &= (selected_df['Threads'] == chosen['Threads'])
    if 'compression_tool' in selected_df.columns and 'compression_tool' in chunked_df.columns:
        std_mask &= (selected_df['compression_tool'] == chosen.get('compression_tool'))

    std_rows = selected_df.loc[std_mask].copy()
    if not std_rows.empty:
        if tp_col in std_rows.columns:
            std_rows[tp_col] = pd.to_numeric(std_rows[tp_col], errors='coerce')
            final_rows.append(std_rows.loc[std_rows[tp_col].idxmax()])
        else:
            final_rows.append(std_rows.iloc[0])

    # ---- Add Standard_Chunked_parallel with SAME BlockSize as chosen ----
    std_chunk_mask = (
        (selected_df['DatasetName'] == chosen['DatasetName']) &
        (selected_df['RunType'] == 'Standard_Chunked_parallel')
    )
    if 'Threads' in selected_df.columns:
        std_chunk_mask &= (selected_df['Threads'] == chosen['Threads'])
    if 'BlockSize' in selected_df.columns and 'BlockSize' in chosen.index:
        std_chunk_mask &= (selected_df['BlockSize'] == chosen['BlockSize'])
    if 'compression_tool' in selected_df.columns and 'compression_tool' in chunked_df.columns:
        std_chunk_mask &= (selected_df['compression_tool'] == chosen.get('compression_tool'))

    std_chunk_rows = selected_df.loc[std_chunk_mask].copy()
    if not std_chunk_rows.empty:
        if tp_col in std_chunk_rows.columns:
            std_chunk_rows[tp_col] = pd.to_numeric(std_chunk_rows[tp_col], errors='coerce')
            final_rows.append(std_chunk_rows.loc[std_chunk_rows[tp_col].idxmax()])
        else:
            final_rows.append(std_chunk_rows.iloc[0])

final_df_A = pd.DataFrame(final_rows)

print("Count of Standard_Chunked_parallel in final_df_A:",
      (final_df_A['RunType'] == 'Standard_Chunked_parallel').sum() if not final_df_A.empty else 0)

# Round CompressionRatio nicely using CR_raw if available
if 'CompressionRatio' in final_df_A.columns and 'CR_raw' in final_df_A.columns:
    final_df_A['CompressionRatio'] = pd.to_numeric(final_df_A['CR_raw'], errors='coerce').round(3)

final_output_path_A = '/home/jamalids/Documents/Sep 6/avx/max_compression_new.csv'
final_df_A.to_csv(final_output_path_A, index=False)
print(f'CSV with CR-vs-TP selected pairs saved to {final_output_path_A}')
