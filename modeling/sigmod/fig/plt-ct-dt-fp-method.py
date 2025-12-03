# #!/usr/bin/env python3
# # VLDB-style CT/DT boxplots (PNG + PDF), log-scale by default (toggleable)
#
# import re
# import os
# import pandas as pd
# import numpy as np
# import matplotlib as mpl
# import matplotlib.pyplot as plt
# from pathlib import Path
#
# # ───────────────── VLDB figure defaults ─────────────────
# # Single-column width ~3.35 in (85mm), but we widen to fit many labels.
# FIG_WIDTH_IN   = 7.0    # ~double-column half; adjust if needed
# FIG_HEIGHT_IN  = 3.2
#
# mpl.rcParams.update({
#     "text.usetex": False,                       # keep TrueType & unicode friendly
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Times", "Latin Modern Roman", "DejaVu Serif"],
#     "font.size": 10,                            # body
#     "axes.labelsize": 10,
#     "axes.titlesize": 10,
#     "xtick.labelsize": 9,
#     "ytick.labelsize": 9,
#     "legend.fontsize": 9,
#     "pdf.fonttype": 42,                         # embed TrueType in PDF
#     "ps.fonttype": 42,
#     "axes.spines.top": False,
#     "axes.spines.right": False,
#     "axes.linewidth": 0.8,
# })
#
# # ───────────────── Inputs/Outputs ─────────────────
# in_path = Path("/home/jamalids/Documents/Sep 6/throughput1.csv")
# out_dir = Path("/home/jamalids/Documents/Sep 6/")
# out_dir.mkdir(parents=True, exist_ok=True)
#
# # Output filenames
# comp_png  = out_dir / "comp_throughput_boxplot.png"
# comp_pdf  = out_dir / "comp_throughput_boxplot.pdf"
# decomp_png = out_dir / "decomp_throughput_boxplot.png"
# decomp_pdf = out_dir / "decomp_throughput_boxplot.pdf"
#
# comp_csv = out_dir / "comp_throughput_long.csv"
# decomp_csv = out_dir / "decomp_throughput_long.csv"
# both_csv = out_dir / "throughput_long.csv"
#
# # ───────────────── Controls ─────────────────
# LOG_SCALE = True  # VLDB figure often fine with log for wide ranges; set False for linear
#
# # ───────────────── Load ─────────────────
# df = pd.read_csv(in_path)
#
# # Identify columns by suffix
# comp_cols  = [c for c in df.columns if re.search(r"(?:_|)CompGBs$", c)]
# decomp_cols = [c for c in df.columns if re.search(r"(?:_|)DecompGBs$", c)]
#
# # ───────────────── Helpers ─────────────────
# def make_long(sub_df: pd.DataFrame, suffix: str) -> pd.DataFrame:
#     """Wide -> long; strip suffix to get tool name."""
#     if sub_df.empty:
#         return pd.DataFrame(columns=["tool", "GBps"])
#     long_df = sub_df.melt(var_name="tool_metric", value_name="GBps")
#     long_df = long_df[pd.to_numeric(long_df["GBps"], errors="coerce").notna()].copy()
#     long_df["GBps"] = long_df["GBps"].astype(float)
#     long_df["tool"] = long_df["tool_metric"].str.replace(fr"_?{suffix}$", "", regex=True)
#     return long_df[["tool", "GBps"]].reset_index(drop=True)
#
# def boxplot_from_long(long_df: pd.DataFrame, title: str, out_png: Path, out_pdf: Path,
#                       log_scale: bool = True):
#     """VLDB-style boxplot: slim spines, rotated x labels, PNG + PDF."""
#     if long_df.empty:
#         fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN))
#         plt.title(title + " (no data)")
#         plt.savefig(out_png, bbox_inches="tight", dpi=300)
#         plt.savefig(out_pdf, bbox_inches="tight")
#         plt.close(fig)
#         return
#
#     # Prepare data grouped by tool
#     grouped = long_df.groupby("tool")["GBps"].apply(list)
#     labels  = list(grouped.index)
#     data    = [grouped[k] for k in labels]
#
#     fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN))
#     ax = plt.gca()
#
#     # Show whiskers at min/max to reflect full spread clearly
#     bp = ax.boxplot(
#         data,
#         showmeans=True,
#         whis=(0, 100),
#         widths=0.6,
#         medianprops=dict(linewidth=1.2),
#         meanprops=dict(marker='o', markersize=3, markerfacecolor='none'),
#         boxprops=dict(linewidth=0.9),
#         whiskerprops=dict(linewidth=0.9),
#         capprops=dict(linewidth=0.9),
#     )
#
#     if log_scale:
#         ax.set_yscale("log")
#         ax.set_ylabel("GB/s (log scale)")
#         # Hide minor tick clutter on log if desired:
#         ax.yaxis.set_minor_locator(mpl.ticker.LogLocator(subs=(1.0,), numticks=12))
#     else:
#         ax.set_ylabel("GB/s")
#         # Linear padding
#         flat = pd.Series([v for lst in data for v in lst], dtype=float)
#         flat = flat[np.isfinite(flat)]
#         if not flat.empty:
#             vmin, vmax = float(flat.min()), float(flat.max())
#             pad = 0.05 * (vmax - vmin if vmax > vmin else max(abs(vmax), 1.0))
#             ax.set_ylim(vmin - pad, vmax + pad)
#         ax.yaxis.set_major_locator(mpl.ticker.MaxNLocator(nbins=6))
#         sf = mpl.ticker.ScalarFormatter(useMathText=False)
#         sf.set_scientific(False); sf.set_useOffset(False)
#         ax.yaxis.set_major_formatter(sf)
#
#     ax.set_title(title)
#     ax.set_xticks(range(1, len(labels) + 1))
#     ax.set_xticklabels(labels, rotation=45, ha="right")
#     ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.35)
#
#     plt.tight_layout()
#     plt.savefig(out_png, bbox_inches="tight", dpi=300)
#     plt.savefig(out_pdf, bbox_inches="tight")
#     plt.close(fig)
#
# # ───────────────── Build long ─────────────────
# comp_long   = make_long(df[comp_cols], "CompGBs")   if comp_cols else pd.DataFrame(columns=["tool","GBps"])
# decomp_long = make_long(df[decomp_cols], "DecompGBs") if decomp_cols else pd.DataFrame(columns=["tool","GBps"])
#
# # Save CSVs (long form)
# comp_long.to_csv(comp_csv, index=False)
# decomp_long.to_csv(decomp_csv, index=False)
# both = pd.concat(
#     [comp_long.assign(metric="CompGBs"),
#      decomp_long.assign(metric="DecompGBs")],
#     ignore_index=True
# )
# both.to_csv(both_csv, index=False)
#
# # ───────────────── Render ─────────────────
# boxplot_from_long(comp_long,   "Compression Throughput (GB/s) by Tool",   comp_png,   comp_pdf,   log_scale=LOG_SCALE)
# boxplot_from_long(decomp_long, "Decompression Throughput (GB/s) by Tool", decomp_png, decomp_pdf, log_scale=LOG_SCALE)
#
# # ───────────────── Summary ─────────────────
# print({
#     "comp_cols_found": comp_cols,
#     "decomp_cols_found": decomp_cols,
#     "outputs": {
#         "comp_csv": str(comp_csv),
#         "decomp_csv": str(decomp_csv),
#         "both_csv": str(both_csv),
#         "comp_png": str(comp_png),
#         "comp_pdf": str(comp_pdf),
#         "decomp_png": str(decomp_png),
#         "decomp_pdf": str(decomp_pdf),
#     }
# })
# # --zstd
# # "/home/jamalids/Documents/Sep 6/zstd/zstd.csv"
# # --alp
# # "/home/jamalids/Documents/Sep 6/alp/alp_all.csv"
# # --elf
# # "/home/jamalids/Documents/Sep 6/elf/elf_all.csv"
# # --size
# # "/home/jamalids/Documents/Sep 6/DatasetId.csv"
# # --out
# # "/home/jamalids/Documents/Sep 6/throughput.csv"
#!/usr/bin/env python3
# VLDB-style CT/DT boxplots (PNG + PDF), log-scale by default (toggleable)
import re
import os
import pandas as pd
import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
from pathlib import Path

