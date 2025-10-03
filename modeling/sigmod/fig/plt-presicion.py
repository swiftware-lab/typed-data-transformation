# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import seaborn as sns
# from scipy.stats import gmean
# import matplotlib as mpl
# import os
#
# # ────────── VLDB font / figure defaults ──────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 11,
#     "axes.labelsize": 10,
#     "xtick.labelsize": 10,
#     "ytick.labelsize": 10,
#     "legend.fontsize": 10,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ────────── 1) Gather all CSVs ──────────
# files = {
#     'lz4':               '/home/jamalids/Documents/Sep 6/all/lz4.csv',
#     'snappy':            '/home/jamalids/Documents/Sep 6/all/snappy.csv',
#     'zlib':              '/home/jamalids/Documents/Sep 6/all/zlib.csv',
#     'zstd':              '/home/jamalids/Documents/Sep 6/all/zstd.csv',
#     'bzip':              '/home/jamalids/Documents/Sep 6/all/bzip.csv',
#     # 'nvCOMP::lz4':       '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv',
#     # 'nvCOMP::zstd':      '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv',
#     # 'nvCOMP::GDeflate':  '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv',
# }
#
# dfs = []
# for tool, path in files.items():
#     if not os.path.exists(path):
#         raise FileNotFoundError(f"Missing file: {path}")
#     df_i = pd.read_csv(path)
#     df_i['compression_tool'] = tool
#     dfs.append(df_i)
#
# combined_df = pd.concat(dfs, ignore_index=True)
#
# # ────────── 2) Normalize RunType & DatasetName ──────────
# combined_df['RunType'] = combined_df['RunType'].replace({
#     "Component(LZ4)": "TDT",
#     "Component(GDeflate)": "TDT",
#     "Component(Zstd)": "TDT",
#     "Chunked_TDT_Parallel": "TDT",
#     "Chunk-TDT_Parallel":  "TDT",
#     "TDT_Chunk_Parallel":  "TDT",
#     "Whole(Zstd)": "standard",
#     "Whole(LZ4)": "standard",
#     "Whole(GDeflate)":"standard",
#     "Standard(Non-blocking)": "standard",
# })
#
# combined_df['DatasetName'] = combined_df['DatasetName'].replace({
#     "LLama": "Llama_f16",
#     "gov30_tw": "gov30_f64",
#     "gov40_tw": "gov30_f64",
#     "cms1_tw": "cms1_f64",
#     "cms9_tw": "cms1_f64",
#     "poi_lat_tw": "poi_lat_f64",
#     "poi_lon_tw": "poi_lon_f64",
# })
#
# # ────────── 3) Merge with metadata (Domain/ID/etc.) ──────────
# entropy_df = pd.read_csv("/home/jamalids/Documents/Sep 6/DatasetId.csv")
# entropy_df['DatasetName'] = entropy_df['DatasetName'].replace({
#     "Llama": "Llama_f16",
#     "gov30_tw": "gov30_f64",
#     "gov40_tw": "gov30_f64",
#     "cms1_tw": "cms1_f64",
#     "cms9_tw": "cms1_f64",
#     "poi_lat_tw": "poi_lat_f64",
#     "poi_lon_tw": "poi_lon_f64",
# })
#
# need_cols_main = {"DatasetName", "CompressionRatio", "RunType", "compression_tool"}
# need_cols_meta = {"DatasetName", "Domain"}
# if not need_cols_main.issubset(combined_df.columns):
#     missing = need_cols_main - set(combined_df.columns)
#     raise ValueError(f"Missing columns in combined data: {missing}")
# if not need_cols_meta.issubset(entropy_df.columns):
#     missing = need_cols_meta - set(entropy_df.columns)
#     raise ValueError(f"Missing columns in DatasetId.csv: {missing}")
#
# df = pd.merge(combined_df, entropy_df, on='DatasetName', how='inner')
#
# # Keep only TDT & standard rows
# df = df[df['RunType'].isin(['TDT', 'standard'])].copy()
#
# # ────────── 4) Safe geometric mean (ignore non-positives) ──────────
# def safe_gmean(series):
#     arr = pd.to_numeric(series, errors='coerce').astype(float)
#     arr = arr[arr > 0]  # gmean requires strictly positive
#     if len(arr) == 0:
#         return np.nan
#     return gmean(arr)
#
# # ────────── 5) Domain × Tool × RunType: geometric mean CR ──────────
# gmean_df = (
#     df.groupby(['Domain', 'compression_tool', 'RunType'])['CompressionRatio']
#       .agg(safe_gmean)
#       .reset_index()
#       .rename(columns={'CompressionRatio': 'GeometricMeanCR'})
# )
#
# # Optional: save the table if you want to inspect it
# #gmean_df.to_csv('/home/jamalids/Documents/Sep 6/gmean_by_domain_tool_runtype.csv', index=False)
#
# # ────────── 6) Precision-wise Improvement (TDT vs standard) ──────────
# suffix_label_map = {'16': 'half', '32': 'single', '64': 'double'}
# improvement_data = []
#
# for suffix in ['32', '64', '16']:
#     df_suffix = df[df['DatasetName'].str.endswith(suffix)]
#     if df_suffix.empty:
#         continue
#
#     grouped = (
#         df_suffix.groupby(['compression_tool', 'RunType'])['CompressionRatio']
#                  .agg(safe_gmean)
#                  .unstack()
#     )
#     # ensure both columns exist
#     if {'TDT', 'standard'}.issubset(grouped.columns):
#         std = grouped['standard'].replace(0, np.nan)
#         tdt = grouped['TDT']
#
#         grouped['Improvement (%)'] = (tdt - std) / std * 100
#         grouped['Precision'] = suffix_label_map[suffix]
#
#         improvement_data.append(
#             grouped[['Improvement (%)', 'Precision']].reset_index()
#         )
#
# if improvement_data:
#     improvement_df = pd.concat(improvement_data, ignore_index=True)
#
#     # ────────── 7) Colors & order ──────────
#     base_colors = {
#         'lz4':              '#d62728',
#         'snappy':           '#6a3d9a',
#         'zlib':             '#17becf',
#         'zstd':             '#1f77b4',
#         'bzip':             '#2ca02c',
#         'nvCOMP::lz4':      '#bcbd22',
#         'nvCOMP::zstd':     '#8c564b',
#         'nvCOMP::GDeflate': '#ff7f0e',
#     }
#     tool_order = ['lz4', 'snappy', 'zlib', 'zstd', 'bzip',
#                   'nvCOMP::lz4', 'nvCOMP::zstd', 'nvCOMP::GDeflate']
#
#     # Ensure consistent ordering and palette
#     improvement_df['compression_tool'] = pd.Categorical(
#         improvement_df['compression_tool'], categories=tool_order, ordered=True
#     )
#
#     # ────────── 8) Plot: % Improvement (geometric-mean CR) ──────────
#     fig, ax = plt.subplots(figsize=(6.2, 2.7))
#     sns.barplot(
#         data=improvement_df,
#         x='Precision', y='Improvement (%)',
#         hue='compression_tool',
#         hue_order=tool_order,
#         palette=[base_colors[t] for t in tool_order],
#         ax=ax
#     )
#
#     ax.set_ylabel("Improvement (%) in GMean CR")
#     ax.set_xlabel("Precision")
#     ax.axhline(0, color='gray', linestyle='--', linewidth=0.8)
#     ax.legend(title="Compression Tool", bbox_to_anchor=(1.02, 1),
#               loc='upper left', frameon=False)
#
#     fig.tight_layout(pad=0.5)
#     fig.savefig('/home/jamalids/Documents/Sep 6/gmean-precisions.pdf',
#                 dpi=300, bbox_inches='tight')
#     fig.savefig('/home/jamalids/Documents/Sep 6/gmean-precisions.png',
#                 dpi=300, bbox_inches='tight')
#     plt.close(fig)
#
# print("✅ All plots saved with safe gmean (non-positives ignored) and VLDB formatting.")
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import gmean
import matplotlib as mpl
import os

