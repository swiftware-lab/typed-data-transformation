# # # import pandas as pd
# # # import numpy as np
# # # import matplotlib.pyplot as plt
# # # import matplotlib as mpl
# # # from pathlib import Path
# # # import re
# # #
# # # # ---- Style ----
# # # mpl.rcParams.update({
# # #     "text.usetex": False,
# # #     "font.family": "serif",
# # #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# # #     "font.size": 11,
# # #     "axes.labelsize": 10,
# # #     "xtick.labelsize": 9,
# # #     "ytick.labelsize": 9,
# # #     "legend.fontsize": 9,
# # #     "pdf.fonttype": 42,
# # #     "ps.fonttype": 42,
# # # })
# # #
# # # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # # Paths (edit these for your machine)
# # # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus45-all")
# # # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# # #
# # # # Axis scales
# # # LOG_X = True
# # # LOG_Y = False  # set True if you want DT on a log y-axis
# # #
# # # # ---- Load ----
# # # df = pd.read_csv(CSV_PATH)
# # #
# # # # ---- Metric columns (auto) ----
# # # def col_match(cands, regexes):
# # #     for c in cands:
# # #         low = c.lower()
# # #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# # #             return c
# # #     return None
# # #
# # # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# # #
# # # # Required columns
# # # if CR_COL is None or CT_COL is None or DT_COL is None:
# # #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# # #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# # #
# # # # ---- Restrict tools ----
# # # allowed = {
# # #     "zstd", "bzip", "zlib", "snappy",
# # #     "nvcomp::gdeflate", "nvcomp::zstd",
# # # }
# # # df = df[df["compression_tool"].str.lower().isin(allowed)].copy()
# # #
# # #
# # # # ---- Label by RunType ----
# # # def make_label(row):
# # #     base = row["compression_tool"].lower()
# # #     rt = str(row["RunType"]).lower()
# # #     return f"tdt+{base}" if "tdt" in rt else base
# # #
# # # df["compression_tool_label"] = df.apply(make_label, axis=1)
# # #
# # # # ---- Positive numeric helper ----
# # # def pos(x):
# # #     x = pd.to_numeric(x, errors="coerce")
# # #     return x[(x > 0) & np.isfinite(x)]
# # #
# # # df["CR"] = pos(df[CR_COL])
# # # df["CT"] = pos(df[CT_COL])
# # # df["DT"] = pos(df[DT_COL])
# # #
# # # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # # if df_valid.empty:
# # #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# # #
# # # # ---- Geometric mean ----
# # # def gmean(series):
# # #     x = pd.to_numeric(series, errors="coerce")
# # #     x = x[(x > 0) & np.isfinite(x)]
# # #     if x.empty:
# # #         return np.nan
# # #     return float(np.exp(np.log(x).mean()))
# # #
# # # agg = (
# # #     df_valid.groupby("compression_tool_label", as_index=True)
# # #     .agg(
# # #         CR_gmean=("CR", gmean),
# # #         CT_gmean=("CT", gmean),
# # #         DT_gmean=("DT", gmean),
# # #         n_points=("CR", "size"),
# # #     )
# # # )
# # #
# # # # ---- Order ----
# # # order = [
# # #     "zstd","tdt+zstd",
# # #
# # #
# # #     "bzip","tdt+bzip",
# # #     "zlib","tdt+zlib",
# # #     "snappy","tdt+snappy",
# # #     "nvcomp::GDeflate","tdt+nvcomp::GDeflate",
# # #     "nvcomp::zstd","tdt+nvcomp::zstd",
# # # #"nvcomp::lz4","tdt+nvcomp::lz4",
# # #
# # #
# # # ]
# # # present = [k for k in order if k in agg.index]
# # # extras = [k for k in agg.index if k not in present]
# # # agg = agg.loc[present + sorted(extras, key=str.lower)]
# # #
# # # # Save table
# # # agg_rounded = agg.round(3)
# # # agg_rounded.to_csv(OUT_CSV)
# # #
# # # # ---- Color palette (matplotlib-only) ----
# # # def hex_to_rgb(hex_str):
# # #     hex_str = hex_str.strip().lstrip("#")
# # #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# # #
# # # def rgb_to_hex(rgb):
# # #     r, g, b = rgb
# # #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# # #
# # # def blend_with_white(hex_color, alpha=0.55):
# # #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# # #     r, g, b = hex_to_rgb(hex_color)
# # #     r2 = alpha*r + (1-alpha)*1.0
# # #     g2 = alpha*g + (1-alpha)*1.0
# # #     b2 = alpha*b + (1-alpha)*1.0
# # #     return rgb_to_hex((r2, g2, b2))
# # #
# # # tool_colors = {
# # #     'zstd':   '#1f77b4',
# # #     'gzip':   '#ff7f0e',
# # #     'lz4':    '#d62728',
# # #     'fastlz': '#9467bd',
# # #     'huffman':'#8c564b',
# # #     'fpzip':  '#e377c2',
# # #     'xor':    '#7f7f7f',
# # #     'nvcomp::gdeflate': '#bcbd22',
# # #     'bzip':   '#2ca02c',
# # #     'zlib':   '#17becf',
# # #     'snappy': '#6a3d9a',
# # #     "nvcomp::lz4":'#d62728',
# # #     "nvcomp::zstd": '#8c564b',
# # # }
# # # # build the light/dark pairs
# # # final_palette = {}
# # # for tool, col in tool_colors.items():
# # #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# # #     final_palette[f'{tool} (TDT)'] = col
# # #
# # # def label_to_palette_key(lbl: str):
# # #     if lbl.startswith("tdt+"):
# # #         base = lbl.split("+", 1)[1]
# # #         return f"{base} (TDT)"
# # #     else:
# # #         return f"{lbl} (standard)"
# # #
# # #
# # # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# # #
# # # # ---- Plot (x=CT, y=DT) ----
# # # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # # for label, r in agg.iterrows():
# # #     ax.scatter(
# # #         float(r["CT_gmean"]), float(r["DT_gmean"]),   # << y is DT now
# # #         s=90, edgecolors="black", linewidths=0.6,
# # #         label=label, zorder=3, color=series_colors[label]
# # #     )
# # #
# # # if LOG_X: ax.set_xscale("log")
# # # if LOG_Y: ax.set_yscale("log")
# # # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # # ax.set_ylabel("Decompression Throughput, DT (GB/s, gmean)")  # << updated
# # #
# # # # ax.grid(True, which="both" if (LOG_X or LOG_Y) else "major",
# # # #         linestyle=":", linewidth=0.6, alpha=0.6)
# # # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# # #
# # # # ---- Legend outside the plot (right side) ----
# # # handles, labels = ax.get_legend_handles_labels()
# # # seen, H, L = set(), [], []
# # # for h, l in zip(handles, labels):
# # #     if l not in seen:
# # #         H.append(h); L.append(l); seen.add(l)
# # #
# # # leg = ax.legend(
# # #     H, L,
# # #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# # #     borderaxespad=0.0, frameon=True
# # # )
# # # leg.get_frame().set_alpha(0.9)
# # #
# # # # Leave space at right for the legend
# # # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# # #
# # # # ---- Slanted annotations (show CR instead of DT) ----
# # # def annotate_slanted_cr1(ax, df_points, *, rotation_deg=45, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
# # #     """
# # #     Place 'CR X.XX×' at a slanted angle above each point.
# # #     Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
# # #     Overlap-aware upward stacking in pixel coordinates.
# # #     """
# # #     fig = ax.figure
# # #     renderer = fig.canvas.get_renderer()
# # #
# # #     # Measure rotated label sizes in pixels
# # #     entries, temps = [], []
# # #     for key, row in df_points.iterrows():
# # #         x = float(row["CT_gmean"])
# # #         y = float(row["DT_gmean"])
# # #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# # #         label = "CR n/a" if not np.isfinite(cr) else f"CR {cr:.2f}×"
# # #
# # #         x_px, y_px = ax.transData.transform((x, y))
# # #
# # #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# # #                     va="bottom", ha="center", visible=False)
# # #         temps.append(t)
# # #         fig.canvas.draw()
# # #         bb = t.get_window_extent(renderer=renderer)  # rotated bbox
# # #
# # #         entries.append({
# # #             "key": key, "label": label,
# # #             "x_px": x_px, "y_px": y_px,
# # #             "w_px": bb.width, "h_px": bb.height
# # #         })
# # #
# # #     for t in temps:
# # #         t.remove()
# # #
# # #     # Sort by screen x so neighbors handled together
# # #     entries.sort(key=lambda e: e["x_px"])
# # #
# # #     placed = []
# # #     dpi = fig.dpi
# # #     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset
# # #
# # #     for e in entries:
# # #         y_bottom = e["y_px"] + base_px
# # #         x_left   = e["x_px"] - e["w_px"] / 2.0
# # #         x_right  = e["x_px"] + e["w_px"] / 2.0
# # #
# # #         top_needed = y_bottom
# # #         for p in placed:
# # #             overlap_h = not (x_right < p["x_left"] - hpad_px or
# # #                              x_left  > p["x_right"] + hpad_px)
# # #             if overlap_h:
# # #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# # #
# # #         y_bottom = top_needed
# # #         y_top    = y_bottom + e["h_px"]
# # #
# # #         ax.annotate(
# # #             e["label"],
# # #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# # #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# # #             textcoords="offset points",
# # #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# # #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# # #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# # #             zorder=4, clip_on=False
# # #         )
# # #
# # #         placed.append({
# # #             "x_left": x_left, "x_right": x_right,
# # #             "y_top": y_top, "y_bottom": y_bottom
# # #         })
# # # def annotate_slanted_cr(ax, df_points, *, rotation_deg=90, fontsize=9, base_px=12, vpad_px=4, hpad_px=8):
# # #     """
# # #     Place 'Compression ratio X.XX×' at a slanted angle above each point.
# # #     Points are at (CT_gmean, DT_gmean); we annotate using CR_gmean.
# # #     Overlap-aware upward stacking in pixel coordinates.
# # #     """
# # #     fig = ax.figure
# # #     renderer = fig.canvas.get_renderer()
# # #
# # #     # Measure rotated label sizes in pixels
# # #     entries, temps = [], []
# # #     for key, row in df_points.iterrows():
# # #         x = float(row["CT_gmean"])
# # #         y = float(row["DT_gmean"])
# # #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# # #         label = "Compression ratio n/a" if not np.isfinite(cr) else f" {cr:.2f}×"
# # #
# # #         x_px, y_px = ax.transData.transform((x, y))
# # #
# # #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# # #                     va="bottom", ha="center", visible=False)
# # #         temps.append(t)
# # #         fig.canvas.draw()
# # #         bb = t.get_window_extent(renderer=renderer)  # rotated bbox
# # #
# # #         entries.append({
# # #             "key": key, "label": label,
# # #             "x_px": x_px, "y_px": y_px,
# # #             "w_px": bb.width, "h_px": bb.height
# # #         })
# # #
# # #     for t in temps:
# # #         t.remove()
# # #
# # #     # Sort by screen x so neighbors handled together
# # #     entries.sort(key=lambda e: e["x_px"])
# # #
# # #     placed = []
# # #     dpi = fig.dpi
# # #     px2pt = lambda px: px * 72.0 / dpi  # pixel -> points for offset
# # #
# # #     for e in entries:
# # #         y_bottom = e["y_px"] + base_px
# # #         x_left   = e["x_px"] - e["w_px"] / 2.0
# # #         x_right  = e["x_px"] + e["w_px"] / 2.0
# # #
# # #         top_needed = y_bottom
# # #         for p in placed:
# # #             overlap_h = not (x_right < p["x_left"] - hpad_px or
# # #                              x_left  > p["x_right"] + hpad_px)
# # #             if overlap_h:
# # #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# # #
# # #         y_bottom = top_needed
# # #         y_top    = y_bottom + e["h_px"]
# # #
# # #         ax.annotate(
# # #             e["label"],
# # #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# # #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# # #             textcoords="offset points",
# # #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# # #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# # #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# # #             zorder=4, clip_on=False
# # #         )
# # #
# # #         placed.append({
# # #             "x_left": x_left, "x_right": x_right,
# # #             "y_top": y_top, "y_bottom": y_bottom
# # #         })
# # #
# # # # Add the slanted CR annotations (45° by default; change rotation_deg if you like)
# # # annotate_slanted_cr(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# # #
# # # # ---- Save ----
# # # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# # #
# # # print(f"Saved table to: {OUT_CSV}")
# # # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # # print(f"Saved figure (PNG) to: {OUT_PNG}")
# # # import pandas as pd
# # # import numpy as np
# # # import matplotlib.pyplot as plt
# # # import matplotlib as mpl
# # # from pathlib import Path
# # # import re
# # #
# # # # ---- Style ----
# # # mpl.rcParams.update({
# # #     "text.usetex": False,
# # #     "font.family": "serif",
# # #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# # #     "font.size": 11,
# # #     "axes.labelsize": 10,
# # #     "xtick.labelsize": 9,
# # #     "ytick.labelsize": 9,
# # #     "legend.fontsize": 9,
# # #     "pdf.fonttype": 42,
# # #     "ps.fonttype": 42,
# # # })
# # #
# # # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # # Paths (edit these for your machine)
# # # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus33-all")
# # # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# # #
# # # # Axis scales
# # # LOG_X = True
# # # LOG_Y = False  # set True if you want DT on a log y-axis
# # #
# # # # ---- Load ----
# # # df = pd.read_csv(CSV_PATH)
# # #
# # # # ---- Metric columns (auto) ----
# # # def col_match(cands, regexes):
# # #     for c in cands:
# # #         low = c.lower()
# # #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# # #             return c
# # #     return None
# # #
# # # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# # #
# # # # Required columns
# # # if CR_COL is None or CT_COL is None or DT_COL is None:
# # #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# # #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# # #
# # # # ---- Restrict tools (include ALP; case/space robust) ----
# # # allowed = {
# # #     "zstd", "bzip", "zlib", "snappy",
# # #     "nvcomp::gdeflate", "nvcomp::zstd",
# # #     "alp",
# # # }
# # # tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# # # df = df[tool_norm.isin(allowed)].copy()
# # # df["compression_tool"] = tool_norm  # normalize column for downstream use
# # #
# # # # ---- Label by RunType (never create 'tdt+alp') ----
# # # def make_label(row):
# # #     base = str(row["compression_tool"]).strip().lower()
# # #     rt = str(row["RunType"]).strip().lower()
# # #     if base == "alp":
# # #         return "alp"             # keep ALP standard only
# # #     return f"tdt+{base}" if "tdt" in rt else base
# # #
# # # df["compression_tool_label"] = df.apply(make_label, axis=1)
# # #
# # # # ---- Positive numeric helper ----
# # # def pos(x):
# # #     x = pd.to_numeric(x, errors="coerce")
# # #     return x[(x > 0) & np.isfinite(x)]
# # #
# # # df["CR"] = pos(df[CR_COL])
# # # df["CT"] = pos(df[CT_COL])
# # # df["DT"] = pos(df[DT_COL])
# # #
# # # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # # if df_valid.empty:
# # #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# # #
# # # # ---- Geometric mean ----
# # # def gmean(series):
# # #     x = pd.to_numeric(series, errors="coerce")
# # #     x = x[(x > 0) & np.isfinite(x)]
# # #     if x.empty:
# # #         return np.nan
# # #     return float(np.exp(np.log(x).mean()))
# # #
# # # agg = (
# # #     df_valid.groupby("compression_tool_label", as_index=True)
# # #     .agg(
# # #         CR_gmean=("CR", gmean),
# # #         CT_gmean=("CT", gmean),
# # #         DT_gmean=("DT", gmean),
# # #         n_points=("CR", "size"),
# # #     )
# # # )
# # #
# # # # ---- Order (labels are lowercase) ----
# # # order = [
# # #     "zstd","tdt+zstd",
# # #     "bzip","tdt+bzip",
# # #     "zlib","tdt+zlib",
# # #     "snappy","tdt+snappy",
# # #     "nvcomp::gdeflate","tdt+nvcomp::gdeflate",
# # #     "nvcomp::zstd","tdt+nvcomp::zstd",
# # #     "alp",
# # # ]
# # # present = [k for k in order if k in agg.index]
# # # extras = [k for k in agg.index if k not in present]
# # # agg = agg.loc[present + sorted(extras, key=str.lower)]
# # #
# # # # Save table
# # # agg.round(3).to_csv(OUT_CSV)
# # #
# # # # ---- Color palette (matplotlib-only) ----
# # # def hex_to_rgb(hex_str):
# # #     hex_str = hex_str.strip().lstrip("#")
# # #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# # #
# # # def rgb_to_hex(rgb):
# # #     r, g, b = rgb
# # #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# # #
# # # def blend_with_white(hex_color, alpha=0.55):
# # #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# # #     r, g, b = hex_to_rgb(hex_color)
# # #     r2 = alpha*r + (1-alpha)*1.0
# # #     g2 = alpha*g + (1-alpha)*1.0
# # #     b2 = alpha*b + (1-alpha)*1.0
# # #     return rgb_to_hex((r2, g2, b2))
# # #
# # # tool_colors = {
# # #     'zstd':   '#1f77b4',
# # #     'gzip':   '#ff7f0e',
# # #     'lz4':    '#d62728',
# # #     'fastlz': '#9467bd',
# # #     'huffman':'#8c564b',
# # #     'fpzip':  '#e377c2',
# # #     'xor':    '#7f7f7f',
# # #     'nvcomp::gdeflate': '#bcbd22',
# # #     'bzip':   '#2ca02c',
# # #     'zlib':   '#17becf',
# # #     'snappy': '#6a3d9a',
# # #     "nvcomp::lz4":'#d62728',
# # #     "nvcomp::zstd": '#8c564b',
# # #     "alp": '#000000',           # ALP color
# # # }
# # #
# # # # build the light/dark pairs
# # # final_palette = {}
# # # for tool, col in tool_colors.items():
# # #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# # #     final_palette[f'{tool} (TDT)'] = col
# # #
# # # def label_to_palette_key(lbl: str):
# # #     if lbl.startswith("tdt+"):
# # #         base = lbl.split("+", 1)[1]
# # #         return f"{base} (TDT)"
# # #     else:
# # #         return f"{lbl} (standard)"
# # #
# # # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# # #
# # # # ---- Marker: ALP -> square; others -> circle ----
# # # def label_to_marker(lbl: str) -> str:
# # #     return 's' if lbl.strip().lower() == 'alp' else 'o'
# # #
# # # # ---- Plot (x=CT, y=DT) ----
# # # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # # for label, r in agg.iterrows():
# # #     ax.scatter(
# # #         float(r["CT_gmean"]), float(r["DT_gmean"]),
# # #         s=90, edgecolors="black", linewidths=0.6,
# # #         label=label, zorder=3,
# # #         color=series_colors[label],
# # #         marker=label_to_marker(label)  # << ALP square, others circle
# # #     )
# # #
# # # if LOG_X: ax.set_xscale("log")
# # # if LOG_Y: ax.set_yscale("log")
# # # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # # ax.set_ylabel("Decompression Throughput, DT (GB/s, gmean)")
# # # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# # #
# # # # ---- Legend outside the plot (right side) ----
# # # handles, labels = ax.get_legend_handles_labels()
# # # seen, H, L = set(), [], []
# # # for h, l in zip(handles, labels):
# # #     if l not in seen:
# # #         H.append(h); L.append(l); seen.add(l)
# # #
# # # leg = ax.legend(
# # #     H, L,
# # #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# # #     borderaxespad=0.0, frameon=True
# # # )
# # # leg.get_frame().set_alpha(0.9)
# # #
# # # # Leave space at right for the legend
# # # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# # #
# # # # ---- Slanted annotations (show CR) ----
# # # def annotate_slanted_cr(ax, df_points, *, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2):
# # #     fig = ax.figure
# # #     renderer = fig.canvas.get_renderer()
# # #
# # #     entries, temps = [], []
# # #     for key, row in df_points.iterrows():
# # #         x = float(row["CT_gmean"])
# # #         y = float(row["DT_gmean"])
# # #         cr = float(row["CR_gmean"]) if pd.notna(row["CR_gmean"]) else np.nan
# # #         label = "CR n/a" if not np.isfinite(cr) else f"{cr:.2f}×"
# # #
# # #         x_px, y_px = ax.transData.transform((x, y))
# # #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# # #                     va="bottom", ha="center", visible=False)
# # #         temps.append(t); fig.canvas.draw()
# # #         bb = t.get_window_extent(renderer=renderer)
# # #
# # #         entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
# # #                         "w_px": bb.width, "h_px": bb.height})
# # #     for t in temps: t.remove()
# # #
# # #     entries.sort(key=lambda e: e["x_px"])
# # #     placed = []; dpi = fig.dpi
# # #     px2pt = lambda px: px * 72.0 / dpi
# # #
# # #     for e in entries:
# # #         y_bottom = e["y_px"] + base_px
# # #         x_left   = e["x_px"] - e["w_px"] / 2.0
# # #         x_right  = e["x_px"] + e["w_px"] / 2.0
# # #
# # #         top_needed = y_bottom
# # #         for p in placed:
# # #             overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
# # #             if overlap_h:
# # #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# # #
# # #         y_bottom = top_needed
# # #         y_top    = y_bottom + e["h_px"]
# # #
# # #         ax.annotate(
# # #             e["label"],
# # #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# # #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# # #             textcoords="offset points",
# # #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# # #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# # #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# # #             zorder=4, clip_on=False
# # #         )
# # #         placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})
# # #
# # # # Add the CR annotations
# # # annotate_slanted_cr(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# # #
# # # # ---- Save ----
# # # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# # #
# # # print(f"Saved table to: {OUT_CSV}")
# # # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # # print(f"Saved figure (PNG) to: {OUT_PNG}")
# # # import pandas as pd
# # # import numpy as np
# # # import matplotlib.pyplot as plt
# # # import matplotlib as mpl
# # # from pathlib import Path
# # # import re
# # #
# # # # ---- Style ----
# # # mpl.rcParams.update({
# # #     "text.usetex": False,
# # #     "font.family": "serif",
# # #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# # #     "font.size": 11,
# # #     "axes.labelsize": 10,
# # #     "xtick.labelsize": 9,
# # #     "ytick.labelsize": 9,
# # #     "legend.fontsize": 9,
# # #     "pdf.fonttype": 42,
# # #     "ps.fonttype": 42,
# # # })
# # #
# # # # >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# # # # Paths (edit these for your machine)
# # # CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# # # OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/by_tool_runtype_exact_colored_plus33-all")
# # # OUT_CSV = OUT_PREFIX.with_suffix(".csv")
# # # OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
# # # OUT_PNG = OUT_PREFIX.with_suffix(".png")
# # # # <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
# # #
# # # # Axis scales
# # # LOG_X = True    # CT on x-axis
# # # LOG_Y = False   # CR on y-axis
# # #
# # # # ---- Load ----
# # # df = pd.read_csv(CSV_PATH)
# # #
# # # # ---- Metric columns (auto) ----
# # # def col_match(cands, regexes):
# # #     for c in cands:
# # #         low = c.lower()
# # #         if any(re.fullmatch(rx, low) or re.search(rx, low) for rx in regexes):
# # #             return c
# # #     return None
# # #
# # # CR_COL = col_match(df.columns, [r"compressionratio", r"^cr(?:atio)?$"])
# # # CT_COL = col_match(df.columns, [r"compressionthroughput", r"\bcomp.*throughput\b"])
# # # DT_COL = col_match(df.columns, [r"decompressionthroughput", r"\bdecomp.*throughput\b"])
# # #
# # # # Required columns
# # # if CR_COL is None or CT_COL is None or DT_COL is None:
# # #     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# # # if "compression_tool" not in df.columns or "RunType" not in df.columns:
# # #     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
# # #
# # # # ---- Restrict tools (include ALP; case/space robust) ----
# # # allowed = {
# # #     "zstd", "bzip", "zlib", "snappy",
# # #     "nvcomp::gdeflate", "nvcomp::zstd",
# # #     "alp",
# # # }
# # # tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# # # df = df[tool_norm.isin(allowed)].copy()
# # # df["compression_tool"] = tool_norm  # normalize column for downstream use
# # #
# # # # ---- Label by RunType (never create 'tdt+alp') ----
# # # def make_label(row):
# # #     base = str(row["compression_tool"]).strip().lower()
# # #     rt = str(row["RunType"]).strip().lower()
# # #     if base == "alp":
# # #         return "alp"             # keep ALP standard only
# # #     return f"tdt+{base}" if "tdt" in rt else base
# # #
# # # df["compression_tool_label"] = df.apply(make_label, axis=1)
# # #
# # # # ---- Positive numeric helper ----
# # # def pos(x):
# # #     x = pd.to_numeric(x, errors="coerce")
# # #     return x[(x > 0) & np.isfinite(x)]
# # #
# # # df["CR"] = pos(df[CR_COL])   # compression ratio (×)
# # # df["CT"] = pos(df[CT_COL])   # compression throughput (GB/s)
# # # df["DT"] = pos(df[DT_COL])   # decompression throughput (GB/s)
# # #
# # # df_valid = df.dropna(subset=["compression_tool_label", "CR", "CT", "DT"]).copy()
# # # if df_valid.empty:
# # #     raise SystemExit("No valid rows after filtering to selected tools with positive CR/CT/DT.")
# # #
# # # # ---- Geometric mean ----
# # # def gmean(series):
# # #     x = pd.to_numeric(series, errors="coerce")
# # #     x = x[(x > 0) & np.isfinite(x)]
# # #     if x.empty:
# # #         return np.nan
# # #     return float(np.exp(np.log(x).mean()))
# # #
# # # agg = (
# # #     df_valid.groupby("compression_tool_label", as_index=True)
# # #     .agg(
# # #         CR_gmean=("CR", gmean),
# # #         CT_gmean=("CT", gmean),
# # #         DT_gmean=("DT", gmean),
# # #         n_points=("CR", "size"),
# # #     )
# # # )
# # #
# # # # ---- Order (labels are lowercase) ----
# # # order = [
# # #     "zstd","tdt+zstd",
# # #     "bzip","tdt+bzip",
# # #     "zlib","tdt+zlib",
# # #     "snappy","tdt+snappy",
# # #     "nvcomp::gdeflate","tdt+nvcomp::gdeflate",
# # #     "nvcomp::zstd","tdt+nvcomp::zstd",
# # #     "alp",
# # # ]
# # # present = [k for k in order if k in agg.index]
# # # extras = [k for k in agg.index if k not in present]
# # # agg = agg.loc[present + sorted(extras, key=str.lower)]
# # #
# # # # Save table
# # # agg.round(3).to_csv(OUT_CSV)
# # #
# # # # ---- Color palette (matplotlib-only) ----
# # # def hex_to_rgb(hex_str):
# # #     hex_str = hex_str.strip().lstrip("#")
# # #     return tuple(int(hex_str[i:i+2], 16)/255.0 for i in (0, 2, 4))
# # #
# # # def rgb_to_hex(rgb):
# # #     r, g, b = rgb
# # #     return "#{:02x}{:02x}{:02x}".format(int(round(r*255)), int(round(g*255)), int(round(b*255)))
# # #
# # # def blend_with_white(hex_color, alpha=0.55):
# # #     """Lighten a hex color by blending with white; alpha is weight of the base color."""
# # #     r, g, b = hex_to_rgb(hex_color)
# # #     r2 = alpha*r + (1-alpha)*1.0
# # #     g2 = alpha*g + (1-alpha)*1.0
# # #     b2 = alpha*b + (1-alpha)*1.0
# # #     return rgb_to_hex((r2, g2, b2))
# # #
# # # tool_colors = {
# # #     'zstd':   '#1f77b4',
# # #     'gzip':   '#ff7f0e',
# # #     'lz4':    '#d62728',
# # #     'fastlz': '#9467bd',
# # #     'huffman':'#8c564b',
# # #     'fpzip':  '#e377c2',
# # #     'xor':    '#7f7f7f',
# # #     'nvcomp::gdeflate': '#bcbd22',
# # #     'bzip':   '#2ca02c',
# # #     'zlib':   '#17becf',
# # #     'snappy': '#6a3d9a',
# # #     "nvcomp::lz4":'#d62728',
# # #     "nvcomp::zstd": '#8c564b',
# # #     "alp": '#000000',           # ALP color
# # # }
# # #
# # # # build the light/dark pairs
# # # final_palette = {}
# # # for tool, col in tool_colors.items():
# # #     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
# # #     final_palette[f'{tool} (TDT)'] = col
# # #
# # # def label_to_palette_key(lbl: str):
# # #     if lbl.startswith("tdt+"):
# # #         base = lbl.split("+", 1)[1]
# # #         return f"{base} (TDT)"
# # #     else:
# # #         return f"{lbl} (standard)"
# # #
# # # series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
# # #
# # # # ---- Marker: ALP -> square; others -> circle ----
# # # def label_to_marker(lbl: str) -> str:
# # #     return 's' if lbl.strip().lower() == 'alp' else 'o'
# # #
# # # # ---- Plot (x=CT, y=CR) ----
# # # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # # for label, r in agg.iterrows():
# # #     ax.scatter(
# # #         float(r["CT_gmean"]), float(r["CR_gmean"]),   # x=CT, y=CR
# # #         s=90, edgecolors="black", linewidths=0.6,
# # #         label=label, zorder=3,
# # #         color=series_colors[label],
# # #         marker=label_to_marker(label)  # ALP square, others circle
# # #     )
# # #
# # # if LOG_X: ax.set_xscale("log")
# # # if LOG_Y: ax.set_yscale("log")
# # # ax.set_xlabel("Compression Throughput, CT (GB/s, gmean)")
# # # ax.set_ylabel("Compression Ratio, CR (×, gmean)")
# # # ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
# # #
# # # # ---- Legend outside the plot (right side) ----
# # # handles, labels = ax.get_legend_handles_labels()
# # # seen, H, L = set(), [], []
# # # for h, l in zip(handles, labels):
# # #     if l not in seen:
# # #         H.append(h); L.append(l); seen.add(l)
# # #
# # # leg = ax.legend(
# # #     H, L,
# # #     loc="upper left", bbox_to_anchor=(1.02, 1.0),
# # #     borderaxespad=0.0, frameon=True
# # # )
# # # leg.get_frame().set_alpha(0.9)
# # #
# # # # Leave space at right for the legend
# # # fig.tight_layout(rect=[0.0, 0.0, 0.78, 1.0])
# # #
# # # # ---- Annotations: show DT near each point ----
# # # def annotate_dt(ax, df_points, *, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2):
# # #     """
# # #     Place 'DT X.XX GB/s' (using DT_gmean) near each point at (CT_gmean, CR_gmean).
# # #     Overlap-aware upward stacking in pixel coordinates.
# # #     """
# # #     fig = ax.figure
# # #     renderer = fig.canvas.get_renderer()
# # #
# # #     entries, temps = [], []
# # #     for key, row in df_points.iterrows():
# # #         x = float(row["CT_gmean"])
# # #         y = float(row["CR_gmean"])
# # #         dt = float(row["DT_gmean"]) if pd.notna(row["DT_gmean"]) else np.nan
# # #         label = "DT n/a" if not np.isfinite(dt) else f"DT {dt:.2f} GB/s"
# # #
# # #         x_px, y_px = ax.transData.transform((x, y))
# # #         t = ax.text(0, 0, label, fontsize=fontsize, rotation=rotation_deg,
# # #                     va="bottom", ha="center", visible=False)
# # #         temps.append(t); fig.canvas.draw()
# # #         bb = t.get_window_extent(renderer=renderer)
# # #
# # #         entries.append({"key": key, "label": label, "x_px": x_px, "y_px": y_px,
# # #                         "w_px": bb.width, "h_px": bb.height})
# # #     for t in temps: t.remove()
# # #
# # #     entries.sort(key=lambda e: e["x_px"])
# # #     placed = []; dpi = fig.dpi
# # #     px2pt = lambda px: px * 72.0 / dpi
# # #
# # #     for e in entries:
# # #         y_bottom = e["y_px"] + base_px
# # #         x_left   = e["x_px"] - e["w_px"] / 2.0
# # #         x_right  = e["x_px"] + e["w_px"] / 2.0
# # #
# # #         top_needed = y_bottom
# # #         for p in placed:
# # #             overlap_h = not (x_right < p["x_left"] - hpad_px or x_left > p["x_right"] + hpad_px)
# # #             if overlap_h:
# # #                 top_needed = max(top_needed, p["y_top"] + vpad_px)
# # #
# # #         y_bottom = top_needed
# # #         y_top    = y_bottom + e["h_px"]
# # #
# # #         ax.annotate(
# # #             e["label"],
# # #             xy=ax.transData.inverted().transform((e["x_px"], e["y_px"])),
# # #             xytext=(0, px2pt(y_bottom - e["y_px"])),
# # #             textcoords="offset points",
# # #             rotation=rotation_deg, ha="center", va="bottom", fontsize=fontsize, color="black",
# # #             bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="black", lw=0.4, alpha=0.97),
# # #             arrowprops=dict(arrowstyle="-", color="gray", lw=0.8, alpha=0.85),
# # #             zorder=4, clip_on=False
# # #         )
# # #         placed.append({"x_left": x_left, "x_right": x_right, "y_top": y_top, "y_bottom": y_bottom})
# # #
# # # # Add the DT annotations (rotation=0 by default)
# # # annotate_dt(ax, agg, rotation_deg=0, fontsize=7, base_px=12, vpad_px=8, hpad_px=2)
# # #
# # # # ---- Save ----
# # # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# # #
# # # print(f"Saved table to: {OUT_CSV}")
# # # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # # print(f"Saved figure (PNG) to: {OUT_PNG}")
# # #!/usr/bin/env python3
# # # -*- coding: utf-8 -*-
# #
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
# # # ---- Restrict tools (include ALP/ELF/CHIMP; case/space robust) ----
# # allowed = {
# #     "zstd", "bzip", "zlib", "snappy",
# #     "nvcomp::gdeflate", "nvcomp::zstd",
# #     "alp", "elf", "chimp",
# # }
# # tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# # df = df[tool_norm.isin(allowed)].copy()
# # df["compression_tool"] = tool_norm  # normalize column for downstream use
# #
# # # ---- Label by RunType (never create 'tdt+' for alp/elf/chimp) ----
# # square_only = {"alp", "elf", "chimp"}  # standard-only set
# #
# # def make_label(row):
# #     base = str(row["compression_tool"]).strip().lower()
# #     rt = str(row["RunType"]).strip().lower()
# #     if base in square_only:
# #         return base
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
# #     "ALP", "elf", "chimp",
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
# #     # squares: distinct colors
# #     "alp":   '#ff7f0e',
# #     "elf":   '#ff1493',  # deep pink
# #     "chimp": '#00b894',  # teal/green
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
# # # ---- Marker: ALP/ELF/CHIMP -> square; others -> circle ----
# # def label_to_marker(lbl: str) -> str:
# #     return 's' if lbl.strip().lower() in {"alp", "elf", "chimp"} else 'o'
# #
# # # ---- Plot (x=CT, y=CR) ----
# # fig, ax = plt.subplots(figsize=(6.8, 4.6))
# # for label, r in agg.iterrows():
# #     ax.scatter(
# #         float(r["CT_gmean"]), float(r["CR_gmean"]),   # x=CT, y=CR
# #         s=90, edgecolors="black", linewidths=0.6,
# #         label=label, zorder=3,
# #         color=series_colors[label],
# #         marker=label_to_marker(label)  # ALP/ELF/CHIMP squares, others circles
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
# # # >>> Only tweak: show 'alp' as 'ALP' in legend (leave everything else unchanged)
# # L = ["ALP" if (l.strip().lower() == "alp") else l for l in L]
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
# # annotate_dt(ax, agg, rotation_deg=90, fontsize=6, base_px=6, vpad_px=6, hpad_px=2)
# #
# # # ---- Save ----
#
# # fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# # fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# #
# # print(f"Saved table to: {OUT_CSV}")
# # print(f"Saved figure (PDF) to: {OUT_PDF}")
# # print(f"Saved figure (PNG) to: {OUT_PNG}")
# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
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
# # ───────────────────────────────── Style ─────────────────────────────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 20,
#     "axes.labelsize": 16,
#     "xtick.labelsize": 16,
#     "ytick.labelsize": 16,
#     "legend.fontsize": 20,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ─────────────────────────────── Paths ──────────────────────────────────
# CSV_PATH  = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
# OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/generic-tools3")
# OUT_CSV   = OUT_PREFIX.with_suffix(".csv")
# OUT_PDF   = OUT_PREFIX.with_suffix(".pdf")
# OUT_PNG   = OUT_PREFIX.with_suffix(".png")
#
# # Axes scales
# LOG_X = True    # Compression Throughput on x-axis
# LOG_Y = False   # Compression Ratio on y-axis
#
# # ─────────────────────────────── Load ───────────────────────────────────
# df = pd.read_csv(CSV_PATH)
#
# # ───────── Metric columns (auto-detect, case/space robust) ──────────────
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
# if CR_COL is None or CT_COL is None or DT_COL is None:
#     raise SystemExit(f"Missing metric columns (found: {list(df.columns)})")
# if "compression_tool" not in df.columns or "RunType" not in df.columns:
#     raise SystemExit("Expected columns 'compression_tool' and 'RunType' not found.")
#
# # ─────────────── Restrict tools (include ALP/ELF/CHIMP) ─────────────────
# # ─────────────── Restrict tools (include FPZIP instead of ALP) ───────────
# allowed = {
#     "zstd", "bzip", "zlib", "snappy",
#     "nvcomp::gdeflate", "nvcomp::zstd",
#     "fpzip", "elf", "chimp",   # <-- alp -> fpzip
# }
#
# # ───────────── Label by RunType (no 'tdt+' for fpzip/elf/chimp) ──────────
# square_only = {"fpzip", "elf", "chimp"}  # <-- alp -> fpzip
#
# tool_norm = df["compression_tool"].astype(str).str.strip().str.lower()
# df = df[tool_norm.isin(allowed)].copy()
# df["compression_tool"] = tool_norm  # normalize for downstream
#
# # ───────────── Label by RunType (no 'tdt+' for alp/elf/chimp) ───────────
# square_only = {"alp", "elf", "chimp"}  # show as standard-only (squares)
#
# def make_label1(row):
#     base = str(row["compression_tool"]).strip().lower()
#     rt   = str(row["RunType"]).strip().lower()
#     if base in square_only:
#         return base
#     return f"tdt+{base}" if "tdt" in rt else base
# # ───────────── Label by RunType (no 'TDT+' for fpzip/elf/chimp) ──────────
# square_only = {"fpzip", "elf", "chimp"}
#
# def make_label(row):
#     base = str(row["compression_tool"]).strip().lower()
#     rt   = str(row["RunType"]).strip().lower()
#     if base in square_only:
#         return base
#     return f"TDT+{base}" if "tdt" in rt else base
#
# df["compression_tool_label"] = df.apply(make_label, axis=1)
#
#
#
# # ───────────────────────── Positive numeric helper ──────────────────────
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
# # ───────────────────────────── Geometric mean ───────────────────────────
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
# # ─────────────────────────────── Ordering ───────────────────────────────
# # labels are lowercase
# order = [
#     "zstd","TDT+zstd",
#     "bzip","TDT+bzip",
#     "zlib","TDT+zlib",
#     "snappy","TDT+snappy",
#     "nvcomp::gdeflate","TDT+nvcomp::gdeflate",
#     "nvcomp::zstd","TDT+nvcomp::zstd",
#     "fpzip", "elf", "chimp",
# ]
#
# present = [k for k in order if k in agg.index]
# extras  = [k for k in agg.index if k not in present]
# agg = agg.loc[present + sorted(extras, key=str.lower)]
#
# # Save the table
# agg.round(3).to_csv(OUT_CSV)
#
# # ─────────────────────────── Color palette ──────────────────────────────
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
#     # squares (FP-only compressors): distinct hues
#     "alp":   '#ff7f0e',
#     "elf":   '#ff1493',
#     "chimp": '#00b894',
# }
#
# # build light/dark pairs
# final_palette = {}
# for tool, col in tool_colors.items():
#     final_palette[f'{tool} (standard)'] = blend_with_white(col, alpha=0.55)
#     final_palette[f'{tool} (TDT)'] = col
#
# def label_to_palette_key(lbl: str):
#     lbl = str(lbl)
#     if lbl.startswith("TDT+"):
#         base = lbl.split("+", 1)[1]
#         return f"{base} (TDT)"
#     else:
#         return f"{lbl} (standard)"
#
# def label_to_marker(lbl: str) -> str:
#     return 's' if lbl.strip().lower() in {"fpzip", "elf", "chimp"} else 'o'
#
#
# series_colors = {lbl: final_palette.get(label_to_palette_key(lbl), "#333333") for lbl in agg.index}
#
# # markers: ALP/ELF/CHIMP squares; others circles
# def label_to_marker(lbl: str) -> str:
#     return 's' if lbl.strip().lower() in {"alp", "elf", "chimp"} else 'o'
#
# # ─────────────────────────────── Plot ───────────────────────────────────
# fig, ax = plt.subplots(figsize=(7, 5.8))
#
# # scatter points
# for label, r in agg.iterrows():
#     ax.scatter(
#         float(r["CT_gmean"]), float(r["CR_gmean"]),
#         s=90, edgecolors="black", linewidths=0.6,
#         label=label, zorder=3,
#         color=series_colors[label],
#         marker=label_to_marker(label)
#     )
#
# # pair connectors WITH ARROWHEADS: point from standard → TDT
# rows = {label: r for label, r in agg.iterrows()}
# pair_bases = ["zstd", "bzip", "zlib", "snappy", "nvcomp::gdeflate", "nvcomp::zstd"]
# for b in pair_bases:
#     std_lbl = b
#     tdt_lbl = f"TDT+{b}"
#     if std_lbl in rows and tdt_lbl in rows:
#         x1, y1 = float(rows[std_lbl]["CT_gmean"]), float(rows[std_lbl]["CR_gmean"])
#         x2, y2 = float(rows[tdt_lbl]["CT_gmean"]), float(rows[tdt_lbl]["CR_gmean"])
#         conn_color = series_colors.get(tdt_lbl, "#444444")
#         ax.annotate(
#             "", xy=(x2, y2), xytext=(x1, y1),
#             arrowprops=dict(
#                 arrowstyle="-|>",           # arrow head like --->
#                 lw=1.0,
#                 color=conn_color,
#                 alpha=0.8,
#                 shrinkA=2, shrinkB=2,       # keep off marker edges
#                 mutation_scale=15         # arrowhead size (10–14 typical)
#             ),
#             zorder=2,
#         )
#
# # axes style (updated labels without CT/CR/gmean)
# if LOG_X: ax.set_xscale("log")
# if LOG_Y: ax.set_yscale("log")
# ax.set_xlabel("Compression Throughput (GB/s)")
# ax.set_ylabel("Compression Ratio (×)")
# ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
#
# # ───────────────────── Legend inside (ordered by pairs) ─────────────────
# # horizontal legend with gentle wrap (3 columns here)
# handles, labels = ax.get_legend_handles_labels()
# seen, H_raw, L_raw = set(), [], []
# for h, l in zip(handles, labels):
#     if l not in seen:
#         H_raw.append(h); L_raw.append(l); seen.add(l)
#
# label_to_handle = dict(zip(L_raw, H_raw))
# legend_order = [lbl for lbl in order if lbl in label_to_handle] + [lbl for lbl in L_raw if lbl not in order]
# H = [label_to_handle[lbl] for lbl in legend_order]
# L = ["fpzip" if (lbl == "fpzip") else lbl for lbl in legend_order]
#
# leg = ax.legend(
#     H, L,
#     loc="lower right",
#     # bbox_to_anchor=(0.60, 0.02),
#     bbox_to_anchor=(0.34, -0.02),
#     ncol=min(len(L),1),
#     frameon=True,
#     fontsize=9.4,
#     handlelength=0.5,
#     handletextpad=0.6,
#     columnspacing=0.8,
#     borderaxespad=0.4,
# )
# # leg.get_frame().set_alpha(0.92)
# # leg.get_frame().set_linewidth(0.6)
# leg.get_frame().set_facecolor("none")
# leg.get_frame().set_alpha(0.0)
# leg.get_frame().set_linewidth(0.6)
#
# # ─────────────── Annotations: show DT near each point (angled) ──────────
# def annotate_dt(ax, df_points, *, rotation_deg=45, fontsize=6, base_px=4, vpad_px=6, hpad_px=2):
#     """
#     Place 'DT X.XX GB/s' near each point at (CT_gmean, CR_gmean), overlap-aware.
#     rotation_deg defaults to 45° for readability with horizontal legend.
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
#     # sort left→right so neighbors can stack cleanly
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
# annotate_dt(ax, agg, rotation_deg=15, fontsize=9, base_px=4, vpad_px=4, hpad_px=2)
#
# # ─────────────────────────────── Save ───────────────────────────────────
# fig.tight_layout()
# fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
# fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
#
# print(f"Saved table to: {OUT_CSV}")
# print(f"Saved figure (PDF) to: {OUT_PDF}")
# print(f"Saved figure (PNG) to: {OUT_PNG}")
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import re
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ───────────────────────────────── Style ─────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": [
        "Times New Roman",
        "Latin Modern Roman",
        "Times",
        "DejaVu Serif",
    ],
    "font.size": 20,
    "axes.labelsize": 16,
    "xtick.labelsize": 16,
    "ytick.labelsize": 16,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


