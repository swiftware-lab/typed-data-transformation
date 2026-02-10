# # import pandas as pd
# # import numpy as np
# # import matplotlib.pyplot as plt
# # import matplotlib as mpl
# # from pathlib import Path
# # import re
# #
# # # ---- Style ----
# # mpl.rcParams.update({
# #     "text.usetex": False,
# #     "font.family": "serif",
# #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# #     "font.size": 11,
# #     "axes.labelsize": 10,
# #     "xtick.labelsize": 9,
# #     "ytick.labelsize": 9,
# #     "legend.fontsize": 9,
# #     "pdf.fonttype": 42,
# #     "ps.fonttype": 42,
# # })
# #
# # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # Paths (edit these for your machine)
# # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus45-all")
# # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# #
# # # Axis scales
# # LOG_X = True
# # LOG_Y = False  # set True if you want DT on a log y-axis
# #
# # # ---- Load ----
# # df = pd.read_csv(CSV_PATH)
# #
# # # ---- Metric columns (auto) ----
# # def col_match(cands, regexes):
# #     for c in cands:
# #         low = c.lower()
# #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# #             return c
# #     return None
# #
# # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# #
# # # Required columns
# # if CR_COL is None or CT_COL is None or DT_COL is None:
# #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# #
# # # ---- Restrict tools ----
# # allowed = {
# #     "zstd", "bzip", "zlib", "snappy",
# #     "nvcomp::gdeflate", "nvcomp::zstd",
# # }
# # df = df[df["compression_tool"].str.lower().isin(allowed)].copy()
# #
# #
# # # ---- Label by RunType ----
# # def make_label(row):
# #     base = row["compression_tool"].lower()
# #     rt = str(row["RunType"]).lower()
# #     return f"tdt+{base}" if "tdt" in rt else base
# #
# # df["compression_tool_label"] = df.apply(make_label, axis=1)
# #
# # # ---- Positive numeric helper ----
# # def pos(x):
# #     x = pd.to_numeric(x, errors="coerce")
# #     return x[(x > 0) & np.isfinite(x)]
# #
# # df["CR"] = pos(df[CR_COL])
# # df["CT"] = pos(df[CT_COL])
# # df["DT"] = pos(df[DT_COL])
# #
# # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # if df_valid.empty:
# #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# #
# # # ---- Geometric mean ----
# # def gmean(series):
# #     x = pd.to_numeric(series, errors="coerce")
# #     x = x[(x > 0) & np.isfinite(x)]
# #     if x.empty:
# #         return np.nan
# #     return float(np.exp(np.log(x).mean()))
# #
# # agg = (
# #     df_valid.groupby("compression_tool_label", as_index=True)
# #     .agg(
# #         CR_gmean=("CR", gmean),
# #         CT_gmean=("CT", gmean),
# #         DT_gmean=("DT", gmean),
# #         n_points=("CR", "size"),
# #     )
# # )
# #
# # # ---- Order ----
# # order = [
# #     "zstd","tdt+zstd",
# #
# #
# #     "bzip","tdt+bzip",
# #     "zlib","tdt+zlib",
# #     "snappy","tdt+snappy",
# #     "nvcomp::GDeflate","tdt+nvcomp::GDeflate",
# #     "nvcomp::zstd","tdt+nvcomp::zstd",
# # #"nvcomp::lz4","tdt+nvcomp::lz4",
# #
# #
# # ]
# # present = [k for k in order if k in agg.index]
# # extras = [k for k in agg.index if k not in present]
# # agg = agg.loc[present + sorted(extras, key=str.lower)]
# #
# # # Save table
# # agg_rounded = agg.round(3)
# # agg_rounded.to_csv(OUT_CSV)
# #
# # # ---- Color palette (matplotlib-only) ----
# # def hex_to_rgb(hex_str):
# #     hex_str = hex_str.strip().lstrip("#")
# #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# #
# # def rgb_to_hex(rgb):
# #     r, g, b = rgb
# #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# #
# # def blend_with_white(hex_color, alpha=0.55):
# #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# #     r, g, b = hex_to_rgb(hex_color)
# #     r2 = alpha*r + (1-alpha)*1.0
# #     g2 = alpha*g + (1-alpha)*1.0
# #     b2 = alpha*b + (1-alpha)*1.0
# #     return rgb_to_hex((r2, g2, b2))
# #
# # tool_colors = {
# #     'zstd':   '#1f77b4',
# #     'gzip':   '#ff7f0e',
# #     'lz4':    '#d62728',
# #     'fastlz': '#9467bd',
# #     'huffman':'#8c564b',
# #     'fpzip':  '#e377c2',
# #     'xor':    '#7f7f7f',
# #     'nvcomp::gdeflate': '#bcbd22',
# #     'bzip':   '#2ca02c',
# #     'zlib':   '#17becf',
# #     'snappy': '#6a3d9a',
# #     "nvcomp::lz4":'#d62728',
# #     "nvcomp::zstd": '#8c564b',
# # }
# # # build the light/dark pairs
# # final_palette = {}
# # for tool, col in tool_colors.items():
# #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# #     final_palette[f'{tool} (TDT)'] = col
# #
# # def label_to_palette_key(lbl: str):
# #     if lbl.startswith("tdt+"):
# #         base = lbl.split("+", 1)[1]
# #         return f"{base} (TDT)"
# #     else:
# #         return f"{lbl} (standard)"
# #
# #
# # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# #
# # # ---- Plot (x=CT, y=DT) ----
# # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # for label, r in agg.iterrows():
# #     ax.scatter(
# #         float(r["CT_gmean"]), float(r["DT_gmean"]),   # << y is DT now
# #         s=90, edgecolors="black", linewidths=0.6,
# #         label=label, zorder=3, color=series_colors[label]
# #     )
# #
# # if LOG_X: ax.set_xscale("log")
# # if LOG_Y: ax.set_yscale("log")
# # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # ax.set_ylabel("Decompression Throughput, DT (GB/s, gmean)")  # << updated
# #
# # # ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major",
# # #         linestyle=":", linewidth=0.6, alpha=0.6)
# # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# #
# # # ---- Legend outside the plot (right side) ----
# # handles, labels = ax.get_legend_handles_labels()
# # seen, H, L = set(), [], []
# # for h, l in zip(handles, labels):
# #     if l not in seen:
# #         H.append(h); L.append(l); seen.add(l)
# #
# # leg = ax.legend(
# #     H, L,
# #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# #     borderaxespad=0.0, frameon=True
# # )
# # leg.get_frame().set_alpha(0.9)
# #
# # # Leave space at right for the legend
# # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# #
# # # ---- Slanted annotations (show CR instead of DT) ----
# # def annotate_slanted_cr1(ax, df_points, *, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
# #     """
# #     Place 'CR X.XX×' at a slanted angle above each point.
# #     Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
# #     Overlap-aware upward stacking in pixel coordinates.
# #     """
# #     fig = ax.figure
# #     renderer = fig.canvas.get_renderer()
# #
# #     # Measure rotated label sizes in pixels
# #     entries, temps = [], []
# #     for key, row in df_points.iterrows():
# #         x = float(row["CT_gmean"])
# #         y = float(row["DT_gmean"])
# #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# #         label = "CR n/a" if not np.isfinite(cr) else f"CR {cr:.2f}×"
# #
# #         x_px, y_px = ax.transData.transform((x, y))
# #
# #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# #                     va="bottom", ha="center", visible=False)
# #         temps.append(t)
# #         fig.canvas.draw()
# #         bb = t.get_window_extent(renderer=renderer)  # rotated bbox
# #
# #         entries.append({
# #             "key": key, "label": label,
# #             "x_px": x_px, "y_px": y_px,
# #             "w_px": bb.width, "h_px": bb.height
# #         })
# #
# #     for t in temps:
# #         t.remove()
# #
# #     # Sort by screen x so neighbors handled together
# #     entries.sort(key=lambda e: e["x_px"])
# #
# #     placed = []
# #     dpi = fig.dpi
# #     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset
# #
# #     for e in entries:
# #         y_bottom = e["y_px"] + base_px
# #         x_left   = e["x_px"] - e["w_px"] / 2.0
# #         x_right  = e["x_px"] + e["w_px"] / 2.0
# #
# #         top_needed = y_bottom
# #         for p in placed:
# #             overlap_h = not (x_right < p["x_left"] - hpad_px or
# #                              x_left  > p["x_right"] + hpad_px)
# #             if overlap_h:
# #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# #
# #         y_bottom = top_needed
# #         y_top    = y_bottom + e["h_px"]
# #
# #         ax.annotate(
# #             e["label"],
# #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# #             textcoords="offset points",
# #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# #             zorder=4, clip_on=False
# #         )
# #
# #         placed.append({
# #             "x_left": x_left, "x_right": x_right,
# #             "y_top": y_top, "y_bottom": y_bottom
# #         })
# # def annotate_slanted_cr(ax, df_points, *, rotation_deg=90, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
# #     """
# #     Place 'Compression ratio X.XX×' at a slanted angle above each point.
# #     Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
# #     Overlap-aware upward stacking in pixel coordinates.
# #     """
# #     fig = ax.figure
# #     renderer = fig.canvas.get_renderer()
# #
# #     # Measure rotated label sizes in pixels
# #     entries, temps = [], []
# #     for key, row in df_points.iterrows():
# #         x = float(row["CT_gmean"])
# #         y = float(row["DT_gmean"])
# #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# #         label = "Compression ratio n/a" if not np.isfinite(cr) else f" {cr:.2f}×"
# #
# #         x_px, y_px = ax.transData.transform((x, y))
# #
# #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# #                     va="bottom", ha="center", visible=False)
# #         temps.append(t)
# #         fig.canvas.draw()
# #         bb = t.get_window_extent(renderer=renderer)  # rotated bbox
# #
# #         entries.append({
# #             "key": key, "label": label,
# #             "x_px": x_px, "y_px": y_px,
# #             "w_px": bb.width, "h_px": bb.height
# #         })
# #
# #     for t in temps:
# #         t.remove()
# #
# #     # Sort by screen x so neighbors handled together
# #     entries.sort(key=lambda e: e["x_px"])
# #
# #     placed = []
# #     dpi = fig.dpi
# #     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset
# #
# #     for e in entries:
# #         y_bottom = e["y_px"] + base_px
# #         x_left   = e["x_px"] - e["w_px"] / 2.0
# #         x_right  = e["x_px"] + e["w_px"] / 2.0
# #
# #         top_needed = y_bottom
# #         for p in placed:
# #             overlap_h = not (x_right < p["x_left"] - hpad_px or
# #                              x_left  > p["x_right"] + hpad_px)
# #             if overlap_h:
# #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# #
# #         y_bottom = top_needed
# #         y_top    = y_bottom + e["h_px"]
# #
# #         ax.annotate(
# #             e["label"],
# #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# #             textcoords="offset points",
# #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# #             zorder=4, clip_on=False
# #         )
# #
# #         placed.append({
# #             "x_left": x_left, "x_right": x_right,
# #             "y_top": y_top, "y_bottom": y_bottom
# #         })
# #
# # # Add the slanted CR annotations (45° by default; change rotation_deg if you like)
# # annotate_slanted_cr(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# #
# # # ---- Save ----
# # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# #
# # print(f"Saved table to: {OUT_CSV}")
# # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # print(f"Saved figure (PNG) to: {OUT_PNG}")
# # import pandas as pd
# # import numpy as np
# # import matplotlib.pyplot as plt
# # import matplotlib as mpl
# # from pathlib import Path
# # import re
# #
# # # ---- Style ----
# # mpl.rcParams.update({
# #     "text.usetex": False,
# #     "font.family": "serif",
# #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# #     "font.size": 11,
# #     "axes.labelsize": 10,
# #     "xtick.labelsize": 9,
# #     "ytick.labelsize": 9,
# #     "legend.fontsize": 9,
# #     "pdf.fonttype": 42,
# #     "ps.fonttype": 42,
# # })
# #
# # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # Paths (edit these for your machine)
# # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus33-all")
# # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# #
# # # Axis scales
# # LOG_X = True
# # LOG_Y = False  # set True if you want DT on a log y-axis
# #
# # # ---- Load ----
# # df = pd.read_csv(CSV_PATH)
# #
# # # ---- Metric columns (auto) ----
# # def col_match(cands, regexes):
# #     for c in cands:
# #         low = c.lower()
# #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# #             return c
# #     return None
# #
# # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# #
# # # Required columns
# # if CR_COL is None or CT_COL is None or DT_COL is None:
# #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# #
# # # ---- Restrict tools (include ALP; case/space robust) ----
# # allowed = {
# #     "zstd", "bzip", "zlib", "snappy",
# #     "nvcomp::gdeflate", "nvcomp::zstd",
# #     "alp",
# # }
# # tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# # df = df[tool_norm.isin(allowed)].copy()
# # df["compression_tool"] = tool_norm  # normalize column for downstream use
# #
# # # ---- Label by RunType (never create 'tdt+alp') ----
# # def make_label(row):
# #     base = str(row["compression_tool"]).strip().lower()
# #     rt = str(row["RunType"]).strip().lower()
# #     if base == "alp":
# #         return "alp"             # keep ALP standard only
# #     return f"tdt+{base}" if "tdt" in rt else base
# #
# # df["compression_tool_label"] = df.apply(make_label, axis=1)
# #
# # # ---- Positive numeric helper ----
# # def pos(x):
# #     x = pd.to_numeric(x, errors="coerce")
# #     return x[(x > 0) & np.isfinite(x)]
# #
# # df["CR"] = pos(df[CR_COL])
# # df["CT"] = pos(df[CT_COL])
# # df["DT"] = pos(df[DT_COL])
# #
# # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # if df_valid.empty:
# #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# #
# # # ---- Geometric mean ----
# # def gmean(series):
# #     x = pd.to_numeric(series, errors="coerce")
# #     x = x[(x > 0) & np.isfinite(x)]
# #     if x.empty:
# #         return np.nan
# #     return float(np.exp(np.log(x).mean()))
# #
# # agg = (
# #     df_valid.groupby("compression_tool_label", as_index=True)
# #     .agg(
# #         CR_gmean=("CR", gmean),
# #         CT_gmean=("CT", gmean),
# #         DT_gmean=("DT", gmean),
# #         n_points=("CR", "size"),
# #     )
# # )
# #
# # # ---- Order (labels are lowercase) ----
# # order = [
# #     "zstd","tdt+zstd",
# #     "bzip","tdt+bzip",
# #     "zlib","tdt+zlib",
# #     "snappy","tdt+snappy",
# #     "nvcomp::gdeflate","tdt+nvcomp::gdeflate",
# #     "nvcomp::zstd","tdt+nvcomp::zstd",
# #     "alp",
# # ]
# # present = [k for k in order if k in agg.index]
# # extras = [k for k in agg.index if k not in present]
# # agg = agg.loc[present + sorted(extras, key=str.lower)]
# #
# # # Save table
# # agg.round(3).to_csv(OUT_CSV)
# #
# # # ---- Color palette (matplotlib-only) ----
# # def hex_to_rgb(hex_str):
# #     hex_str = hex_str.strip().lstrip("#")
# #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# #
# # def rgb_to_hex(rgb):
# #     r, g, b = rgb
# #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# #
# # def blend_with_white(hex_color, alpha=0.55):
# #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# #     r, g, b = hex_to_rgb(hex_color)
# #     r2 = alpha*r + (1-alpha)*1.0
# #     g2 = alpha*g + (1-alpha)*1.0
# #     b2 = alpha*b + (1-alpha)*1.0
# #     return rgb_to_hex((r2, g2, b2))
# #
# # tool_colors = {
# #     'zstd':   '#1f77b4',
# #     'gzip':   '#ff7f0e',
# #     'lz4':    '#d62728',
# #     'fastlz': '#9467bd',
# #     'huffman':'#8c564b',
# #     'fpzip':  '#e377c2',
# #     'xor':    '#7f7f7f',
# #     'nvcomp::gdeflate': '#bcbd22',
# #     'bzip':   '#2ca02c',
# #     'zlib':   '#17becf',
# #     'snappy': '#6a3d9a',
# #     "nvcomp::lz4":'#d62728',
# #     "nvcomp::zstd": '#8c564b',
# #     "alp": '#000000',           # ALP color
# # }
# #
# # # build the light/dark pairs
# # final_palette = {}
# # for tool, col in tool_colors.items():
# #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# #     final_palette[f'{tool} (TDT)'] = col
# #
# # def label_to_palette_key(lbl: str):
# #     if lbl.startswith("tdt+"):
# #         base = lbl.split("+", 1)[1]
# #         return f"{base} (TDT)"
# #     else:
# #         return f"{lbl} (standard)"
# #
# # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# #
# # # ---- Marker: ALP -> square; others -> circle ----
# # def label_to_marker(lbl: str) -> str:
# #     return 's' if lbl.strip().lower() == 'alp' else 'o'
# #
# # # ---- Plot (x=CT, y=DT) ----
# # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # for label, r in agg.iterrows():
# #     ax.scatter(
# #         float(r["CT_gmean"]), float(r["DT_gmean"]),
# #         s=90, edgecolors="black", linewidths=0.6,
# #         label=label, zorder=3,
# #         color=series_colors[label],
# #         marker=label_to_marker(label)  # << ALP square, others circle
# #     )
# #
# # if LOG_X: ax.set_xscale("log")
# # if LOG_Y: ax.set_yscale("log")
# # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # ax.set_ylabel("Decompression Throughput, DT (GB/s, gmean)")
# # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# #
# # # ---- Legend outside the plot (right side) ----
# # handles, labels = ax.get_legend_handles_labels()
# # seen, H, L = set(), [], []
# # for h, l in zip(handles, labels):
# #     if l not in seen:
# #         H.append(h); L.append(l); seen.add(l)
# #
# # leg = ax.legend(
# #     H, L,
# #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# #     borderaxespad=0.0, frameon=True
# # )
# # leg.get_frame().set_alpha(0.9)
# #
# # # Leave space at right for the legend
# # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# #
# # # ---- Slanted annotations (show CR) ----
# # def annotate_slanted_cr(ax, df_points, *, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2):
# #     fig = ax.figure
# #     renderer = fig.canvas.get_renderer()
# #
# #     entries, temps = [], []
# #     for key, row in df_points.iterrows():
# #         x = float(row["CT_gmean"])
# #         y = float(row["DT_gmean"])
# #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# #         label = "CR n/a" if not np.isfinite(cr) else f"{cr:.2f}×"
# #
# #         x_px, y_px = ax.transData.transform((x, y))
# #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# #                     va="bottom", ha="center", visible=False)
# #         temps.append(t); fig.canvas.draw()
# #         bb = t.get_window_extent(renderer=renderer)
# #
# #         entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
# #                         "w_px": bb.width, "h_px": bb.height})
# #     for t in temps: t.remove()
# #
# #     entries.sort(key=lambda e: e["x_px"])
# #     placed = []; dpi = fig.dpi
# #     px2pt = lambda px: px * 72.0 / dpi
# #
# #     for e in entries:
# #         y_bottom = e["y_px"] + base_px
# #         x_left   = e["x_px"] - e["w_px"] / 2.0
# #         x_right  = e["x_px"] + e["w_px"] / 2.0
# #
# #         top_needed = y_bottom
# #         for p in placed:
# #             overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
# #             if overlap_h:
# #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# #
# #         y_bottom = top_needed
# #         y_top    = y_bottom + e["h_px"]
# #
# #         ax.annotate(
# #             e["label"],
# #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# #             textcoords="offset points",
# #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# #             zorder=4, clip_on=False
# #         )
# #         placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})
# #
# # # Add the CR annotations
# # annotate_slanted_cr(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# #
# # # ---- Save ----
# # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# #
# # print(f"Saved table to: {OUT_CSV}")
# # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # print(f"Saved figure (PNG) to: {OUT_PNG}")
# # import pandas as pd
# # import numpy as np
# # import matplotlib.pyplot as plt
# # import matplotlib as mpl
# # from pathlib import Path
# # import re
# #
# # # ---- Style ----
# # mpl.rcParams.update({
# #     "text.usetex": False,
# #     "font.family": "serif",
# #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# #     "font.size": 11,
# #     "axes.labelsize": 10,
# #     "xtick.labelsize": 9,
# #     "ytick.labelsize": 9,
# #     "legend.fontsize": 9,
# #     "pdf.fonttype": 42,
# #     "ps.fonttype": 42,
# # })
# #
# # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # Paths (edit these for your machine)
# # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus33-all")
# # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# #
# # # Axis scales
# # LOG_X = True    # CT on x-axis
# # LOG_Y = False   # CR on y-axis
# #
# # # ---- Load ----
# # df = pd.read_csv(CSV_PATH)
# #
# # # ---- Metric columns (auto) ----
# # def col_match(cands, regexes):
# #     for c in cands:
# #         low = c.lower()
# #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# #             return c
# #     return None
# #
# # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# #
# # # Required columns
# # if CR_COL is None or CT_COL is None or DT_COL is None:
# #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# #
# # # ---- Restrict tools (include ALP; case/space robust) ----
# # allowed = {
# #     "zstd", "bzip", "zlib", "snappy",
# #     "nvcomp::gdeflate", "nvcomp::zstd",
# #     "alp",
# # }
# # tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# # df = df[tool_norm.isin(allowed)].copy()
# # df["compression_tool"] = tool_norm  # normalize column for downstream use
# #
# # # ---- Label by RunType (never create 'tdt+alp') ----
# # def make_label(row):
# #     base = str(row["compression_tool"]).strip().lower()
# #     rt = str(row["RunType"]).strip().lower()
# #     if base == "alp":
# #         return "alp"             # keep ALP standard only
# #     return f"tdt+{base}" if "tdt" in rt else base
# #
# # df["compression_tool_label"] = df.apply(make_label, axis=1)
# #
# # # ---- Positive numeric helper ----
# # def pos(x):
# #     x = pd.to_numeric(x, errors="coerce")
# #     return x[(x > 0) & np.isfinite(x)]
# #
# # df["CR"] = pos(df[CR_COL])   # compression ratio (×)
# # df["CT"] = pos(df[CT_COL])   # compression throughput (GB/s)
# # df["DT"] = pos(df[DT_COL])   # decompression throughput (GB/s)
# #
# # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # if df_valid.empty:
# #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# #
# # # ---- Geometric mean ----
# # def gmean(series):
# #     x = pd.to_numeric(series, errors="coerce")
# #     x = x[(x > 0) & np.isfinite(x)]
# #     if x.empty:
# #         return np.nan
# #     return float(np.exp(np.log(x).mean()))
# #
# # agg = (
# #     df_valid.groupby("compression_tool_label", as_index=True)
# #     .agg(
# #         CR_gmean=("CR", gmean),
# #         CT_gmean=("CT", gmean),
# #         DT_gmean=("DT", gmean),
# #         n_points=("CR", "size"),
# #     )
# # )
# #
# # # ---- Order (labels are lowercase) ----
# # order = [
# #     "zstd","tdt+zstd",
# #     "bzip","tdt+bzip",
# #     "zlib","tdt+zlib",
# #     "snappy","tdt+snappy",
# #     "nvcomp::gdeflate","tdt+nvcomp::gdeflate",
# #     "nvcomp::zstd","tdt+nvcomp::zstd",
# #     "alp",
# # ]
# # present = [k for k in order if k in agg.index]
# # extras = [k for k in agg.index if k not in present]
# # agg = agg.loc[present + sorted(extras, key=str.lower)]
# #
# # # Save table
# # agg.round(3).to_csv(OUT_CSV)
# #
# # # ---- Color palette (matplotlib-only) ----
# # def hex_to_rgb(hex_str):
# #     hex_str = hex_str.strip().lstrip("#")
# #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# #
# # def rgb_to_hex(rgb):
# #     r, g, b = rgb
# #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# #
# # def blend_with_white(hex_color, alpha=0.55):
# #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# #     r, g, b = hex_to_rgb(hex_color)
# #     r2 = alpha*r + (1-alpha)*1.0
# #     g2 = alpha*g + (1-alpha)*1.0
# #     b2 = alpha*b + (1-alpha)*1.0
# #     return rgb_to_hex((r2, g2, b2))
# #
# # tool_colors = {
# #     'zstd':   '#1f77b4',
# #     'gzip':   '#ff7f0e',
# #     'lz4':    '#d62728',
# #     'fastlz': '#9467bd',
# #     'huffman':'#8c564b',
# #     'fpzip':  '#e377c2',
# #     'xor':    '#7f7f7f',
# #     'nvcomp::gdeflate': '#bcbd22',
# #     'bzip':   '#2ca02c',
# #     'zlib':   '#17becf',
# #     'snappy': '#6a3d9a',
# #     "nvcomp::lz4":'#d62728',
# #     "nvcomp::zstd": '#8c564b',
# #     "alp": '#000000',           # ALP color
# # }
# #
# # # build the light/dark pairs
# # final_palette = {}
# # for tool, col in tool_colors.items():
# #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# #     final_palette[f'{tool} (TDT)'] = col
# #
# # def label_to_palette_key(lbl: str):
# #     if lbl.startswith("tdt+"):
# #         base = lbl.split("+", 1)[1]
# #         return f"{base} (TDT)"
# #     else:
# #         return f"{lbl} (standard)"
# #
# # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# #
# # # ---- Marker: ALP -> square; others -> circle ----
# # def label_to_marker(lbl: str) -> str:
# #     return 's' if lbl.strip().lower() == 'alp' else 'o'
# #
# # # ---- Plot (x=CT, y=CR) ----
# # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # for label, r in agg.iterrows():
# #     ax.scatter(
# #         float(r["CT_gmean"]), float(r["CR_gmean"]),   # x=CT, y=CR
# #         s=90, edgecolors="black", linewidths=0.6,
# #         label=label, zorder=3,
# #         color=series_colors[label],
# #         marker=label_to_marker(label)  # ALP square, others circle
# #     )
# #
# # if LOG_X: ax.set_xscale("log")
# # if LOG_Y: ax.set_yscale("log")
# # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # ax.set_ylabel("Compression Ratio, CR (×, gmean)")
# # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# #
# # # ---- Legend outside the plot (right side) ----
# # handles, labels = ax.get_legend_handles_labels()
# # seen, H, L = set(), [], []
# # for h, l in zip(handles, labels):
# #     if l not in seen:
# #         H.append(h); L.append(l); seen.add(l)
# #
# # leg = ax.legend(
# #     H, L,
# #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# #     borderaxespad=0.0, frameon=True
# # )
# # leg.get_frame().set_alpha(0.9)
# #
# # # Leave space at right for the legend
# # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# #
# # # ---- Annotations: show DT near each point ----
# # def annotate_dt(ax, df_points, *, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2):
# #     """
# #     Place 'DT X.XX GB/s' (using DT_gmean) near each point at (CT_gmean, CR_gmean).
# #     Overlap-aware upward stacking in pixel coordinates.
# #     """
# #     fig = ax.figure
# #     renderer = fig.canvas.get_renderer()
# #
# #     entries, temps = [], []
# #     for key, row in df_points.iterrows():
# #         x = float(row["CT_gmean"])
# #         y = float(row["CR_gmean"])
# #         dt = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
# #         label = "DT n/a" if not np.isfinite(dt) else f"DT {dt:.2f} GB/s"
# #
# #         x_px, y_px = ax.transData.transform((x, y))
# #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# #                     va="bottom", ha="center", visible=False)
# #         temps.append(t); fig.canvas.draw()
# #         bb = t.get_window_extent(renderer=renderer)
# #
# #         entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
# #                         "w_px": bb.width, "h_px": bb.height})
# #     for t in temps: t.remove()
# #
# #     entries.sort(key=lambda e: e["x_px"])
# #     placed = []; dpi = fig.dpi
# #     px2pt = lambda px: px * 72.0 / dpi
# #
# #     for e in entries:
# #         y_bottom = e["y_px"] + base_px
# #         x_left   = e["x_px"] - e["w_px"] / 2.0
# #         x_right  = e["x_px"] + e["w_px"] / 2.0
# #
# #         top_needed = y_bottom
# #         for p in placed:
# #             overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
# #             if overlap_h:
# #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# #
# #         y_bottom = top_needed
# #         y_top    = y_bottom + e["h_px"]
# #
# #         ax.annotate(
# #             e["label"],
# #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# #             textcoords="offset points",
# #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# #             zorder=4, clip_on=False
# #         )
# #         placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})
# #
# # # Add the DT annotations (rotation=0 by default)
# # annotate_dt(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# #
# # # ---- Save ----
# # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# #
# # print(f"Saved table to: {OUT_CSV}")
# # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # print(f"Saved figure (PNG) to: {OUT_PNG}")
# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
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
# CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus33-all")
# OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
#
# # Axis scales
# LOG_X = True    # CT on x-axis
# LOG_Y = False   # CR on y-axis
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
# # ---- Restrict tools (include ALP/ELF/CHIMP; case/space robust) ----
# allowed = {
#     "zstd", "bzip", "zlib", "snappy",
#     "nvcomp::gdeflate", "nvcomp::zstd",
#     "alp", "elf", "chimp",
# }
# tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# df = df[tool_norm.isin(allowed)].copy()
# df["compression_tool"] = tool_norm  # normalize column for downstream use
#
# # ---- Label by RunType (never create 'tdt+' for alp/elf/chimp) ----
# square_only = {"alp", "elf", "chimp"}  # standard-only set
#
# def make_label(row):
#     base = str(row["compression_tool"]).strip().lower()
#     rt = str(row["RunType"]).strip().lower()
#     if base in square_only:
#         return base
#     return f"tdt+{base}" if "tdt" in rt else base
#
# df["compression_tool_label"] = df.apply(make_label, axis=1)
#
# # ---- Positive numeric helper ----
# def pos(x):
#     x = pd.to_numeric(x, errors="coerce")
#     return x[(x > 0) & np.isfinite(x)]
#
# df["CR"] = pos(df[CR_COL])   # compression ratio (×)
# df["CT"] = pos(df[CT_COL])   # compression throughput (GB/s)
# df["DT"] = pos(df[DT_COL])   # decompression throughput (GB/s)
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
# # ---- Order (labels are lowercase) ----
# order = [
#     "zstd","tdt+zstd",
#     "bzip","tdt+bzip",
#     "zlib","tdt+zlib",
#     "snappy","tdt+snappy",
#     "nvcomp::gdeflate","tdt+nvcomp::gdeflate",
#     "nvcomp::zstd","tdt+nvcomp::zstd",
#     "ALP", "elf", "chimp",
# ]
# present = [k for k in order if k in agg.index]
# extras = [k for k in agg.index if k not in present]
# agg = agg.loc[present + sorted(extras, key=str.lower)]
#
# # Save table
# agg.round(3).to_csv(OUT_CSV)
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
#     'fastlz': '#9467bd',
#     'huffman':'#8c564b',
#     'fpzip':  '#e377c2',
#     'xor':    '#7f7f7f',
#     'nvcomp::gdeflate': '#bcbd22',
#     'bzip':   '#2ca02c',
#     'zlib':   '#17becf',
#     'snappy': '#6a3d9a',
#     "nvcomp::lz4":'#d62728',
#     "nvcomp::zstd": '#8c564b',
#     # squares: distinct colors
#     "alp":   '#ff7f0e',
#     "elf":   '#ff1493',  # deep pink
#     "chimp": '#00b894',  # teal/green
# }
#
# # build the light/dark pairs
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
# # ---- Marker: ALP/ELF/CHIMP -> square; others -> circle ----
# def label_to_marker(lbl: str) -> str:
#     return 's' if lbl.strip().lower() in {"alp", "elf", "chimp"} else 'o'
#
# # ---- Plot (x=CT, y=CR) ----
# fig, ax = plt.subplots(figsize=(6.8, 4.6))
# for label, r in agg.iterrows():
#     ax.scatter(
#         float(r["CT_gmean"]), float(r["CR_gmean"]),   # x=CT, y=CR
#         s=90, edgecolors="black", linewidths=0.6,
#         label=label, zorder=3,
#         color=series_colors[label],
#         marker=label_to_marker(label)  # ALP/ELF/CHIMP squares, others circles
#     )
#
# if LOG_X: ax.set_xscale("log")
# if LOG_Y: ax.set_yscale("log")
# ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# ax.set_ylabel("Compression Ratio, CR (×, gmean)")
# ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
#
# # ---- Legend outside the plot (right side) ----
# handles, labels = ax.get_legend_handles_labels()
# seen, H, L = set(), [], []
# for h, l in zip(handles, labels):
#     if l not in seen:
#         H.append(h); L.append(l); seen.add(l)
#
# # >>> Only tweak: show 'alp' as 'ALP' in legend (leave everything else unchanged)
# L = ["ALP" if (l.strip().lower() == "alp") else l for l in L]
#
# leg = ax.legend(
#     H, L,
#     loc="upper left", bbox_to_anchor=(1.02, 1.0),
#     borderaxespad=0.0, frameon=True
# )
# leg.get_frame().set_alpha(0.9)
#
# # Leave space at right for the legend
# fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
#
# # ---- Annotations: show DT near each point ----
# def annotate_dt(ax, df_points, *, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2):
#     """
#     Place 'DT X.XX GB/s' (using DT_gmean) near each point at (CT_gmean, CR_gmean).
#     Overlap-aware upward stacking in pixel coordinates.
#     """
#     fig = ax.figure
#     renderer = fig.canvas.get_renderer()
#
#     entries, temps = [], []
#     for key, row in df_points.iterrows():
#         x = float(row["CT_gmean"])
#         y = float(row["CR_gmean"])
#         dt = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
#         label = "DT n/a" if not np.isfinite(dt) else f"DT {dt:.2f} GB/s"
#
#         x_px, y_px = ax.transData.transform((x, y))
#         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
#                     va="bottom", ha="center", visible=False)
#         temps.append(t); fig.canvas.draw()
#         bb = t.get_window_extent(renderer=renderer)
#
#         entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
#                         "w_px": bb.width, "h_px": bb.height})
#     for t in temps: t.remove()
#
#     entries.sort(key=lambda e: e["x_px"])
#     placed = []; dpi = fig.dpi
#     px2pt = lambda px: px * 72.0 / dpi
#
#     for e in entries:
#         y_bottom = e["y_px"] + base_px
#         x_left   = e["x_px"] - e["w_px"] / 2.0
#         x_right  = e["x_px"] + e["w_px"] / 2.0
#
#         top_needed = y_bottom
#         for p in placed:
#             overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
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
#             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
#             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
#             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
#             zorder=4, clip_on=False
#         )
#         placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})
#
# # Add the DT annotations (rotation=0 by default)
# annotate_dt(ax, agg, rotation_deg=90, fontsize=6, base_px=6, vpad_px=6, hpad_px=2)
#
# # ---- Save ----

# fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
#
# print(f"Saved table to: {OUT_CSV}")
# print(f"Saved figure (PDF) to: {OUT_PDF}")
# print(f"Saved figure (PNG) to: {OUT_PNG}")
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path
import re

# ───────────────────────────────── Style ─────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 20,
    "axes.labelsize": 16,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "legend.fontsize": 20,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ─────────────────────────────── Paths ──────────────────────────────────
CSV_PATH  = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/generic-tools3")
OUT_CSV   = OUT_PREFIX.with_suffix(".csv")
OUT_PDF   = OUT_PREFIX.with_suffix(".pdf")
OUT_PNG   = OUT_PREFIX.with_suffix(".png")

# Axes scales
LOG_X = True    # Compression Throughput on x-axis
LOG_Y = False   # Compression Ratio on y-axis

# ─────────────────────────────── Load ───────────────────────────────────
df = pd.read_csv(CSV_PATH)

# ───────── Metric columns (auto-detect, case/space robust) ──────────────
def col_match(cands, regexes):
    for c in cands:
        low = c.lower()
        if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
            return c
    return None

CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])

if CR_COL is None or CT_COL is None or DT_COL is None:
    raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
if "compression_tool" not in df.columns or "RunType" not in df.columns:
    raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")

# ─────────────── Restrict tools (include ALP/ELF/CHIMP) ─────────────────
# ─────────────── Restrict tools (include FPZIP instead of ALP) ───────────
allowed = {
    "zstd", "bzip", "zlib", "snappy",
    "nvcomp::gdeflate", "nvcomp::zstd",
    "fpzip", "elf", "chimp",   # <-- alp -> fpzip
}