# ────────── VLDB font / figure defaults ──────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ────────── 1) Gather all CSVs ──────────
files = {
    'lz4':               '/home/jamalids/Documents/Sep 6/all/lz4.csv',
    'snappy':            '/home/jamalids/Documents/Sep 6/all/snappy.csv',
    'zlib':              '/home/jamalids/Documents/Sep 6/all/zlib.csv',
    'zstd':              '/home/jamalids/Documents/Sep 6/all/zstd.csv',
    'bzip':              '/home/jamalids/Documents/Sep 6/all/bzip.csv',
    # 'nvCOMP::lz4':       '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::lz4.csv',
    # 'nvCOMP::zstd':      '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::zstd.csv',
    # 'nvCOMP::GDeflate':  '/home/jamalids/Documents/Sep 6/gpu-f/nvcomp::GDeflate.csv',
}

dfs = []
for tool, path in files.items():
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing file: {path}")
    df_i = pd.read_csv(path)
    df_i['compression_tool'] = tool
    dfs.append(df_i)

combined_df = pd.concat(dfs, ignore_index=True)

# ────────── 2) Normalize RunType & DatasetName ──────────
combined_df['RunType'] = combined_df['RunType'].replace({
    "Component(LZ4)": "TDT",
    "Component(GDeflate)": "TDT",
    "Component(Zstd)": "TDT",
    "Chunked_TDT_Parallel": "TDT",
    "Chunk-TDT_Parallel":  "TDT",
    "TDT_Chunk_Parallel":  "TDT",
    "Whole(Zstd)": "standard",
    "Whole(LZ4)": "standard",
    "Whole(GDeflate)":"standard",
    "Standard(Non-blocking)": "standard",
})

