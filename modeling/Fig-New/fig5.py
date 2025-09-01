
import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # For non-interactive backends (no GUI)
import matplotlib.pyplot as plt
from pathlib import Path
import matplotlib as mpl

# === Match Overleaf font and style ===
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def process_and_plot(directory_path, save_prefix, col_name, bar_color="#4E79A7"):

    # Step 1: Load CSVs
    directory = Path(directory_path)
    dataframes = []

    for file in directory.glob("*.csv"):
        try:
            df = pd.read_csv(file)
            df.fillna(0, inplace=True)
            # Fix column names in your main DataFrame
            # Standardize column name
            if 'decomposed xor col-order ratio' in df.columns:
                df.rename(
                    columns={'decomposed xor col-order ratio': 'decomposed xor compression ratio'},
                    inplace=True)
            if 'standard xor ratio' in df.columns:
                df.rename(
                    columns={'standard xor ratio': 'standard xor compression ratio'},
                    inplace=True)

            if "DatasetName" not in df.columns and "dataset name" in df.columns:
                df.rename(columns={"dataset name": "DatasetName"}, inplace=True)

            if "DatasetName" not in df.columns:
                df["DatasetName"] = file.stem

            dataframes.append(df)
        except Exception as e:
            print(f"Error reading {file}: {e}")

    if not dataframes:
        print("No CSV files found.")
        return

    combined_df = pd.concat(dataframes, ignore_index=True)
    if "Index" in combined_df.columns:
        combined_df.drop(columns=["Index"], inplace=True)

    combined_path = Path(r'C:\Users\jamalids\Downloads\figs\combined_all_{save_prefix}.csv')
    combined_df.to_csv(combined_path, index=False)

    # Step 2: Load meta
    meta_path = Path(r'C:\Users\jamalids\Downloads\figs\DatasetIdMapping.csv')
    main_df = pd.read_csv(combined_path)
    meta_df = pd.read_csv(meta_path)

    merged_df = pd.merge(main_df, meta_df, on="DatasetName")
    ####################################################
    if "huffman" in col_name.lower():
        if "decomposed huffman_compress col-order ratio" in merged_df.columns:
            merged_df.rename(columns={
                "decomposed huffman_compress col-order ratio": "decomposed huffman compression ratio",
                "standard huffman_compress ratio": "standard huffman compression ratio"

            }, inplace=True)
            print("✅ Renamed Huffman decomposed column successfully.")

    merged_df["Ratio"] = merged_df[f"decomposed {col_name} compression ratio"] / merged_df[f"standard {col_name} compression ratio"]
    # ------------------------------------------------------------------
    #  ⬇︎  ADD right after the merged_df = pd.merge(…) line
    # ------------------------------------------------------------------
    # Give the two compression-ratio columns short, explicit names
    merged_df["TDT_CR"] = merged_df[f"decomposed {col_name} compression ratio"]
    merged_df["Standard_CR"] = merged_df[f"standard {col_name} compression ratio"]

    # Compression-ratio improvement (CRI): >1 means TDT wins
    merged_df["CRI"] = merged_df["TDT_CR"] / merged_df["Standard_CR"]
    merged_df.to_csv((r"C:\Users\jamalids\Downloads\m.csv"))
    # ------------------------------------------------------------------

    # #sorted_df = merged_df.sort_values(by=["Domain", "Entropy"])
    # sorted_df = merged_df.sort_values(by="DatasetID")
    sorted_df = merged_df.copy()
    sorted_df["DatasetID_SortKey"] = sorted_df["DatasetID"].str.extract(r'D(\d+)').astype(int)
    sorted_df = sorted_df.sort_values(by="DatasetID_SortKey")

    # === Special fix for Huffman case ===

    # Step 3: Plot
    fig, ax = plt.subplots(figsize=(5.9, 2.5))
    bars = ax.bar(sorted_df["DatasetID"], sorted_df["Ratio"],
                  width=0.8, color=bar_color, edgecolor="black", linewidth=0.3)

    # ax.set_xlabel(r"Dataset ID", labelpad=6)
    ax.set_ylabel("TDT / Standard CR\n(Huffman)", labelpad=6)

   #  label = col_name[0].upper() + col_name[1:]
   #  ax.set_ylabel(rf"TDT / Standard CR ({label})", labelpad=6)


    # X ticks
    if len(sorted_df) > 40:
        step = 5
        ticks = sorted_df["DatasetID"][::step]
        ax.set_xticks(ticks)
        ax.set_xticklabels(ticks, rotation=45)
    else:
        ax.set_xticks(sorted_df["DatasetID"])
        ax.set_xticklabels(sorted_df["DatasetID"], rotation=45)
    # Add horizontal red line at y=1
    ax.axhline(y=1, color='red', linestyle='--', linewidth=1)
    # # Value labels (optional)
    # for i, bar in enumerate(bars):
    #     height = bar.get_height()
    #     if height < 10:
    #         ax.text(bar.get_x() + bar.get_width() / 2, height + 0.03, f"{height:.2f}",
    #                 ha="center", va="bottom", fontsize=7)

    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.tight_layout(pad=0.5)

    output_base = r"C:\Users\jamalids\Downloads\figs\results\{save_prefix}"
    fig.savefig(f"{output_base}.pdf", bbox_inches="tight", dpi=300)
    fig.savefig(f"{output_base}.png", bbox_inches="tight", dpi=300)
    plt.close(fig)

