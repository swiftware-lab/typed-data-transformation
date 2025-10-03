# # Read the uploaded CSV, extract *_CompGBs and *_DecompGBs columns,
# # save long-form CSVs, and create two box plots (compression & decompression).
#
# import re
# import os
# import pandas as pd
# import matplotlib.pyplot as plt
# from pathlib import Path
#
#
# in_path = Path("/home/jamalids/Documents/Sep 6/throughput1.csv")
# out_dir = Path("/home/jamalids/Documents/Sep 6/")
# out_dir.mkdir(parents=True, exist_ok=True)
#
# # Load CSV
# df = pd.read_csv(in_path)
#
# # Identify columns by suffix
# comp_cols = [c for c in df.columns if re.search(r"(?:_|)CompGBs$", c)]
# decomp_cols = [c for c in df.columns if re.search(r"(?:_|)DecompGBs$", c)]
#
# # Helper to convert wide -> long and strip suffix to get tool name
# def make_long(sub_df: pd.DataFrame, suffix: str) -> pd.DataFrame:
#     long_df = sub_df.melt(var_name="tool_metric", value_name="GBps")
#     # Drop NaNs and non-finite
#     long_df = long_df[pd.to_numeric(long_df["GBps"], errors="coerce").notna()].copy()
#     long_df["GBps"] = long_df["GBps"].astype(float)
#     # Extract tool (remove optional underscore + suffix at the end)
#     long_df["tool"] = long_df["tool_metric"].str.replace(fr"_?{suffix}$", "", regex=True)
#     long_df = long_df[["tool", "GBps"]].reset_index(drop=True)
#     return long_df
#
# comp_long = make_long(df[comp_cols], "CompGBs") if comp_cols else pd.DataFrame(columns=["tool", "GBps"])
# decomp_long = make_long(df[decomp_cols], "DecompGBs") if decomp_cols else pd.DataFrame(columns=["tool", "GBps"])
#
# # Save CSVs
# comp_csv = out_dir / "comp_throughput_long.csv"
# decomp_csv = out_dir / "decomp_throughput_long.csv"
# both_csv = out_dir / "throughput_long.csv"
#
# comp_long.to_csv(comp_csv, index=False)
# decomp_long.to_csv(decomp_csv, index=False)
#
# both = pd.concat(
#     [
#         comp_long.assign(metric="CompGBs"),
#         decomp_long.assign(metric="DecompGBs"),
#     ],
#     ignore_index=True
# )
# both.to_csv(both_csv, index=False)
#
#
#
# # Create box plots (separate figures) without specifying colors or styles
# def boxplot_from_long(long_df: pd.DataFrame, title: str, out_png: Path):
#     if long_df.empty:
#         # Create an empty placeholder plot to keep behavior predictable
#         fig = plt.figure()
#         plt.title(title + " (no data)")
#         plt.savefig(out_png, bbox_inches="tight")
#         plt.close(fig)
#         return
#
#     # Prepare data grouped by tool
#     grouped = long_df.groupby("tool")["GBps"].apply(list)
#     labels = list(grouped.index)
#     data = [grouped[k] for k in labels]
#
#     fig = plt.figure(figsize=(max(6, len(labels) * 0.6), 5))
#     plt.boxplot(data, showmeans=True)
#     #plt.yscale("log")
#     plt.xticks(range(1, len(labels) + 1), labels, rotation=45, ha="right")
#     plt.ylabel("GB/s")
#     plt.title(title)
#     plt.tight_layout()
#     plt.savefig(out_png, bbox_inches="tight")
#     plt.close(fig)
#
# comp_png = out_dir / "comp_throughput_boxplot.png"
# decomp_png = out_dir / "decomp_throughput_boxplot.png"
#
# boxplot_from_long(comp_long, "Compression Throughput (GB/s) by Tool", comp_png)
# boxplot_from_long(decomp_long, "Decompression Throughput (GB/s) by Tool", decomp_png)
#
# {
#     "comp_cols_found": comp_cols,
#     "decomp_cols_found": decomp_cols,
#     "outputs": {
#         "comp_csv": str(comp_csv),
#         "decomp_csv": str(decomp_csv),
#         "both_csv": str(both_csv),
#         "comp_png": str(comp_png),
#         "decomp_png": str(decomp_png),
#     }
# }
# Read CSV, extract *_CompGBs / *_DecompGBs, save long-form CSVs,
# make two boxplots:
#  - Compression: regular linear y-axis (nice ticks)
#  - Decompression: one plot with a CUSTOM NON-UNIFORM y-axis where the y-ticks
#    are EXACTLY the given values and are spaced evenly (by label order),
#    NOT by numeric distance.

#!/usr/bin/env python3
# Read CSV, extract *_CompGBs / *_DecompGBs, save long-form CSVs,
# make two boxplots:
#  - Compression: regular linear y-axis (no scientific notation)
#  - Decompression: custom NON-UNIFORM y-axis with exact tick values, evenly spaced by label order
#!/usr/bin/env python3
# Make boxplots for CT/DT with custom NON-UNIFORM y-axes (string-like ticks, evenly spaced by order)

import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FixedFormatter
from pathlib import Path

# ---------- paths ----------
in_path = Path("/home/jamalids/Documents/Sep 6/throughput1.csv")
out_dir = Path("/home/jamalids/Documents/Sep 6/throughput1-out")
out_dir.mkdir(parents=True, exist_ok=True)

# ---------- load ----------
df = pd.read_csv(in_path)