combined_df['DatasetName'] = combined_df['DatasetName'].replace({
    "LLama": "Llama_f16",
    "gov30_tw": "gov30_f64",
    "gov40_tw": "gov30_f64",
    "cms1_tw": "cms1_f64",
    "cms9_tw": "cms1_f64",
    "poi_lat_tw": "poi_lat_f64",
    "poi_lon_tw": "poi_lon_f64",
})

# ────────── 3) Merge with metadata (Domain/ID/etc.) ──────────
entropy_df = pd.read_csv("/home/jamalids/Documents/Sep 6/DatasetId.csv")
entropy_df['DatasetName'] = entropy_df['DatasetName'].replace({
    "Llama": "Llama_f16",
    "gov30_tw": "gov30_f64",
    "gov40_tw": "gov30_f64",
    "cms1_tw": "cms1_f64",
    "cms9_tw": "cms1_f64",
    "poi_lat_tw": "poi_lat_f64",
    "poi_lon_tw": "poi_lon_f64",
})

need_cols_main = {"DatasetName", "CompressionRatio", "RunType", "compression_tool"}
need_cols_meta = {"DatasetName", "Domain"}
if not need_cols_main.issubset(combined_df.columns):
    missing = need_cols_main - set(combined_df.columns)
    raise ValueError(f"Missing columns in combined data: {missing}")
if not need_cols_meta.issubset(entropy_df.columns):
    missing = need_cols_meta - set(entropy_df.columns)
    raise ValueError(f"Missing columns in DatasetId.csv: {missing}")

df = pd.merge(combined_df, entropy_df, on='DatasetName', how='inner')

# Keep only TDT & standard rows
df = df[df['RunType'].isin(['TDT', 'standard'])].copy()