# ───────────────── VLDB figure defaults ─────────────────
FIG_WIDTH_IN   = 7.0
FIG_HEIGHT_IN  = 3.2

mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "Latin Modern Roman", "DejaVu Serif"],
    "font.size": 10,
    "axes.labelsize": 10,
    "axes.titlesize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
})

# ───────────────── Inputs/Outputs ─────────────────
in_path = Path("/home/jamalids/Documents/Sep 6/throughput-ff.csv")
out_dir = Path("/home/jamalids/Documents/Sep 6/throughput-fp")
out_dir.mkdir(parents=True, exist_ok=True)

# Output filenames
comp_png   = out_dir / "comp_throughput_boxplot.png"
comp_pdf   = out_dir / "comp_throughput_fp.pdf"
decomp_png = out_dir / "decomp_throughput_boxplot.png"
decomp_pdf = out_dir / "decomp_throughput_fp.pdf"

comp_csv = out_dir / "comp_throughput_long.csv"
decomp_csv = out_dir / "decomp_throughput_long.csv"
both_csv = out_dir / "throughput_long.csv"

# ───────────────── Controls ─────────────────
LOG_SCALE = True  # set False for linear

# ───────────────── Load ─────────────────
df = pd.read_csv(in_path)

# Identify columns by suffix
comp_cols   = [c for c in df.columns if re.search(r"(?:_|)CompGBs$", c)]
decomp_cols = [c for c in df.columns if re.search(r"(?:_|)DecompGBs$", c)]