# ─────────────────────────────── Paths ──────────────────────────────────
CSV_PATH = Path("/home/jamalids/Documents/Sep 6/all/nwrge-2.csv")
OUT_PREFIX = Path("/home/jamalids/Documents/Sep 6/all/generic-tools-one-figure-larger-spacing")

OUT_CSV = OUT_PREFIX.with_suffix(".csv")
OUT_PDF = OUT_PREFIX.with_suffix(".pdf")
OUT_PNG = OUT_PREFIX.with_suffix(".png")


# ───────────────────────────── Axis scales ──────────────────────────────
LOG_CT_X = True
LOG_DT_X = True
LOG_CR_Y = False


# ─────────────────────────────── Load ───────────────────────────────────
if not CSV_PATH.exists():
    raise FileNotFoundError(f"Input CSV was not found:\n{CSV_PATH}")

df = pd.read_csv(CSV_PATH)


# ───────── Metric columns: auto-detect, case/space robust ───────────────
def normalize_column_name(name):
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def find_metric_column(columns, accepted_names):
    normalized = {
        normalize_column_name(column): column
        for column in columns
    }

    for accepted in accepted_names:
        key = normalize_column_name(accepted)
        if key in normalized:
            return normalized[key]

    return None


CR_COL = find_metric_column(
    df.columns,
    ["CompressionRatio", "Compression Ratio", "CR", "CRatio"],
)
CT_COL = find_metric_column(
    df.columns,
    ["CompressionThroughput", "Compression Throughput"],
)
DT_COL = find_metric_column(
    df.columns,
    ["DecompressionThroughput", "Decompression Throughput"],
)