# ────────── 4) Safe geometric mean (ignore non-positives) ──────────
def safe_gmean(series):
    arr = pd.to_numeric(series, errors='coerce').astype(float)
    arr = arr[arr > 0]  # gmean requires strictly positive
    if len(arr) == 0:
        return np.nan
    return gmean(arr)

# ────────── 5) Domain × Tool × RunType: geometric mean CR ──────────
gmean_df = (
    df.groupby(['Domain', 'compression_tool', 'RunType'])['CompressionRatio']
      .agg(safe_gmean)
      .reset_index()
      .rename(columns={'CompressionRatio': 'GeometricMeanCR'})
)

# ────────── 6) Precision-wise Improvement (TDT vs standard) ──────────
suffix_label_map = {'16': 'half', '32': 'single', '64': 'double'}
improvement_data = []

for suffix in ['32', '64', '16']:
    df_suffix = df[df['DatasetName'].str.endswith(suffix)]
    if df_suffix.empty:
        continue

    grouped = (
        df_suffix.groupby(['compression_tool', 'RunType'])['CompressionRatio']
                 .agg(safe_gmean)
                 .unstack()
    )

    # Remove lz4 & bzip ONLY for half precision (16)
    if suffix == '16':
        grouped = grouped.drop(index=['lz4', 'bzip'], errors='ignore')

    if {'TDT', 'standard'}.issubset(grouped.columns):
        std = grouped['standard'].replace(0, np.nan)
        tdt = grouped['TDT']
        grouped['Improvement (%)'] = (tdt - std) / std * 100
        grouped['Precision'] = suffix_label_map[suffix]
        improvement_data.append(
            grouped[['Improvement (%)', 'Precision']].reset_index()
        )

if improvement_data:
    improvement_df = pd.concat(improvement_data, ignore_index=True)

    # ────────── 7) Colors & order ──────────
    base_colors = {
        'lz4':              '#d62728',
        'snappy':           '#6a3d9a',
        'zlib':             '#17becf',
        'zstd':             '#1f77b4',
        'bzip':             '#2ca02c',
        'nvCOMP::lz4':      '#bcbd22',
        'nvCOMP::zstd':     '#8c564b',
        'nvCOMP::GDeflate': '#ff7f0e',
    }
    tool_order = ['lz4', 'snappy', 'zlib', 'zstd', 'bzip',
                  'nvCOMP::lz4', 'nvCOMP::zstd', 'nvCOMP::GDeflate']

    # Filter legend/tools to only those present after the half-precision drop
    present_tools = improvement_df['compression_tool'].dropna().unique().tolist()
    tool_order_plot = [t for t in tool_order if t in present_tools]
    palette_plot = [base_colors[t] for t in tool_order_plot]

    improvement_df['compression_tool'] = pd.Categorical(
        improvement_df['compression_tool'], categories=tool_order_plot, ordered=True
    )

    # ────────── 8) Plot: % Improvement (geometric-mean CR) ──────────
    fig, ax = plt.subplots(figsize=(6.2, 2.7))
    sns.barplot(
        data=improvement_df,
        x='Precision', y='Improvement (%)',
        hue='compression_tool',
        hue_order=tool_order_plot,
        palette=palette_plot,
        ax=ax
    )

    ax.set_ylabel("Improvement (%) in GMean CR")
    ax.set_xlabel("Precision")
    ax.axhline(0, color='gray', linestyle='--', linewidth=0.8)

    # Legend: only present tools
    ax.legend(title="Compression Tool", bbox_to_anchor=(1.02, 1),
              loc='upper left', frameon=False)

    fig.tight_layout(pad=0.5)
    fig.savefig('/home/jamalids/Documents/Sep 6/gmean-precisions.pdf',
                dpi=300, bbox_inches='tight')
    fig.savefig('/home/jamalids/Documents/Sep 6/gmean-precisions.png',
                dpi=300, bbox_inches='tight')
    plt.close(fig)

print("✅ All plots saved (lz4 & bzip removed for half precision only).")
