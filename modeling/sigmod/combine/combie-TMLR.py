import os

import pandas as pd
import numpy as np
import matplotlib

matplotlib.use('Agg')

import matplotlib.pyplot as plt
import re


# ============================================================
# 1. Directories
# ============================================================

# directories = ['/mnt/c/Users/jamalids/Downloads/figs/results/results1_zlib']
# directories = ['/home/jamalids/Documents/results2/1']
# directories = ['/home/jamalids/Documents/Sep 6/zstd/all-daraset-zstd']
# directories = ['/home/jamalids/Documents/Sep 6/lz4/all-daraset-lz4']

directories = [
    '/home/jamalids/Documents/zstd-static1'
]

# directories = ['/home/jamalids/Documents/Sep 6/bzip/all-daraset-bzip']
# directories = ['/home/jamalids/Documents/Sep 6/zlib/all-daraset-zlib']


dataframes = []


# ============================================================
# 2. Read all CSV files
# ============================================================

for directory_path in directories:

    for file in os.listdir(directory_path):

        if file.endswith('.csv'):

            # Avoid reading previously generated combined file
            if file == 'all.csv':
                continue

            file_path = os.path.join(
                directory_path,
                file
            )

            try:

                # First try semicolon-separated
                df = pd.read_csv(
                    file_path,
                    sep=';'
                )

                # If only one column appears, file may actually
                # be comma-separated
                if len(df.columns) == 1:
                    df = pd.read_csv(file_path)

                # ------------------------------------------------
                # Ensure DatasetName exists
                # ------------------------------------------------

                if (
                    'DatasetName' not in df.columns
                    and 'dataset' in df.columns
                ):
                    df.rename(
                        columns={
                            'dataset': 'DatasetName'
                        },
                        inplace=True
                    )

                if 'DatasetName' not in df.columns:

                    df['DatasetName'] = (
                        os.path.basename(file_path)
                        .replace('.csv', '')
                    )

                dataframes.append(df)

            except Exception as e:

                print(
                    f"Error reading {file_path}: {e}"
                )


# ============================================================
# Check
# ============================================================

if not dataframes:

    print(
        "No CSV files were processed. "
        "Please check the directories."
    )

    exit()


# ============================================================
# 3. Combine all data
# ============================================================

combined_df = pd.concat(
    dataframes,
    ignore_index=True,
    sort=False
)


if 'Index' in combined_df.columns:

    combined_df.drop(
        columns=['Index'],
        inplace=True
    )


print(
    "Columns in combined_df:",
    combined_df.columns.tolist()
)


if 'RunType' in combined_df.columns:

    print("\nRunTypes found:")

    print(
        combined_df['RunType']
        .dropna()
        .unique()
    )


# ============================================================
# Save all raw combined data
# ============================================================

all_data_output_path = (
    "/home/jamalids/Documents/all.csv"

)


combined_df.to_csv(
    all_data_output_path,
    index=False
)


print(
    f'Combined CSV with all data saved to '
    f'{all_data_output_path}'
)


# ============================================================
# 4. Required columns
# ============================================================

required_cols = [
    'DatasetName',
    'Threads',
    'RunType',
    'BlockSize',
    'ConfigString',
    'TotalTimeCompressed',
    'TotalTimeDecompressed',
    'CompressionThroughput',
    'DecompressionThroughput',
    'CompressionRatio'
]


missing_cols = [
    col
    for col in required_cols
    if col not in combined_df.columns
]


if missing_cols:

    print(
        "Missing columns in combined_df:",
        missing_cols
    )

    exit()


# ============================================================
# 5. Convert numeric columns
# ============================================================

numeric_cols = [
    'Threads',
    'BlockSize',
    'TotalTimeCompressed',
    'TotalTimeDecompressed',
    'CompressionThroughput',
    'DecompressionThroughput',
    'CompressionRatio'
]


for col in numeric_cols:

    combined_df[col] = pd.to_numeric(
        combined_df[col],
        errors='coerce'
    )


# ============================================================
# 6. Median aggregation
# ============================================================

group_columns = [
    'DatasetName',
    'Threads',
    'RunType',
    'BlockSize',
    'ConfigString'
]


median_df = (
    combined_df
    .groupby(
        group_columns,
        as_index=False,
        dropna=False
    )
    .median(
        numeric_only=True
    )
)