if CR_COL is None or CT_COL is None or DT_COL is None:
    raise SystemExit(
        "Missing one or more metric columns.\n"
        f"Detected columns: {list(df.columns)}\n"
        f"CR_COL={CR_COL}, CT_COL={CT_COL}, DT_COL={DT_COL}"
    )

required_columns = {"compression_tool", "RunType"}
missing_required = required_columns.difference(df.columns)

if missing_required:
    raise SystemExit(
        f"Missing required columns: {sorted(missing_required)}"
    )


# ─────────────────────────── Select compressors ─────────────────────────
allowed = {
    "zstd",
    "bzip",
    "zlib",
    "snappy",
    "nvcomp::gdeflate",
    "nvcomp::zstd",
    "fpzip",
    "elf",
    "chimp",
}

standard_only = {"fpzip", "elf", "chimp"}

df["compression_tool"] = (
    df["compression_tool"]
    .astype(str)
    .str.strip()
    .str.lower()
)

df = df[df["compression_tool"].isin(allowed)].copy()


# ───────────────────────────── Method labels ────────────────────────────
def make_label(row):
    base = str(row["compression_tool"]).strip().lower()
    run_type = str(row["RunType"]).strip().lower()

    if base in standard_only:
        return base

    if "tdt" in run_type:
        return f"TDT+{base}"

    return base