# ───────────────── Helpers ─────────────────
def make_long(sub_df: pd.DataFrame, suffix: str) -> pd.DataFrame:
    """Wide -> long; strip suffix to get tool name."""
    if sub_df.empty:
        return pd.DataFrame(columns=["tool", "GBps"])
    long_df = sub_df.melt(var_name="tool_metric", value_name="GBps")
    long_df = long_df[pd.to_numeric(long_df["GBps"], errors="coerce").notna()].copy()
    long_df["GBps"] = long_df["GBps"].astype(float)
    long_df["tool"] = long_df["tool_metric"].str.replace(fr"_?{suffix}$", "", regex=True)
    return long_df[["tool", "GBps"]].reset_index(drop=True)

# ───────────────── Canonicalize + filter to 4 tools ─────────────────
ORDERED_TOOLS = ["ALP", "Zstd", "TDT+zstd", "FPZIP"]

def _canonical_display(name: str) -> str | None:
    """Map many possible column/tool variants to our 4 canonical display names."""
    if not isinstance(name, str):
        return None
    k = name.strip().lower()
    k = k.replace("_", "").replace("-", "").replace(" ", "")
    k = k.replace("plus", "+")  # e.g., "tdtpluszstd" → "tdt+zstd"
    if k.startswith("alp"):                  return "ALP"
    if k in {"zstd", "zst"}:                 return "Zstd"
    if k in {"tdt+zstd", "tdtzstd"}:         return "TDT+zstd"
    if k.startswith("fpzip"):                return "FPZIP"
    return None

def _filter_and_order(long_df: pd.DataFrame) -> pd.DataFrame:
    """Keep only the 4 target tools, collapse variants to canonical names, and order."""
    if long_df.empty:
        return long_df
    df2 = long_df.copy()
    df2["tool"] = df2["tool"].map(_canonical_display)
    df2 = df2[df2["tool"].notna()]
    df2["tool"] = pd.Categorical(df2["tool"], categories=ORDERED_TOOLS, ordered=True)
    df2 = df2.sort_values("tool").reset_index(drop=True)
    return df2

# Optional: ensure pretty caps for display (already canonical, but keep robust)
def _cap_for_display(name: str) -> str:
    if not isinstance(name, str):
        return name
    key = name.strip().lower().replace("-", "").replace("_", "")
    if key.startswith("alp"):        return "ALP"
    if key.startswith("elf"):        return "ELF"
    if key.startswith("tdt+zstd") or key.startswith("tdtzstd"): return "TDT+zstd"
    if key.startswith("fpzip"):      return "FPZIP"
    if key in {"zstd", "zst"}:       return "Zstd"
    return name

