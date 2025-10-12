import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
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
# Paths (edit these for your machine)
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus45")
OUT_CSV = OUT_PREFIX.with_suffix(".csv")
OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
OUT_PNG = OUT_PREFIX.with_suffix(".png")
# <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<

# Axis scales
LOG_X = True
LOG_Y = False  # set True if you want DT on a log y-axis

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

# ---- Restrict tools ----
allowed = { "zstd", "bzip", "zlib", "snappy"}
df = df[df["compression_tool"].str.lower().isin(allowed)].copy()

# ---- Label by RunType ----
def make_label(row):
    base = row["compression_tool"].lower()
    rt = str(row["RunType"]).lower()
    return f"tdt+{base}" if "tdt" in rt else base

df["compression_tool_label"] = df.apply(make_label, axis=1)

# ---- Positive numeric helper ----
def pos(x):
    x = pd.to_numeric(x, errors="coerce")
    return x[(x > 0) & np.isfinite(x)]

df["CR"] = pos(df[CR_COL])
df["CT"] = pos(df[CT_COL])
df["DT"] = pos(df[DT_COL])

df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
if df_valid.empty:
    raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")

# ---- Geometric mean ----
def gmean(series):
    x = pd.to_numeric(series, errors="coerce")
    x = x[(x > 0) & np.isfinite(x)]
    if x.empty:
        return np.nan
    return float(np.exp(np.log(x).mean()))

agg = (
    df_valid.groupby("compression_tool_label", as_index=True)
    .agg(
        CR_gmean=("CR", gmean),
        CT_gmean=("CT", gmean),
        DT_gmean=("DT", gmean),
        n_points=("CR", "size"),
    )
)

# ---- Order ----
order = [
    "zstd","tdt+zstd",

    "bzip","tdt+bzip",
    "zlib","tdt+zlib",
    "snappy","tdt+snappy"
]
present = [k for k in order if k in agg.index]
extras = [k for k in agg.index if k not in present]
agg = agg.loc[present + sorted(extras, key=str.lower)]

# Save table
agg_rounded = agg.round(3)
agg_rounded.to_csv(OUT_CSV)

# ---- Color palette (matplotlib-only) ----
def hex_to_rgb(hex_str):
    hex_str = hex_str.strip().lstrip("#")
    return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))

def rgb_to_hex(rgb):
    r, g, b = rgb
    return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))

def blend_with_white(hex_color, alpha=0.55):
    """Lighten a hex color by blending with white; alpha is weight of the base color."""
    r, g, b = hex_to_rgb(hex_color)
    r2 = alpha*r + (1-alpha)*1.0
    g2 = alpha*g + (1-alpha)*1.0
    b2 = alpha*b + (1-alpha)*1.0
    return rgb_to_hex((r2, g2, b2))

tool_colors = {
    'zstd':   '#1f77b4',
    'gzip':   '#ff7f0e',
    'lz4':    '#d62728',
    'FastLZ': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvCOMP': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a'
}

final_palette = {}
for tool, col in tool_colors.items():
    final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
    final_palette[f'{tool} (TDT)'] = col

def label_to_palette_key(lbl: str):
    if lbl.startswith("tdt+"):
        base = lbl.split("+", 1)[1]
        return f"{base} (TDT)"
    else:
        return f"{lbl} (standard)"

series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}

# ---- Plot (x=CT, y=DT) ----
fig, ax = plt.subplots(figsize=(6.8, 4.6))
for label, r in agg.iterrows():
    ax.scatter(
        float(r["CT_gmean"]), float(r["DT_gmean"]),   # << y is DT now
        s=90, edgecolors="black", linewidths=0.6,
        label=label, zorder=3, color=series_colors[label]
    )

if LOG_X: ax.set_xscale("log")
if LOG_Y: ax.set_yscale("log")
ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
ax.set_ylabel("Decompression Throughput, DT (GB/s, gmean)")  # << updated

# ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major",
#         linestyle=":", linewidth=0.6, alpha=0.6)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)

# ---- Legend outside the plot (right side) ----
handles, labels = ax.get_legend_handles_labels()
seen, H, L = set(), [], []
for h, l in zip(handles, labels):
    if l not in seen:
        H.append(h); L.append(l); seen.add(l)

leg = ax.legend(
    H, L,
    loc="upper left", bbox_to_anchor=(1.02, 1.0),
    borderaxespad=0.0, frameon=True
)
leg.get_frame().set_alpha(0.9)

# Leave space at right for the legend
fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])

# ---- Slanted annotations (show CR instead of DT) ----
def annotate_slanted_cr1(ax, df_points, *, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
    """
    Place 'CR X.XX×' at a slanted angle above each point.
    Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
    Overlap-aware upward stacking in pixel coordinates.
    """
    fig = ax.figure
    renderer = fig.canvas.get_renderer()

    # Measure rotated label sizes in pixels
    entries, temps = [], []
    for key, row in df_points.iterrows():
        x = float(row["CT_gmean"])
        y = float(row["DT_gmean"])
        cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
        label = "CR n/a" if not np.isfinite(cr) else f"CR {cr:.2f}×"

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
def annotate_slanted_cr(ax, df_points, *, rotation_deg=90, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
    """
    Place 'Compression ratio X.XX×' at a slanted angle above each point.
    Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
    Overlap-aware upward stacking in pixel coordinates.
    """
    fig = ax.figure
    renderer = fig.canvas.get_renderer()

    # Measure rotated label sizes in pixels
    entries, temps = [], []
    for key, row in df_points.iterrows():
        x = float(row["CT_gmean"])
        y = float(row["DT_gmean"])
        cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
        label = "Compression ratio n/a" if not np.isfinite(cr) else f" {cr:.2f}×"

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

# Add the slanted CR annotations (45° by default; change rotation_deg if you like)
annotate_slanted_cr(ax, agg, rotation_deg=0, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)

# ---- Save ----
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")

print(f"Saved table to: {OUT_CSV}")
print(f"Saved figure (PDF) to: {OUT_PDF}")
print(f"Saved figure (PNG) to: {OUT_PNG}")