# ---------- pick columns ----------
comp_cols   = [c for c in df.columns if re.search(r"(?:_|)CompGBs$",   c)]
decomp_cols = [c for c in df.columns if re.search(r"(?:_|)DecompGBs$", c)]

# ---------- helpers ----------
def make_long(sub_df: pd.DataFrame, suffix: str) -> pd.DataFrame:
    if sub_df.empty:
        return pd.DataFrame(columns=["tool", "GBps"])
    long_df = sub_df.melt(var_name="tool_metric", value_name="GBps")
    long_df = long_df[pd.to_numeric(long_df["GBps"], errors="coerce").notna()].copy()
    long_df["GBps"] = long_df["GBps"].astype(float)
    long_df["tool"] = long_df["tool_metric"].str.replace(fr"_?{suffix}$", "", regex=True)
    return long_df[["tool", "GBps"]].reset_index(drop=True)

def make_piecewise_scale(ticks):
    """
    Map data values (ascending tick list) to evenly spaced positions 0..N-1.
    Returns forward (data->axis) and inverse (axis->data).
    """
    x = np.asarray(ticks, dtype=float)               # data-space tick values (ascending)
    u = np.arange(len(x), dtype=float)               # equal spacing

    def forward(y):
        y = np.asarray(y, dtype=float)
        out = np.interp(y, x, u)
        # clamp outside the range so out-of-range values don't blow up the scale
        out = np.where(y < x[0], u[0], out)
        out = np.where(y > x[-1], u[-1], out)
        return out

    def inverse(v):
        v = np.asarray(v, dtype=float)
        return np.interp(v, u, x)

    return forward, inverse

def boxplot_custom_nonuniform_axis(long_df: pd.DataFrame, title: str, out_png: Path, custom_ticks: list[float]):
    """
    Single plot with a NON-UNIFORM y-axis:
      - y-ticks are exactly 'custom_ticks' (in that order)
      - ticks are spaced evenly (not proportional to numeric distance)
      - labels shown exactly as strings
      - whiskers at min/max (whis=(0,100))
    """
    if long_df.empty:
        fig = plt.figure()
        plt.title(title + " (no data)")
        plt.savefig(out_png, bbox_inches="tight"); plt.close(fig); return

    grouped = long_df.groupby("tool")["GBps"].apply(list)
    tools   = list(grouped.index)
    data    = [grouped[t] for t in tools]

    # Build & apply function scale (Matplotlib ≥ 3.5 supports 'function' scale)
    forward, inverse = make_piecewise_scale(custom_ticks)

    fig = plt.figure(figsize=(max(6, len(tools) * 0.75), 6))
    plt.boxplot(data, showmeans=True, whis=(0, 100))
    ax = plt.gca()

    # Set function scale (non-uniform axis)
    ax.set_yscale('function', functions=(forward, inverse))

    # Exact ticks & labels (use given order and string form)
    ax.yaxis.set_major_locator(FixedLocator(custom_ticks))
    ax.yaxis.set_major_formatter(FixedFormatter([str(t) for t in custom_ticks]))

    # Limits: first→last tick (data space)
    ax.set_ylim(custom_ticks[0], custom_ticks[-1])

    plt.xticks(range(1, len(tools) + 1), tools, rotation=45, ha="right")
    plt.ylabel("GB/s (custom non-uniform)")
    plt.title(title)
    plt.tight_layout(); plt.savefig(out_png, bbox_inches="tight"); plt.close(fig)

# ---------- build long ----------
comp_long   = make_long(df[comp_cols],   "CompGBs")   if comp_cols   else pd.DataFrame(columns=["tool","GBps"])
decomp_long = make_long(df[decomp_cols], "DecompGBs") if decomp_cols else pd.DataFrame(columns=["tool","GBps"])

# ---------- save CSVs ----------
comp_csv = out_dir / "comp_throughput_long.csv"
decomp_csv = out_dir / "decomp_throughput_long.csv"
both_csv = out_dir / "throughput_long.csv"

comp_long.to_csv(comp_csv, index=False)
decomp_long.to_csv(decomp_csv, index=False)
both = pd.concat([comp_long.assign(metric="CompGBs"),
                  decomp_long.assign(metric="DecompGBs")], ignore_index=True)
both.to_csv(both_csv, index=False)

# ---------- custom tick lists ----------
custom_ct_ticks = [0, 0.000001, 0.000002, 0.5, 0.75, 1.03, 2,3,4, 6, 8]
custom_dt_ticks = [0, 0.000001, 0.000002, 0.5, 0.75, 1.03, 2, 8.37, 11,15,16 ,27, 44]

# ---------- plots (both non-uniform) ----------
comp_png   = out_dir / "comp_throughput_boxplot_nonuniform.png"
decomp_png = out_dir / "decomp_throughput_boxplot_nonuniform.png"

boxplot_custom_nonuniform_axis(
    comp_long, "Compression Throughput (GB/s) by Tool",
    comp_png, custom_ticks=custom_ct_ticks
)
boxplot_custom_nonuniform_axis(
    decomp_long, "Decompression Throughput (GB/s) by Tool",
    decomp_png, custom_ticks=custom_dt_ticks
)

# ---------- report ----------
print({
    "outputs": {
        "comp_csv": str(comp_csv),
        "decomp_csv": str(decomp_csv),
        "both_csv": str(both_csv),
        "comp_png": str(comp_png),
        "decomp_png": str(decomp_png),
    }
})
