import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')            # non-interactive backend (no GUI)
import matplotlib.pyplot as plt
from pathlib import Path
import matplotlib as mpl

# ── Overleaf-style fonts ────────────────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 16,
    "axes.labelsize": 16,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "legend.fontsize": 16,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ────────────────────────────────────────────────────────────────────
def process_and_plot(
        directory_path: str,
        save_prefix:   str,
        col_name:      str,
        bar_color:     str = "#4E79A7",
        metric_to_plot: str = "CRI"      # "CRI", "TDT_CR", or "Standard_CR"
):
    """
    * directory_path : folder containing per-dataset CSVs
    * save_prefix    : base name for output files
    * col_name       : 'xor', 'rle', 'huffman' … (used to locate columns)
    * bar_color      : hex colour for bars
    * metric_to_plot : which metric to show on the y-axis
    """

    # 1 ── Load & unify all CSVs ──────────────────────────────────────
    directory   = Path(directory_path)
    dataframes  = []

    for file in directory.glob("*.csv"):
        try:
            df = pd.read_csv(file).fillna(0)

            # Standardise column names that vary across runs
            rename_map = {
                'decomposed xor col-order ratio': 'decomposed xor compression ratio',
                'standard xor ratio':             'standard xor compression ratio',
                'decomposed huffman_compress col-order ratio':
                        'decomposed huffman compression ratio',
                'standard huffman_compress ratio':
                        'standard huffman compression ratio',
                'dataset name': 'DatasetName'
            }
            df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns},
                      inplace=True)

            if "DatasetName" not in df.columns:
                df["DatasetName"] = file.stem

            dataframes.append(df)

        except Exception as e:
            print(f"❌  Error reading {file}: {e}")

    if not dataframes:
        print("No CSV files found in", directory_path)
        return

    combined_df = pd.concat(dataframes, ignore_index=True)
    combined_df.drop(columns=[c for c in ["Index"] if c in combined_df.columns],
                     inplace=True)

    combined_path = Path(
        rf"C:\Users\jamalids\Downloads\figs\combined_all_{save_prefix}.csv")
    combined_df.to_csv(combined_path, index=False)

    # 2 ── Merge with metadata ───────────────────────────────────────
    meta_path  = Path(r"C:\Users\jamalids\Downloads\figs\DatasetIdMapping.csv")
    merged_df  = pd.merge(combined_df, pd.read_csv(meta_path), on="DatasetName")

    # 3 ── Add explicit CR + CRI columns ─────────────────────────────
    merged_df["TDT_CR"] = merged_df[f"decomposed {col_name} compression ratio"]
    merged_df["Standard_CR"] = merged_df[f"standard {col_name} compression ratio"]
    merged_df["CRI"] = merged_df["TDT_CR"] / merged_df["Standard_CR"]

    # 4 ── Sort by DatasetID numeric suffix (D1, D2, …) ──────────────
    merged_df["DatasetID_SortKey"] = (
        merged_df["DatasetID"].str.extract(r"D(\d+)").astype(int)
    )
    sorted_df = merged_df.sort_values("DatasetID_SortKey")

    # 5 ── Plot ──────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(6.8, 3))

    bars = ax.bar(
        sorted_df["DatasetID"],
        sorted_df[metric_to_plot],
        width=0.8, color=bar_color, edgecolor="black", linewidth=0.3
    )

    # Dynamic y-axis label
    label_map = {
        "CRI":          "TDT / Standard CR\n($\\Delta$-based)",
        "TDT_CR":       "TDT Compression Ratio",
        "Standard_CR":  "Standard Compression Ratio",
    }
    ax.set_ylabel(label_map[metric_to_plot], labelpad=6)

    # X-tick density
    if len(sorted_df) > 40:
        step  = 5
        ticks = sorted_df["DatasetID"][::step]
        ax.set_xticks(ticks)
        ax.set_xticklabels(ticks, rotation=45)
    else:
        ax.set_xticks(sorted_df["DatasetID"])
        ax.set_xticklabels(sorted_df["DatasetID"], rotation=45)

    # Reference line at y = 1  (only useful for CRI)
    if metric_to_plot == "CRI":
        ax.axhline(y=1, color="red", linestyle="--", linewidth=1)

    # Cosmetic tweaks
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    fig.tight_layout(pad=0.5)

    # 6 ── Save ───────────────────────────────────────────────────────
    output_base = rf"C:\Users\jamalids\Downloads\figs\results\{save_prefix}"
    fig.savefig(f"{output_base}.pdf", bbox_inches="tight", dpi=300)
    fig.savefig(f"{output_base}.png", bbox_inches="tight", dpi=300)
    plt.close(fig)
    print(f"✅  Saved {output_base}.pdf/png")


# ── Run examples ────────────────────────────────────────────────────
process_and_plot(
    directory_path=r"C:\Users\jamalids\Downloads\figs\results\xor1",
    save_prefix="xor",
    col_name="xor",
    bar_color="#7f7f7f",
    metric_to_plot="CRI"        # ← change if you want TDT_CR or Standard_CR
)

# To plot RLE or Huffman, uncomment and adjust:
# process_and_plot(
#     directory_path=r"C:\Users\jamalids\Downloads\figs\results\rle",
#     save_prefix="rle",
#     col_name="rle",
#     bar_color="#F28E2B",
#     metric_to_plot="CRI",
# )
# process_and_plot(
#     directory_path=r"C:\Users\jamalids\Downloads\figs\results\huffman",
#     save_prefix="huffman",
#     col_name="huffman",
#     bar_color="#8c564b",
#     metric_to_plot="CRI",
# )