# ───────────── Label by RunType (no 'tdt+' for fpzip/elf/chimp) ──────────
square_only = {"fpzip", "elf", "chimp"}  # <-- alp -> fpzip

tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
df = df[tool_norm.isin(allowed)].copy()
df["compression_tool"] = tool_norm  # normalize for downstream

# ───────────── Label by RunType (no 'tdt+' for alp/elf/chimp) ───────────
square_only = {"alp", "elf", "chimp"}  # show as standard-only (squares)

def make_label1(row):
    base = str(row["compression_tool"]).strip().lower()
    rt   = str(row["RunType"]).strip().lower()
    if base in square_only:
        return base
    return f"tdt+{base}" if "tdt" in rt else base
# ───────────── Label by RunType (no 'TDT+' for fpzip/elf/chimp) ──────────
square_only = {"fpzip", "elf", "chimp"}

def make_label(row):
    base = str(row["compression_tool"]).strip().lower()
    rt   = str(row["RunType"]).strip().lower()
    if base in square_only:
        return base
    return f"TDT+{base}" if "tdt" in rt else base

df["compression_tool_label"] = df.apply(make_label, axis=1)



# ───────────────────────── Positive numeric helper ──────────────────────
def pos(x):
    x = pd.to_numeric(x, errors="coerce")
    return x[(x > 0) & np.isfinite(x)]

