# #!/usr/bin/env python3
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import matplotlib as mpl
# from pathlib import Path
# import re
#
# # ── Styling ─────────────────────────────────────────────────────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 11,
#     "axes.labelsize": 10,
#     "xtick.labelsize": 9,
#     "ytick.labelsize": 9,
#     "legend.fontsize": 9,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ── Inputs/outputs ──────────────────────────────────────────────────
# CSV_PATH = Path("/home/jamalids/Documents/Sep 6/fp_new13.csv")
# OUT_BASE = Path("/home/jamalids/Documents/Sep 6/combin_time_3boxplots_log_sharedx13")
# OUT_FIG  = OUT_BASE.with_name(OUT_BASE.name + "_gmean_scatter")
# OUT_CSV  = OUT_BASE.parent / "gmean_summary.csv"
# LOG_AXES = True  # set False to use linear axes
#
# # Preferred order (optional)
# PREFERRED_ORDER = [
#     "alp", "tdt+zstd", "zstd",
#     "ElfOnChimpNCompressor", "ChimpNCompressor", "GorillaCompressorOS",
#     "ElfCompressor", "ChimpCompressor", "ElfOnGorillaCompressorOS", "ElfOnChimpCompressor",
# ]
#
# # Column name overrides for special tools
# SPECIAL_TPUT = [
#     ("alp",      "alp_comp_GBs",      "alp_decomp_GBs"),
#     ("tdt+zstd", "tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs"),
#     ("zstd",     "zstd_comp_GBs",     "zstd_decomp_GBs"),
# ]
#
# # ── Helpers ─────────────────────────────────────────────────────────
# def smart_read_csv(path: Path) -> pd.DataFrame:
#     for sep, eng in ((None, "python"), ("\t", "c"), (",", "c")):
#         try:
#             return pd.read_csv(path, sep=sep, engine=eng)
#         except Exception:
#             pass
#     return pd.read_csv(path)
#
# def find_tools_from_columns(columns):
#     """
#     Infer tool base names from columns:
#       - <TOOL>               (ratio)
#       - <TOOL>_CompGBs       (compression throughput)
#       - <TOOL>_DecompGBs     (decompression throughput)
#     """
#     tools = set()
#     comp_suffix = re.compile(r"^(.*)_CompGBs$")
#     decomp_suffix = re.compile(r"^(.*)_DecompGBs$")
#     skip = {"dataset","datasets","name","filename","path","size","runtype","entropy"}
#     for c in columns:
#         cs = str(c)
#         m = comp_suffix.match(cs)
#         if m:
#             tools.add(m.group(1)); continue
#         m = decomp_suffix.match(cs)
#         if m:
#             tools.add(m.group(1)); continue
#         if ("_" not in cs) and cs.lower() not in skip:
#             tools.add(cs)  # likely ratio column
#     return tools
#
# def tool_order(tools):
#     ordered = [t for t in PREFERRED_ORDER if t in tools]
#     ordered += [t for t in sorted(tools, key=str.lower) if t not in ordered]
#     return ordered
#
# def col_for_comp(tool, cols):
#     for base, ccol, _ in SPECIAL_TPUT:
#         if tool == base and ccol in cols:
#             return ccol
#     cand = f"{tool}_CompGBs"
#     return cand if cand in cols else None
#
# def col_for_decomp(tool, cols):
#     for base, _, dcol in SPECIAL_TPUT:
#         if tool == base and dcol in cols:
#             return dcol
#     cand = f"{tool}_DecompGBs"
#     return cand if cand in cols else None
#
# def get_values(df, colname):
#     if colname is None or colname not in df.columns:
#         return np.array([])
#     v = pd.to_numeric(df[colname], errors="coerce")
#     v = v[np.isfinite(v) & (v > 0)]
#     return v.to_numpy()
#
# def safe_gmean(arr_like):
#     x = np.asarray(arr_like, dtype=float)
#     x = x[np.isfinite(x) & (x > 0)]
#     if x.size == 0:
#         return np.nan
#     return float(np.exp(np.mean(np.log(x))))
#
# # --- VERTICAL CR LABELS (no overlap, stacked upward) ----------------
# def annotate_cr_vertical(ax, df_points, *, fontsize=9,
#                          base_px=12, vpad_px=4, hpad_px=8):
#     """
#     Write 'CR x.xx×' for each tool as a vertical (90°) label centered above
#     its point. Labels are stacked upward to avoid overlap with earlier
#     labels that horizontally intersect (±hpad_px). Placement is in pixels.
#     """
#     fig = ax.figure
#     renderer = fig.canvas.get_renderer()
#
#     # Measure rotated label sizes in pixels using invisible texts
#     entries, temps = [], []
#     for tool, row in df_points.iterrows():
#         x = float(row["CompGBs_gmean"]); y = float(row["DecompGBs_gmean"])
#         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
#         label = "CR n/a" if not np.isfinite(cr) else f"CR {cr:.2f}×"
#
#         x_px, y_px = ax.transData.transform((x, y))
#
#         t = ax.text(0, 0, label, fontsize=fontsize, rotation=90,
#                     va="bottom", ha="center", visible=False)
#         temps.append(t)
#         fig.canvas.draw()
#         bb = t.get_window_extent(renderer=renderer)  # rotated bbox
#
#         entries.append({
#             "tool": tool, "label": label,
#             "x_px": x_px, "y_px": y_px,
#             "w_px": bb.width, "h_px": bb.height
#         })
#
#     for t in temps:
#         t.remove()
#
#     # Sort by screen x so close neighbors handled together
#     entries.sort(key=lambda e: e["x_px"])
#
#     placed = []  # dicts: x_left, x_right, y_top, y_bottom
#     dpi = fig.dpi
#     px2pt = lambda px: px * 72.0 / dpi  # pixel -> point conversion for xytext
#
#     for e in entries:
#         y_bottom = e["y_px"] + base_px
#         x_left   = e["x_px"] - e["w_px"] / 2.0
#         x_right  = e["x_px"] + e["w_px"] / 2.0
#
#         # if horizontally overlapping any placed label, push upward
#         top_needed = y_bottom
#         for p in placed:
#             overlap_h = not (x_right < p["x_left"] - hpad_px or
#                              x_left  > p["x_right"] + hpad_px)
#             if overlap_h:
#                 top_needed = max(top_needed, p["y_top"] + vpad_px)
#
#         y_bottom = top_needed
#         y_top    = y_bottom + e["h_px"]
#
#         # draw vertical label centered above the point
#         ax.annotate(
#             e["label"],
#             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
#             xytext=(0, px2pt(y_bottom - e["y_px"])),
#             textcoords="offset points",
#             rotation=90, ha="center", va="bottom", fontsize=fontsize, color="black",
#             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
#             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
#             zorder=4, clip_on=False
#         )
#
#         placed.append({
#             "x_left": x_left, "x_right": x_right,
#             "y_top": y_top, "y_bottom": y_bottom
#         })
#
# # ── Load / compute gmeans ───────────────────────────────────────────
# df = smart_read_csv(CSV_PATH)
# all_tools = find_tools_from_columns(df.columns)
#
# tools = []
# for t in all_tools:
#     if t in df.columns and col_for_comp(t, df.columns) and col_for_decomp(t, df.columns):
#         tools.append(t)
# tools = tool_order(tools)
# if not tools:
#     raise SystemExit("No tools with ratio + comp/decomp throughput columns were found.")
#
# rows = []
# for t in tools:
#     cr = safe_gmean(get_values(df, t))
#     cg = safe_gmean(get_values(df, col_for_comp(t, df.columns)))
#     dg = safe_gmean(get_values(df, col_for_decomp(t, df.columns)))
#     rows.append({"tool": t, "CR_gmean": cr, "CompGBs_gmean": cg, "DecompGBs_gmean": dg})
#
# gm = pd.DataFrame(rows).set_index("tool")
# gm = gm.loc[tool_order(gm.index.tolist())]
# gm.round(3).to_csv(OUT_CSV)
# print(f"Saved gmean summary to {OUT_CSV}")
#
# # ── Plot ────────────────────────────────────────────────────────────
# plot_df = gm.replace([np.inf, -np.inf], np.nan).dropna(subset=["CompGBs_gmean","DecompGBs_gmean"])
# plot_df = plot_df[(plot_df["CompGBs_gmean"] > 0) & (plot_df["DecompGBs_gmean"] > 0)]
# if plot_df.empty:
#     raise SystemExit("No valid gmean points (need positive Comp/Decomp GB/s).")
#
# palette = mpl.rcParams['axes.prop_cycle'].by_key().get('color', ['C0','C1','C2','C3','C4','C5','C6','C7'])
# color_map = {t: palette[i % len(palette)] for i, t in enumerate(plot_df.index)}
#
# fig, ax = plt.subplots(1, 1, figsize=(6.8, 4.6))
# for t, r in plot_df.iterrows():
#     ax.scatter(float(r["CompGBs_gmean"]), float(r["DecompGBs_gmean"]),
#                s=64, c=color_map[t], edgecolors="black", linewidths=0.6, label=t, zorder=3)
#
# if LOG_AXES:
#     ax.set_xscale("log"); ax.set_yscale("log")
# ax.set_xlabel("Compression Throughput (GB/s, gmean)")
# ax.set_ylabel("Decompression Throughput (GB/s, gmean)")
# ax.grid(True, which="both", linestyle=":", linewidth=0.6, alpha=0.6)
# ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
#
# # Legend (dedup)
# handles, labels = ax.get_legend_handles_labels()
# seen, H, L = set(), [], []
# for h, l in zip(handles, labels):
#     if l not in seen:
#         H.append(h); L.append(l); seen.add(l)
# leg = ax.legend(H, L, title="Compressor", loc="lower right", frameon=True)
# leg.get_frame().set_alpha(0.9)
#
# # y = x guideline
# xmin, xmax = ax.get_xlim(); ymin, ymax = ax.get_ylim()
# xymin, xymax = max(xmin, ymin), min(xmax, ymax)
# ax.plot([xymin, xymax], [xymin, xymax], linestyle="--", linewidth=0.8, color="gray", alpha=0.8, zorder=2)
#
# # --- add clean, vertical, non-overlapping CR labels above points ----
# annotate_cr_vertical(ax, plot_df, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)
#
# fig.tight_layout()
# fig.savefig(OUT_FIG.with_suffix(".pdf"), format="pdf", bbox_inches="tight")
# fig.savefig(OUT_FIG.with_suffix(".png"), dpi=300, bbox_inches="tight")
# print(f"Saved: {OUT_FIG.with_suffix('.pdf')}")
# print(f"Saved: {OUT_FIG.with_suffix('.png')}")
#!/usr/bin/env python3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
import re