df["compression_tool_label"] = df.apply(make_label, axis=1)


# ───────────────────────── Numeric conversion ───────────────────────────
def positive_numeric(series):
    values = pd.to_numeric(series, errors="coerce")
    return values.where((values > 0) & np.isfinite(values))


df["CR"] = positive_numeric(df[CR_COL])
df["CT"] = positive_numeric(df[CT_COL])
df["DT"] = positive_numeric(df[DT_COL])

df_valid = df.dropna(
    subset=["compression_tool_label", "CR", "CT", "DT"]
).copy()

if df_valid.empty:
    raise SystemExit(
        "No valid rows remain after filtering for positive CR, CT, and DT."
    )


# ───────────────────────────── Geometric mean ───────────────────────────
def gmean(series):
    values = pd.to_numeric(series, errors="coerce")
    values = values[(values > 0) & np.isfinite(values)]

    if values.empty:
        return np.nan

    return float(np.exp(np.log(values).mean()))


agg = (
    df_valid
    .groupby("compression_tool_label", as_index=True)
    .agg(
        CR_gmean=("CR", gmean),
        CT_gmean=("CT", gmean),
        DT_gmean=("DT", gmean),
        n_points=("CR", "size"),
    )
)


# ─────────────────────────────── Ordering ───────────────────────────────
order = [
    "zstd",
    "TDT+zstd",
    "bzip",
    "TDT+bzip",
    "zlib",
    "TDT+zlib",
    "snappy",
    "TDT+snappy",
    "nvcomp::gdeflate",
    "TDT+nvcomp::gdeflate",
    "nvcomp::zstd",
    "TDT+nvcomp::zstd",
    "fpzip",
    "elf",
    "chimp",
]