df["CR"] = pos(df[CR_COL])   # compression ratio (×)
df["CT"] = pos(df[CT_COL])   # compression throughput (GB/s)
df["DT"] = pos(df[DT_COL])   # decompression throughput (GB/s)

df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
if df_valid.empty:
    raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")

# ───────────────────────────── Geometric mean ───────────────────────────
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

# ─────────────────────────────── Ordering ───────────────────────────────
# labels are lowercase
order = [
    "zstd","TDT+zstd",
    "bzip","TDT+bzip",
    "zlib","TDT+zlib",
    "snappy","TDT+snappy",
    "nvcomp::gdeflate","TDT+nvcomp::gdeflate",
    "nvcomp::zstd","TDT+nvcomp::zstd",
    "fpzip", "elf", "chimp",
]

present = [k for k in order if k in agg.index]
extras  = [k for k in agg.index if k not in present]
agg = agg.loc[present + sorted(extras, key=str.lower)]

# Save the table
agg.round(3).to_csv(OUT_CSV)

# ─────────────────────────── Color palette ──────────────────────────────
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
    'fastlz': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvcomp::gdeflate': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a',
    "nvcomp::lz4":'#d62728',
    "nvcomp::zstd": '#8c564b',
    # squares (FP-only compressors): distinct hues
    "alp":   '#ff7f0e',
    "elf":   '#ff1493',
    "chimp": '#00b894',
}

