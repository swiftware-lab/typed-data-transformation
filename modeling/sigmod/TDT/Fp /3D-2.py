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
# CSV_PATH = Path("/home/jamalids/Documents/Sep 6/combine_all_time3.csv")
# OUT_BASE = Path("/home/jamalids/Documents/Sep 6/combin_time_3boxplots_log_sharedx")
# OUT_FIG  = OUT_BASE.with_name(OUT_BASE.name + "_gmean_scatter_compX_crY")
# OUT_CSV  = OUT_BASE.parent / "gmean_summary.csv"
#
# # Axis scales
# LOG_X = True   # compression throughput (GB/s) on log-x
# LOG_Y = False  # compression ratio on linear-y
#
# VERBOSE = True     # print per-tool mapping/positives
# FOCUS_TOOL = "GorillaCompressorOS"  # extra diagnostics focus
#
# # Preferred order (optional)
# PREFERRED_ORDER = [
#     "alp", "tdt+zstd", "zstd",
#     "ElfOnChimpNCompressor", "ChimpNCompressor", "GorillaCompressorOS",
#     "ElfCompressor", "ChimpCompressor", "ElfOnGorillaCompressorOS", "ElfOnChimpCompressor",
# ]
#
# # Known explicit mappings (override if present)
# SPECIAL_TPUT = {
#     "alp":             ("alp_comp_GBs",      "alp_decomp_GBs"),
#     "tdt+zstd":        ("tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs"),
#     "zstd":            ("zstd_comp_GBs",     "zstd_decomp_GBs"),
#     # Add a Gorilla mapping if you know the exact columns in your CSV:
#     # "GorillaCompressorOS": ("GorillaCompressorOS_CompGBs", "GorillaCompressorOS_DecompGBs"),
# }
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
# def normalize(s: str) -> str:
#     return re.sub(r'[^a-z0-9]+', '', str(s).lower())
#
# def find_tools_from_columns(columns):
#     """
#     Infer tool base names from columns:
#       - <TOOL>               (ratio)
#       - <TOOL>_CompGBs       (compression throughput)
#       - <TOOL>_DecompGBs     (decompression throughput)
#     """
#     tools = set()
#     comp_suffix = re.compile(r"^(.*)_CompGBs$", re.I)
#     decomp_suffix = re.compile(r"^(.*)_DecompGBs$", re.I)
#     skip = {"dataset","datasets","name","filename","path","size","runtype","entropy"}
#     for c in columns:
#         cs = str(c)
#         m = comp_suffix.match(cs)
#         if m:
#             tools.add(m.group(1)); continue
#         m = decomp_suffix.match(cs)
#         if m:
#             tools.add(m.group(1)); continue
#         if ("_" not in cs) and normalize(cs) not in {normalize(x) for x in skip}:
#             tools.add(cs)  # likely ratio column
#     return tools
#
# def tool_order(tools):
#     ordered = [t for t in PREFERRED_ORDER if t in tools]
#     ordered += [t for t in sorted(tools, key=str.lower) if t not in ordered]
#     return ordered
#
# def clean_vals(series_like):
#     """Return np.array of positive finite values (for gmean/log safety)."""
#     if series_like is None:
#         return np.array([])
#     v = pd.to_numeric(series_like, errors="coerce")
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
# def scan_best_col(df: pd.DataFrame, tool: str, kind: str) -> str | None:
#     """
#     Heuristic: find the best matching throughput column for tool/kind ('comp' or 'decomp')
#     by scanning column names and choosing the one with the most positive numeric entries.
#     """
#     assert kind in ("comp", "decomp")
#     tnorm = normalize(tool)
#     kw = "decomp" if kind == "decomp" else "comp"
#     # candidate columns containing tool tag and kind tag
#     cands = []
#     for col in df.columns:
#         cnorm = normalize(col)
#         if tnorm in cnorm and kw in cnorm:
#             cands.append(col)
#     # if none, broaden search to ANY 'comp'/'decomp' columns (last-resort)
#     if not cands:
#         for col in df.columns:
#             cnorm = normalize(col)
#             if kw in cnorm and any(tag in cnorm for tag in (tnorm, tnorm.replace("compressoros","gorilla"))):
#                 cands.append(col)
#     # rank candidates by count of positives then mean value
#     best, best_pos, best_mean = None, -1, -1.0
#     for col in cands:
#         s = pd.to_numeric(df[col], errors="coerce")
#         pos = int((s > 0).sum())
#         mean = float(s[s > 0].mean()) if pos > 0 else 0.0
#         if pos > best_pos or (pos == best_pos and mean > best_mean):
#             best, best_pos, best_mean = col, pos, mean
#     return best
#
# def get_tput_cols(df: pd.DataFrame, tool: str) -> tuple[str|None, str|None]:
#     """Return (comp_col, decomp_col) for a given tool via SPECIAL_TPUT or scanning."""
#     # Explicit mapping wins if present and exists
#     if tool in SPECIAL_TPUT:
#         ccol, dcol = SPECIAL_TPUT[tool]
#         ccol = ccol if ccol in df.columns else None
#         dcol = dcol if dcol in df.columns else None
#         # Fall back to scanning if missing
#         if ccol is None:
#             ccol = scan_best_col(df, tool, "comp")
#         if dcol is None:
#             dcol = scan_best_col(df, tool, "decomp")
#         return ccol, dcol
#     # Otherwise, try standard names first
#     std_c = f"{tool}_CompGBs"
#     std_d = f"{tool}_DecompGBs"
#     ccol = std_c if std_c in df.columns else scan_best_col(df, tool, "comp")
#     dcol = std_d if std_d in df.columns else scan_best_col(df, tool, "decomp")
#     return ccol, dcol
#
# # --- VERTICAL LABELS (non-overlap, stacked upward) ------------------
# def annotate_vertical_decomp(ax, df_points, *, fontsize=9,
#                              base_px=12, vpad_px=4, hpad_px=8):
#     """
#     Write 'Decomp X.XX GB/s' vertically (90°) centered above each point.
#     Labels are stacked upward to avoid overlap with earlier labels that
#     horizontally intersect (±hpad_px). Placement is in pixels.
#     """
#     fig = ax.figure
#     renderer = fig.canvas.get_renderer()
#
#     # Measure rotated label sizes in pixels using invisible texts
#     entries, temps = [], []
#     for tool, row in df_points.iterrows():
#         x = float(row["CompGBs_gmean"])
#         y = float(row["CR_gmean"])
#         dgb = float(row["DecompGBs_gmean"]) if pd.notna(row["DecompGBs_gmean"]) else np.nan
#         label = "Decomp n/a" if not np.isfinite(dgb) else f"Decomp {dgb:.2f} GB/s"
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
#     # Sort by screen x so neighbors handled together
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
# # ── Load CSV ────────────────────────────────────────────────────────
# df = smart_read_csv(CSV_PATH)
#
# # Diagnostics: show Gorilla-related columns and quick stats
# gor_cols = [c for c in df.columns if "gorilla" in c.lower()]
# if gor_cols:
#     print("Gorilla-related columns found:", gor_cols)
#     for c in gor_cols:
#         s = pd.to_numeric(df[c], errors="coerce")
#         print(f"  {c}: positives={(s>0).sum()}, zeros={(s==0).sum()}, NaNs={s.isna().sum()}")
#
# # Discover candidate tools
# all_tools = find_tools_from_columns(df.columns)
# all_tools = tool_order(all_tools)
#
# # --- Resolve columns & FILTER OUT compressors missing any metric -----
# resolved = {}  # tool -> dict with rcol, ccol, dcol, counts
# valid_tools = []
#
# for t in all_tools:
#     # Ratio column (most CSVs have the ratio column exactly as tool name)
#     rcol = t if t in df.columns else None
#
#     # Resolve throughput columns via mapping or scan
#     ccol, dcol = get_tput_cols(df, t)
#
#     # Collect positives
#     cr_vals = clean_vals(df[rcol]) if rcol else np.array([])
#     cg_vals = clean_vals(df[ccol]) if ccol else np.array([])
#     dg_vals = clean_vals(df[dcol]) if dcol else np.array([])
#
#     resolved[t] = {
#         "rcol": rcol, "ccol": ccol, "dcol": dcol,
#         "cr_pos": cr_vals.size, "cg_pos": cg_vals.size, "dg_pos": dg_vals.size
#     }
#
#     # Drop tool if ANY metric has no positive values
#     if cr_vals.size == 0 or cg_vals.size == 0 or dg_vals.size == 0:
#         continue
#
#     valid_tools.append((t, cr_vals, cg_vals, dg_vals))
#
# # Extra verbose printout (especially for Gorilla)
# if VERBOSE:
#     for t, info in resolved.items():
#         tag = " <FOCUS>" if t == FOCUS_TOOL else ""
#         print(f"[{t}]{tag} "
#               f"ratio_col={info['rcol']}({info['cr_pos']}+), "
#               f"comp_col={info['ccol']}({info['cg_pos']}+), "
#               f"decomp_col={info['dcol']}({info['dg_pos']}+)")
#
# if not valid_tools:
#     raise SystemExit("No compressors have complete (non-null, positive) data for CR/Comp/Decomp.")
#
# # Compute gmeans ONLY on the filtered set
# rows = []
# for t, cr_vals, cg_vals, dg_vals in valid_tools:
#     rows.append({
#         "tool": t,
#         "CR_gmean":        safe_gmean(cr_vals),
#         "CompGBs_gmean":   safe_gmean(cg_vals),
#         "DecompGBs_gmean": safe_gmean(dg_vals),
#     })
#
# gm = pd.DataFrame(rows).set_index("tool")
# gm = gm.loc[tool_order(gm.index.tolist())]
#
# # Save summary (only valid compressors)
# gm.round(3).to_csv(OUT_CSV)
# print(f"Saved gmean summary to {OUT_CSV}")
#
# # ── Plot (x = comp GB/s, y = CR) ────────────────────────────────────
# plot_df = gm.copy()
# palette = mpl.rcParams['axes.prop_cycle'].by_key().get('color', ['C0','C1','C2','C3','C4','C5','C6','C7'])
# color_map = {t: palette[i % len(palette)] for i, t in enumerate(plot_df.index)}
#
# fig, ax = plt.subplots(1, 1, figsize=(6.8, 4.6))
# for t, r in plot_df.iterrows():
#     ax.scatter(float(r["CompGBs_gmean"]), float(r["CR_gmean"]),
#                s=64, c=color_map[t], edgecolors="black", linewidths=0.6, label=t, zorder=3)
#
# if LOG_X: ax.set_xscale("log")
# if LOG_Y: ax.set_yscale("log")
# ax.set_xlabel("Compression Throughput (GB/s, gmean)")
# ax.set_ylabel("Compression Ratio (gmean)")
# ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major", linestyle=":", linewidth=0.6, alpha=0.6)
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
# # Vertical labels: show Decomp GB/s (non-overlapping)
# annotate_vertical_decomp(ax, plot_df, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)
#
# fig.tight_layout()
# fig.savefig(OUT_FIG.with_suffix(".pdf"), format="pdf", bbox_inches="tight")
# fig.savefig(OUT_FIG.with_suffix(".png"), dpi=300, bbox_inches="tight")
# print(f"Saved: {OUT_FIG.with_suffix('.pdf')}")
# print(f"Saved: {OUT_FIG.with_suffix('.png')}")
# Use explicit columns: 'compression_tool' and 'RunType' to build labels like
#   zstd, tdt+zstd, lz4, tdt+lz4, bzip, tdt+bzip
# Restrict to the three tools you specified.
# Apply custom colors for (standard) vs (TDT) variants of lz4, zstd, bzip
# using ONLY matplotlib (no seaborn). We'll approximate a "light palette"
# by blending the base color with white for the (standard) variant.
#
# Inputs: /mnt/data/combined_df.csv with columns:
#   - compression_tool ∈ {lz4, zstd, bzip, ...}
#   - RunType ∈ {standard, TDT}
#   - CompressionRatio, CompressionThroughput, DecompressionThroughput
#
# Outputs: CSV + PDF/PNG with the specified colors.
# Extend to include zlib and snappy; keep TDT-vs-standard coloring per your palette.
# Inputs: /mnt/data/combined_df.csv (expects: compression_tool, RunType,
#         and CompressionRatio/CompressionThroughput/DecompressionThroughput).
# Outputs: CSV + PDF/PNG saved to /mnt/data/ with updated tools and colors.
#!/usr/bin/env python3
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import matplotlib as mpl
# from pathlib import Path
# import re
#
# # ---- Style ----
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
# # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # Paths (edit these for your machine)
# CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
# OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus1")
# OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
#
# # Axis scales
# LOG_X = True
# LOG_Y = False
#
# # ---- Load ----
# df = pd.read_csv(CSV_PATH)
#
# # ---- Metric columns (auto) ----
# def col_match(cands, regexes):
#     for c in cands:
#         low = c.lower()
#         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
#             return c
#     return None
#
# CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
#
# # Required columns
# if CR_COL is None or CT_COL is None or DT_COL is None:
#     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# if "compression_tool" not in df.columns or "RunType" not in df.columns:
#     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
#
# # ---- Restrict tools ----
# allowed = {"lz4", "zstd", "bzip", "zlib", "snappy"}
# df = df[df["compression_tool"].str.lower().isin(allowed)].copy()
#
# # ---- Label by RunType ----
# def make_label(row):
#     base = row["compression_tool"].lower()
#     rt = str(row["RunType"]).lower()
#     return f"tdt+{base}" if "tdt" in rt else base
#
# df["compression_tool_label"] = df.apply(make_label, axis=1)
#
# # ---- Positive numeric helper ----
# def pos(x):
#     x = pd.to_numeric(x, errors="coerce")
#     return x[(x > 0) & np.isfinite(x)]
#
# df["CR"] = pos(df[CR_COL])
# df["CT"] = pos(df[CT_COL])
# df["DT"] = pos(df[DT_COL])
#
# df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# if df_valid.empty:
#     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
#
# # ---- Geometric mean ----
# def gmean(series):
#     x = pd.to_numeric(series, errors="coerce")
#     x = x[(x > 0) & np.isfinite(x)]
#     if x.empty:
#         return np.nan
#     return float(np.exp(np.log(x).mean()))
#
# agg = (
#     df_valid.groupby("compression_tool_label", as_index=True)
#     .agg(
#         CR_gmean=("CR", gmean),
#         CT_gmean=("CT", gmean),
#         DT_gmean=("DT", gmean),
#         n_points=("CR", "size"),
#     )
# )
#
# # ---- Order ----
# order = [
#     "zstd","tdt+zstd",
#     "lz4","tdt+lz4",
#     "bzip","tdt+bzip",
#     "zlib","tdt+zlib",
#     "snappy","tdt+snappy"
# ]
# present = [k for k in order if k in agg.index]
# extras = [k for k in agg.index if k not in present]
# agg = agg.loc[present + sorted(extras, key=str.lower)]
#
# # Save table
# agg_rounded = agg.round(3)
# agg_rounded.to_csv(OUT_CSV)
#
# # ---- Color palette (matplotlib-only) ----
# def hex_to_rgb(hex_str):
#     hex_str = hex_str.strip().lstrip("#")
#     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
#
# def rgb_to_hex(rgb):
#     r, g, b = rgb
#     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
#
# def blend_with_white(hex_color, alpha=0.55):
#     """Lighten a hex color by blending with white; alpha is weight of the base color."""
#     r, g, b = hex_to_rgb(hex_color)
#     r2 = alpha*r + (1-alpha)*1.0
#     g2 = alpha*g + (1-alpha)*1.0
#     b2 = alpha*b + (1-alpha)*1.0
#     return rgb_to_hex((r2, g2, b2))
#
# tool_colors = {
#     'zstd':   '#1f77b4',
#     'gzip':   '#ff7f0e',
#     'lz4':    '#d62728',
#     'FastLZ': '#9467bd',
#     'huffman':'#8c564b',
#     'fpzip':  '#e377c2',
#     'xor':    '#7f7f7f',
#     'nvCOMP': '#bcbd22',
#     'bzip':   '#2ca02c',
#     'zlib':   '#17becf',
#     'snappy': '#6a3d9a'
# }
#
# final_palette = {}
# for tool, col in tool_colors.items():
#     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
#     final_palette[f'{tool} (TDT)'] = col
#
# def label_to_palette_key(lbl: str):
#     if lbl.startswith("tdt+"):
#         base = lbl.split("+", 1)[1]
#         return f"{base} (TDT)"
#     else:
#         return f"{lbl} (standard)"
#
# series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
#
# # ---- Plot ----
# fig, ax = plt.subplots(figsize=(6.8, 4.6))
# for label, r in agg.iterrows():
#     ax.scatter(
#         float(r["CT_gmean"]), float(r["CR_gmean"]),
#         s=90, edgecolors="black", linewidths=0.6,
#         label=label, zorder=3, color=series_colors[label]
#     )
#
# if LOG_X: ax.set_xscale("log")
# if LOG_Y: ax.set_yscale("log")
# ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# ax.set_ylabel("Compression Ratio, CR (gmean)")
# ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major",
#         linestyle=":", linewidth=0.6, alpha=0.6)
# ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
#
# # ---- Legend outside the plot (right side) ----
# handles, labels = ax.get_legend_handles_labels()
# seen, H, L = set(), [], []
# for h, l in zip(handles, labels):
#     if l not in seen:
#         H.append(h); L.append(l); seen.add(l)
#
# leg = ax.legend(
#     H, L, title="compression_tool",
#     loc="upper left", bbox_to_anchor=(1.02, 1.0),
#     borderaxespad=0.0, frameon=True
# )
# leg.get_frame().set_alpha(0.9)
#
# # Leave space at right for the legend
# fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
#
# # ---- Horizontal DT annotations with overlap-aware stacking ----
# def annotate_horizontal_dt(ax, df_points, *, fontsize=9, base_px=10, vpad_px=4, hpad_px=6):
#     """
#     Place 'DT X.XX GB/s' horizontally above each point.
#     Labels are stacked upward to avoid overlapping earlier labels that
#     are horizontally close (±hpad_px). Pixel-based placement for stability.
#     """
#     fig = ax.figure
#     renderer = fig.canvas.get_renderer()
#
#     # Measure label sizes (unrotated)
#     entries, temps = [], []
#     for key, row in df_points.iterrows():
#         x = float(row["CT_gmean"]); y = float(row["CR_gmean"])
#         d = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
#         label = "DT n/a" if not np.isfinite(d) else f"DT {d:.2f} GB/s"
#
#         x_px, y_px = ax.transData.transform((x, y))
#
#         t = ax.text(0, 0, label, fontsize=fontsize, rotation=0,
#                     va="bottom", ha="center", visible=False)
#         temps.append(t)
#         fig.canvas.draw()
#         bb = t.get_window_extent(renderer=renderer)
#
#         entries.append({
#             "key": key, "label": label,
#             "x_px": x_px, "y_px": y_px,
#             "w_px": bb.width, "h_px": bb.height
#         })
#
#     for t in temps:
#         t.remove()
#
#     # Sort by screen x so neighbors handled together
#     entries.sort(key=lambda e: e["x_px"])
#
#     placed = []
#     dpi = fig.dpi
#     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points
#
#     for e in entries:
#         y_bottom = e["y_px"] + base_px
#         x_left   = e["x_px"] - e["w_px"] / 2.0
#         x_right  = e["x_px"] + e["w_px"] / 2.0
#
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
#         ax.annotate(
#             e["label"],
#             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
#             xytext=(0, px2pt(y_bottom - e["y_px"])),
#             textcoords="offset points",
#             rotation=0, ha="center", va="bottom", fontsize=fontsize, color="black",
#             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
#             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
#             zorder=4, clip_on=False
#         )
#
#         placed.append({
#             "x_left": x_left, "x_right": x_right,
#             "y_top": y_top, "y_bottom": y_bottom
#         })
# def annotate_slanted_dt(ax, df_points, *, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
#     """
#     Place 'DT X.XX GB/s' at a slanted angle above each point (default 45°).
#     Labels are stacked upward to avoid overlapping earlier labels that are
#     horizontally close (±hpad_px). Placement uses pixel coords for stability.
#     """
#     fig = ax.figure
#     renderer = fig.canvas.get_renderer()
#
#     # Measure *rotated* label sizes in pixels
#     entries, temps = [], []
#     for key, row in df_points.iterrows():
#         x = float(row["CT_gmean"]); y = float(row["CR_gmean"])
#         d = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
#         label = "DT n/a" if not np.isfinite(d) else f"DT {d:.2f} GB/s"
#
#         x_px, y_px = ax.transData.transform((x, y))
#
#         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
#                     va="bottom", ha="center", visible=False)
#         temps.append(t)
#         fig.canvas.draw()
#         bb = t.get_window_extent(renderer=renderer)  # already rotated
#
#         entries.append({
#             "key": key, "label": label,
#             "x_px": x_px, "y_px": y_px,
#             "w_px": bb.width, "h_px": bb.height
#         })
#
#     for t in temps:
#         t.remove()
#
#     # Sort by screen x so neighbors handled together
#     entries.sort(key=lambda e: e["x_px"])
#
#     placed = []
#     dpi = fig.dpi
#     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset in annotate
#
#     for e in entries:
#         # start a bit above the point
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
#         # draw slanted label centered above the point
#         ax.annotate(
#             e["label"],
#             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
#             xytext=(0, px2pt(y_bottom - e["y_px"])),
#             textcoords="offset points",
#             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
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
# #annotate_horizontal_dt(ax, agg, fontsize=9, base_px=10, vpad_px=4, hpad_px=6)
# annotate_slanted_dt(ax, agg, rotation_deg=90, fontsize=9, base_px=12, vpad_px=4, hpad_px=8)
#
#
# # ---- Save ----
# fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
#
# print(f"Saved table to: {OUT_CSV}")
# print(f"Saved figure (PDF) to: {OUT_PDF}")
# print(f"Saved figure (PNG) to: {OUT_PNG}")
#!/usr/bin/env python3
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

ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major",
        linestyle=":", linewidth=0.6, alpha=0.6)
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
