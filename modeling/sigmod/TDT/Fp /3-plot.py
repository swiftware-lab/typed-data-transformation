#!/usr/bin/env python3
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
import re

# ── VLDB-ish font setup ─────────────────────────────────────────────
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

CSV_PATH = Path("/home/jamalids/Documents/Sep 6/combine_all_time3.csv")
OUT_BASE = Path("/home/jamalids/Documents/Sep 6/combin_time_3boxplots_log_sharedx")

PREFERRED_ORDER = [
    "ElfOnChimpNCompressor",
    "ChimpNCompressor",
    "GorillaCompressorOS",
    "ElfCompressor",
    "ChimpCompressor",
    "ElfOnGorillaCompressorOS",
    "ElfOnChimpCompressor",
]

# Special non-ELF columns for throughputs
SPECIAL_TPUT = [
    ("alp",      "alp_comp_GBs",      "alp_decomp_GBs"),
    ("tdt+zstd", "tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs"),
    ("zstd",     "zstd_comp_GBs",     "zstd_decomp_GBs"),
]

def smart_read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, sep=None, engine="python")
    except Exception:
        pass
    try:
        return pd.read_csv(path, sep="\t")
    except Exception:
        pass
    return pd.read_csv(path)

def find_tools_from_columns(columns):
    """Infer tool base names from columns like <TOOL>, <TOOL>_CompGBs, <TOOL>_DecompGBs."""
    tools = set()
    comp_suffix = re.compile(r"^(.*)_CompGBs$")
    decomp_suffix = re.compile(r"^(.*)_DecompGBs$")
    for c in columns:
        cs = str(c)
        m = comp_suffix.match(cs)
        if m:
            tools.add(m.group(1))
            continue
        m = decomp_suffix.match(cs)
        if m:
            tools.add(m.group(1))
            continue
        # bare ratio column (avoid obvious meta columns)
        if ("_" not in cs) and cs.lower() not in {"dataset","datasets","name","filename","path","size","runtype","entropy"}:
            tools.add(cs)
    return tools

def tool_order(tools):
    ordered = [t for t in PREFERRED_ORDER if t in tools]
    ordered += [t for t in sorted(tools) if t not in ordered]
    return ordered

def get_values(df, colname, for_log=False):
    if colname not in df.columns:
        return None
    vals = pd.to_numeric(df[colname], errors="coerce")
    if for_log:
        vals = vals[vals > 0]  # log-safe
    vals = vals.dropna()
    return vals.tolist() if len(vals) else None

# Load
df = smart_read_csv(CSV_PATH)

# Discover tools present in file (drop 'entropy')
auto_tools = find_tools_from_columns(df.columns)
auto_tools = [t for t in tool_order(auto_tools) if t.lower() != "entropy"]

# Ensure SPECIAL_TPUT bases are included if their columns exist
for base, ccol, dcol in SPECIAL_TPUT:
    if (ccol in df.columns) or (dcol in df.columns):
        if base not in auto_tools:
            auto_tools.append(base)

# --- Build tool lists per panel ---
tools_ratio = auto_tools[:]  # include everything (fpzip stays in ratio)
tools_tput  = [t for t in auto_tools if t.lower() != "fpzip"]  # REMOVE fpzip from throughputs

# Map each tool list to positions
pos_ratio = {t: i+1 for i, t in enumerate(tools_ratio)}
pos_tput  = {t: i+1 for i, t in enumerate(tools_tput)}

# Consistent colors (by list)
cycle = mpl.rcParams['axes.prop_cycle'].by_key().get('color', ['C0','C1','C2','C3','C4','C5','C6','C7'])
colors_ratio = {t: cycle[i % len(cycle)] for i, t in enumerate(tools_ratio)}
colors_tput  = {t: cycle[i % len(cycle)] for i, t in enumerate(tools_tput)}

# Value getters (ratios + throughputs, with SPECIAL_TPUT handling)
def ratio_vals(df, tool, for_log=False):
    return get_values(df, tool, for_log=for_log)

def comp_tput_vals(df, tool, for_log=False):
    for base, ccol, _ in SPECIAL_TPUT:
        if tool == base:
            return get_values(df, ccol, for_log=for_log)
    return get_values(df, f"{tool}_CompGBs", for_log=for_log)

def decomp_tput_vals(df, tool, for_log=False):
    for base, _, dcol in SPECIAL_TPUT:
        if tool == base:
            return get_values(df, dcol, for_log=for_log)
    return get_values(df, f"{tool}_DecompGBs", for_log=for_log)

def draw_panel(ax, df, value_getter, ylabel, logy, tools, positions_map, colors):
    # Draw boxes only where data exists; ticks only for the tools of this panel
    for tool in tools:
        vals = value_getter(df, tool, for_log=logy)
        if vals is None or len(vals) == 0:
            continue
        p = positions_map[tool]
        ax.boxplot([vals], positions=[p], widths=0.6, patch_artist=True,
                   boxprops=dict(facecolor=colors[tool], color='black'),
                   medianprops=dict(color='black'),
                   whiskerprops=dict(color='black'),
                   capprops=dict(color='black'),
                   flierprops=dict(markerfacecolor='gray', marker='o', markersize=3,
                                   linestyle='none', markeredgecolor='black'))
    # X axis for this panel
    ax.set_xlim(0.5, len(tools) + 0.5)
    ax.set_xticks([positions_map[t] for t in tools])
    ax.set_xticklabels(tools, rotation=45, ha='right')
    # Y
    if logy:
        ax.set_yscale('log')
    ax.set_ylabel(ylabel, labelpad=6)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

# Plot (separate x per panel because throughput drops fpzip)
fig, axes = plt.subplots(1, 3, figsize=(10.8, 3.2))

# 1) Compression ratio (log) + CR=1 line; includes fpzip
draw_panel(axes[0], df, ratio_vals, "Compression Ratio", logy=True,
           tools=tools_ratio, positions_map=pos_ratio, colors=colors_ratio)
axes[0].axhline(y=1.0, color='black', linestyle='--', linewidth=1, alpha=0.8)

# 2) Compression throughput (log); fpzip removed
draw_panel(axes[1], df, comp_tput_vals, "Compression Throughput (GB/s)", logy=True,
           tools=tools_tput, positions_map=pos_tput, colors=colors_tput)

# 3) Decompression throughput (log); fpzip removed
draw_panel(axes[2], df, decomp_tput_vals, "Decompression Throughput (GB/s)", logy=True,
           tools=tools_tput, positions_map=pos_tput, colors=colors_tput)

fig.tight_layout(pad=0.6, w_pad=0.8)
fig.savefig(OUT_BASE.with_suffix(".pdf"), format="pdf", bbox_inches="tight")
fig.savefig(OUT_BASE.with_suffix(".png"), dpi=300, bbox_inches="tight")
print(f"Saved: {OUT_BASE.with_suffix('.pdf')}")
print(f"Saved: {OUT_BASE.with_suffix('.png')}")