present = [label for label in order if label in agg.index]
extras = [label for label in agg.index if label not in present]

agg = agg.loc[present + sorted(extras, key=str.lower)]
agg.round(3).to_csv(OUT_CSV)


# ─────────────────────────── Color palette ──────────────────────────────
def hex_to_rgb(hex_string):
    value = hex_string.strip().lstrip("#")
    return tuple(
        int(value[index:index + 2], 16) / 255.0
        for index in (0, 2, 4)
    )


def rgb_to_hex(rgb):
    red, green, blue = rgb
    return "#{:02x}{:02x}{:02x}".format(
        int(round(red * 255)),
        int(round(green * 255)),
        int(round(blue * 255)),
    )


def blend_with_white(hex_color, alpha=0.55):
    red, green, blue = hex_to_rgb(hex_color)

    return rgb_to_hex((
        alpha * red + (1 - alpha),
        alpha * green + (1 - alpha),
        alpha * blue + (1 - alpha),
    ))


tool_colors = {
    "zstd": "#1f77b4",
    "bzip": "#2ca02c",
    "zlib": "#17becf",
    "snappy": "#6a3d9a",
    "nvcomp::gdeflate": "#bcbd22",
    "nvcomp::zstd": "#8c564b",
    "fpzip": "#e377c2",
    "elf": "#ff1493",
    "chimp": "#00b894",
}