median_output_path = (
    '/home/jamalids/Documents/'
    'combined_median_rows.csv'
)


median_df.to_csv(
    median_output_path,
    index=False
)


print(
    f'Combined CSV with median-based values '
    f'saved to {median_output_path}'
)


# ============================================================
# 7. Method names
# ============================================================

TDT_METHOD = 'Chunked_TDT_Parallel'

FUSED_METHOD = (
    'TDT_Fused_Block_Component'
)

STANDARD_BLOCK_METHOD = (
    'Standard_Chunked_parallel'
)

STANDARD_FULL_METHOD = (
    'Standard(Non-blocking)'
)


# ============================================================
# Fixed block size
# ============================================================

TARGET_BLOCK_SIZE = 10485760
# 10 MB


# ============================================================
# 8. CSV 1
#
# FIXED BLOCK SIZE
#
# Same block size for:
#   Fused TDT
#   Chunked TDT
#   Standard blocked
#
# Same thread count as well.
#
# This is the FAIR comparison.
# ============================================================

fixed_block_rows = []


for dataset, group in median_df.groupby(
    'DatasetName'
):

    print(
        "\n===================================="
    )

    print(
        f"Dataset: {dataset}"
    )

    print(
        "===================================="
    )


    # ========================================================
    # FUSED TDT
    # Fixed 10 MB block
    # ========================================================

    fused_rows = group[
        (
            group['RunType']
            == FUSED_METHOD
        )
        &
        (
            group['BlockSize']
            == TARGET_BLOCK_SIZE
        )
    ]


    if fused_rows.empty:

        print(
            "No fused TDT row found "
            "at 10 MB."
        )

        continue


    # Choose highest decompression throughput
    best_fused = fused_rows.loc[
        fused_rows[
            'DecompressionThroughput'
        ].idxmax()
    ]


    selected_threads = (
        best_fused['Threads']
    )


    fixed_block_rows.append(
        best_fused
    )


    print(
        "Fused TDT:"
    )

    print(
        "  Threads =",
        selected_threads
    )

    print(
        "  BlockSize =",
        best_fused['BlockSize']
    )

    print(
        "  DT =",
        best_fused[
            'DecompressionThroughput'
        ]
    )


    # ========================================================
    # CHUNKED TDT
    #
    # Same dataset
    # Same 10 MB block
    # Same threads
    # ========================================================

    tdt_rows = group[
        (
            group['RunType']
            == TDT_METHOD
        )
        &
        (
            group['BlockSize']
            == TARGET_BLOCK_SIZE
        )
        &
        (
            group['Threads']
            == selected_threads
        )
    ]


    if not tdt_rows.empty:

        best_tdt = tdt_rows.loc[
            tdt_rows[
                'DecompressionThroughput'
            ].idxmax()
        ]


        fixed_block_rows.append(
            best_tdt
        )


        print(
            "Chunked TDT:"
        )

        print(
            "  DT =",
            best_tdt[
                'DecompressionThroughput'
            ]
        )

    else:

        print(
            "Chunked TDT not found "
            "for same threads/block."
        )


    # ========================================================
    # STANDARD BLOCKED
    #
    # Same dataset
    # Same 10 MB block
    # Same threads
    # ========================================================

    standard_rows = group[
        (
            group['RunType']
            == STANDARD_BLOCK_METHOD
        )
        &
        (
            group['BlockSize']
            == TARGET_BLOCK_SIZE
        )
        &
        (
            group['Threads']
            == selected_threads
        )
    ]


    if not standard_rows.empty:

        best_standard = (
            standard_rows.loc[
                standard_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )


        fixed_block_rows.append(
            best_standard
        )


        print(
            "Standard blocked:"
        )

        print(
            "  DT =",
            best_standard[
                'DecompressionThroughput'
            ]
        )

    else:

        print(
            "Standard blocked not found "
            "for same threads/block."
        )


    # ========================================================
    # STANDARD NON-BLOCKING
    #
    # Block size is irrelevant.
    # Try same threads first.
    # ========================================================

    full_rows = group[
        group['RunType']
        == STANDARD_FULL_METHOD
    ]


    if not full_rows.empty:

        same_thread_full = full_rows[
            full_rows['Threads']
            == selected_threads
        ]


        if not same_thread_full.empty:

            full_rows = (
                same_thread_full
            )


        best_full = full_rows.loc[
            full_rows[
                'DecompressionThroughput'
            ].idxmax()
        ]


        fixed_block_rows.append(
            best_full
        )


        print(
            "Standard non-blocking:"
        )

        print(
            "  DT =",
            best_full[
                'DecompressionThroughput'
            ]
        )

    else:

        print(
            "Standard non-blocking "
            "not found."
        )


# ============================================================
# Build fixed-block dataframe
# ============================================================

fixed_block_df = pd.DataFrame(
    fixed_block_rows
)


if not fixed_block_df.empty:

    fixed_block_df[
        'CompressionRatio'
    ] = (
        fixed_block_df[
            'CompressionRatio'
        ]
        .round(3)
    )


    fixed_block_df[
        'CompressionThroughput'
    ] = (
        fixed_block_df[
            'CompressionThroughput'
        ]
        .round(3)
    )


    fixed_block_df[
        'DecompressionThroughput'
    ] = (
        fixed_block_df[
            'DecompressionThroughput'
        ]
        .round(3)
    )


    # ========================================================
    # Add DT speedup versus blocked standard
    # ========================================================

    fixed_block_df[
        'DT_Speedup_vs_Standard_Blocked'
    ] = np.nan


    for dataset in (
        fixed_block_df[
            'DatasetName'
        ].unique()
    ):

        mask = (
            fixed_block_df[
                'DatasetName'
            ]
            == dataset
        )


        d = fixed_block_df[
            mask
        ]


        baseline = d[
            d['RunType']
            == STANDARD_BLOCK_METHOD
        ]


        if not baseline.empty:

            baseline_dt = (
                baseline.iloc[0][
                    'DecompressionThroughput'
                ]
            )


            if baseline_dt > 0:

                fixed_block_df.loc[
                    mask,
                    'DT_Speedup_vs_Standard_Blocked'
                ] = (
                    fixed_block_df.loc[
                        mask,
                        'DecompressionThroughput'
                    ]
                    /
                    baseline_dt
                )


    fixed_block_df[
        'DT_Speedup_vs_Standard_Blocked'
    ] = (
        fixed_block_df[
            'DT_Speedup_vs_Standard_Blocked'
        ]
        .round(3)
    )


    # ========================================================
    # Save fixed-block CSV
    # ========================================================

    fixed_block_output = (
        '/home/jamalids/Documents/'
         'fixed_block_10MB_comparison.csv'
    )


    fixed_block_df.to_csv(
        fixed_block_output,
        index=False
    )


    print(
        "\nFixed-block comparison saved to:"
    )

    print(
        fixed_block_output
    )


# # ============================================================
# # 9. CSV 2
# #
# # DIFFERENT / BEST BLOCK SIZE
# #
# # Every method independently selects the block size
# # giving its highest decompression throughput.
# #
# # This shows the maximum performance of each method.
# # ============================================================
#
# best_block_rows = []
#
#
# for dataset, group in median_df.groupby(
#     'DatasetName'
# ):
#
#
#     # ========================================================
#     # FUSED TDT
#     # Best block size
#     # ========================================================
#
#     fused_rows = group[
#         group['RunType']
#         == FUSED_METHOD
#     ]
#
#
#     if not fused_rows.empty:
#
#         best_fused = fused_rows.loc[
#             fused_rows[
#                 'DecompressionThroughput'
#             ].idxmax()
#         ]
#
#
#         best_block_rows.append(
#             best_fused
#         )
#
#
#     # ========================================================
#     # CHUNKED TDT
#     # Best block size
#     # ========================================================
#
#     tdt_rows = group[
#         group['RunType']
#         == TDT_METHOD
#     ]
#
#
#     if not tdt_rows.empty:
#
#         best_tdt = tdt_rows.loc[
#             tdt_rows[
#                 'DecompressionThroughput'
#             ].idxmax()
#         ]
#
#
#         best_block_rows.append(
#             best_tdt
#         )
#
#
#     # ========================================================
#     # STANDARD BLOCKED
#     # Best block size
#     # ========================================================
#
#     standard_rows = group[
#         group['RunType']
#         == STANDARD_BLOCK_METHOD
#     ]
#
#
#     if not standard_rows.empty:
#
#         best_standard = (
#             standard_rows.loc[
#                 standard_rows[
#                     'DecompressionThroughput'
#                 ].idxmax()
#             ]
#         )
#
#
#         best_block_rows.append(
#             best_standard
#         )
#
#
#     # ========================================================
#     # STANDARD NON-BLOCKING
#     # ========================================================
#
#     full_rows = group[
#         group['RunType']
#         == STANDARD_FULL_METHOD
#     ]
#
#
#     if not full_rows.empty:
#
#         best_full = full_rows.loc[
#             full_rows[
#                 'DecompressionThroughput'
#             ].idxmax()
#         ]
#
#
#         best_block_rows.append(
#             best_full
#         )
#
#
# # ============================================================
# # Build best-block dataframe
# # ============================================================
#
# best_block_df = pd.DataFrame(
#     best_block_rows
# )
#
#
# if not best_block_df.empty:
#
#     best_block_df[
#         'CompressionRatio'
#     ] = (
#         best_block_df[
#             'CompressionRatio'
#         ]
#         .round(3)
#     )
#
#
#     best_block_df[
#         'CompressionThroughput'
#     ] = (
#         best_block_df[
#             'CompressionThroughput'
#         ]
#         .round(3)
#     )
#
#
#     best_block_df[
#         'DecompressionThroughput'
#     ] = (
#         best_block_df[
#             'DecompressionThroughput'
#         ]
#         .round(3)
#     )
#
#
#     # ========================================================
#     # Add speedup versus best Standard Blocked
#     # ========================================================
#
#     best_block_df[
#         'DT_Speedup_vs_Standard_Blocked'
#     ] = np.nan
#
#
#     for dataset in (
#         best_block_df[
#             'DatasetName'
#         ].unique()
#     ):
#
#         mask = (
#             best_block_df[
#                 'DatasetName'
#             ]
#             == dataset
#         )
#
#
#         d = best_block_df[
#             mask
#         ]
#
#
#         baseline = d[
#             d['RunType']
#             == STANDARD_BLOCK_METHOD
#         ]
#
#
#         if not baseline.empty:
#
#             baseline_dt = (
#                 baseline.iloc[0][
#                     'DecompressionThroughput'
#                 ]
#             )
#
#
#             if baseline_dt > 0:
#
#                 best_block_df.loc[
#                     mask,
#                     'DT_Speedup_vs_Standard_Blocked'
#                 ] = (
#                     best_block_df.loc[
#                         mask,
#                         'DecompressionThroughput'
#                     ]
#                     /
#                     baseline_dt
#                 )
#
#
#     best_block_df[
#         'DT_Speedup_vs_Standard_Blocked'
#     ] = (
#         best_block_df[
#             'DT_Speedup_vs_Standard_Blocked'
#         ]
#         .round(3)
#     )
#
#
#     # ========================================================
#     # Save best-block CSV
#     # ========================================================
#
#     best_block_output = (
#         '/home/jamalids/Documents/'
#         'best_block_per_method.csv'
#     )
#
#
#     best_block_df.to_csv(
#         best_block_output,
#         index=False
#     )
#
#
#     print(
#         "\nBest-block comparison saved to:"
#     )
#
#     print(
#         best_block_output
#     )
# ============================================================
# 9. CSV 2
#
# BEST CONFIGURATION PER METHOD
#
# Includes:
#   Standard non-blocking
#   TDT non-chunked
#   Standard chunked
#   TDT chunked
#   TDT fused
#
# For chunked methods:
#   select the block size with maximum DT
#
# For non-chunked methods:
#   select the row with maximum DT
# ============================================================

TDT_NONCHUNKED_METHOD = 'TDT_NonChunked'

best_block_rows = []


for dataset, group in median_df.groupby(
    'DatasetName'
):

    print(
        "\n===================================="
    )
    print(
        f"Best configuration: {dataset}"
    )
    print(
        "===================================="
    )


    # ========================================================
    # 1. STANDARD NON-BLOCKING
    # ========================================================

    standard_full_rows = group[
        group['RunType']
        == STANDARD_FULL_METHOD
    ]

    if not standard_full_rows.empty:

        best_standard_full = (
            standard_full_rows.loc[
                standard_full_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )

        best_block_rows.append(
            best_standard_full
        )

        print(
            "Standard non-blocking:",
            best_standard_full[
                'DecompressionThroughput'
            ]
        )


    # ========================================================
    # 2. TDT NON-CHUNKED
    # ========================================================

    tdt_nonchunked_rows = group[
        group['RunType']
        == TDT_NONCHUNKED_METHOD
    ]

    if not tdt_nonchunked_rows.empty:

        best_tdt_nonchunked = (
            tdt_nonchunked_rows.loc[
                tdt_nonchunked_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )

        best_block_rows.append(
            best_tdt_nonchunked
        )

        print(
            "TDT non-chunked:",
            best_tdt_nonchunked[
                'DecompressionThroughput'
            ]
        )


    # ========================================================
    # 3. STANDARD CHUNKED
    #
    # Best block size
    # ========================================================

    standard_chunked_rows = group[
        group['RunType']
        == STANDARD_BLOCK_METHOD
    ]

    if not standard_chunked_rows.empty:

        best_standard_chunked = (
            standard_chunked_rows.loc[
                standard_chunked_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )

        best_block_rows.append(
            best_standard_chunked
        )

        print(
            "Standard chunked:",
            best_standard_chunked[
                'DecompressionThroughput'
            ],
            "Block:",
            best_standard_chunked[
                'BlockSize'
            ]
        )


    # ========================================================
    # 4. CHUNKED TDT
    #
    # Best block size
    # ========================================================

    tdt_chunked_rows = group[
        group['RunType']
        == TDT_METHOD
    ]

    if not tdt_chunked_rows.empty:

        best_tdt_chunked = (
            tdt_chunked_rows.loc[
                tdt_chunked_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )

        best_block_rows.append(
            best_tdt_chunked
        )

        print(
            "Chunked TDT:",
            best_tdt_chunked[
                'DecompressionThroughput'
            ],
            "Block:",
            best_tdt_chunked[
                'BlockSize'
            ]
        )


    # ========================================================
    # 5. FUSED TDT
    #
    # Best block size
    # ========================================================

    fused_rows = group[
        group['RunType']
        == FUSED_METHOD
    ]

    if not fused_rows.empty:

        best_fused = (
            fused_rows.loc[
                fused_rows[
                    'DecompressionThroughput'
                ].idxmax()
            ]
        )

        best_block_rows.append(
            best_fused
        )

        print(
            "Fused TDT:",
            best_fused[
                'DecompressionThroughput'
            ],
            "Block:",
            best_fused[
                'BlockSize'
            ]
        )


# ============================================================
# Build best configuration dataframe
# ============================================================

best_block_df = pd.DataFrame(
    best_block_rows
)


if not best_block_df.empty:

    best_block_df[
        'CompressionRatio'
    ] = (
        best_block_df[
            'CompressionRatio'
        ]
        .round(3)
    )

    best_block_df[
        'CompressionThroughput'
    ] = (
        best_block_df[
            'CompressionThroughput'
        ]
        .round(3)
    )

    best_block_df[
        'DecompressionThroughput'
    ] = (
        best_block_df[
            'DecompressionThroughput'
        ]
        .round(3)
    )


    # ========================================================
    # Speedup vs Standard non-blocking
    # ========================================================

    best_block_df[
        'DT_Speedup_vs_Standard_NonBlocking'
    ] = np.nan


    # ========================================================
    # Speedup vs Standard chunked
    # ========================================================

    best_block_df[
        'DT_Speedup_vs_Standard_Chunked'
    ] = np.nan


    for dataset in (
        best_block_df[
            'DatasetName'
        ].unique()
    ):

        dataset_mask = (
            best_block_df[
                'DatasetName'
            ]
            == dataset
        )

        d = best_block_df[
            dataset_mask
        ]


        # ----------------------------------------------------
        # Standard non-blocking reference
        # ----------------------------------------------------

        standard_full = d[
            d['RunType']
            == STANDARD_FULL_METHOD
        ]

        if not standard_full.empty:

            baseline_dt = (
                standard_full.iloc[0][
                    'DecompressionThroughput'
                ]
            )

            if baseline_dt > 0:

                best_block_df.loc[
                    dataset_mask,
                    'DT_Speedup_vs_Standard_NonBlocking'
                ] = (
                    best_block_df.loc[
                        dataset_mask,
                        'DecompressionThroughput'
                    ]
                    /
                    baseline_dt
                )


        # ----------------------------------------------------
        # Standard chunked reference
        # ----------------------------------------------------

        standard_chunked = d[
            d['RunType']
            == STANDARD_BLOCK_METHOD
        ]

        if not standard_chunked.empty:

            baseline_dt = (
                standard_chunked.iloc[0][
                    'DecompressionThroughput'
                ]
            )

            if baseline_dt > 0:

                best_block_df.loc[
                    dataset_mask,
                    'DT_Speedup_vs_Standard_Chunked'
                ] = (
                    best_block_df.loc[
                        dataset_mask,
                        'DecompressionThroughput'
                    ]
                    /
                    baseline_dt
                )


    best_block_df[
        'DT_Speedup_vs_Standard_NonBlocking'
    ] = (
        best_block_df[
            'DT_Speedup_vs_Standard_NonBlocking'
        ]
        .round(3)
    )


    best_block_df[
        'DT_Speedup_vs_Standard_Chunked'
    ] = (
        best_block_df[
            'DT_Speedup_vs_Standard_Chunked'
        ]
        .round(3)
    )


    # ========================================================
    # Order methods
    # ========================================================

    method_order = {
        'Standard(Non-blocking)': 0,
        'TDT_NonChunked': 1,
        'Standard_Chunked_parallel': 2,
        'Chunked_TDT_Parallel': 3,
        'TDT_Fused_Block_Component': 4
    }


    best_block_df[
        'MethodOrder'
    ] = (
        best_block_df[
            'RunType'
        ]
        .map(method_order)
    )


    best_block_df = (
        best_block_df
        .sort_values(
            [
                'DatasetName',
                'MethodOrder'
            ]
        )
        .drop(
            columns=[
                'MethodOrder'
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # ========================================================
    # Save
    # ========================================================

    best_block_output = (
        '/home/jamalids/Documents/'
         'best_configuration_per_method.csv'
    )


    best_block_df.to_csv(
        best_block_output,
        index=False
    )


    print(
        "\nBest configuration comparison saved to:"
    )

    print(
        best_block_output
    )


# ============================================================
# Print summary
# ============================================================

columns_to_show = [
    'DatasetName',
    'RunType',
    'Threads',
    'BlockSize',
    'CompressionRatio',
    'CompressionThroughput',
    'DecompressionThroughput',
    'DT_Speedup_vs_Standard_NonBlocking',
    'DT_Speedup_vs_Standard_Chunked'
]


print(
    "\n\n==========================================="
)

print(
    "BEST CONFIGURATION PER METHOD"
)

print(
    "==========================================="
)


if not best_block_df.empty:

    print(
        best_block_df[
            [
                col
                for col in columns_to_show
                if col in best_block_df.columns
            ]
        ]
        .to_string(
            index=False
        )
    )

# ============================================================
# 10. Print useful summaries
# ============================================================

columns_to_show = [
    'DatasetName',
    'RunType',
    'Threads',
    'BlockSize',
    'CompressionRatio',
    'CompressionThroughput',
    'DecompressionThroughput',
    'DT_Speedup_vs_Standard_Blocked'
]


# ============================================================
# Fixed block
# ============================================================

print(
    "\n\n"
    "==========================================="
)

print(
    "FIXED 10 MB BLOCK COMPARISON"
)

print(
    "==========================================="
)


if not fixed_block_df.empty:

    print(
        fixed_block_df[
            [
                col
                for col in columns_to_show
                if col in fixed_block_df.columns
            ]
        ]
        .sort_values(
            [
                'DatasetName',
                'RunType'
            ]
        )
        .to_string(
            index=False
        )
    )


# ============================================================
# Best block
# ============================================================

print(
    "\n\n"
    "==========================================="
)

print(
    "BEST BLOCK SIZE PER METHOD"
)

print(
    "==========================================="
)


if not best_block_df.empty:

    print(
        best_block_df[
            [
                col
                for col in columns_to_show
                if col in best_block_df.columns
            ]
        ]
        .sort_values(
            [
                'DatasetName',
                'RunType'
            ]
        )
        .to_string(
            index=False
        )
    )


print(
    "\nDone."
)