# ── Styling ─────────────────────────────────────────────────────────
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

# ── Inputs/outputs ──────────────────────────────────────────────────
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/fp_new12.csv")
OUT_BASE = Path("/home/jamalids/Documents/Sep 6/combin_time_3boxplots_log_sharedx")
OUT_FIG  = OUT_BASE.with_name(OUT_BASE.name + "_gmean_scatter_compX_crY")
OUT_CSV  = OUT_BASE.parent / "gmean_summary.csv"

# Axis scales
LOG_X = True   # compression throughput (GB/s)
LOG_Y = False  # compression ratio

# Preferred order (optional)
PREFERRED_ORDER = [
    "alp", "tdt+zstd", "zstd",
    "ElfOnChimpNCompressor", "ChimpNCompressor", "GgorillaCompressorOS",
    "ElfCompressor", "ChimpCompressor", "ElfOnGorillaCompressorOS", "ElfOnChimpCompressor",
]

# Column name overrides for special tools
SPECIAL_TPUT = [
    ("alp",      "alp_comp_GBs",      "alp_decomp_GBs"),
    ("tdt+zstd", "tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs"),
    ("zstd",     "zstd_comp_GBs",     "zstd_decomp_GBs"),
]

# ── Helpers ─────────────────────────────────────────────────────────
def smart_read_csv(path: Path) -> pd.DataFrame:
    for sep, eng in ((None, "python"), ("\t", "c"), (",", "c")):
        try:
            return pd.read_csv(path, sep=sep, engine=eng)
        except Exception:
            pass
    return pd.read_csv(path)