final_palette = {}

for tool, color in tool_colors.items():
    final_palette[f"{tool} (standard)"] = blend_with_white(
        color,
        alpha=0.55,
    )
    final_palette[f"{tool} (TDT)"] = color


def label_to_palette_key(label):
    label = str(label)

    if label.startswith("TDT+"):
        base = label.split("+", 1)[1]
        return f"{base} (TDT)"

    return f"{label} (standard)"


series_colors = {
    label: final_palette.get(
        label_to_palette_key(label),
        "#333333",
    )
    for label in agg.index
}


def label_to_marker(label):
    if label.strip().lower() in standard_only:
        return "s"

    return "o"


# ───────────────────────── Plot helper function ─────────────────────────
pair_bases = [
    "zstd",
    "bzip",
    "zlib",
    "snappy",
    "nvcomp::gdeflate",
    "nvcomp::zstd",
]

rows = {
    label: row
    for label, row in agg.iterrows()
}


def draw_panel(ax, x_column, x_label, panel_label, use_log_x):
    for label, row in agg.iterrows():
        ax.scatter(
            float(row[x_column]),
            float(row["CR_gmean"]),
            s=90,
            edgecolors="black",
            linewidths=0.6,
            label=label,
            zorder=3,
            color=series_colors[label],
            marker=label_to_marker(label),
        )

    # Arrows point from the standard compressor to TDT+compressor.
    for base in pair_bases:
        standard_label = base
        tdt_label = f"TDT+{base}"

        if standard_label not in rows or tdt_label not in rows:
            continue

        x1 = float(rows[standard_label][x_column])
        y1 = float(rows[standard_label]["CR_gmean"])
        x2 = float(rows[tdt_label][x_column])
        y2 = float(rows[tdt_label]["CR_gmean"])

        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x1, y1),
            arrowprops={
                "arrowstyle": "-|>",
                "linewidth": 1.0,
                "color": series_colors.get(tdt_label, "#444444"),
                "alpha": 0.8,
                "shrinkA": 2,
                "shrinkB": 2,
                "mutation_scale": 14,
            },
            zorder=2,
        )

    if use_log_x:
        ax.set_xscale("log")

    if LOG_CR_Y:
        ax.set_yscale("log")

    ax.set_xlabel(x_label)
    ax.set_title(panel_label, loc="left", fontsize=17)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.tick_params(
        axis="both",
        which="both",
        direction="out",
    )