# build light/dark pairs
final_palette = {}
for tool, col in tool_colors.items():
    final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
    final_palette[f'{tool} (TDT)'] = col

def label_to_palette_key(lbl: str):
    lbl = str(lbl)
    if lbl.startswith("TDT+"):
        base = lbl.split("+", 1)[1]
        return f"{base} (TDT)"
    else:
        return f"{lbl} (standard)"

def label_to_marker(lbl: str) -> str:
    return 's' if lbl.strip().lower() in {"fpzip", "elf", "chimp"} else 'o'


series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}

# markers: ALP/ELF/CHIMP squares; others circles
def label_to_marker(lbl: str) -> str:
    return 's' if lbl.strip().lower() in {"alp", "elf", "chimp"} else 'o'

# ─────────────────────────────── Plot ───────────────────────────────────
fig, ax = plt.subplots(figsize=(7, 5.8))

# scatter points
for label, r in agg.iterrows():
    ax.scatter(
        float(r["CT_gmean"]), float(r["CR_gmean"]),
        s=90, edgecolors="black", linewidths=0.6,
        label=label, zorder=3,
        color=series_colors[label],
        marker=label_to_marker(label)
    )

# pair connectors WITH ARROWHEADS: point from standard → TDT
rows = {label: r for label, r in agg.iterrows()}
pair_bases = ["zstd", "bzip", "zlib", "snappy", "nvcomp::gdeflate", "nvcomp::zstd"]
for b in pair_bases:
    std_lbl = b
    tdt_lbl = f"TDT+{b}"
    if std_lbl in rows and tdt_lbl in rows:
        x1, y1 = float(rows[std_lbl]["CT_gmean"]), float(rows[std_lbl]["CR_gmean"])
        x2, y2 = float(rows[tdt_lbl]["CT_gmean"]), float(rows[tdt_lbl]["CR_gmean"])
        conn_color = series_colors.get(tdt_lbl, "#444444")
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(
                arrowstyle="-|>",           # arrow head like --->
                lw=1.0,
                color=conn_color,
                alpha=0.8,
                shrinkA=2, shrinkB=2,       # keep off marker edges
                mutation_scale=15         # arrowhead size (10–14 typical)
            ),
            zorder=2,
        )