def find_tools_from_columns(columns):
    """
    Infer tool base names from columns:
      - <TOOL>               (ratio)
      - <TOOL>_CompGBs       (compression throughput)
      - <TOOL>_DecompGBs     (decompression throughput)
    """
    tools = set()
    comp_suffix = re.compile(r"^(.*)_CompGBs$")
    decomp_suffix = re.compile(r"^(.*)_DecompGBs$")
    skip = {"dataset","datasets","name","filename","path","size","runtype","entropy"}
    for c in columns:
        cs = str(c)
        m = comp_suffix.match(cs)
        if m:
            tools.add(m.group(1)); continue
        m = decomp_suffix.match(cs)
        if m:
            tools.add(m.group(1)); continue
        if ("_" not in cs) and cs.lower() not in skip:
            tools.add(cs)  # likely ratio column
    return tools

def tool_order(tools):
    ordered = [t for t in PREFERRED_ORDER if t in tools]
    ordered += [t for t in sorted(tools, key=str.lower) if t not in ordered]
    return ordered

def col_for_comp(tool, cols):
    for base, ccol, _ in SPECIAL_TPUT:
        if tool == base and ccol in cols:
            return ccol
    cand = f"{tool}_CompGBs"
    return cand if cand in cols else None

def col_for_decomp(tool, cols):
    for base, _, dcol in SPECIAL_TPUT:
        if tool == base and dcol in cols:
            return dcol
    cand = f"{tool}_DecompGBs"
    return cand if cand in cols else None