# ───────────────────────────── Two panels ───────────────────────────────
fig, (ax_ct, ax_dt) = plt.subplots(
    nrows=1,
    ncols=2,
    figsize=(15.8, 6.8),
    sharey=True,
)

draw_panel(
    ax=ax_ct,
    x_column="CT_gmean",
    x_label="Compression Throughput (GB/s)",
    panel_label="(a) Compression",
    use_log_x=LOG_CT_X,
)

draw_panel(
    ax=ax_dt,
    x_column="DT_gmean",
    x_label="Decompression Throughput (GB/s)",
    panel_label="(b) Decompression",
    use_log_x=LOG_DT_X,
)

# Shared y-axis.
ax_ct.set_ylabel("Compression Ratio (×)")
ax_dt.tick_params(axis="y", labelleft=False)

# Exact shared y limits, including a small margin.
cr_values = agg["CR_gmean"].to_numpy(dtype=float)
cr_values = cr_values[np.isfinite(cr_values) & (cr_values > 0)]

if cr_values.size:
    if LOG_CR_Y:
        lower = cr_values.min() / 1.15
        upper = cr_values.max() * 1.15
    else:
        margin = max(
            0.05 * (cr_values.max() - cr_values.min()),
            0.05,
        )
        lower = max(0.0, cr_values.min() - margin)
        upper = cr_values.max() + margin

    ax_ct.set_ylim(lower, upper)