# axes style (updated labels without CT/CR/gmean)
if LOG_X: ax.set_xscale("log")
if LOG_Y: ax.set_yscale("log")
ax.set_xlabel("Compression Throughput (GB/s)")
ax.set_ylabel("Compression Ratio (×)")
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)

# ───────────────────── Legend inside (ordered by pairs) ─────────────────
# horizontal legend with gentle wrap (3 columns here)
handles, labels = ax.get_legend_handles_labels()
seen, H_raw, L_raw = set(), [], []
for h, l in zip(handles, labels):
    if l not in seen:
        H_raw.append(h); L_raw.append(l); seen.add(l)

label_to_handle = dict(zip(L_raw, H_raw))
legend_order = [lbl for lbl in order if lbl in label_to_handle] + [lbl for lbl in L_raw if lbl not in order]
H = [label_to_handle[lbl] for lbl in legend_order]
L = ["fpzip" if (lbl == "fpzip") else lbl for lbl in legend_order]

leg = ax.legend(
    H, L,
    loc="lower right",
    # bbox_to_anchor=(0.60, 0.02),
    bbox_to_anchor=(0.34, -0.02),
    ncol=min(len(L),1),
    frameon=True,
    fontsize=9.4,
    handlelength=0.5,
    handletextpad=0.6,
    columnspacing=0.8,
    borderaxespad=0.4,
)
# leg.get_frame().set_alpha(0.92)
# leg.get_frame().set_linewidth(0.6)
leg.get_frame().set_facecolor("none")
leg.get_frame().set_alpha(0.0)
leg.get_frame().set_linewidth(0.6)

