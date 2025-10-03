# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# """
# One-figure CRI comparison: TDT+{Zstd, Snappy, Zlib, LZ4, Bzip2} vs FP methods.
#
# CRI(tool) = GM_over_datasets( Baseline_Compressor_Ratio / FP_tool_Ratio )
# Baseline is the TDT run of each compressor CSV.
#
# Outputs (in OUT_DIR):
#   - CRI_TDT_AllCompressors_vs_FP.{png,pdf}
#   - CRI_TDT_{<comp>}_vs_FP.csv  (one per baseline that exists)
#   - CRI_TDT_AllCompressors_vs_FP.csv (long table)
# """
#
# import os
# import math
# import numpy as np
# import pandas as pd
# import matplotlib as mpl
# import matplotlib.pyplot as plt
# import matplotlib.colors as mcolors
# from pathlib import Path
#
# # ========= Paths (EDIT THESE) =========
# # FP “combine” wide table and optional ALP:
# PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine-all-fp.csv")   # wide: 'dataset' + FP cols
# PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")      # optional; columns ['column','Comp-ratio']
#
# # Per-compressor CSVs (add/remove as needed). Missing files are skipped gracefully.
# COMPRESSOR_CSVS = {
#     "Zstd":   Path("/home/jamalids/Documents/Sep 6/all/zstd.csv"),
#     "Snappy": Path("/home/jamalids/Documents/Sep 6/all/snappy.csv"),
#     "Zlib":   Path("/home/jamalids/Documents/Sep 6/all/zlib.csv"),
#     "LZ4":    Path("/home/jamalids/Documents/Sep 6/all/lz4.csv"),
#     "Bzip2":  Path("/home/jamalids/Documents/Sep 6/all/bzip.csv"),
# }
#
# OUT_DIR = Path("/home/jamalids/Documents/Sep 6/plot_cri_all_tdt")
# OUT_DIR.mkdir(parents=True, exist_ok=True)
#
# # ========= VLDB-ish style =========
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman","Times","Latin Modern Roman","DejaVu Serif"],
#     "font.size": 12,
#     "axes.labelsize": 12,
#     "xtick.labelsize": 11,
#     "ytick.labelsize": 11,
#     "legend.fontsize": 11,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
#     "axes.spines.top": False,
#     "axes.spines.right": False,
#     "axes.linewidth": 0.8,
# })
#
# # ========= Helpers =========
# def read_any(path: Path) -> pd.DataFrame:
#     try:
#         return pd.read_csv(path)
#     except Exception:
#         return pd.read_csv(path, sep=None, engine="python")
#
# def gmean_np(x: pd.Series) -> float:
#     a = pd.to_numeric(x, errors="coerce").dropna()
#     a = a[a > 0]
#     if len(a) == 0:
#         return float("nan")
#     return float(np.exp(np.log(a).mean()))
#
# def sem_np(x: pd.Series) -> float:
#     a = pd.to_numeric(x, errors="coerce").dropna()
#     if len(a) <= 1:
#         return 0.0
#     return float(a.std(ddof=1) / math.sqrt(len(a)))
#
# def lighten_hex(hex_color: str, amount: float = 0.40) -> str:
#     r, g, b = mcolors.to_rgb(hex_color)
#     r = r + (1.0 - r) * amount
#     g = g + (1.0 - g) * amount
#     b = b + (1.0 - b) * amount
#     return mcolors.to_hex((r, g, b), keep_alpha=False)
#
# # Palette for baselines
# BASE_COLORS = {
#     "Zstd":   "#1f77b4",
#     "Snappy": "#ff7f0e",
#     "Zlib":   "#2ca02c",
#     "LZ4":    "#d62728",
#     "Bzip2":  "#9467bd",
# }
#
# def normalize_runtype(df: pd.DataFrame) -> pd.DataFrame:
#     """Unify RunType names and keep necessary columns."""
#     if "RunType" not in df.columns:
#         raise RuntimeError("Compressor CSV must have a 'RunType' column.")
#     repl = {
#         "Chunked_TDT_Parallel": "TDT",
#         "Chunk-TDT_Parallel":   "TDT",
#         "TDT_Chunk_Parallel":   "TDT",
#         "Component":            "TDT",
#         "Whole":                "standard",
#         "Full":                 "standard",
#         "Chunked_parallel":     "standard",
#         "Standard(Non-blocking)":"standard",
#         "Standard":             "standard",
#         "standard":             "standard",
#         "tdt":                  "TDT",
#     }
#     out = df.copy()
#     out["RunType"] = out["RunType"].replace(repl)
#     must = {"DatasetName","RunType","CompressionRatio"}
#     if not must.issubset(out.columns):
#         miss = must - set(out.columns)
#         raise RuntimeError(f"Missing columns in compressor CSV: {miss}")
#     return out[["DatasetName","RunType","CompressionRatio"]]
#
# def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
#     """
#     baseline: ['DatasetName','Baseline']
#     fp_long:  ['DatasetName','CompressionRatio','compression_tool']
#     returns ['FP_Tool','Baseline','Label','N','CRI_GM','CRI_SEM']
#     """
#     rows = []
#     for tool in sorted(fp_long["compression_tool"].dropna().unique()):
#         base = (fp_long[fp_long["compression_tool"] == tool]
#                 [["DatasetName","CompressionRatio"]]
#                 .rename(columns={"CompressionRatio":"FP"}))
#         merged = pd.merge(baseline, base, on="DatasetName", how="inner")
#         if len(merged) == 0:
#             continue
#         ratios = merged["Baseline"] / merged["FP"]
#         rows.append({
#             "FP_Tool": tool,
#             "Baseline": label_prefix,
#             "Label": f"{label_prefix}/{tool}",
#             "N": int(len(ratios)),
#             "CRI_GM": gmean_np(ratios),
#             "CRI_SEM": sem_np(ratios),
#         })
#     return pd.DataFrame(rows).dropna(subset=["CRI_GM"])
# def plot_all_baselines_dot(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
#                            title: str = ""):
#     """
#     One figure: y-axis = FP tools, x = CRI, one marker per baseline compressor.
#     Error bars = SEM. Vertical line at 1.0. Legend sits OUTSIDE (right).
#     X-axis limits derive from data (no forced 0).
#     """
#     if cri_long.empty:
#         fig, ax = plt.subplots(figsize=(8.2, 4.4))
#         ax.set_title(title + " (no data)")
#         fig.savefig(out_png, dpi=300, bbox_inches="tight")
#         fig.savefig(out_pdf, bbox_inches="tight")
#         plt.close(fig)
#         return
#
#     # Order FP tools by average CRI (or choose your own order)
#     order = (cri_long.groupby("FP_Tool")["CRI_GM"].mean()
#              .sort_values(ascending=True).index.tolist())
#
#     cri_plot = cri_long.copy()
#     cri_plot["FP_Tool"] = pd.Categorical(cri_plot["FP_Tool"], categories=order, ordered=True)
#     cri_plot = cri_plot.sort_values(["FP_Tool","Baseline"])
#
#     fp_tools = order
#     pos = {name: i for i, name in enumerate(fp_tools)}  # name -> row index
#     y_pos = np.arange(len(fp_tools))
#
#     # widen a bit because legend goes on the right
#     fig, ax = plt.subplots(figsize=(10.0, max(3.6, 0.38*len(fp_tools)+1.6)))
#
#     baselines = sorted(cri_plot["Baseline"].unique())
#     nB = len(baselines)
#     jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]
#
#     for j, base in enumerate(baselines):
#         sub = cri_plot[cri_plot["Baseline"] == base].copy()
#         sub = sub[sub["FP_Tool"].astype(str).isin(pos.keys())]
#         if sub.empty:
#             continue
#
#         xs   = sub["CRI_GM"].to_numpy(dtype=float)
#         xerr = sub["CRI_SEM"].to_numpy(dtype=float)
#         ys   = sub["FP_Tool"].astype(str).map(pos).to_numpy(dtype=float)
#
#         ax.errorbar(
#             xs, ys + jitter[j],
#             xerr=xerr, fmt="o", ms=4.5, lw=1.1, capsize=3,
#             color=BASE_COLORS.get(base.split("+")[-1], "#333333"),
#             label=base
#         )
#
#     # vertical reference at 1.0 (only if within the axis later)
#     vline = ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)
#
#     ax.set_yticks(y_pos)
#     ax.set_yticklabels(fp_tools)
#     ax.set_xlabel("CRI  (CR(baseline) / CR(Float compressor))")
#     ax.set_title(title)
#     ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.35)
#     for side in ("top","right"):
#         ax.spines[side].set_visible(False)
#
#     # ==== X limits from DATA (no forced zero) ====
#     all_x  = cri_plot["CRI_GM"].to_numpy(dtype=float)
#     all_se = cri_plot["CRI_SEM"].to_numpy(dtype=float)
#     # guard for NaNs
#     all_x  = all_x[np.isfinite(all_x)]
#     all_se = all_se[np.isfinite(all_se)]
#     if all_x.size:
#         x_low  = np.maximum(all_x - (all_se if all_se.size == all_x.size else 0.0), 1e-12)
#         x_high = all_x + (all_se if all_se.size == all_x.size else 0.0)
#         xmin = float(np.nanmin(x_low))
#         xmax = float(np.nanmax(x_high))
#         pad  = 0.06 * (xmax - xmin if xmax > xmin else max(xmax, 1.0))
#         ax.set_xlim(xmin - pad, xmax + pad)
#         # hide vline if it's outside new range
#         if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]):
#             vline.set_visible(False)
#
#     # ==== Legend OUTSIDE (right) ====
#     handles, labels = ax.get_legend_handles_labels()
#     by_label = dict(zip(labels, handles))
#     ax.legend(
#         by_label.values(), by_label.keys(),
#         title="Baselines",
#         loc="upper left", bbox_to_anchor=(1.02, 1.0),
#         borderaxespad=0.0, frameon=False
#     )
#
#     # leave room on the right for the legend
#     fig.tight_layout(pad=0.6)
#     fig.subplots_adjust(right=0.78)
#
#     fig.savefig(out_png, dpi=300, bbox_inches="tight")
#     fig.savefig(out_pdf, bbox_inches="tight")
#     plt.close(fig)
#
#
# # ========= Load FP long =========
# comb_df = read_any(PATH_COMB)
# if "dataset" not in comb_df.columns:
#     raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")
# fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]
#
# fp_frames = []
# for m in fp_cols:
#     sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
#     sub["compression_tool"] = m
#     fp_frames.append(sub)
#
# if PATH_ALP.exists():
#     alp_df = read_any(PATH_ALP)
#     if {"column","Comp-ratio"}.issubset(alp_df.columns):
#         alp_long = pd.DataFrame({
#             "DatasetName": alp_df["column"].astype(str),
#             "CompressionRatio": pd.to_numeric(alp_df["Comp-ratio"], errors="coerce"),
#             "compression_tool": "ALP"
#         })
#         fp_frames.append(alp_long)
#
# fp_long = pd.concat(fp_frames, ignore_index=True)
# fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()
#
# # ========= Build CRI for each available compressor baseline (TDT) =========
# cri_tables = []
# for comp_name, path in COMPRESSOR_CSVS.items():
#     if not path.exists():
#         continue
#     dfc = read_any(path)
#     dfc = normalize_runtype(dfc)
#     tdt_base = (dfc[dfc["RunType"]=="TDT"][["DatasetName","CompressionRatio"]]
#                 .rename(columns={"CompressionRatio":"Baseline"}))
#     if tdt_base.empty:
#         continue
#     label_prefix = f"TDT+{comp_name}"
#     cri = compute_cri_table(tdt_base, fp_long, label_prefix=label_prefix)
#     if not cri.empty:
#         cri.to_csv(OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv", index=False)
#         cri_tables.append(cri)
#
# if not cri_tables:
#     raise SystemExit("No CRI tables were produced. Check your compressor CSVs and RunType==TDT availability.")
#
# cri_all = pd.concat(cri_tables, ignore_index=True)
# cri_all.to_csv(OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv", index=False)
#
# # ========= One combined plot =========
# plot_cri_table_path_png = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.png"
# plot_cri_table_path_pdf = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.pdf"
# plot_all_baselines_dot(
#     cri_all,
#     out_png=plot_cri_table_path_png,
#     out_pdf=plot_cri_table_path_pdf,
#    # title="CRI: TDT+{Compressor} vs FP Methods"
# )
#
# print("[OK] Wrote:")
# print(" ", plot_cri_table_path_png.as_posix())
# print(" ", plot_cri_table_path_pdf.as_posix())
# print(" ", (OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv").as_posix())
# for comp_name in COMPRESSOR_CSVS:
#     f = OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv"
#     if f.exists():
#         print(" ", f.as_posix())
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
One-figure CRI comparison: TDT+{Zstd, Snappy, Zlib, LZ4, Bzip2, ...} vs FP methods.