def boxplot_from_long(long_df: pd.DataFrame, title: str, out_png: Path, out_pdf: Path,
                      log_scale: bool = True, y_label_base: str = "Throughput"):
    """VLDB-style boxplot with configurable y-axis label base."""
    if long_df.empty:
        fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN))
        plt.title(title + " (no data)")
        plt.savefig(out_png, bbox_inches="tight", dpi=300)
        plt.savefig(out_pdf, bbox_inches="tight")
        plt.close(fig)
        return

    # Prepare data grouped by tool (in categorical order)
    grouped = long_df.groupby("tool", observed=True)["GBps"].apply(list)
    labels  = list(grouped.index.astype(str))
    data    = [grouped[k] for k in grouped.index]

    display_labels = [_cap_for_display(x) for x in labels]

    fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN))
    ax = plt.gca()

    # Show whiskers at min/max to reflect full spread clearly
    ax.boxplot(
        data,
        showmeans=True,
        whis=(0, 100),
        widths=0.6,
        medianprops=dict(linewidth=1.2),
        meanprops=dict(marker='o', markersize=3, markerfacecolor='none'),
        boxprops=dict(linewidth=0.9),
        whiskerprops=dict(linewidth=0.9),
        capprops=dict(linewidth=0.9),
    )

    if log_scale:
        ax.set_yscale("log")
        ax.set_ylabel(f"{y_label_base} (GB/s)")
        ax.yaxis.set_minor_locator(mpl.ticker.LogLocator(subs=(1.0,), numticks=12))
    else:
        ax.set_ylabel(f"{y_label_base} (GB/s)")
        flat = pd.Series([v for lst in data for v in lst], dtype=float)
        flat = flat[np.isfinite(flat)]
        if not flat.empty:
            vmin, vmax = float(flat.min()), float(flat.max())
            pad = 0.05 * (vmax - vmin if vmax > vmin else max(abs(vmax), 1.0))
            ax.set_ylim(vmin - pad, vmax + pad)
        ax.yaxis.set_major_locator(mpl.ticker.MaxNLocator(nbins=6))
        sf = mpl.ticker.ScalarFormatter(useMathText=False)
        sf.set_scientific(False); sf.set_useOffset(False)
        ax.yaxis.set_major_formatter(sf)

    ax.set_title(title)
    ax.set_xticks(range(1, len(labels) + 1))
    ax.set_xticklabels(display_labels, rotation=45, ha="right")
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.35)

    plt.tight_layout()
    plt.savefig(out_png, bbox_inches="tight", dpi=300)
    plt.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)

# ───────────────── Build long ─────────────────
comp_long   = make_long(df[comp_cols], "CompGBs")     if comp_cols else pd.DataFrame(columns=["tool","GBps"])
decomp_long = make_long(df[decomp_cols], "DecompGBs") if decomp_cols else pd.DataFrame(columns=["tool","GBps"])

# Apply filter + canonicalization + ordering
comp_long   = _filter_and_order(comp_long)
decomp_long = _filter_and_order(decomp_long)

# Save CSVs (long form) — now only 4 tools are present
comp_long.to_csv(comp_csv, index=False)
decomp_long.to_csv(decomp_csv, index=False)
both = pd.concat(
    [comp_long.assign(metric="CompGBs"),
     decomp_long.assign(metric="DecompGBs")],
    ignore_index=True
)
both.to_csv(both_csv, index=False)

# ───────────────── Render ─────────────────
boxplot_from_long(
    comp_long, "", comp_png, comp_pdf,
    log_scale=LOG_SCALE, y_label_base="Compression throughput"
)
boxplot_from_long(
    decomp_long, "", decomp_png, decomp_pdf,
    log_scale=LOG_SCALE, y_label_base="Decompression throughput"
)

# ───────────────── Summary ─────────────────
print({
    "comp_cols_found": comp_cols,
    "decomp_cols_found": decomp_cols,
    "outputs": {
        "comp_csv": str(comp_csv),
        "decomp_csv": str(decomp_csv),
        "both_csv": str(both_csv),
        "comp_png": str(comp_png),
        "comp_pdf": str(comp_pdf),
        "decomp_png": str(decomp_png),
        "decomp_pdf": str(decomp_pdf),
    }
})