# ───────────────────────────── Shared legend ────────────────────────────
handles, labels = ax_ct.get_legend_handles_labels()

unique_handles = []
unique_labels = []
seen = set()

for handle, label in zip(handles, labels):
    if label in seen:
        continue

    unique_handles.append(handle)
    unique_labels.append(label)
    seen.add(label)

handle_by_label = dict(zip(unique_labels, unique_handles))

legend_order = [
    label
    for label in order
    if label in handle_by_label
]

legend_order.extend(
    label
    for label in unique_labels
    if label not in legend_order
)

legend_handles = [
    handle_by_label[label]
    for label in legend_order
]

legend_labels = [
    "FPZIP" if label == "fpzip" else label
    for label in legend_order
]

fig.legend(
    legend_handles,
    legend_labels,
    loc="lower center",
    bbox_to_anchor=(0.5, -0.02),
    ncol=7,
    frameon=False,
    fontsize=16,
    handlelength=0.8,
    handletextpad=0.5,
    columnspacing=1.0,
)


# ─────────────────────────────── Save ───────────────────────────────────
fig.subplots_adjust(
    left=0.08,
    right=0.985,
    top=0.91,
    bottom=0.24,
    wspace=0.22,
)

fig.savefig(
    OUT_PDF,
    format="pdf",
    bbox_inches="tight",
)
fig.savefig(
    OUT_PNG,
    dpi=300,
    bbox_inches="tight",
)

print(f"Saved table to: {OUT_CSV}")
print(f"Saved figure (PDF) to: {OUT_PDF}")
print(f"Saved figure (PNG) to: {OUT_PNG}")