# ─────────────── Annotations: show DT near each point (angled) ──────────
def annotate_dt(ax, df_points, *, rotation_deg=45, fontsize=6, base_px=4, vpad_px=6, hpad_px=2):
    """
    Place 'DT X.XX GB/s' near each point at (CT_gmean, CR_gmean), overlap-aware.
    rotation_deg defaults to 45° for readability with horizontal legend.
    """
    fig = ax.figure
    renderer = fig.canvas.get_renderer()

    entries, temps = [], []
    for key, row in df_points.iterrows():
        x = float(row["CT_gmean"])
        y = float(row["CR_gmean"])
        dt = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
        label = "DT n/a" if not np.isfinite(dt) else f"DT {dt:.2f} GB/s"

        x_px, y_px = ax.transData.transform((x, y))
        t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
                    va="bottom", ha="center", visible=False)
        temps.append(t); fig.canvas.draw()
        bb = t.get_window_extent(renderer=renderer)

        entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
                        "w_px": bb.width, "h_px": bb.height})
    for t in temps: t.remove()

    # sort left→right so neighbors can stack cleanly
    entries.sort(key=lambda e: e["x_px"])
    placed = []; dpi = fig.dpi
    px2pt = lambda px: px * 72.0 / dpi

    for e in entries:
        y_bottom = e["y_px"] + base_px
        x_left   = e["x_px"] - e["w_px"] / 2.0
        x_right  = e["x_px"] + e["w_px"] / 2.0

        top_needed = y_bottom
        for p in placed:
            overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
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
        placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})

annotate_dt(ax, agg, rotation_deg=15, fontsize=9, base_px=4, vpad_px=4, hpad_px=2)

# ─────────────────────────────── Save ───────────────────────────────────
fig.tight_layout()
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")

print(f"Saved table to: {OUT_CSV}")
print(f"Saved figure (PDF) to: {OUT_PDF}")
print(f"Saved figure (PNG) to: {OUT_PNG}")