def get_values(df, colname):
    if colname is None or colname not in df.columns:
        return np.array([])
    v = pd.to_numeric(df[colname], errors="coerce")
    v = v[np.isfinite(v) & (v > 0)]
    return v.to_numpy()

def safe_gmean(arr_like):
    x = np.asarray(arr_like, dtype=float)
    x = x[np.isfinite(x) & (x > 0)]
    if x.size == 0:
        return np.nan
    return float(np.exp(np.mean(np.log(x))))

# --- VERTICAL LABELS (non-overlap, stacked upward) ------------------
def annotate_vertical_decomp(ax, df_points, *, fontsize=9,
                             base_px=12, vpad_px=4, hpad_px=8):
    """
    Write 'Decomp X.XX GB/s' vertically (90°) centered above each point.
    Labels are stacked upward to avoid overlap with earlier labels that
    horizontally intersect (±hpad_px). Placement is in pixels.
    """
    fig = ax.figure
    renderer = fig.canvas.get_renderer()

    # Measure rotated label sizes in pixels using invisible texts
    entries, temps = [], []
    for tool, row in df_points.iterrows():
        x = float(row["CompGBs_gmean"]);
        y = float(row["CR_gmean"])
        dgb = float(row["DecompGBs_gmean"]) if pd.notna(row["DecompGBs_gmean"]) else np.nan
        label = "Decomp n/a" if not np.isfinite(dgb) else f"Decomp {dgb:.2f} GB/s"

        x_px, y_px = ax.transData.transform((x, y))

        t = ax.text(0, 0, label, fontsize=fontsize, rotation=90,
                    va="bottom", ha="center", visible=False)
        temps.append(t)
        fig.canvas.draw()
        bb = t.get_window_extent(renderer=renderer)  # rotated bbox

        entries.append({
            "tool": tool, "label": label,
            "x_px": x_px, "y_px": y_px,
            "w_px": bb.width, "h_px": bb.height
        })

    for t in temps:
        t.remove()

    # Sort by screen x so neighbors handled together
    entries.sort(key=lambda e: e["x_px"])

    placed = []  # dicts: x_left, x_right, y_top, y_bottom
    dpi = fig.dpi
    px2pt = lambda px: px * 72.0 / dpi  # pixel -> point conversion for xytext

    for e in entries:
        y_bottom = e["y_px"] + base_px
        x_left   = e["x_px"] - e["w_px"] / 2.0
        x_right  = e["x_px"] + e["w_px"] / 2.0

        # if horizontally overlapping any placed label, push upward
        top_needed = y_bottom
        for p in placed:
            overlap_h = not (x_right < p["x_left"] - hpad_px or
                             x_left  > p["x_right"] + hpad_px)
            if overlap_h:
                top_needed = max(top_needed, p["y_top"] + vpad_px)

        y_bottom = top_needed
        y_top    = y_bottom + e["h_px"]

        # draw vertical label centered above the point
        ax.annotate(
            e["label"],
            xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
            xytext=(0, px2pt(y_bottom - e["y_px"])),
            textcoords="offset points",
            rotation=90, ha="center", va="bottom", fontsize=fontsize, color="black",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
            arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
            zorder=4, clip_on=False
        )

        placed.append({
            "x_left": x_left, "x_right": x_right,
            "y_top": y_top, "y_bottom": y_bottom
        })

