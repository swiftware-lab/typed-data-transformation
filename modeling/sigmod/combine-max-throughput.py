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
directories = ['/home/jamalids/Documents/Sep 6/zstd/all_zstd']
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

all_data_output_path = '/home/jamalids/Documents/Sep 6/zstd/combined_all_data.csv'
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

median_output_path = '/home/jamalids/Documents/Sep 6/zstd/combined_median_rows.csv'
median_df.to_csv(median_output_path, index=False)
print(f'Combined CSV with median-based values saved to {median_output_path}')

# ------------------------------------
# 3) Pick best rows per (DatasetName, Threads, BlockSize)
#    - take best Chunked_* (by CompressionRatio then CompressionThroughput)
#    - also take Full / Standard(Non-blocking)
# ------------------------------------
selected_pairs = []

for (dataset, threads, blockSize), group in median_df.groupby(['DatasetName', 'Threads', 'BlockSize']):
    # Prefer chunked types (either naming)
    decompose_rows = group[group['RunType'].isin(['Chunked_TDT_Parallel', 'Chunked_Decompose_Parallel'])]
    if not decompose_rows.empty:
        sorted_decompose = decompose_rows.sort_values(
            by=['CompressionRatio', 'CompressionThroughput'],
            ascending=False
        )
        chosen_decompose = sorted_decompose.iloc[0]
        selected_pairs.append(chosen_decompose)

    # Also pick a full row (either naming)
    full_rows = group[group['RunType'].isin(['Standard(Non-blocking)', 'Full'])]
    if not full_rows.empty:
        corresponding_full = full_rows.iloc[0]
        selected_pairs.append(corresponding_full)

selected_df = pd.DataFrame(selected_pairs)

# ------------------------------------
# 4) FINAL LABEL MAPPING (as requested)
#    Full -> Standard(Non-blocking)
#    Chunked_Decompose_Parallel -> Chunked_TDT_Parallel
# ------------------------------------
if 'RunType' in selected_df.columns:
    selected_df['RunType'] = selected_df['RunType'].replace({
        'Full': 'Standard(Non-blocking)',
        'Chunked_Decompose_Parallel': 'Chunked_TDT_Parallel'
    })

# Round CR for readability
if 'CompressionRatio' in selected_df.columns:
    selected_df['CompressionRatio'] = selected_df['CompressionRatio'].round(3)

selected_pairs_out = '/home/jamalids/Documents/Sep 6/zstd/selected_pairs.csv'
selected_df.to_csv(selected_pairs_out, index=False)
print(f"Done. CSV with selected pairs saved to {selected_pairs_out}")

# ------------------------------------
# 5) Build final pairs:
#    - Best chunked (now labeled 'Chunked_TDT_Parallel') at BlockSize=10 MiB
#    - Matching Standard(Non-blocking)
# ------------------------------------
final_A = []

# Keep only chunked rows after relabeling
chunked_df = selected_df[selected_df['RunType'] == 'Chunked_TDT_Parallel'].copy()

# If you only want 10 MiB = 10485760:
chunked_df = chunked_df[chunked_df['BlockSize'] == 10485760].copy()

if not chunked_df.empty:
    # Best by CompressionThroughput within each dataset
    best_chunked = chunked_df.loc[
        chunked_df.groupby('DatasetName')['CompressionThroughput'].idxmax()
    ]

    for _, row in best_chunked.iterrows():
        dataset = row['DatasetName']
        threads = row['Threads']

        final_A.append(row)

        # Find matching Standard(Non-blocking) row after relabeling
        full_row = selected_df[
            (selected_df['DatasetName'] == dataset) &
            (selected_df['Threads'] == threads) &
            (selected_df['RunType'] == 'Standard(Non-blocking)')
        ]
        if not full_row.empty:
            final_A.append(full_row.iloc[0])

final_df_A = pd.DataFrame(final_A)

# Enforce mapping again before saving (harmless redundancy)
if 'RunType' in final_df_A.columns:
    final_df_A['RunType'] = final_df_A['RunType'].replace({
        'Full': 'Standard(Non-blocking)',
        'Chunked_Decompose_Parallel': 'Chunked_TDT_Parallel'
    })

final_output_path_A = '/home/jamalids/Documents/Sep 6/zstd/max_compression_throughput_pairs.csv'
final_df_A.to_csv(final_output_path_A, index=False)
print(f'CSV with pairs having maximum CompressionThroughput saved to {final_output_path_A}')
