#!/usr/bin/env python3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.ticker import LogLocator, NullFormatter, FuncFormatter
from pathlib import Path
import re

# ---- Style ----
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# Paths (edit for your machine)
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_RUNTYPE_2group_cleanx")
OUT_CSV = OUT_PREFIX.with_suffix(".csv")
OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
OUT_PNG = OUT_PREFIX.with_suffix(".png")
# <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<

# Axis scales
LOG_X = True
LOG_Y = False

# ---- Load ----
df = pd.read_csv(CSV_PATH)

# ---- Metric columns (auto) ----
def col_match(cands, regexes):
    for c in cands:
        low = c.lower()
        if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
            return c
    return None

CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])

# Required columns
if CR_COL is None or CT_COL is None or DT_COL is None:
    raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
if "compression_tool" not in df.columns or "RunType" not in df.columns:
    raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")

# ---- Restrict to general-purpose tools ----
allowed = {"lz4", "zstd", "bzip", "zlib", "snappy"}
df = df[df["compression_tool"].str.lower().isin(allowed)].copy()

# ---- Build 2-group label (no per-tool grouping)
def two_group_label(rt_val: str) -> str:
    rt = str(rt_val).lower()
    if "tdt" in rt:
        return "TDT + general-purpose tools"
    return "general-purpose compression tools"

df["two_group_label"] = df["RunType"].map(two_group_label)

# ---- Positive numeric helper ----
def pos(x):
    x = pd.to_numeric(x, errors="coerce")
    return x[(x > 0) & np.isfinite(x)]

df["CR"] = pos(df[CR_COL])
df["CT"] = pos(df[CT_COL])
df["DT"] = pos(df[DT_COL])

df_valid = df.dropna(subset=["two_group_label", "CR", "CT", "DT"]).copy()
if df_valid.empty:
    raise SystemExit("No valid rows after filtering to the two groups with positive CR/CT/DT.")

# ---- Geometric mean ----
def gmean(series):
    x = pd.to_numeric(series, errors="coerce")
    x = x[(x > 0) & np.isfinite(x)]
    if x.empty:
        return np.nan
    return float(np.exp(np.log(x).mean()))

agg = (
    df_valid.groupby("two_group_label", as_index=True)
    .agg(
        CR_gmean=("CR", gmean),
        CT_gmean=("CT", gmean),
        DT_gmean=("DT", gmean),
        n_points=("CR", "size"),
    )
)

# ---- Fixed order: standard then TDT (if present)
order = ["general-purpose compression tools", "TDT + general-purpose tools"]
present = [k for k in order if k in agg.index]
extras  = [k for k in agg.index if k not in present]
agg     = agg.loc[present + sorted(extras, key=str.lower)]

# Save table
agg_rounded = agg.round(3)
agg_rounded.to_csv(OUT_CSV)

# ---- Colors: TDT = black, Standard = light gray
STD_COLOR = "#bfbfbf"   # light gray
TDT_COLOR = "#000000"   # pure black

series_colors = {
    "general-purpose compression tools": STD_COLOR,
    "TDT + general-purpose tools": TDT_COLOR
}

# ---- Plot ----
fig, ax = plt.subplots(figsize=(6.8, 4.6))
for label, r in agg.iterrows():
    ax.scatter(
        float(r["CT_gmean"]), float(r["CR_gmean"]),
        s=120,
        edgecolors="black" if label != "TDT + general-purpose tools" else "white",
        linewidths=0.9,
        label=label, zorder=3, color=series_colors.get(label, "#333333")
    )

# Axes scaling/labels
if LOG_X:
    ax.set_xscale("log", base=10)
if LOG_Y:
    ax.set_yscale("log")
ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
ax.set_ylabel("Compression Ratio, CR (gmean)")

# --- Clean up the log X axis (CT) ---
# Major ticks at 1, 2, 5 within each decade; minor ticks hidden
ax.xaxis.set_major_locator(LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))
ax.xaxis.set_minor_locator(LogLocator(base=10.0, subs=np.arange(1, 10) * 0.1))
ax.xaxis.set_minor_formatter(NullFormatter())
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, pos: f"{v:g}"))

# Reasonable x-limits padded ~20%
xmin = max(1e-12, float(agg["CT_gmean"].min()))
xmax = float(agg["CT_gmean"].max())
ax.set_xlim(xmin / 1.2, xmax * 1.2)

ax.grid(True, which="both", linestyle=":", linewidth=0.6, alpha=0.6)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)

# ---- Legend outside the plot (right side) ----
handles, labels = ax.get_legend_handles_labels()
seen, H, L = set(), [], []
for h, l in zip(handles, labels):
    if l not in seen:
        H.append(h); L.append(l); seen.add(l)

leg = ax.legend(
    H, L, title="compression_tool",
    loc="upper left", bbox_to_anchor=(1.02, 1.0),
    borderaxespad=0.0, frameon=True
)
leg.get_frame().set_alpha(0.9)

# Leave space at right for the legend
fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])

# ---- Slanted (45°) DT annotations with overlap-aware stacking ----
def annotate_slanted_dt(ax, df_points, *, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
    """
    Place 'DT X.XX GB/s' at a slanted angle above each point (default 45°).
    Labels are stacked upward to avoid overlapping earlier labels that are
    horizontally close (±hpad_px). Placement uses pixel coords for stability.
    """
    fig = ax.figure
    renderer = fig.canvas.get_renderer()

    # Measure rotated label sizes in pixels
    entries, temps = [], []
    for key, row in df_points.iterrows():
        x = float(row["CT_gmean"]); y = float(row["CR_gmean"])
        d = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
        label = "DT n/a" if not np.isfinite(d) else f"DT {d:.2f} GB/s"

        x_px, y_px = ax.transData.transform((x, y))

        t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
                    va="bottom", ha="center", visible=False)
        temps.append(t)
        fig.canvas.draw()
        bb = t.get_window_extent(renderer=renderer)  # rotated bbox

        entries.append({
            "key": key, "label": label,
            "x_px": x_px, "y_px": y_px,
            "w_px": bb.width, "h_px": bb.height
        })

    for t in temps:
        t.remove()

    # Sort by screen x so neighbors handled together
    entries.sort(key=lambda e: e["x_px"])

    placed = []
    dpi = fig.dpi
    px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset

    for e in entries:
        y_bottom = e["y_px"] + base_px
        x_left   = e["x_px"] - e["w_px"] / 2.0
        x_right  = e["x_px"] + e["w_px"] / 2.0

        top_needed = y_bottom
        for p in placed:
            overlap_h = not (x_right < p["x_left"] - hpad_px or
                             x_left  > p["x_right"] + hpad_px)
            if overlap_h:
                top_needed = max(top_needed, p["y_top"] + vpad_px)

        y_bottom = top_needed
        y_top    = y_bottom + e["h_px"]

        ax.annotate(
            e["label"],
            xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
            xytext=(0, px2pt(y_bottom - e["y_px"])),
            textcoords="offset points",
            rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
            arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
            zorder=4, clip_on=False
        )

        placed.append({
            "x_left": x_left, "x_right": x_right,
            "y_top": y_top, "y_bottom": y_bottom
        })

# Add the 45° annotations
annotate_slanted_dt(ax, agg, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)

# ---- Save ----
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")

print(f"Saved table to: {OUT_CSV}")
print(f"Saved figure (PDF) to: {OUT_PDF}")
print(f"Saved figure (PNG) to: {OUT_PNG}")