# ── Load / compute gmeans ───────────────────────────────────────────
df = smart_read_csv(CSV_PATH)
all_tools = find_tools_from_columns(df.columns)

tools = []
for t in all_tools:
    if t in df.columns and col_for_comp(t, df.columns) and col_for_decomp(t, df.columns):
        tools.append(t)
tools = tool_order(tools)
if not tools:
    raise SystemExit("No tools with ratio + comp/decomp throughput columns were found.")

rows = []
for t in tools:
    cr = safe_gmean(get_values(df, t))                               # compression ratio
    cg = safe_gmean(get_values(df, col_for_comp(t, df.columns)))     # comp GB/s
    dg = safe_gmean(get_values(df, col_for_decomp(t, df.columns)))   # decomp GB/s
    rows.append({"tool": t, "CR_gmean": cr, "CompGBs_gmean": cg, "DecompGBs_gmean": dg})

gm = pd.DataFrame(rows).set_index("tool")
gm = gm.loc[tool_order(gm.index.tolist())]
gm.round(3).to_csv(OUT_CSV)
print(f"Saved gmean summary to {OUT_CSV}")

# ── Plot (x = comp GB/s, y = CR) ────────────────────────────────────
plot_df = gm.replace([np.inf, -np.inf], np.nan).dropna(subset=["CompGBs_gmean","CR_gmean"])
plot_df = plot_df[(plot_df["CompGBs_gmean"] > 0) & (plot_df["CR_gmean"] > 0)]
if plot_df.empty:
    raise SystemExit("No valid gmean points (need positive CompGB/s and CR).")

palette = mpl.rcParams['axes.prop_cycle'].by_key().get('color', ['C0','C1','C2','C3','C4','C5','C6','C7'])
color_map = {t: palette[i % len(palette)] for i, t in enumerate(plot_df.index)}

fig, ax = plt.subplots(1, 1, figsize=(6.8, 4.6))
for t, r in plot_df.iterrows():
    ax.scatter(float(r["CompGBs_gmean"]), float(r["CR_gmean"]),
               s=64, c=color_map[t], edgecolors="black", linewidths=0.6, label=t, zorder=3)

if LOG_X: ax.set_xscale("log")
if LOG_Y: ax.set_yscale("log")
ax.set_xlabel("Compression Throughput (GB/s, gmean)")
ax.set_ylabel("Compression Ratio (gmean)")
ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major", linestyle=":", linewidth=0.6, alpha=0.6)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)

# Legend (dedup)
handles, labels = ax.get_legend_handles_labels()
seen, H, L = set(), [], []
for h, l in zip(handles, labels):
    if l not in seen:
        H.append(h); L.append(l); seen.add(l)
leg = ax.legend(H, L, title="Compressor", loc="lower right", frameon=True)
leg.get_frame().set_alpha(0.9)

# NOTE: y=x guideline removed (different units)

# --- add vertical, non-overlapping labels with decomp throughput ----
annotate_vertical_decomp(ax, plot_df, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)

fig.tight_layout()
fig.savefig(OUT_FIG.with_suffix(".pdf"), format="pdf", bbox_inches="tight")
fig.savefig(OUT_FIG.with_suffix(".png"), dpi=300, bbox_inches="tight")
print(f"Saved: {OUT_FIG.with_suffix('.pdf')}")
print(f"Saved: {OUT_FIG.with_suffix('.png')}")