CRI(tool) = GM_over_datasets( Baseline_Compressor_Ratio / FP_tool_Ratio )
Baseline is the TDT run of each compressor CSV.

Outputs (in OUT_DIR):
  - CRI_TDT_AllCompressors_vs_FP.{png,pdf}
  - CRI_TDT_{<comp>}_vs_FP.csv  (one per baseline that exists)
  - CRI_TDT_AllCompressors_vs_FP.csv (long table)
"""

import os
import math
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from pathlib import Path

# ========= Paths (EDIT THESE) =========
PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine-all-fp.csv")  # wide: 'dataset' + FP cols
PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")        # optional; flexible loader handles variants

# Per-compressor CSVs (add/remove as needed). Missing files are skipped gracefully.
COMPRESSOR_CSVS = {
    "Zstd":   Path("/home/jamalids/Documents/Sep 6/all/zstd.csv"),
    "Snappy": Path("/home/jamalids/Documents/Sep 6/all/snappy.csv"),
    "Zlib":   Path("/home/jamalids/Documents/Sep 6/all/zlib.csv"),
    "LZ4":    Path("/home/jamalids/Documents/Sep 6/all/lz4.csv"),
    "Bzip2":  Path("/home/jamalids/Documents/Sep 6/all/bzip.csv"),
    # add more if you have them
}

OUT_DIR = Path("/home/jamalids/Documents/Sep 6/plot_cri_all_tdt")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ========= VLDB-ish style =========
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman","Times","Latin Modern Roman","DejaVu Serif"],
    "font.size": 12,
    "axes.labelsize": 12,
    "xtick.labelsize": 11,
    "ytick.labelsize": 11,
    "legend.fontsize": 11,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
})

# ========= Colors (your palette; baseline = TDT + compressor) =========
TOOL_COLORS = {
    'zstd':   '#1f77b4',
    'gzip':   '#ff7f0e',
    'lz4':    '#d62728',
    'fastlz': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvcomp': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a'
}
ALIAS_TO_KEY = {
    'zstd': 'zstd', 'zstandard': 'zstd',
    'gzip': 'gzip',
    'zlib': 'zlib',
    'lz4': 'lz4',
    'snappy': 'snappy',
    'bzip': 'bzip', 'bzip2': 'bzip',
    'fastlz': 'fastlz',
    'fpzip': 'fpzip',
    'huffman': 'huffman',
    'xor': 'xor',
    'nvcomp': 'nvcomp',
}
def _canonical_tool_key(name: str) -> str:
    if not name:
        return ""
    n = name.strip().lower().replace(" ", "")
    return ALIAS_TO_KEY.get(n, n)
def color_for_baseline_label(baseline_label: str) -> str:
    # baseline labels look like "TDT+Zstd"
    comp = baseline_label.split('+', 1)[-1] if '+' in baseline_label else baseline_label
    key = _canonical_tool_key(comp)
    return TOOL_COLORS.get(key, "#333333")

# ========= Helpers =========
def read_any(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.read_csv(path, sep=None, engine="python")

def normalize_dataset_name_series(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip()
    # If sources use file paths/extensions, uncomment:
    # s = s.str.replace(r".*[\\/]", "", regex=True)                 # strip directories
    # s = s.str.replace(r"\.(csv|tsv|parquet|txt|json)$", "", regex=True)  # strip extensions
    return s

def load_alp_flexible(path: Path) -> pd.DataFrame:
    """
    Accept dataset columns: ['DatasetName','dataset','Dataset','column','file','name']
    Accept ratio columns:   ['CompressionRatio','Comp-ratio','comp_ratio','ratio','cr']
    Returns: ['DatasetName','CompressionRatio','compression_tool'='ALP']
    """
    df = read_any(path)
    ds_candidates = ["DatasetName","dataset","Dataset","column","file","name"]
    cr_candidates = ["CompressionRatio","Comp-ratio","comp_ratio","ratio","cr"]
    ds_col = next((c for c in ds_candidates if c in df.columns), None)
    cr_col = next((c for c in cr_candidates if c in df.columns), None)
    if ds_col is None or cr_col is None:
        raise RuntimeError(f"ALP file {path.name} missing dataset/ratio col. Has: {list(df.columns)}")
    out = pd.DataFrame({
        "DatasetName": normalize_dataset_name_series(df[ds_col]),
        "CompressionRatio": pd.to_numeric(df[cr_col], errors="coerce"),
        "compression_tool": "ALP"
    })
    return out[pd.notna(out["CompressionRatio"])].copy()

def gmean_np(x: pd.Series) -> float:
    a = pd.to_numeric(x, errors="coerce").dropna()
    a = a[a > 0]
    if len(a) == 0:
        return float("nan")
    return float(np.exp(np.log(a).mean()))

def sem_np(x: pd.Series) -> float:
    a = pd.to_numeric(x, errors="coerce").dropna()
    if len(a) <= 1:
        return 0.0
    return float(a.std(ddof=1) / math.sqrt(len(a)))

def normalize_runtype(df: pd.DataFrame) -> pd.DataFrame:
    """Unify RunType names and keep necessary columns."""
    if "RunType" not in df.columns:
        raise RuntimeError("Compressor CSV must have a 'RunType' column.")
    repl = {
        "Chunked_TDT_Parallel": "TDT",
        "Chunk-TDT_Parallel":   "TDT",
        "TDT_Chunk_Parallel":   "TDT",
        "Component":            "TDT",
        "Whole":                "standard",
        "Full":                 "standard",
        "Chunked_parallel":     "standard",
        "Standard(Non-blocking)":"standard",
        "Standard":             "standard",
        "standard":             "standard",
        "tdt":                  "TDT",
    }
    out = df.copy()
    out["RunType"] = out["RunType"].replace(repl)
    must = {"DatasetName","RunType","CompressionRatio"}
    if not must.issubset(out.columns):
        miss = must - set(out.columns)
        raise RuntimeError(f"Missing columns in compressor CSV: {miss}")
    return out[["DatasetName","RunType","CompressionRatio"]]

def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
    """
    baseline: ['DatasetName','Baseline']
    fp_long:  ['DatasetName','CompressionRatio','compression_tool']
    returns:  ['FP_Tool','Baseline','Label','N','CRI_GM','CRI_SEM']
    """
    rows = []
    for tool in sorted(fp_long["compression_tool"].dropna().unique()):
        base = (fp_long[fp_long["compression_tool"] == tool]
                [["DatasetName","CompressionRatio"]]
                .rename(columns={"CompressionRatio":"FP"}))
        merged = pd.merge(baseline, base, on="DatasetName", how="inner")
        if len(merged) == 0:
            continue
        ratios = merged["Baseline"] / merged["FP"]
        rows.append({
            "FP_Tool": tool,
            "Baseline": label_prefix,
            "Label": f"{label_prefix}/{tool}",
            "N": int(len(ratios)),
            "CRI_GM": gmean_np(ratios),
            "CRI_SEM": sem_np(ratios),
        })
    return pd.DataFrame(rows).dropna(subset=["CRI_GM"])

def plot_all_baselines_dot(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
                           title: str = "CRI: TDT+{Compressor} vs FP Methods"):
    """
    One figure: y-axis = FP tools, x = CRI, one marker per baseline compressor.
    Error bars = SEM. Vertical line at 1.0. Legend OUTSIDE (right).
    X-axis limits derive from data (no forced 0).
    """
    if cri_long.empty:
        fig, ax = plt.subplots(figsize=(8.2, 4.4))
        ax.set_title(title + " (no data)")
        fig.savefig(out_png, dpi=300, bbox_inches="tight")
        fig.savefig(out_pdf, bbox_inches="tight")
        plt.close(fig)
        return

    # order FP tools by mean CRI across baselines (or customize here)
    order = (cri_long.groupby("FP_Tool")["CRI_GM"].mean()
             .sort_values(ascending=True).index.tolist())

    cri_plot = cri_long.copy()
    cri_plot["FP_Tool"] = pd.Categorical(cri_plot["FP_Tool"], categories=order, ordered=True)
    cri_plot = cri_plot.sort_values(["FP_Tool","Baseline"])

    fp_tools = order
    pos = {name: i for i, name in enumerate(fp_tools)}  # name -> row index
    y_pos = np.arange(len(fp_tools))

    fig, ax = plt.subplots(figsize=(10.0, max(3.6, 0.38*len(fp_tools)+1.6)))

    baselines = sorted(cri_plot["Baseline"].unique())
    nB = len(baselines)
    jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]

    for j, base in enumerate(baselines):
        sub = cri_plot[cri_plot["Baseline"] == base].copy()
        sub = sub[sub["FP_Tool"].astype(str).isin(pos.keys())]
        if sub.empty:
            continue
        xs   = sub["CRI_GM"].to_numpy(dtype=float)
        xerr = sub["CRI_SEM"].to_numpy(dtype=float)
        ys   = sub["FP_Tool"].astype(str).map(pos).to_numpy(dtype=float)

        ax.errorbar(
            xs, ys + jitter[j],
            xerr=xerr, fmt="o", ms=4.5, lw=1.1, capsize=3,
            color=color_for_baseline_label(base),   # <— your palette here
            label=base
        )

    vline = ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(fp_tools)
    ax.set_xlabel("CRI  (GM(baseline) / GM(tool))")
    ax.set_title(title)
    ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.35)
    for side in ("top","right"):
        ax.spines[side].set_visible(False)

    # x-limits from data (no forced zero)
    all_x  = cri_plot["CRI_GM"].to_numpy(dtype=float)
    all_se = cri_plot["CRI_SEM"].to_numpy(dtype=float)
    all_x  = all_x[np.isfinite(all_x)]
    all_se = all_se[np.isfinite(all_se)]
    if all_x.size:
        # be tolerant if SEM length differs
        if all_se.size == all_x.size:
            x_low, x_high = all_x - all_se, all_x + all_se
        else:
            x_low, x_high = all_x, all_x
        xmin = float(np.nanmin(x_low))
        xmax = float(np.nanmax(x_high))
        pad  = 0.06 * (xmax - xmin if xmax > xmin else max(xmax, 1.0))
        ax.set_xlim(xmin - pad, xmax + pad)
        if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]):
            vline.set_visible(False)

    # legend outside on the right, de-duplicated
    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(
        by_label.values(), by_label.keys(),
        title="Baselines",
        loc="upper left", bbox_to_anchor=(1.02, 1.0),
        borderaxespad=0.0, frameon=False
    )
    fig.tight_layout(pad=0.6)
    fig.subplots_adjust(right=0.78)

    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    fig.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)

# ========= Load FP long (wide -> long) =========
comb_df = read_any(PATH_COMB)
if "dataset" not in comb_df.columns:
    raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")

fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]
fp_frames = []
for m in fp_cols:
    sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
    sub["DatasetName"] = normalize_dataset_name_series(sub["DatasetName"])
    sub["compression_tool"] = m
    fp_frames.append(sub)

alp_added = False
if PATH_ALP.exists():
    try:
        alp_long = load_alp_flexible(PATH_ALP)
        fp_frames.append(alp_long)
        alp_added = True
    except Exception as e:
        print(f"[WARN] Could not load ALP from {PATH_ALP}: {e}")
else:
    print(f"[INFO] ALP file not found at {PATH_ALP}")

fp_long = pd.concat(fp_frames, ignore_index=True)
fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()

print("[DEBUG] FP tools loaded:", sorted(fp_long["compression_tool"].unique()))
if alp_added:
    print("[DEBUG] ALP rows:", int((fp_long["compression_tool"] == "ALP").sum()))

# ========= Build CRI for each available compressor baseline (TDT) =========
cri_tables = []
for comp_name, path in COMPRESSOR_CSVS.items():
    if not path.exists():
        continue
    dfc = read_any(path)
    dfc = normalize_runtype(dfc)
    # normalize dataset names to improve joins
    dfc["DatasetName"] = normalize_dataset_name_series(dfc["DatasetName"])

    tdt_base = (dfc[dfc["RunType"]=="TDT"][["DatasetName","CompressionRatio"]]
                .rename(columns={"CompressionRatio":"Baseline"}))
    if tdt_base.empty:
        print(f"[INFO] Skipping {comp_name}: no TDT rows.")
        continue

    label_prefix = f"TDT+{comp_name}"
    cri = compute_cri_table(tdt_base, fp_long, label_prefix=label_prefix)
    if cri.empty:
        print(f"[INFO] Skipping {comp_name}: no overlap with FP datasets.")
        continue

    cri.to_csv(OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv", index=False)
    cri_tables.append(cri)

if not cri_tables:
    raise SystemExit("No CRI tables produced. Check compressor CSVs and TDT availability / dataset name alignment.")

cri_all = pd.concat(cri_tables, ignore_index=True)
cri_all.to_csv(OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv", index=False)

# ========= One combined plot =========
plot_png = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.png"
plot_pdf = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.pdf"
plot_all_baselines_dot(
    cri_all,
    out_png=plot_png,
    out_pdf=plot_pdf,
    title="CRI: TDT+{Compressor} vs FP Methods"
)

print("[OK] Wrote:")
print(" ", plot_png.as_posix())
print(" ", plot_pdf.as_posix())
print(" ", (OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv").as_posix())
for comp_name in COMPRESSOR_CSVS:
    f = OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv"
    if f.exists():
        print(" ", f.as_posix())
# ========= Collect ALL compression ratios (compressors + FP) and save CSVs =========
ratio_frames = []

# 1) Add FP methods (incl. ALP) — already in tidy/long form
# Columns we keep: DatasetName, CompressionRatio, tool_label, source, run_type, compressor
if not fp_long.empty:
    tmp = fp_long[["DatasetName", "CompressionRatio", "compression_tool"]].copy()
    tmp.rename(columns={"compression_tool": "tool_label"}, inplace=True)
    tmp["source"] = "FP"
    tmp["run_type"] = pd.NA
    tmp["compressor"] = pd.NA
    ratio_frames.append(tmp)

# 2) Add compressor runs for ALL available compressors (TDT, standard, etc.)
#    Re-read each compressor CSV so we include *all* RunTypes, not only TDT
for comp_name, path in COMPRESSOR_CSVS.items():
    if not path.exists():
        continue
    dfc_all = read_any(path)
    dfc_all = normalize_runtype(dfc_all)
    dfc_all["DatasetName"] = normalize_dataset_name_series(dfc_all["DatasetName"])

    # keep only rows with valid numeric ratios
    dfc_all["CompressionRatio"] = pd.to_numeric(dfc_all["CompressionRatio"], errors="coerce")
    dfc_all = dfc_all[pd.notna(dfc_all["CompressionRatio"])].copy()
    if dfc_all.empty:
        continue

    # build a readable tool label: "TDT+Zstd" or "Zstd (standard)"
    def _label(row):
        rt = str(row["RunType"])
        if rt == "TDT":
            return f"TDT+{comp_name}"
        else:
            return f"{comp_name} ({rt})"

    tmp = pd.DataFrame({
        "DatasetName": dfc_all["DatasetName"],
        "CompressionRatio": dfc_all["CompressionRatio"],
        "tool_label": dfc_all.apply(_label, axis=1),
        "source": "Compressor",
        "run_type": dfc_all["RunType"],
        "compressor": comp_name,
    })
    ratio_frames.append(tmp)

# 3) Concatenate and save
if ratio_frames:
    all_ratios_long = pd.concat(ratio_frames, ignore_index=True)

    # Optional: sort nicely
    all_ratios_long = all_ratios_long.sort_values(
        by=["source", "tool_label", "DatasetName"], kind="mergesort"
    ).reset_index(drop=True)

    # Write long/tidy CSV
    all_long_path = OUT_DIR / "ALL_CompressionRatios_Long.csv"
    all_ratios_long.to_csv(all_long_path, index=False)

    # Also write a wide pivot: rows = dataset, columns = tool_label
    all_ratios_wide = (
        all_ratios_long
        .pivot_table(index="DatasetName",
                     columns="tool_label",
                     values="CompressionRatio",
                     aggfunc="mean")  # if duplicates exist, mean them
        .reset_index()
    )
    all_wide_path = OUT_DIR / "ALL_CompressionRatios_Wide.csv"
    all_ratios_wide.to_csv(all_wide_path, index=False)

    print("[OK] Wrote all-ratio CSVs:")
    print(" ", all_long_path.as_posix())
    print(" ", all_wide_path.as_posix())
else:
    print("[INFO] No ratio rows found to export.")