# === Run for XOR ===
# XOR
# process_and_plot(
#     directory_path=r"C:\Users\jamalids\Downloads\figs\results\xor1",
#     save_prefix="xor",
#     col_name="xor",
#     bar_color="#7f7f7f"
# )

# # RLE
# process_and_plot(
#     directory_path="/mnt/c/Users/jamalids/Downloads/figs/results/rle",
#     save_prefix="rle",
#     col_name="rle",
#     bar_color="#F28E2B"
# )

#Huffman
process_and_plot(
    directory_path=r'C:\Users\jamalids\Downloads\figs\results\huffman',
    save_prefix="huffman",
    col_name="huffman",
    bar_color="#8c564b"
)
# import numpy as np
# import pandas as pd
# import matplotlib
# matplotlib.use("Agg")            # non-GUI backend
# import matplotlib.pyplot as plt
# from pathlib import Path
# import matplotlib as mpl
# from scipy.stats import gmean
#
# # ── Overleaf / VLDB style fonts ──────────────────────────────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 16,
#     "axes.labelsize": 16,
#     "xtick.labelsize": 16,
#     "ytick.labelsize": 16,
#     "legend.fontsize": 16,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ─────────────────────────────────────────────────────────────────
# def process_and_plot(
#         directory_path: str,
#         save_prefix:    str,
#         col_name:       str,            # "xor", "huffman", …
#         bar_color:      str = "#4E79A7",
#         metric_to_plot: str = "CRI"     # "CRI", "TDT_CR", "Standard_CR"
# ):
#     """
#     directory_path : folder with per-dataset CSVs
#     save_prefix    : base filename for combined CSV + figure
#     col_name       : codec tag used in column headers
#     bar_color      : hex colour for bars
#     metric_to_plot : which metric to show on the y-axis
#     """
#
#     # ── 1. LOAD and harmonise every CSV ───────────────────────────
#     directory  = Path(directory_path)
#     frames     = []
#
#     for file in directory.glob("*.csv"):
#         try:
#             df = pd.read_csv(file).fillna(0)
#
#             # --- canonicalise varying header spellings ------------
#             ren = {
#                 # XOR
#                 "decomposed xor col-order ratio": "decomposed xor compression ratio",
#                 "standard xor ratio":             "standard xor compression ratio",
#                 # Huffman
#                 "decomposed huffman_compress col-order ratio":
#                     "decomposed huffman compression ratio",
#                 "standard huffman_compress ratio":
#                     "standard huffman compression ratio",
#                 # misc
#                 "dataset name": "DatasetName"
#             }
#             df.rename(columns={k: v for k, v in ren.items() if k in df.columns},
#                       inplace=True)
#
#             # If DatasetName missing, derive from filename
#             if "DatasetName" not in df.columns:
#                 df["DatasetName"] = file.stem
#
#             frames.append(df)
#
#         except Exception as exc:
#             print(f"⚠️  {file.name}: {exc}")
#
#     if not frames:
#         print("No CSV files found in", directory_path)
#         return
#
#     combined_df = pd.concat(frames, ignore_index=True)
#     combined_df.drop(columns=[c for c in ["Index"] if c in combined_df.columns],
#                      inplace=True)
#
#     out_combined = Path(
#         rf"C:\Users\jamalids\Downloads\figs\combined_all_{save_prefix}.csv")
#     combined_df.to_csv(out_combined, index=False)
#
#     # ── 2. MERGE with DatasetID metadata ──────────────────────────
#     meta = pd.read_csv(
#         r"C:\Users\jamalids\Downloads\figs\DatasetIdMapping.csv")
#     merged = pd.merge(combined_df, meta, on="DatasetName")
#
#     # ── 3. ADD TDT_CR / Standard_CR / CRI columns ────────────────
#     merged["TDT_CR"]      = merged[f"decomposed {col_name} compression ratio"]
#     merged["Standard_CR"] = merged[f"standard {col_name} compression ratio"]
#     merged["CRI"]         = merged["TDT_CR"] / merged["Standard_CR"]
#
#     # ── 4. PRINT geometric-mean CRI (skip invalids) ───────────────
#     valid = merged["CRI"].replace([np.inf, -np.inf], np.nan).dropna()
#     if len(valid) and (valid > 0).any():
#         gmean_cri = gmean(valid[valid > 0])
#         print(f"{col_name.upper():8s}  geometric-mean CRI = {gmean_cri:.3f}")
#     else:
#         print(f"{col_name.upper():8s}  geometric-mean CRI = (no valid data)")
#
#     # ── 5. SORT by numeric suffix of DatasetID (D1, D2, …) ───────
#     merged["DatasetID_num"] = merged["DatasetID"].str.extract(r"D(\d+)").astype(int)
#     sorted_df = merged.sort_values("DatasetID_num")
#
#     # ── 6. PLOT ───────────────────────────────────────────────────
#     fig, ax = plt.subplots(figsize=(6.8, 3))
#
#     bars = ax.bar(sorted_df["DatasetID"],
#                   sorted_df[metric_to_plot],
#                   width=0.8,
#                   color=bar_color,
#                   edgecolor="black",
#                   linewidth=0.3)
#
#     # Y-axis label auto-switch
#     label_map = {
#         "CRI":          "TDT / Standard CR\n($\\Delta$-based)",
#         "TDT_CR":       "TDT Compression Ratio",
#         "Standard_CR":  "Standard Compression Ratio",
#     }
#     ax.set_ylabel(label_map[metric_to_plot], labelpad=6)
#
#     # X-ticks (sparsify if many datasets)
#     if len(sorted_df) > 40:
#         step  = 5
#         ticks = sorted_df["DatasetID"][::step]
#         ax.set_xticks(ticks)
#         ax.set_xticklabels(ticks, rotation=45)
#     else:
#         ax.set_xticks(sorted_df["DatasetID"])
#         ax.set_xticklabels(sorted_df["DatasetID"], rotation=45)
#
#     # Reference line y=1 for CRI plots
#     if metric_to_plot == "CRI":
#         ax.axhline(1, color="red", linestyle="--", linewidth=1)
#
#     # Cosmetic trim
#     ax.spines["top"].set_visible(False)
#     ax.spines["right"].set_visible(False)
#     fig.tight_layout(pad=0.5)
#
#     # ── 7. SAVE artefacts ────────────────────────────────────────
#     out_base = rf"C:\Users\jamalids\Downloads\figs\results\{save_prefix}"
#     fig.savefig(f"{out_base}.pdf",  bbox_inches="tight", dpi=300)
#     fig.savefig(f"{out_base}.png",  bbox_inches="tight", dpi=300)
#     plt.close(fig)
#     print(f"✅  saved  {out_base}.pdf / .png")
#
#
# # ── RUN EXAMPLES ─────────────────────────────────────────────────
# process_and_plot(
#     directory_path=r"C:\Users\jamalids\Downloads\figs\results\xor1",
#     save_prefix="xor",
#     col_name="xor",
#     bar_color="#7f7f7f",
#     metric_to_plot="CRI"          # or "TDT_CR", "Standard_CR"
# )
#
# process_and_plot(
#     directory_path=r"C:\Users\jamalids\Downloads\figs\results\huffman",
#     save_prefix="huffman",
#     col_name="huffman",
#     bar_color="#8c564b",
#     metric_to_plot="CRI"
# )
