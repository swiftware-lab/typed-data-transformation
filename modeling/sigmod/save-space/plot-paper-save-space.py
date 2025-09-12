# ────────── VLDB font / figure defaults ──────────
import matplotlib as mpl
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,  # embed as Type 42 for editable text in Illustrator
    "ps.fonttype": 42,
})

# ────────── Plot: Percent storage saved by method (VLDB-ready) ──────────
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from pathlib import Path

in_path  = Path("/home/jamalids/Documents/Sep 6/storage_savings_totals.csv")
out_dir  = Path("/home/jamalids/Documents/Sep 6/plot")
out_dir.mkdir(parents=True, exist_ok=True)
fig_png  = out_dir / "plot_storage_savings_percent_vldb.png"
fig_pdf  = out_dir / "plot_storage_savings_percent_vldb.pdf"
percent_csv = Path("/home/jamalids/Documents/Sep 6/storage_savings_percent_by_method.csv")

# Read
df = pd.read_csv(in_path)
df.columns = [c.strip().lower() for c in df.columns]

def pick(cols, cands):
    for c in cands:
        if c in cols: return c
    raise KeyError(f"Missing columns. Tried {cands}, found {list(cols)}")

compressor_col = pick(df.columns, ["compressor","method","tool"])
orig_col       = pick(df.columns, ["total_original_mb","original_mb","orig_mb","orig_total_mb"])
saved_col      = pick(df.columns, ["total_saved_mb","saved_mb","total_savings_mb","savings_mb"])

# Compute percent saved
df["percent_saved"] = (pd.to_numeric(df[saved_col], errors="coerce") /
                       pd.to_numeric(df[orig_col], errors="coerce")) * 100.0

# Tidy + sort
plot_df = (df[[compressor_col, "percent_saved"]]
           .rename(columns={compressor_col: "compressor"})
           .dropna(subset=["percent_saved"]))
plot_df["percent_saved"] = plot_df["percent_saved"].clip(lower=0)
plot_df = plot_df.sort_values("percent_saved", ascending=False).reset_index(drop=True)

# Save table for appendix/supp
plot_df.round({"percent_saved": 1}).to_csv(percent_csv, index=False)

# Pretty labels for paper
pretty_map = {
    "zstd": "Zstd",
    "tdt+zstd": "TDT+Zstd",
    "alp": "ALP",
    "ElfCompressor".lower(): "ELF",
    "ChimpNCompressor".lower(): "ChimpN",
    "GorillaCompressorOS".lower(): "Gorilla",
    "ChimpCompressor".lower(): "Chimp",
    "ElfOnChimpNCompressor".lower(): "ELF on ChimpN",
    "ElfOnGorillaCompressorOS".lower(): "ELF on Gorilla",
    "ElfOnChimpCompressor".lower(): "ELF on Chimp",
}
plot_df["label"] = [pretty_map.get(str(x).strip().lower(), str(x)) for x in plot_df["compressor"]]

# ────────── Colors: TDT+Zstd base blue + lighter Zstd (no seaborn) ──────────
def lighten_hex(hex_color: str, amount: float = 0.40) -> str:
    """Lighten color by mixing with white. amount∈[0,1]; ~0.35–0.45 ≈ sns.light_palette(...)[3]."""
    r, g, b = mcolors.to_rgb(hex_color)
    r = r + (1.0 - r) * amount
    g = g + (1.0 - g) * amount
    b = b + (1.0 - b) * amount
    return mcolors.to_hex((r, g, b), keep_alpha=False)

_BASE_BLUE = "#1f77b4"             # TDT+Zstd
_ZSTD_LIGHT = lighten_hex(_BASE_BLUE, amount=0.40)  # Zstd (lighter shade of same blue)

base_colors = {
    "TDT+Zstd": _BASE_BLUE,
    "Zstd": _ZSTD_LIGHT,
    "ALP":  "#ff7f0e",
    "ELF":  "#2ca02c",
    "ChimpN": "#9467bd",
    "Gorilla": "#d62728",
    "Chimp": "#e377c2",
    'fpzip':    '#e377c2',
    "ELF on ChimpN":      lighten_hex("#2ca02c", 0.25),
    "ELF on Gorilla":     lighten_hex("#2ca02c", 0.40),
    "ELF on Chimp":       lighten_hex("#2ca02c", 0.55),
}
fallback_cycle = ["tab:blue","tab:orange","tab:green","tab:red","tab:purple",
                  "tab:brown","tab:pink","tab:gray","tab:olive","tab:cyan"]

colors = []
used = set(base_colors.values())
fb_idx = 0
for lbl in plot_df["label"]:
    if lbl in base_colors:
        colors.append(base_colors[lbl])
    else:
        # assign next unused fallback
        while fallback_cycle[fb_idx % len(fallback_cycle)] in used:
            fb_idx += 1
        col = fallback_cycle[fb_idx % len(fallback_cycle)]
        colors.append(col)
        used.add(col)
        fb_idx += 1

# Figure size scales with #methods (tight, journal-friendly)
n = len(plot_df)
fig_w = max(6.0, 0.55 * n + 1.5)
fig_h = 3.2

fig, ax = plt.subplots(figsize=(fig_w, fig_h))
ax.bar(plot_df["label"], plot_df["percent_saved"], color=colors)

# Axes & labels (no big title—typical for VLDB figures)
ax.set_ylabel("Storage Saved (%)")
ax.set_ylim(0, max(100, plot_df["percent_saved"].max() * 1.12))

# Clean look
ax.grid(axis="y", linestyle="-", linewidth=0.6, alpha=0.25)
ax.set_axisbelow(True)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

# Compact x labels
plt.setp(ax.get_xticklabels(), rotation=20, ha="right")

# Data labels (1 decimal); small offset above bars
for i, v in enumerate(plot_df["percent_saved"]):
    ax.text(i, v + max(plot_df["percent_saved"].max()*0.012, 0.25),
            f"{v:.1f}%", ha="center", va="bottom", fontsize=9)

fig.tight_layout()
fig.savefig(fig_png, dpi=300)
fig.savefig(fig_pdf)   # vector for camera-ready
plt.close(fig)

print("WROTE:", fig_png, fig_pdf, percent_csv)
