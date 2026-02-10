# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# import os
# import math
# import numpy as np
# import pandas as pd
# import matplotlib as mpl
# import matplotlib.pyplot as plt
# import matplotlib.colors as mcolors
# from pathlib import Path
#
# # ========= Percentiles for error bars (5th–95th) =========
# P_LO, P_HI = 5, 95
#
# # ========= Paths (EDIT THESE) =========
# PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine-all-fp.csv")  # wide: 'dataset' + FP cols
# PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")        # optional
#
# COMPRESSOR_CSVS = {
#     "Zstd":   Path("/home/jamalids/Documents/Sep 6/all/zstd.csv"),
#     "Snappy": Path("/home/jamalids/Documents/Sep 6/all/snappy.csv"),
#     "Zlib":   Path("/home/jamalids/Documents/Sep 6/all/zlib.csv"),
#     "LZ4":    Path("/home/jamalids/Documents/Sep 6/all/lz4.csv"),
#     "Bzip2":  Path("/home/jamalids/Documents/Sep 6/all/bzip.csv"),
# }
#
# OUT_DIR = Path("/home/jamalids/Documents/Sep 6/plot_cri_all_tdt")
# OUT_DIR.mkdir(parents=True, exist_ok=True)
#
# # ========= Style =========
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman","Times","Latin Modern Roman","DejaVu Serif"],
#     "font.size": 14,
#     "axes.labelsize": 14,
#     "xtick.labelsize": 13,
#     "ytick.labelsize": 13,
#     "legend.fontsize": 13,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
#     "axes.spines.top": False,
#     "axes.spines.right": False,
#     "axes.linewidth": 0.8,
# })
#
# # ========= Baseline color palette (for TDT+<compressor> labels) =========
# TOOL_COLORS = {
#     'zstd':   '#1f77b4',
#     'gzip':   '#ff7f0e',
#     'lz4':    '#d62728',
#     'fastlz': '#9467bd',
#     'huffman':'#8c564b',
#     'fpzip':  '#e377c2',
#     'xor':    '#7f7f7f',
#     'nvcomp': '#bcbd22',
#     'bzip':   '#2ca02c',
#     'zlib':   '#17becf',
#     'snappy': '#6a3d9a'
# }
# ALIAS_TO_KEY = {
#     'zstd': 'zstd', 'zstandard': 'zstd',
#     'gzip': 'gzip',
#     'zlib': 'zlib',
#     'lz4': 'lz4',
#     'snappy': 'snappy',
#     'bzip': 'bzip', 'bzip2': 'bzip',
#     'fastlz': 'fastlz',
#     'fpzip': 'fpzip',
#     'huffman': 'huffman',
#     'xor': 'xor',
#     'nvcomp': 'nvcomp',
# }
# def _canonical_tool_key(name: str) -> str:
#     if not name:
#         return ""
#     n = name.strip().lower().replace(" ", "")
#     return ALIAS_TO_KEY.get(n, n)
#
# def color_for_baseline_label(baseline_label: str) -> str:
#     # baseline labels look like "TDT+Zstd"
#     comp = baseline_label.split('+', 1)[-1] if '+' in baseline_label else baseline_label
#     key = _canonical_tool_key(comp)
#     return TOOL_COLORS.get(key, "#333333")
#
# # ========= FP tool canonicalization & requirements =========
# REQUIRED_FP = {"gorilla", "elf", "chimp", "chimp128", "alp"}
# def canonical_fp_tool(name: str) -> str:
#     if not isinstance(name, str):
#         return ""
#     n = name.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
#     if n in {"chimp128", "chimp1 28"}: n = "chimp128"
#     return n
#
# # ========= Helpers =========
# def read_any(path: Path) -> pd.DataFrame:
#     try:
#         return pd.read_csv(path)
#     except Exception:
#         return pd.read_csv(path, sep=None, engine="python")
#
# def normalize_dataset_name_series(s: pd.Series) -> pd.Series:
#     return s.astype(str).str.strip()
#
# def dataset_key_series(s: pd.Series) -> pd.Series:
#     return (s.astype(str)
#               .str.strip()
#               .str.replace(r"\s+", " ", regex=True)
#               .str.casefold())
#
# def load_alp_flexible(path: Path) -> pd.DataFrame:
#     df = read_any(path)
#     ds_candidates = ["DatasetName","dataset","Dataset","column","file","name"]
#     cr_candidates = ["CompressionRatio","Comp-ratio","comp_ratio","ratio","cr"]
#     ds_col = next((c for c in ds_candidates if c in df.columns), None)
#     cr_col = next((c for c in cr_candidates if c in df.columns), None)
#     if ds_col is None or cr_col is None:
#         raise RuntimeError(f"ALP file {path.name} missing dataset/ratio col. Has: {list(df.columns)}")
#     out = pd.DataFrame({
#         "DatasetName": normalize_dataset_name_series(df[ds_col]),
#         "CompressionRatio": pd.to_numeric(df[cr_col], errors="coerce"),
#         "compression_tool": "ALP"
#     })
#     out = out[pd.notna(out["CompressionRatio"])].copy()
#     out["DatasetKey"] = dataset_key_series(out["DatasetName"])
#     out["FPKey"] = "alp"
#     return out
#
# def gmean_np(x: pd.Series) -> float:
#     a = pd.to_numeric(x, errors="coerce").dropna()
#     a = a[a > 0]
#     if len(a) == 0:
#         return float("nan")
#     return float(np.exp(np.log(a).mean()))
#
# def normalize_runtype(df: pd.DataFrame) -> pd.DataFrame:
#     if "RunType" not in df.columns:
#         raise RuntimeError("Compressor CSV must have a 'RunType' column.")
#     repl = {
#         "Chunked_TDT_Parallel": "TDT",
#         "Chunk-TDT_Parallel":   "TDT",
#         "TDT_Chunk_Parallel":   "TDT",
#         "Component":            "TDT",
#         "Whole":                "standard",
#         "Full":                 "standard",
#         "Chunked_parallel":     "standard",
#         "Standard(Non-blocking)":"standard",
#         "Standard":             "standard",
#         "standard":             "standard",
#         "tdt":                  "TDT",
#     }
#     out = df.copy()
#     out["RunType"] = out["RunType"].replace(repl)
#     must = {"DatasetName","RunType","CompressionRatio"}
#     miss = must - set(out.columns)
#     if miss:
#         raise RuntimeError(f"Missing columns in compressor CSV: {miss}")
#     return out[["DatasetName","RunType","CompressionRatio"]]
#
# # ========= CRI with 5th–95th percentile error bars =========
# def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
#     """
#     baseline: ['DatasetKey','Baseline']
#     fp_long:  ['DatasetKey','CompressionRatio','compression_tool']
#     returns:  ['FP_Tool','Baseline','Label','N','CRI_GM','CRI_QLO','CRI_QHI']
#     """
#     rows = []
#     for tool in sorted(fp_long["compression_tool"].dropna().unique()):
#         base = (fp_long[fp_long["compression_tool"] == tool]
#                 [["DatasetKey","CompressionRatio"]]
#                 .rename(columns={"CompressionRatio":"FP"}))
#         merged = pd.merge(baseline[["DatasetKey","Baseline"]], base, on="DatasetKey", how="inner")
#         if len(merged) == 0:
#             continue
#
#         ratios = (merged["Baseline"] / merged["FP"]).astype(float)
#         ratios = ratios[np.isfinite(ratios)]
#         if ratios.empty:
#             continue
#
#         gm  = float(np.exp(np.log(ratios[ratios > 0]).mean())) if (ratios > 0).any() else float("nan")
#         qlo = float(np.percentile(ratios, P_LO))
#         qhi = float(np.percentile(ratios, P_HI))
#
#         rows.append({
#             "FP_Tool": tool,
#             "Baseline": label_prefix,
#             "Label": f"{label_prefix}/{tool}",
#             "N": int(len(ratios)),
#             "CRI_GM": gm,
#             "CRI_QLO": qlo,   # 5th percentile
#             "CRI_QHI": qhi,   # 95th percentile
#         })
#     return pd.DataFrame(rows).dropna(subset=["CRI_GM"])
#
# def plot_all_baselines_dot(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
#                            title: str = "",
#                            swap_axes: bool = False,
#                            fp_order: list[str] | None = None):
#     """
#     swap_axes=False: CRI on X, FP on Y
#     swap_axes=True : CRI on Y, FP on X
#     Error bars = 5th–95th percentile around geometric mean.
#     If fp_order is provided, axes follow that order (after canonicalizing).
#     """
#     if cri_long.empty:
#         fig, ax = plt.subplots(figsize=(8.2, 4.4))
#         ax.set_title(title + " (no data)")
#         fig.savefig(out_png, dpi=300, bbox_inches="tight")
#         fig.savefig(out_pdf, bbox_inches="tight")
#         plt.close(fig)
#         return
#
#     # Canonical FP key for ordering
#     cri_plot = cri_long.copy()
#     cri_plot["FP_Key"] = (
#         cri_plot["FP_Tool"].astype(str)
#         .str.strip().str.lower().str.replace(r"[\s\-_]+", "", regex=True)
#     )
#
#     # Desired order (canonicalized)
#     if fp_order is not None:
#         want = [w.strip().lower().replace("-", "").replace("_", "") for w in fp_order]
#         present = [w for w in want if w in set(cri_plot["FP_Key"])]
#         if present:
#             order_keys = present
#         else:
#             order_keys = (
#                 cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#                 .sort_values(ascending=True).index.tolist()
#             )
#     else:
#         order_keys = (
#             cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#             .sort_values(ascending=True).index.tolist()
#         )
#
#     # Nice tick labels (use most common FP_Tool spelling)
#     label_map = (cri_plot.groupby("FP_Key")["FP_Tool"]
#                  .agg(lambda s: s.value_counts().index[0])).to_dict()
#
#     cri_plot["FP_Key"] = pd.Categorical(cri_plot["FP_Key"],
#                                         categories=order_keys, ordered=True)
#     cri_plot = cri_plot.sort_values(["FP_Key", "Baseline"])
#
#     fp_keys  = [k for k in order_keys if k in set(cri_plot["FP_Key"].astype(str))]
#     pos      = {k: i for i, k in enumerate(fp_keys)}
#     y_pos    = np.arange(len(fp_keys))
#     ticklabs = [label_map.get(k, k) for k in fp_keys]
#
#     # Figure size
#     fig_w = 10.0 if not swap_axes else max(10.0, 0.35 * len(fp_keys) + 8.0)
#     fig_h = max(3.6, 0.38 * len(fp_keys) + 1.6) if not swap_axes else 6.0
#     fig, ax = plt.subplots(figsize=(fig_w, fig_h))
#
#     # Optional title
#     if title:
#         ax.set_title(title, pad=10)
#
#     baselines = sorted(cri_plot["Baseline"].unique())
#     nB = len(baselines)
#     jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]
#
#     for j, base in enumerate(baselines):
#         sub = cri_plot[cri_plot["Baseline"] == base].copy()
#         sub = sub[sub["FP_Key"].astype(str).isin(pos.keys())]
#         if sub.empty:
#             continue
#
#         xs = sub["CRI_GM"].to_numpy(dtype=float)
#         lo = np.clip((sub["CRI_GM"] - sub["CRI_QLO"]).to_numpy(dtype=float), 0, None)
#         hi = np.clip((sub["CRI_QHI"] - sub["CRI_GM"]).to_numpy(dtype=float), 0, None)
#         asym = np.vstack([lo, hi])  # asymmetric bars around GM
#
#         ys = sub["FP_Key"].astype(str).map(pos).to_numpy(dtype=float)
#
#         if swap_axes:
#             ax.errorbar(ys + jitter[j], xs, yerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#         else:
#             ax.errorbar(xs, ys + jitter[j], xerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#
#     # Reference at CRI=1
#     ref = ax.axhline(1.0, ls="--", lw=0.9, color="black", zorder=0) if swap_axes \
#         else ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)
#
#     if swap_axes:
#         ax.set_xticks(y_pos)
#         ax.set_xticklabels(ticklabs, rotation=45, ha="right")
#         ax.set_ylabel("CRI")
#        # ax.set_xlabel("FP Methods")
#     else:
#         ax.set_yticks(y_pos)
#         ax.set_yticklabels(ticklabs)
#         ax.set_xlabel("CRI (GM(baseline) / GM(FP))")
#         ax.set_ylabel("FP Methods")
#
#     # Limits from data
#     lows  = np.minimum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QLO"].to_numpy(float))
#     highs = np.maximum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QHI"].to_numpy(float))
#     lows  = lows[np.isfinite(lows)]
#     highs = highs[np.isfinite(highs)]
#     if lows.size and highs.size:
#         dmin = float(np.nanmin(lows)); dmax = float(np.nanmax(highs))
#         pad  = 0.06 * (dmax - dmin if dmax > dmin else max(dmax, 1.0))
#         if swap_axes:
#             ax.set_ylim(dmin - pad, dmax + pad)
#             if not (ax.get_ylim()[0] <= 1.0 <= ax.get_ylim()[1]): ref.set_visible(False)
#             ax.set_xlim(-0.8, len(fp_keys) - 1 + 0.8)
#         else:
#             ax.set_xlim(dmin - pad, dmax + pad)
#             if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]): ref.set_visible(False)
#             ax.set_ylim(-0.8, len(fp_keys) - 1 + 0.8)
#
#     # ---------------- Legend INSIDE: 2x3 grid, no title ----------------
#     handles, labels = ax.get_legend_handles_labels()
#     by_label = dict(zip(labels, handles))  # de-duplicate
#
#     # Place inside top-left with a small inset; 3 columns → up to 2 rows for 6 items
#     leg = ax.legend(
#         by_label.values(), by_label.keys(),
#         loc="upper left",
#         bbox_to_anchor=(0.02, 0.98),   # nudge in from the corner
#         ncol=5,                        # 2x3 layout
#         frameon=True, framealpha=0.9,  # readable atop points
#         borderpad=0.3, handlelength=1.2,
#         handletextpad=0.4, columnspacing=0.8
#         # No `title=` → removes "Baselines"
#     )
#
#     # Tight layout (no extra right margin reserved)
#     fig.tight_layout(pad=0.6)
#
#     # Save
#     fig.savefig(out_png, dpi=300, bbox_inches="tight")
#     fig.savefig(out_pdf, bbox_inches="tight")
#     plt.close(fig)
#
# # ========= Load FP long (wide -> long) =========
# comb_df = read_any(PATH_COMB)
# if "dataset" not in comb_df.columns:
#     raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")
#
# fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]
# fp_frames = []
# for m in fp_cols:
#     sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
#     sub["DatasetName"] = normalize_dataset_name_series(sub["DatasetName"])
#     sub["DatasetKey"]  = dataset_key_series(sub["DatasetName"])
#     sub["CompressionRatio"] = pd.to_numeric(sub["CompressionRatio"], errors="coerce")
#     sub = sub[pd.notna(sub["CompressionRatio"])]
#     sub["compression_tool"] = m
#     sub["FPKey"] = canonical_fp_tool(m)
#     fp_frames.append(sub)
#
# alp_added = False
# if PATH_ALP.exists():
#     try:
#         alp_long = load_alp_flexible(PATH_ALP)
#         fp_frames.append(alp_long)
#         alp_added = True
#     except Exception as e:
#         print(f"[WARN] Could not load ALP from {PATH_ALP}: {e}")
# else:
#     print(f"[INFO] ALP file not found at {PATH_ALP}")
#
# fp_long = (pd.concat(fp_frames, ignore_index=True)
#            if fp_frames else pd.DataFrame(columns=["DatasetName","DatasetKey","CompressionRatio","compression_tool","FPKey"]))
# fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()
#
# # ========= FAIR SET (TDT for all compressors) =========
# tdt_baselines = {}
# for comp_name, path in COMPRESSOR_CSVS.items():
#     if not path.exists():
#         print(f"[INFO] Skipping {comp_name}: file not found."); continue
#     dfc = read_any(path)
#     dfc = normalize_runtype(dfc)
#     dfc["DatasetName"] = normalize_dataset_name_series(dfc["DatasetName"])
#     dfc["DatasetKey"]  = dataset_key_series(dfc["DatasetName"])
#
#     tdt = (dfc[dfc["RunType"] == "TDT"][["DatasetName","DatasetKey","CompressionRatio"]]
#            .rename(columns={"CompressionRatio": "Baseline"}))
#     tdt["Baseline"] = pd.to_numeric(tdt["Baseline"], errors="coerce")
#     tdt = tdt[pd.notna(tdt["Baseline"])].copy()
#     if tdt.empty:
#         print(f"[INFO] Skipping {comp_name}: no TDT rows with numeric ratio."); continue
#     tdt_baselines[comp_name] = tdt[["DatasetName","DatasetKey","Baseline"]]
#
# if not tdt_baselines:
#     raise SystemExit("No TDT baselines found in any compressor CSV.")
#
# complete_keys_tdt = set.intersection(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
# print(f"[INFO] TDT-complete set size: {len(complete_keys_tdt)}")
#
# # ========= Required FP presence (Gorilla, Elf, Chimp, Chimp128, ALP) =========
# fp_required_sets = {}
# for key in REQUIRED_FP:
#     present_keys = set(fp_long.loc[fp_long["FPKey"] == key, "DatasetKey"])
#     fp_required_sets[key] = present_keys
#     print(f"[INFO] FP '{key}' datasets: {len(present_keys)}")
#
# complete_keys_fp = set.intersection(*(s for s in fp_required_sets.values())) if fp_required_sets else set(fp_long["DatasetKey"])
# print(f"[INFO] Required-FP-complete set size: {len(complete_keys_fp)}")
#
# # ========= FINAL FAIR SET =========
# complete_keys = complete_keys_tdt & complete_keys_fp
# print(f"[INFO] FINAL fair set size: {len(complete_keys)}")
#
# # Optional diagnostics
# all_tdt_keys = set.union(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
# all_fp_keys  = set(fp_long["DatasetKey"])
# universe     = all_tdt_keys | all_fp_keys
# dropped_keys = sorted(universe - complete_keys)
# if dropped_keys:
#     print("[INFO] Dropped datasets (missing in at least one TDT compressor or required FP tool):")
#     sample_frames = list(tdt_baselines.values()) + [fp_long[["DatasetName","DatasetKey"]]]
#     for k in dropped_keys:
#         name = None
#         for fr in sample_frames:
#             hit = fr.loc[fr["DatasetKey"] == k, "DatasetName"]
#             if not hit.empty:
#                 name = hit.iloc[0]; break
#         print(f"   - {name if name else k}  (key='{k}')")
#
# if not complete_keys:
#     raise SystemExit("Fair set is empty. No dataset appears in every compressor's TDT and all required FP tools.")
#
# # ========= Filter to FAIR SET =========
# fp_long = fp_long[fp_long["DatasetKey"].isin(complete_keys)].copy()
#
# # ========= CRI tables (FAIR SET) =========
# cri_tables = []
# for comp_name, base_df in tdt_baselines.items():
#     base_filtered = base_df[base_df["DatasetKey"].isin(complete_keys)].copy()
#     label_prefix = f"TDT+{comp_name}"
#     cri = compute_cri_table(base_filtered, fp_long, label_prefix=label_prefix)
#     if cri.empty:
#         print(f"[INFO] Skipping {comp_name}: CRI empty after fair-set filter."); continue
#     (OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv").write_text(cri.to_csv(index=False))
#     cri_tables.append(cri)
#
# if not cri_tables:
#     raise SystemExit("No CRI tables after fair-set filtering. Check overlaps.")
#
# cri_all = pd.concat(cri_tables, ignore_index=True)
# cri_all.to_csv(OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv", index=False)
#
# # ========= Plot with fixed X order (chimp → chimp128 → elf → gorilla → alp) =========
# plot_png = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.png"
# plot_pdf = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.pdf"
#
# plot_all_baselines_dot(
#     cri_all,
#     out_png=plot_png,
#     out_pdf=plot_pdf,
#     swap_axes=True,  # CRI on Y, FP on X
#     fp_order=["chimp", "chimp128", "elf", "gorilla", "alp"]
# )
#
# print("[OK] Wrote:")
# print(" ", plot_png.as_posix())
# print(" ", plot_pdf.as_posix())
# print(" ", (OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv").as_posix())
#
# # ========= Export ALL ratios (FAIR SET only) =========
# ratio_frames = []
#
# # FP methods
# if not fp_long.empty:
#     tmp = fp_long[["DatasetName", "DatasetKey", "CompressionRatio", "compression_tool"]].copy()
#     tmp.rename(columns={"compression_tool": "tool_label"}, inplace=True)
#     tmp["source"] = "FP"
#     tmp["run_type"] = pd.NA
#     tmp["compressor"] = pd.NA
#     ratio_frames.append(tmp)
#
# # Compressors, all run types
# for comp_name, path in COMPRESSOR_CSVS.items():
#     if not path.exists():
#         continue
#     dfc_all = read_any(path)
#     dfc_all = normalize_runtype(dfc_all)
#     dfc_all["DatasetName"] = normalize_dataset_name_series(dfc_all["DatasetName"])
#     dfc_all["DatasetKey"]  = dataset_key_series(dfc_all["DatasetName"])
#     dfc_all = dfc_all[dfc_all["DatasetKey"].isin(complete_keys)].copy()
#     dfc_all["CompressionRatio"] = pd.to_numeric(dfc_all["CompressionRatio"], errors="coerce")
#     dfc_all = dfc_all[pd.notna(dfc_all["CompressionRatio"])].copy()
#     if dfc_all.empty:
#         continue
#
#     def _label(row):
#         return f"TDT+{comp_name}" if str(row["RunType"]) == "TDT" else f"{comp_name} ({row['RunType']})"
#
#     tmp = pd.DataFrame({
#         "DatasetName": dfc_all["DatasetName"],
#         "DatasetKey":  dfc_all["DatasetKey"],
#         "CompressionRatio": dfc_all["CompressionRatio"],
#         "tool_label": dfc_all.apply(_label, axis=1),
#         "source": "Compressor",
#         "run_type": dfc_all["RunType"],
#         "compressor": comp_name,
#     })
#     ratio_frames.append(tmp)
#
# if ratio_frames:
#     all_ratios_long = pd.concat(ratio_frames, ignore_index=True)
#     all_ratios_long = all_ratios_long[all_ratios_long["DatasetKey"].isin(complete_keys)].copy()
#     all_ratios_long = all_ratios_long.sort_values(
#         by=["source", "tool_label", "DatasetName"], kind="mergesort"
#     ).reset_index(drop=True)
#
#     all_long_path = OUT_DIR / "ALL_CompressionRatios_Long.csv"
#     all_ratios_long.drop(columns=["DatasetKey"]).to_csv(all_long_path, index=False)
#
#     all_ratios_wide = (
#         all_ratios_long
#         .pivot_table(index="DatasetName", columns="tool_label", values="CompressionRatio", aggfunc="mean")
#         .reset_index()
#     )
#     all_wide_path = OUT_DIR / "ALL_CompressionRatios_Wide.csv"
#     all_ratios_wide.to_csv(all_wide_path, index=False)
#
#     print("[OK] Wrote all-ratio CSVs (FAIR SET only):")
#     print(" ", all_long_path.as_posix())
#     print(" ", all_wide_path.as_posix())
# else:
#     print("[INFO] No ratio rows found to export.")
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# import os
# import math
# import numpy as np
# import pandas as pd
# import matplotlib as mpl
# import matplotlib.pyplot as plt
# import matplotlib.colors as mcolors
# from pathlib import Path
#
# # ========= Percentiles for error bars (5th–95th) =========
# P_LO, P_HI = 5, 95
#
# # ========= Paths (EDIT THESE) =========
# PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine-all-fp.csv")  # wide: 'dataset' + FP cols
# PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")        # optional
#
# COMPRESSOR_CSVS = {
#     "Zstd":   Path("/home/jamalids/Documents/Sep 6/all/zstd.csv"),
#     "Snappy": Path("/home/jamalids/Documents/Sep 6/all/snappy.csv"),
#     "Zlib":   Path("/home/jamalids/Documents/Sep 6/all/zlib.csv"),
#     "LZ4":    Path("/home/jamalids/Documents/Sep 6/all/lz4.csv"),
#     "Bzip2":  Path("/home/jamalids/Documents/Sep 6/all/bzip.csv"),
# }
#
# OUT_DIR = Path("/home/jamalids/Documents/Sep 6/plot_cri_all_tdt")
# OUT_DIR.mkdir(parents=True, exist_ok=True)
#
# # ========= Style =========
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman","Times","Latin Modern Roman","DejaVu Serif"],
#     "font.size": 14,
#     "axes.labelsize": 14,
#     "xtick.labelsize": 13,
#     "ytick.labelsize": 13,
#     "legend.fontsize": 13,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
#     "axes.spines.top": False,
#     "axes.spines.right": False,
#     "axes.linewidth": 0.8,
# })
#
# # ========= Baseline color palette (for TDT+<compressor> labels) =========
# TOOL_COLORS = {
#     'zstd':   '#1f77b4',
#     'gzip':   '#ff7f0e',
#     'lz4':    '#d62728',
#     'fastlz': '#9467bd',
#     'huffman':'#8c564b',
#     'fpzip':  '#e377c2',
#     'xor':    '#7f7f7f',
#     'nvcomp': '#bcbd22',
#     'bzip':   '#2ca02c',
#     'zlib':   '#17becf',
#     'snappy': '#6a3d9a'
# }
# ALIAS_TO_KEY = {
#     'zstd': 'zstd', 'zstandard': 'zstd',
#     'gzip': 'gzip',
#     'zlib': 'zlib',
#     'lz4': 'lz4',
#     'snappy': 'snappy',
#     'bzip': 'bzip', 'bzip2': 'bzip',
#     'fastlz': 'fastlz',
#     'fpzip': 'fpzip',
#     'huffman': 'huffman',
#     'xor': 'xor',
#     'nvcomp': 'nvcomp',
# }
# def _canonical_tool_key(name: str) -> str:
#     if not name:
#         return ""
#     n = name.strip().lower().replace(" ", "")
#     return ALIAS_TO_KEY.get(n, n)
#
# def color_for_baseline_label(baseline_label: str) -> str:
#     # baseline labels look like "TDT+Zstd"
#     comp = baseline_label.split('+', 1)[-1] if '+' in baseline_label else baseline_label
#     key = _canonical_tool_key(comp)
#     return TOOL_COLORS.get(key, "#333333")
#
# # ========= FP tool canonicalization & requirements =========
# REQUIRED_FP = {"gorilla", "elf", "chimp", "chimp128", "alp","fpzip"}
# def canonical_fp_tool(name: str) -> str:
#     if not isinstance(name, str):
#         return ""
#     n = name.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
#     if n in {"chimp128", "chimp1 28"}: n = "chimp128"
#     return n
#
# # ========= Helpers =========
# def read_any(path: Path) -> pd.DataFrame:
#     try:
#         return pd.read_csv(path)
#     except Exception:
#         return pd.read_csv(path, sep=None, engine="python")
#
# def normalize_dataset_name_series(s: pd.Series) -> pd.Series:
#     return s.astype(str).str.strip()
#
# def dataset_key_series(s: pd.Series) -> pd.Series:
#     return (s.astype(str)
#               .str.strip()
#               .str.replace(r"\s+", " ", regex=True)
#               .str.casefold())
#
# def load_alp_flexible(path: Path) -> pd.DataFrame:
#     df = read_any(path)
#     ds_candidates = ["DatasetName","dataset","Dataset","column","file","name"]
#     cr_candidates = ["CompressionRatio","Comp-ratio","comp_ratio","ratio","cr"]
#     ds_col = next((c for c in ds_candidates if c in df.columns), None)
#     cr_col = next((c for c in cr_candidates if c in df.columns), None)
#     if ds_col is None or cr_col is None:
#         raise RuntimeError(f"ALP file {path.name} missing dataset/ratio col. Has: {list(df.columns)}")
#     out = pd.DataFrame({
#         "DatasetName": normalize_dataset_name_series(df[ds_col]),
#         "CompressionRatio": pd.to_numeric(df[cr_col], errors="coerce"),
#         "compression_tool": "ALP"
#     })
#     out = out[pd.notna(out["CompressionRatio"])].copy()
#     out["DatasetKey"] = dataset_key_series(out["DatasetName"])
#     out["FPKey"] = "alp"
#     return out
#
# def gmean_np(x: pd.Series) -> float:
#     a = pd.to_numeric(x, errors="coerce").dropna()
#     a = a[a > 0]
#     if len(a) == 0:
#         return float("nan")
#     return float(np.exp(np.log(a).mean()))
#
# def normalize_runtype(df: pd.DataFrame) -> pd.DataFrame:
#     if "RunType" not in df.columns:
#         raise RuntimeError("Compressor CSV must have a 'RunType' column.")
#     repl = {
#         "Chunked_TDT_Parallel": "TDT",
#         "Chunk-TDT_Parallel":   "TDT",
#         "TDT_Chunk_Parallel":   "TDT",
#         "Component":            "TDT",
#         "Whole":                "standard",
#         "Full":                 "standard",
#         "Chunked_parallel":     "standard",
#         "Standard(Non-blocking)":"standard",
#         "Standard":             "standard",
#         "standard":             "standard",
#         "tdt":                  "TDT",
#     }
#     out = df.copy()
#     out["RunType"] = out["RunType"].replace(repl)
#     must = {"DatasetName","RunType","CompressionRatio"}
#     miss = must - set(out.columns)
#     if miss:
#         raise RuntimeError(f"Missing columns in compressor CSV: {miss}")
#     return out[["DatasetName","RunType","CompressionRatio"]]
#
# # ========= CRI with 5th–95th percentile error bars =========
# def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
#     """
#     baseline: ['DatasetKey','Baseline']
#     fp_long:  ['DatasetKey','CompressionRatio','compression_tool']
#     returns:  ['FP_Tool','Baseline','Label','N','CRI_GM','CRI_QLO','CRI_QHI']
#     """
#     rows = []
#     for tool in sorted(fp_long["compression_tool"].dropna().unique()):
#         base = (fp_long[fp_long["compression_tool"] == tool]
#                 [["DatasetKey","CompressionRatio"]]
#                 .rename(columns={"CompressionRatio":"FP"}))
#         merged = pd.merge(baseline[["DatasetKey","Baseline"]], base, on="DatasetKey", how="inner")
#         if len(merged) == 0:
#             continue
#
#         ratios = (merged["Baseline"] / merged["FP"]).astype(float)
#         ratios = ratios[np.isfinite(ratios)]
#         if ratios.empty:
#             continue
#
#         gm  = float(np.exp(np.log(ratios[ratios > 0]).mean())) if (ratios > 0).any() else float("nan")
#         qlo = float(np.percentile(ratios, P_LO))
#         qhi = float(np.percentile(ratios, P_HI))
#
#         rows.append({
#             "FP_Tool": tool,
#             "Baseline": label_prefix,
#             "Label": f"{label_prefix}/{tool}",
#             "N": int(len(ratios)),
#             "CRI_GM": gm,
#             "CRI_QLO": qlo,   # 5th percentile
#             "CRI_QHI": qhi,   # 95th percentile
#         })
#     return pd.DataFrame(rows).dropna(subset=["CRI_GM"])
#
# # ========= Plot (axis swap + fixed FP order) =========
# def plot_all_baselines_dot1(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
#                            title: str = "",
#                            swap_axes: bool = False,
#                            fp_order: list[str] | None = None):
#     """
#     swap_axes=False: CRI on X, FP on Y
#     swap_axes=True : CRI on Y, FP on X
#     Error bars = 5th–95th percentile around geometric mean.
#     If fp_order is provided, axes follow that order (after canonicalizing).
#     """
#     if cri_long.empty:
#         fig, ax = plt.subplots(figsize=(8.2, 4.4))
#         ax.set_title(title + " (no data)")
#         fig.savefig(out_png, dpi=300, bbox_inches="tight"); fig.savefig(out_pdf, bbox_inches="tight")
#         plt.close(fig); return
#
#     # Canonical FP key for ordering
#     cri_plot = cri_long.copy()
#     cri_plot["FP_Key"] = (cri_plot["FP_Tool"].astype(str)
#                           .str.strip().str.lower().str.replace(r"[\s\-_]+", "", regex=True))
#
#     # Desired order (canonicalized)
#     if fp_order is not None:
#         want = [w.strip().lower().replace("-", "").replace("_", "") for w in fp_order]
#         present = [w for w in want if w in set(cri_plot["FP_Key"])]
#         if present:
#             order_keys = present
#         else:
#             order_keys = (cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#                           .sort_values(ascending=True).index.tolist())
#     else:
#         order_keys = (cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#                       .sort_values(ascending=True).index.tolist())
#
#     # Nice tick labels (use most common FP_Tool spelling)
#     label_map = (cri_plot.groupby("FP_Key")["FP_Tool"]
#                  .agg(lambda s: s.value_counts().index[0])).to_dict()
#
#     cri_plot["FP_Key"] = pd.Categorical(cri_plot["FP_Key"], categories=order_keys, ordered=True)
#     cri_plot = cri_plot.sort_values(["FP_Key","Baseline"])
#
#     fp_keys  = [k for k in order_keys if k in set(cri_plot["FP_Key"].astype(str))]
#     pos      = {k: i for i, k in enumerate(fp_keys)}
#     y_pos    = np.arange(len(fp_keys))
#     ticklabs = [label_map.get(k, k) for k in fp_keys]
#
#     # Figure size
#     fig_w = 10.0 if not swap_axes else max(10.0, 0.35 * len(fp_keys) + 8.0)
#     fig_h = max(3.6, 0.38 * len(fp_keys) + 1.6) if not swap_axes else 6.0
#     fig, ax = plt.subplots(figsize=(fig_w, fig_h))
#
#     baselines = sorted(cri_plot["Baseline"].unique())
#     nB = len(baselines)
#     jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]
#
#     for j, base in enumerate(baselines):
#         sub = cri_plot[cri_plot["Baseline"] == base].copy()
#         sub = sub[sub["FP_Key"].astype(str).isin(pos.keys())]
#         if sub.empty:
#             continue
#
#         xs = sub["CRI_GM"].to_numpy(dtype=float)
#         lo = np.clip((sub["CRI_GM"] - sub["CRI_QLO"]).to_numpy(dtype=float), 0, None)
#         hi = np.clip((sub["CRI_QHI"] - sub["CRI_GM"]).to_numpy(dtype=float), 0, None)
#         asym = np.vstack([lo, hi])  # asymmetric bars around GM
#
#         ys = sub["FP_Key"].astype(str).map(pos).to_numpy(dtype=float)
#
#         if swap_axes:
#             ax.errorbar(ys + jitter[j], xs, yerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#         else:
#             ax.errorbar(xs, ys + jitter[j], xerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#
#     # Reference at CRI=1
#     ref = ax.axhline(1.0, ls="--", lw=0.9, color="black", zorder=0) if swap_axes \
#         else ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)
#
#     if swap_axes:
#         ax.set_xticks(y_pos)
#         ax.set_xticklabels(ticklabs, rotation=45, ha="right")
#         ax.set_ylabel(f"CRI (GM(baseline) / GM(FP))")
#         ax.set_xlabel("FP Methods")
#        # ax.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.35)
#     else:
#         ax.set_yticks(y_pos)
#         ax.set_yticklabels(ticklabs)
#         ax.set_xlabel(f"CRI (GM(baseline) / GM(FP))")
#         ax.set_ylabel("FP Methods")
#        # ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.35)
#
#     # Limits from data
#     lows  = np.minimum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QLO"].to_numpy(float))
#     highs = np.maximum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QHI"].to_numpy(float))
#     lows  = lows[np.isfinite(lows)]
#     highs = highs[np.isfinite(highs)]
#     if lows.size and highs.size:
#         dmin = float(np.nanmin(lows)); dmax = float(np.nanmax(highs))
#         pad  = 0.06 * (dmax - dmin if dmax > dmin else max(dmax, 1.0))
#         if swap_axes:
#             ax.set_ylim(dmin - pad, dmax + pad)
#             if not (ax.get_ylim()[0] <= 1.0 <= ax.get_ylim()[1]): ref.set_visible(False)
#             ax.set_xlim(-0.8, len(fp_keys) - 1 + 0.8)
#         else:
#             ax.set_xlim(dmin - pad, dmax + pad)
#             if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]): ref.set_visible(False)
#             ax.set_ylim(-0.8, len(fp_keys) - 1 + 0.8)
#
#     # Legend outside, de-duplicated
#     handles, labels = ax.get_legend_handles_labels()
#     by_label = dict(zip(labels, handles))
#     ax.legend(by_label.values(), by_label.keys(),
#               title="Baselines", loc="upper left",
#               bbox_to_anchor=(1.02, 1.0), borderaxespad=0.0, frameon=False)
#
#     fig.tight_layout(pad=0.6); fig.subplots_adjust(right=0.78)
#     fig.savefig(out_png, dpi=300, bbox_inches="tight")
#     fig.savefig(out_pdf, bbox_inches="tight")
#     plt.close(fig)
# #########################
# def plot_all_baselines_dot(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
#                            title: str = "",
#                            swap_axes: bool = False,
#                            fp_order: list[str] | None = None):
#     """
#     swap_axes=False: CRI on X, FP on Y
#     swap_axes=True : CRI on Y, FP on X
#     Error bars = 5th–95th percentile around geometric mean.
#     If fp_order is provided, axes follow that order (after canonicalizing).
#     """
#     if cri_long.empty:
#         fig, ax = plt.subplots(figsize=(8.2, 4.4))
#         ax.set_title(title + " (no data)")
#         fig.savefig(out_png, dpi=300, bbox_inches="tight")
#         fig.savefig(out_pdf, bbox_inches="tight")
#         plt.close(fig)
#         return
#
#     # Canonical FP key for ordering
#     cri_plot = cri_long.copy()
#     cri_plot["FP_Key"] = (
#         cri_plot["FP_Tool"].astype(str)
#         .str.strip().str.lower().str.replace(r"[\s\-_]+", "", regex=True)
#     )
#
#     # Desired order (canonicalized)
#     if fp_order is not None:
#         want = [w.strip().lower().replace("-", "").replace("_", "") for w in fp_order]
#         present = [w for w in want if w in set(cri_plot["FP_Key"])]
#         if present:
#             order_keys = present
#         else:
#             order_keys = (
#                 cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#                 .sort_values(ascending=True).index.tolist()
#             )
#     else:
#         order_keys = (
#             cri_plot.groupby("FP_Key")["CRI_GM"].mean()
#             .sort_values(ascending=True).index.tolist()
#         )
#
#     # Nice tick labels (use most common FP_Tool spelling)
#     label_map = (cri_plot.groupby("FP_Key")["FP_Tool"]
#                  .agg(lambda s: s.value_counts().index[0])).to_dict()
#
#     cri_plot["FP_Key"] = pd.Categorical(cri_plot["FP_Key"],
#                                         categories=order_keys, ordered=True)
#     cri_plot = cri_plot.sort_values(["FP_Key", "Baseline"])
#
#     fp_keys  = [k for k in order_keys if k in set(cri_plot["FP_Key"].astype(str))]
#     pos      = {k: i for i, k in enumerate(fp_keys)}
#     y_pos    = np.arange(len(fp_keys))
#     ticklabs = [label_map.get(k, k) for k in fp_keys]
#
#     # Figure size
#     fig_w = 10.0 if not swap_axes else max(10.0, 0.35 * len(fp_keys) + 8.0)
#     fig_h = max(3.6, 0.38 * len(fp_keys) + 1.6) if not swap_axes else 6.0
#     fig, ax = plt.subplots(figsize=(fig_w, fig_h))
#
#     # Optional title
#     if title:
#         ax.set_title(title, pad=10)
#
#     baselines = sorted(cri_plot["Baseline"].unique())
#     nB = len(baselines)
#     jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]
#
#     for j, base in enumerate(baselines):
#         sub = cri_plot[cri_plot["Baseline"] == base].copy()
#         sub = sub[sub["FP_Key"].astype(str).isin(pos.keys())]
#         if sub.empty:
#             continue
#
#         xs = sub["CRI_GM"].to_numpy(dtype=float)
#         lo = np.clip((sub["CRI_GM"] - sub["CRI_QLO"]).to_numpy(dtype=float), 0, None)
#         hi = np.clip((sub["CRI_QHI"] - sub["CRI_GM"]).to_numpy(dtype=float), 0, None)
#         asym = np.vstack([lo, hi])  # asymmetric bars around GM
#
#         ys = sub["FP_Key"].astype(str).map(pos).to_numpy(dtype=float)
#
#         if swap_axes:
#             ax.errorbar(ys + jitter[j], xs, yerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#         else:
#             ax.errorbar(xs, ys + jitter[j], xerr=asym,
#                         fmt="o", ms=4.5, lw=1.1, capsize=3,
#                         color=color_for_baseline_label(base), label=base)
#
#     # Reference at CRI=1
#     ref = ax.axhline(1.0, ls="--", lw=0.9, color="black", zorder=0) if swap_axes \
#         else ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)
#
#     if swap_axes:
#         ax.set_xticks(y_pos)
#         ax.set_xticklabels(ticklabs, rotation=45, ha="right")
#         ax.set_ylabel("CRI")
#        # ax.set_xlabel("FP Methods")
#     else:
#         ax.set_yticks(y_pos)
#         ax.set_yticklabels(ticklabs)
#         ax.set_xlabel("CRI (GM(baseline) / GM(FP))")
#         ax.set_ylabel("FP Methods")
#
#     # Limits from data
#     lows  = np.minimum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QLO"].to_numpy(float))
#     highs = np.maximum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QHI"].to_numpy(float))
#     lows  = lows[np.isfinite(lows)]
#     highs = highs[np.isfinite(highs)]
#     if lows.size and highs.size:
#         dmin = float(np.nanmin(lows)); dmax = float(np.nanmax(highs))
#         pad  = 0.06 * (dmax - dmin if dmax > dmin else max(dmax, 1.0))
#         if swap_axes:
#             ax.set_ylim(dmin - pad, dmax + pad)
#             if not (ax.get_ylim()[0] <= 1.0 <= ax.get_ylim()[1]): ref.set_visible(False)
#             ax.set_xlim(-0.8, len(fp_keys) - 1 + 0.8)
#         else:
#             ax.set_xlim(dmin - pad, dmax + pad)
#             if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]): ref.set_visible(False)
#             ax.set_ylim(-0.8, len(fp_keys) - 1 + 0.8)
#
#     # ---------------- Legend INSIDE: 2x3 grid, no title ----------------
#     handles, labels = ax.get_legend_handles_labels()
#     by_label = dict(zip(labels, handles))  # de-duplicate
#
#     # Place inside top-left with a small inset; 3 columns → up to 2 rows for 6 items
#     leg = ax.legend(
#         by_label.values(), by_label.keys(),
#         loc="upper left",
#         bbox_to_anchor=(0.02, 0.98),   # nudge in from the corner
#         ncol=5,                        # 2x3 layout
#         frameon=True, framealpha=0.9,  # readable atop points
#         borderpad=0.3, handlelength=1.2,
#         handletextpad=0.4, columnspacing=0.8
#         # No `title=` → removes "Baselines"
#     )
#
#     # Tight layout (no extra right margin reserved)
#     fig.tight_layout(pad=0.6)
#
#     # Save
#     fig.savefig(out_png, dpi=300, bbox_inches="tight")
#     fig.savefig(out_pdf, bbox_inches="tight")
#     plt.close(fig)
#
# # ========= Load FP long (wide -> long) =========
# comb_df = read_any(PATH_COMB)
# if "dataset" not in comb_df.columns:
#     raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")
#
# fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]
# fp_frames = []
# for m in fp_cols:
#     sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
#     sub["DatasetName"] = normalize_dataset_name_series(sub["DatasetName"])
#     sub["DatasetKey"]  = dataset_key_series(sub["DatasetName"])
#     sub["CompressionRatio"] = pd.to_numeric(sub["CompressionRatio"], errors="coerce")
#     sub = sub[pd.notna(sub["CompressionRatio"])]
#     sub["compression_tool"] = m
#     sub["FPKey"] = canonical_fp_tool(m)
#     fp_frames.append(sub)
#
# alp_added = False
# if PATH_ALP.exists():
#     try:
#         alp_long = load_alp_flexible(PATH_ALP)
#         fp_frames.append(alp_long)
#         alp_added = True
#     except Exception as e:
#         print(f"[WARN] Could not load ALP from {PATH_ALP}: {e}")
# else:
#     print(f"[INFO] ALP file not found at {PATH_ALP}")
#
# fp_long = (pd.concat(fp_frames, ignore_index=True)
#            if fp_frames else pd.DataFrame(columns=["DatasetName","DatasetKey","CompressionRatio","compression_tool","FPKey"]))
# fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()
#
# # ========= FAIR SET (TDT for all compressors) =========
# tdt_baselines = {}
# for comp_name, path in COMPRESSOR_CSVS.items():
#     if not path.exists():
#         print(f"[INFO] Skipping {comp_name}: file not found."); continue
#     dfc = read_any(path)
#     dfc = normalize_runtype(dfc)
#     dfc["DatasetName"] = normalize_dataset_name_series(dfc["DatasetName"])
#     dfc["DatasetKey"]  = dataset_key_series(dfc["DatasetName"])
#
#     tdt = (dfc[dfc["RunType"] == "TDT"][["DatasetName","DatasetKey","CompressionRatio"]]
#            .rename(columns={"CompressionRatio": "Baseline"}))
#     tdt["Baseline"] = pd.to_numeric(tdt["Baseline"], errors="coerce")
#     tdt = tdt[pd.notna(tdt["Baseline"])].copy()
#     if tdt.empty:
#         print(f"[INFO] Skipping {comp_name}: no TDT rows with numeric ratio."); continue
#     tdt_baselines[comp_name] = tdt[["DatasetName","DatasetKey","Baseline"]]
#
# if not tdt_baselines:
#     raise SystemExit("No TDT baselines found in any compressor CSV.")
#
# complete_keys_tdt = set.intersection(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
# print(f"[INFO] TDT-complete set size: {len(complete_keys_tdt)}")
#
# # ========= Required FP presence (Gorilla, Elf, Chimp, Chimp128, ALP) =========
# fp_required_sets = {}
# for key in REQUIRED_FP:
#     present_keys = set(fp_long.loc[fp_long["FPKey"] == key, "DatasetKey"])
#     fp_required_sets[key] = present_keys
#     print(f"[INFO] FP '{key}' datasets: {len(present_keys)}")
#
# complete_keys_fp = set.intersection(*(s for s in fp_required_sets.values())) if fp_required_sets else set(fp_long["DatasetKey"])
# print(f"[INFO] Required-FP-complete set size: {len(complete_keys_fp)}")
#
# # ========= FINAL FAIR SET =========
# complete_keys = complete_keys_tdt & complete_keys_fp
# print(f"[INFO] FINAL fair set size: {len(complete_keys)}")
#
# # Optional diagnostics
# all_tdt_keys = set.union(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
# all_fp_keys  = set(fp_long["DatasetKey"])
# universe     = all_tdt_keys | all_fp_keys
# dropped_keys = sorted(universe - complete_keys)
# if dropped_keys:
#     print("[INFO] Dropped datasets (missing in at least one TDT compressor or required FP tool):")
#     sample_frames = list(tdt_baselines.values()) + [fp_long[["DatasetName","DatasetKey"]]]
#     for k in dropped_keys:
#         name = None
#         for fr in sample_frames:
#             hit = fr.loc[fr["DatasetKey"] == k, "DatasetName"]
#             if not hit.empty:
#                 name = hit.iloc[0]; break
#         print(f"   - {name if name else k}  (key='{k}')")
#
# if not complete_keys:
#     raise SystemExit("Fair set is empty. No dataset appears in every compressor's TDT and all required FP tools.")
#
# # ========= Filter to FAIR SET =========
# fp_long = fp_long[fp_long["DatasetKey"].isin(complete_keys)].copy()
#
# # ========= CRI tables (FAIR SET) =========
# cri_tables = []
# for comp_name, base_df in tdt_baselines.items():
#     base_filtered = base_df[base_df["DatasetKey"].isin(complete_keys)].copy()
#     label_prefix = f"TDT+{comp_name}"
#     cri = compute_cri_table(base_filtered, fp_long, label_prefix=label_prefix)
#     if cri.empty:
#         print(f"[INFO] Skipping {comp_name}: CRI empty after fair-set filter."); continue
#     (OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv").write_text(cri.to_csv(index=False))
#     cri_tables.append(cri)
#
# if not cri_tables:
#     raise SystemExit("No CRI tables after fair-set filtering. Check overlaps.")
#
# cri_all = pd.concat(cri_tables, ignore_index=True)
# cri_all.to_csv(OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv", index=False)
#
# # ========= NEW: Export geometric means & CRI (FAIR SET) =========
# try:
#     # Build a FAIR-set view of the FP wide table
#     comb_df["_DatasetKey"] = dataset_key_series(comb_df["dataset"])
#     comb_fair = comb_df[comb_df["_DatasetKey"].isin(complete_keys)].copy()
#
#     # Geometric mean helper (uses your gmean_np)
#     def _stats(series: pd.Series):
#         vals = pd.to_numeric(series, errors="coerce")
#         vals = vals[np.isfinite(vals) & (vals > 0)]
#         if len(vals) == 0:
#             return np.nan, np.nan, np.nan, np.nan, 0
#         gm  = gmean_np(vals)
#         am  = float(np.mean(vals))
#         p05 = float(np.percentile(vals, 5))
#         p95 = float(np.percentile(vals, 95))
#         return gm, am, p05, p95, int(len(vals))
#
#     # Geometric means for FP methods from PATH_COMB (wide)
#     gmean_rows = []
#     fp_cols_order = [c for c in comb_fair.columns if c not in ("dataset", "_DatasetKey")]
#     for col in fp_cols_order:
#         gm, am, p05, p95, n = _stats(comb_fair[col])
#         gmean_rows.append({
#             "Method": col,
#             "GeometricMeanCR": gm,
#             "ArithmeticMeanCR": am,
#             "P05": p05,
#             "P95": p95,
#             "N": n
#         })
#
#     # Add TDT+Zstd geometric mean from your TDT baselines (filtered to FAIR SET)
#     if "Zstd" in tdt_baselines:
#         tdt_zstd_fair = tdt_baselines["Zstd"][tdt_baselines["Zstd"]["DatasetKey"].isin(complete_keys)]
#         gm, am, p05, p95, n = _stats(tdt_zstd_fair["Baseline"])
#         if n > 0:
#             gmean_rows.append({
#                 "Method": "TDT+Zstd",
#                 "GeometricMeanCR": gm,
#                 "ArithmeticMeanCR": am,
#                 "P05": p05,
#                 "P95": p95,
#                 "N": n
#             })
#
#     gmean_df = pd.DataFrame(gmean_rows).sort_values("GeometricMeanCR", ascending=False)
#     gmean_out = OUT_DIR / "gmean_by_method.csv"
#     gmean_df.to_csv(gmean_out, index=False)
#     print("[OK] Wrote", gmean_out.as_posix())
#
#     # CRI (GeometricMean) = GM(TDT+Zstd) / GM(FP) for required FP methods
#     if "TDT+Zstd" in set(gmean_df["Method"]):
#         tdt_gm = float(gmean_df.loc[gmean_df["Method"] == "TDT+Zstd", "GeometricMeanCR"].iloc[0])
#         rows = []
#         for _, r in gmean_df.iterrows():
#             key = r["Method"].strip().lower().replace(" ", "").replace("_", "").replace("-", "")
#             if key in REQUIRED_FP and r["GeometricMeanCR"] > 0:
#                 rows.append({
#                     "Comparison": f"TDT+Zstd vs {r['Method']}",
#                     "CRI_GeometricMean": tdt_gm / float(r["GeometricMeanCR"])
#                 })
#         if rows:
#             cri_out = OUT_DIR / "cri_TDT_Zstd_vs_fp_gmean.csv"
#             pd.DataFrame(rows).to_csv(cri_out, index=False)
#             print("[OK] Wrote", cri_out.as_posix())
# except Exception as e:
#     print("[WARN] GMean/CRI export failed:", e)
#
# # ========= Plot with fixed X order (chimp → chimp128 → elf → gorilla → alp) =========
# plot_png = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.png"
# plot_pdf = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.pdf"
#
# plot_all_baselines_dot(
#     cri_all,
#     out_png=plot_png,
#     out_pdf=plot_pdf,
#     swap_axes=True,  # CRI on Y, FP on X
#     fp_order=["chimp", "chimp128", "elf", "gorilla", "alp"]
# )
#
# print("[OK] Wrote:")
# print(" ", plot_png.as_posix())
# print(" ", plot_pdf.as_posix())
# print(" ", (OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv").as_posix())
#
# # ========= Export ALL ratios (FAIR SET only) =========
# ratio_frames = []
#
# # FP methods
# if not fp_long.empty:
#     tmp = fp_long[["DatasetName", "DatasetKey", "CompressionRatio", "compression_tool"]].copy()
#     tmp.rename(columns={"compression_tool": "tool_label"}, inplace=True)
#     tmp["source"] = "FP"
#     tmp["run_type"] = pd.NA
#     tmp["compressor"] = pd.NA
#     ratio_frames.append(tmp)
#
# # Compressors, all run types
# for comp_name, path in COMPRESSOR_CSVS.items():
#     if not path.exists():
#         continue
#     dfc_all = read_any(path)
#     dfc_all = normalize_runtype(dfc_all)
#     dfc_all["DatasetName"] = normalize_dataset_name_series(dfc_all["DatasetName"])
#     dfc_all["DatasetKey"]  = dataset_key_series(dfc_all["DatasetName"])
#     dfc_all = dfc_all[dfc_all["DatasetKey"].isin(complete_keys)].copy()
#     dfc_all["CompressionRatio"] = pd.to_numeric(dfc_all["CompressionRatio"], errors="coerce")
#     dfc_all = dfc_all[pd.notna(dfc_all["CompressionRatio"])].copy()
#     if dfc_all.empty:
#         continue
#
#     def _label(row):
#         return f"TDT+{comp_name}" if str(row["RunType"]) == "TDT" else f"{comp_name} ({row['RunType']})"
#
#     tmp = pd.DataFrame({
#         "DatasetName": dfc_all["DatasetName"],
#         "DatasetKey":  dfc_all["DatasetKey"],
#         "CompressionRatio": dfc_all["CompressionRatio"],
#         "tool_label": dfc_all.apply(_label, axis=1),
#         "source": "Compressor",
#         "run_type": dfc_all["RunType"],
#         "compressor": comp_name,
#     })
#     ratio_frames.append(tmp)
#
# if ratio_frames:
#     all_ratios_long = pd.concat(ratio_frames, ignore_index=True)
#     all_ratios_long = all_ratios_long[all_ratios_long["DatasetKey"].isin(complete_keys)].copy()
#     all_ratios_long = all_ratios_long.sort_values(
#         by=["source", "tool_label", "DatasetName"], kind="mergesort"
#     ).reset_index(drop=True)
#
#     all_long_path = OUT_DIR / "ALL_CompressionRatios_Long.csv"
#     all_ratios_long.drop(columns=["DatasetKey"]).to_csv(all_long_path, index=False)
#
#     all_ratios_wide = (
#         all_ratios_long
#         .pivot_table(index="DatasetName", columns="tool_label", values="CompressionRatio", aggfunc="mean")
#         .reset_index()
#     )
#     all_wide_path = OUT_DIR / "ALL_CompressionRatios_Wide.csv"
#     all_ratios_wide.to_csv(all_wide_path, index=False)
#
#     print("[OK] Wrote all-ratio CSVs (FAIR SET only):")
#     print(" ", all_long_path.as_posix())
#     print(" ", all_wide_path.as_posix())
# else:
#     print("[INFO] No ratio rows found to export.")
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import math
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from pathlib import Path

# ========= Percentiles for error bars (5th–95th) =========
P_LO, P_HI = 5, 95

# ========= Paths (EDIT THESE) =========
PATH_COMB = Path("/home/jamalids/Documents/Sep 6/combine-all-fp.csv")   # wide: 'dataset' + FP cols
# PATH_ALP  = Path("/home/jamalids/Documents/Sep 6/alp_all.csv")         # optional
# PATH_FPZIP = Path("/home/jamalids/Documents/Sep 6/fpzip_all.csv")      # optional
PATH_ALP  = Path("")         # optional
PATH_FPZIP = Path("")      # optional


COMPRESSOR_CSVS = {
    "Zstd":   Path("/home/jamalids/Documents/Sep 6/all/zstd.csv"),
    "Snappy": Path("/home/jamalids/Documents/Sep 6/all/snappy.csv"),
    "Zlib":   Path("/home/jamalids/Documents/Sep 6/all/zlib.csv"),
    "LZ4":    Path("/home/jamalids/Documents/Sep 6/all/lz4.csv"),
    "Bzip2":  Path("/home/jamalids/Documents/Sep 6/all/bzip.csv"),
}

OUT_DIR = Path("/home/jamalids/Documents/Sep 6/plot_cri_all_tdt")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ========= Style =========
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman","Times","Latin Modern Roman","DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 13,
    "ytick.labelsize": 13,
    "legend.fontsize": 13,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
})

# ========= Baseline color palette (for TDT+<compressor> labels) =========
TOOL_COLORS = {
    'zstd':   '#1f77b4',
    'gzip':   '#ff7f0e',
    'lz4':    '#d62728',
    'fastlz': '#9467bd',
    'huffman':'#8c564b',
    'fpzip':  '#e377c2',
    'xor':    '#7f7f7f',
    'nvcomp': '#bcbd22',
    'bzip':   '#2ca02c',
    'zlib':   '#17becf',
    'snappy': '#6a3d9a'
}
ALIAS_TO_KEY = {
    'zstd': 'zstd', 'zstandard': 'zstd',
    'gzip': 'gzip',
    'zlib': 'zlib',
    'lz4': 'lz4',
    'snappy': 'snappy',
    'bzip': 'bzip', 'bzip2': 'bzip',
    'fastlz': 'fastlz',
    'fpzip': 'fpzip',
    'huffman': 'huffman',
    'xor': 'xor',
    'nvcomp': 'nvcomp',
}
def _canonical_tool_key(name: str) -> str:
    if not name:
        return ""
    n = name.strip().lower().replace(" ", "")
    return ALIAS_TO_KEY.get(n, n)

def color_for_baseline_label(baseline_label: str) -> str:
    # baseline labels look like "TDT+Zstd"
    comp = baseline_label.split('+', 1)[-1] if '+' in baseline_label else baseline_label
    key = _canonical_tool_key(comp)
    return TOOL_COLORS.get(key, "#333333")

# ========= FP tool canonicalization & requirements =========
REQUIRED_FP = {"gorilla", "elf", "chimp", "chimp128", "alp", "fpzip"}
def canonical_fp_tool(name: str) -> str:
    if not isinstance(name, str):
        return ""
    n = name.strip().lower().replace(" ", "").replace("-", "").replace("_", "")
    if n in {"chimp128", "chimp1 28"}: n = "chimp128"
    return n

# ========= Helpers =========
def read_any(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.read_csv(path, sep=None, engine="python")

def normalize_dataset_name_series(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip()

def dataset_key_series(s: pd.Series) -> pd.Series:
    return (s.astype(str)
              .str.strip()
              .str.replace(r"\s+", " ", regex=True)
              .str.casefold())

def load_alp_flexible(path: Path) -> pd.DataFrame:
    df = read_any(path)
    ds_candidates = ["DatasetName","dataset","Dataset","column","file","name"]
    cr_candidates = ["CompressionRatio","Comp-ratio","comp_ratio","ratio","cr","CR"]
    ds_col = next((c for c in ds_candidates if c in df.columns), None)
    cr_col = next((c for c in cr_candidates if c in df.columns), None)
    if ds_col is None or cr_col is None:
        raise RuntimeError(f"ALP file {path.name} missing dataset/ratio col. Has: {list(df.columns)}")
    out = pd.DataFrame({
        "DatasetName": normalize_dataset_name_series(df[ds_col]),
        "CompressionRatio": pd.to_numeric(df[cr_col], errors="coerce"),
        "compression_tool": "ALP"
    })
    out = out[pd.notna(out["CompressionRatio"])].copy()
    out["DatasetKey"] = dataset_key_series(out["DatasetName"])
    out["FPKey"] = "alp"
    return out

def load_fpzip_flexible(path: Path) -> pd.DataFrame:
    df = read_any(path)
    ds_candidates = ["DatasetName","dataset","Dataset","column","file","name"]
    cr_candidates = ["CompressionRatio","Comp-ratio","comp_ratio","ratio","cr","CR"]
    prec_candidates = ["precision","Precision","PREC","loss_bits","lossbits"]

    ds_col = next((c for c in ds_candidates if c in df.columns), None)
    cr_col = next((c for c in cr_candidates if c in df.columns), None)
    prec_col = next((c for c in prec_candidates if c in df.columns), None)

    if ds_col is None or cr_col is None:
        raise RuntimeError(f"FPZIP file {path.name} missing dataset/ratio col. Has: {list(df.columns)}")

    work = pd.DataFrame({
        "DatasetName": normalize_dataset_name_series(df[ds_col]),
        "CompressionRatio": pd.to_numeric(df[cr_col], errors="coerce")
    })
    if prec_col is not None:
        work["precision"] = pd.to_numeric(df[prec_col], errors="coerce")

    work = work[pd.notna(work["CompressionRatio"])].copy()
    work["DatasetKey"] = dataset_key_series(work["DatasetName"])

    # Prefer lossless precision==0 if present; else best CR per dataset
    if prec_col is not None and (work["precision"] == 0).any():
        work = (work[work["precision"] == 0]
                .sort_values(["DatasetKey","CompressionRatio"], ascending=[True, False])
                .drop_duplicates(subset=["DatasetKey"], keep="first"))
    else:
        work = (work.sort_values(["DatasetKey","CompressionRatio"], ascending=[True, False])
                    .drop_duplicates(subset=["DatasetKey"], keep="first"))

    work["compression_tool"] = "fpzip"
    work["FPKey"] = "fpzip"
    return work

def gmean_np(x: pd.Series | np.ndarray) -> float:
    a = pd.to_numeric(x, errors="coerce")
    a = np.asarray(a[np.isfinite(a) & (a > 0)], dtype=float)
    if a.size == 0:
        return float("nan")
    return float(np.exp(np.log(a).mean()))

def normalize_runtype(df: pd.DataFrame) -> pd.DataFrame:
    if "RunType" not in df.columns:
        raise RuntimeError("Compressor CSV must have a 'RunType' column.")
    repl = {
        "Chunked_TDT_Parallel": "TDT",
        "Chunk-TDT_Parallel":   "TDT",
        "TDT_Chunk_Parallel":   "TDT",
        "Component":            "TDT",
        "Whole":                "standard",
        "Full":                 "standard",
        "Chunked_parallel":     "standard",
        "Standard(Non-blocking)":"standard",
        "Standard":             "standard",
        "standard":             "standard",
        "tdt":                  "TDT",
    }
    out = df.copy()
    out["RunType"] = out["RunType"].replace(repl)
    must = {"DatasetName","RunType","CompressionRatio"}
    miss = must - set(out.columns)
    if miss:
        raise RuntimeError(f"Missing columns in compressor CSV: {miss}")
    return out[["DatasetName","RunType","CompressionRatio"]]

# ========= CRI with 5th–95th percentile error bars =========
def compute_cri_table(baseline: pd.DataFrame, fp_long: pd.DataFrame, label_prefix: str) -> pd.DataFrame:
    """
    baseline: ['DatasetKey','Baseline']
    fp_long:  ['DatasetKey','CompressionRatio','compression_tool']
    returns:  ['FP_Tool','Baseline','Label','N','CRI_GM','CRI_QLO','CRI_QHI']
    """
    rows = []
    for tool in sorted(fp_long["compression_tool"].dropna().unique()):
        base = (fp_long[fp_long["compression_tool"] == tool]
                [["DatasetKey","CompressionRatio"]]
                .rename(columns={"CompressionRatio":"FP"}))
        merged = pd.merge(baseline[["DatasetKey","Baseline"]], base, on="DatasetKey", how="inner")
        if len(merged) == 0:
            continue

        ratios = (merged["Baseline"] / merged["FP"]).astype(float)
        ratios = ratios[np.isfinite(ratios)]
        if ratios.empty:
            continue

        gm  = float(np.exp(np.log(ratios[ratios > 0]).mean())) if (ratios > 0).any() else float("nan")
        qlo = float(np.percentile(ratios, P_LO))
        qhi = float(np.percentile(ratios, P_HI))

        rows.append({
            "FP_Tool": tool,
            "Baseline": label_prefix,
            "Label": f"{label_prefix}/{tool}",
            "N": int(len(ratios)),
            "CRI_GM": gm,
            "CRI_QLO": qlo,   # 5th percentile
            "CRI_QHI": qhi,   # 95th percentile
        })
    return pd.DataFrame(rows).dropna(subset=["CRI_GM"])

# ========= Plot (legend inside; CRI on Y by default) =========
def plot_all_baselines_dot(cri_long: pd.DataFrame, out_png: Path, out_pdf: Path,
                           title: str = "",
                           swap_axes: bool = False,
                           fp_order: list[str] | None = None):
    """
    swap_axes=False: CRI on X, FP on Y
    swap_axes=True : CRI on Y, FP on X
    Error bars = 5th–95th percentile around geometric mean.
    If fp_order is provided, axes follow that order (after canonicalizing).
    """
    if cri_long.empty:
        fig, ax = plt.subplots(figsize=(8.2, 4.4))
        ax.set_title(title + " (no data)")
        fig.savefig(out_png, dpi=300, bbox_inches="tight")
        fig.savefig(out_pdf, bbox_inches="tight")
        plt.close(fig)
        return

    # Canonical FP key for ordering
    cri_plot = cri_long.copy()
    cri_plot["FP_Key"] = (
        cri_plot["FP_Tool"].astype(str)
        .str.strip().str.lower().str.replace(r"[\s\-_]+", "", regex=True)
    )

    # Desired order (canonicalized)
    if fp_order is not None:
        want = [w.strip().lower().replace("-", "").replace("_", "") for w in fp_order]
        present = [w for w in want if w in set(cri_plot["FP_Key"])]
        if present:
            order_keys = present
        else:
            order_keys = (
                cri_plot.groupby("FP_Key")["CRI_GM"].mean()
                .sort_values(ascending=True).index.tolist()
            )
    else:
        order_keys = (
            cri_plot.groupby("FP_Key")["CRI_GM"].mean()
            .sort_values(ascending=True).index.tolist()
        )

    # Nice tick labels (use most common FP_Tool spelling)
    label_map = (cri_plot.groupby("FP_Key")["FP_Tool"]
                 .agg(lambda s: s.value_counts().index[0])).to_dict()

    cri_plot["FP_Key"] = pd.Categorical(cri_plot["FP_Key"],
                                        categories=order_keys, ordered=True)
    cri_plot = cri_plot.sort_values(["FP_Key", "Baseline"])

    fp_keys  = [k for k in order_keys if k in set(cri_plot["FP_Key"].astype(str))]
    pos      = {k: i for i, k in enumerate(fp_keys)}
    y_pos    = np.arange(len(fp_keys))
    ticklabs = [label_map.get(k, k) for k in fp_keys]

    # Figure size
    fig_w = 10.0 if not swap_axes else max(10.0, 0.35 * len(fp_keys) + 8.0)
    fig_h = max(3.6, 0.38 * len(fp_keys) + 1.6) if not swap_axes else 6.0
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))

    # Optional title
    if title:
        ax.set_title(title, pad=10)

    baselines = sorted(cri_plot["Baseline"].unique())
    nB = len(baselines)
    jitter = np.linspace(-0.18, 0.18, nB) if nB > 1 else [0.0]

    for j, base in enumerate(baselines):
        sub = cri_plot[cri_plot["Baseline"] == base].copy()
        sub = sub[sub["FP_Key"].astype(str).isin(pos.keys())]
        if sub.empty:
            continue

        xs = sub["CRI_GM"].to_numpy(dtype=float)
        lo = np.clip((sub["CRI_GM"] - sub["CRI_QLO"]).to_numpy(dtype=float), 0, None)
        hi = np.clip((sub["CRI_QHI"] - sub["CRI_GM"]).to_numpy(dtype=float), 0, None)
        asym = np.vstack([lo, hi])  # asymmetric bars around GM

        ys = sub["FP_Key"].astype(str).map(pos).to_numpy(dtype=float)

        if swap_axes:
            ax.errorbar(ys + jitter[j], xs, yerr=asym,
                        fmt="o", ms=4.5, lw=1.1, capsize=3,
                        color=color_for_baseline_label(base), label=base)
        else:
            ax.errorbar(xs, ys + jitter[j], xerr=asym,
                        fmt="o", ms=4.5, lw=1.1, capsize=3,
                        color=color_for_baseline_label(base), label=base)

    # Reference at CRI=1
    ref = ax.axhline(1.0, ls="--", lw=0.9, color="black", zorder=0) if swap_axes \
        else ax.axvline(1.0, ls="--", lw=0.9, color="black", zorder=0)

    if swap_axes:
        ax.set_xticks(y_pos)
        ax.set_xticklabels(ticklabs, rotation=45, ha="right")
        ax.set_ylabel("Compression Ratio Improvement")
    else:
        ax.set_yticks(y_pos)
        ax.set_yticklabels(ticklabs)
        ax.set_xlabel("Compression Ratio Improvement")
        ax.set_ylabel("FP Methods")

    # Limits from data
    lows  = np.minimum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QLO"].to_numpy(float))
    highs = np.maximum(cri_plot["CRI_GM"].to_numpy(float), cri_plot["CRI_QHI"].to_numpy(float))
    lows  = lows[np.isfinite(lows)]
    highs = highs[np.isfinite(highs)]
    if lows.size and highs.size:
        dmin = float(np.nanmin(lows)); dmax = float(np.nanmax(highs))
        pad  = 0.06 * (dmax - dmin if dmax > dmin else max(dmax, 1.0))
        if swap_axes:
            ax.set_ylim(dmin - pad, dmax + pad)
            if not (ax.get_ylim()[0] <= 1.0 <= ax.get_ylim()[1]): ref.set_visible(False)
            ax.set_xlim(-0.8, len(fp_keys) - 1 + 0.8)
        else:
            ax.set_xlim(dmin - pad, dmax + pad)
            if not (ax.get_xlim()[0] <= 1.0 <= ax.get_xlim()[1]): ref.set_visible(False)
            ax.set_ylim(-0.8, len(fp_keys) - 1 + 0.8)

    # Legend INSIDE, compact
    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(
        by_label.values(), by_label.keys(),
        loc="upper left", bbox_to_anchor=(0.02, 0.98),
        ncol=5, frameon=True, framealpha=0.9,
        borderpad=0.3, handlelength=1.2, handletextpad=0.4, columnspacing=0.8
    )

    fig.tight_layout(pad=0.6)
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    fig.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)

# ========= Load FP long (wide -> long) =========
comb_df = read_any(PATH_COMB)
if "dataset" not in comb_df.columns:
    raise RuntimeError(f"{PATH_COMB.name} must contain a 'dataset' column.")

fp_cols = [c for c in comb_df.columns if c.lower() != "dataset"]
fp_frames = []
for m in fp_cols:
    sub = comb_df[["dataset", m]].rename(columns={"dataset":"DatasetName", m:"CompressionRatio"})
    sub["DatasetName"] = normalize_dataset_name_series(sub["DatasetName"])
    sub["DatasetKey"]  = dataset_key_series(sub["DatasetName"])
    sub["CompressionRatio"] = pd.to_numeric(sub["CompressionRatio"], errors="coerce")
    sub = sub[pd.notna(sub["CompressionRatio"])]
    sub["compression_tool"] = m
    sub["FPKey"] = canonical_fp_tool(m)
    fp_frames.append(sub)

alp_added = False
if PATH_ALP.exists():
    try:
        alp_long = load_alp_flexible(PATH_ALP)
        fp_frames.append(alp_long)
        alp_added = True
    except Exception as e:
        print(f"[WARN] Could not load ALP from {PATH_ALP}: {e}")
else:
    print(f"[INFO] ALP file not found at {PATH_ALP}")

# ======== Try loading external FPZIP too ========
fpzip_added = False
if PATH_FPZIP.exists():
    try:
        fpzip_long = load_fpzip_flexible(PATH_FPZIP)
        fp_frames.append(fpzip_long)
        fpzip_added = True
    except Exception as e:
        print(f"[WARN] Could not load FPZIP from {PATH_FPZIP}: {e}")
else:
    print(f"[INFO] FPZIP file not found at {PATH_FPZIP}")

fp_long = (pd.concat(fp_frames, ignore_index=True)
           if fp_frames else pd.DataFrame(columns=["DatasetName","DatasetKey","CompressionRatio","compression_tool","FPKey"]))
fp_long = fp_long[pd.to_numeric(fp_long["CompressionRatio"], errors="coerce").notnull()].copy()

# ========= FAIR SET (TDT for all compressors) =========
tdt_baselines = {}
for comp_name, path in COMPRESSOR_CSVS.items():
    if not path.exists():
        print(f"[INFO] Skipping {comp_name}: file not found."); continue
    dfc = read_any(path)
    dfc = normalize_runtype(dfc)
    dfc["DatasetName"] = normalize_dataset_name_series(dfc["DatasetName"])
    dfc["DatasetKey"]  = dataset_key_series(dfc["DatasetName"])

    tdt = (dfc[dfc["RunType"] == "TDT"][["DatasetName","DatasetKey","CompressionRatio"]]
           .rename(columns={"CompressionRatio": "Baseline"}))
    tdt["Baseline"] = pd.to_numeric(tdt["Baseline"], errors="coerce")
    tdt = tdt[pd.notna(tdt["Baseline"])].copy()
    if tdt.empty:
        print(f"[INFO] Skipping {comp_name}: no TDT rows with numeric ratio."); continue
    tdt_baselines[comp_name] = tdt[["DatasetName","DatasetKey","Baseline"]]

if not tdt_baselines:
    raise SystemExit("No TDT baselines found in any compressor CSV.")

complete_keys_tdt = set.intersection(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
print(f"[INFO] TDT-complete set size: {len(complete_keys_tdt)}")

# ========= Required FP presence (Gorilla, Elf, Chimp, Chimp128, ALP, FPZIP) =========
fp_required_sets = {}
for key in REQUIRED_FP:
    present_keys = set(fp_long.loc[fp_long["FPKey"] == key, "DatasetKey"])
    fp_required_sets[key] = present_keys
    print(f"[INFO] FP '{key}' datasets: {len(present_keys)}")

complete_keys_fp = set.intersection(*(s for s in fp_required_sets.values())) if fp_required_sets else set(fp_long["DatasetKey"])
print(f"[INFO] Required-FP-complete set size: {len(complete_keys_fp)}")

# ========= FINAL FAIR SET =========
complete_keys = complete_keys_tdt & complete_keys_fp
print(f"[INFO] FINAL fair set size: {len(complete_keys)}")

# Optional diagnostics
all_tdt_keys = set.union(*(set(df["DatasetKey"]) for df in tdt_baselines.values()))
all_fp_keys  = set(fp_long["DatasetKey"])
universe     = all_tdt_keys | all_fp_keys
dropped_keys = sorted(universe - complete_keys)
if dropped_keys:
    print("[INFO] Dropped datasets (missing in at least one TDT compressor or required FP tool):")
    sample_frames = list(tdt_baselines.values()) + [fp_long[["DatasetName","DatasetKey"]]]
    for k in dropped_keys:
        name = None
        for fr in sample_frames:
            hit = fr.loc[fr["DatasetKey"] == k, "DatasetName"]
            if not hit.empty:
                name = hit.iloc[0]; break
        print(f"   - {name if name else k}  (key='{k}')")

if not complete_keys:
    raise SystemExit("Fair set is empty. No dataset appears in every compressor's TDT and all required FP tools.")

# ========= Filter to FAIR SET =========
fp_long = fp_long[fp_long["DatasetKey"].isin(complete_keys)].copy()

# ========= CRI tables (FAIR SET) =========
cri_tables = []
for comp_name, base_df in tdt_baselines.items():
    base_filtered = base_df[base_df["DatasetKey"].isin(complete_keys)].copy()
    label_prefix = f"TDT+{comp_name}"
    cri = compute_cri_table(base_filtered, fp_long, label_prefix=label_prefix)
    if cri.empty:
        print(f"[INFO] Skipping {comp_name}: CRI empty after fair-set filter."); continue
    (OUT_DIR / f"CRI_TDT_{comp_name}_vs_FP.csv").write_text(cri.to_csv(index=False))
    cri_tables.append(cri)

if not cri_tables:
    raise SystemExit("No CRI tables after fair-set filtering. Check overlaps.")

cri_all = pd.concat(cri_tables, ignore_index=True)
cri_all.to_csv(OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv", index=False)

# ========= Export geometric means & CRI (FAIR SET) =========
try:
    # Build a FAIR-set view of the FP wide table
    comb_df["_DatasetKey"] = dataset_key_series(comb_df["dataset"])
    comb_fair = comb_df[comb_df["_DatasetKey"].isin(complete_keys)].copy()

    # Geometric mean helper (uses your gmean_np)
    def _stats(series: pd.Series):
        vals = pd.to_numeric(series, errors="coerce")
        vals = vals[np.isfinite(vals) & (vals > 0)]
        if len(vals) == 0:
            return np.nan, np.nan, np.nan, np.nan, 0
        gm  = gmean_np(vals)
        am  = float(np.mean(vals))
        p05 = float(np.percentile(vals, 5))
        p95 = float(np.percentile(vals, 95))
        return gm, am, p05, p95, int(len(vals))

    # Geometric means for FP methods from PATH_COMB (wide)
    gmean_rows = []
    fp_cols_order = [c for c in comb_fair.columns if c not in ("dataset", "_DatasetKey")]
    for col in fp_cols_order:
        gm, am, p05, p95, n = _stats(comb_fair[col])
        gmean_rows.append({
            "Method": col,
            "GeometricMeanCR": gm,
            "ArithmeticMeanCR": am,
            "P05": p05,
            "P95": p95,
            "N": n
        })

    # Add TDT+Zstd geometric mean from your TDT baselines (filtered to FAIR SET)
    if "Zstd" in tdt_baselines:
        tdt_zstd_fair = tdt_baselines["Zstd"][tdt_baselines["Zstd"]["DatasetKey"].isin(complete_keys)]
        gm, am, p05, p95, n = _stats(tdt_zstd_fair["Baseline"])
        if n > 0:
            gmean_rows.append({
                "Method": "TDT+Zstd",
                "GeometricMeanCR": gm,
                "ArithmeticMeanCR": am,
                "P05": p05,
                "P95": p95,
                "N": n
            })

    gmean_df = pd.DataFrame(gmean_rows).sort_values("GeometricMeanCR", ascending=False)
    gmean_out = OUT_DIR / "gmean_by_method.csv"
    gmean_df.to_csv(gmean_out, index=False)
    print("[OK] Wrote", gmean_out.as_posix())

    # CRI (GeometricMean) = GM(TDT+Zstd) / GM(FP) for required FP methods
    if "TDT+Zstd" in set(gmean_df["Method"]):
        tdt_gm = float(gmean_df.loc[gmean_df["Method"] == "TDT+Zstd", "GeometricMeanCR"].iloc[0])
        rows = []
        for _, r in gmean_df.iterrows():
            key = r["Method"].strip().lower().replace(" ", "").replace("_", "").replace("-", "")
            if key in REQUIRED_FP and r["GeometricMeanCR"] > 0:
                rows.append({
                    "Comparison": f"TDT+Zstd vs {r['Method']}",
                    "CRI_GeometricMean": tdt_gm / float(r["GeometricMeanCR"])
                })
        if rows:
            cri_out = OUT_DIR / "cri_TDT_Zstd_vs_fp_gmean.csv"
            pd.DataFrame(rows).to_csv(cri_out, index=False)
            print("[OK] Wrote", cri_out.as_posix())
except Exception as e:
    print("[WARN] GMean/CRI export failed:", e)

# ========= Plot with fixed X order (chimp → chimp128 → elf → gorilla → alp → fpzip) =========
plot_png = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.png"
plot_pdf = OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.pdf"

plot_all_baselines_dot(
    cri_all,
    out_png=plot_png,
    out_pdf=plot_pdf,
    swap_axes=True,  # CRI on Y, FP on X
    fp_order=["chimp", "chimp128", "elf", "gorilla", "alp", "fpzip"]  # include fpzip
)

print("[OK] Wrote:")
print(" ", plot_png.as_posix())
print(" ", plot_pdf.as_posix())
print(" ", (OUT_DIR / "CRI_TDT_AllCompressors_vs_FP.csv").as_posix())

# ========= Export ALL ratios (FAIR SET only) =========
ratio_frames = []

# FP methods
if not fp_long.empty:
    tmp = fp_long[["DatasetName", "DatasetKey", "CompressionRatio", "compression_tool"]].copy()
    tmp.rename(columns={"compression_tool": "tool_label"}, inplace=True)
    tmp["source"] = "FP"
    tmp["run_type"] = pd.NA
    tmp["compressor"] = pd.NA
    ratio_frames.append(tmp)

# Compressors, all run types
for comp_name, path in COMPRESSOR_CSVS.items():
    if not path.exists():
        continue
    dfc_all = read_any(path)
    dfc_all = normalize_runtype(dfc_all)
    dfc_all["DatasetName"] = normalize_dataset_name_series(dfc_all["DatasetName"])
    dfc_all["DatasetKey"]  = dataset_key_series(dfc_all["DatasetName"])
    dfc_all = dfc_all[dfc_all["DatasetKey"].isin(complete_keys)].copy()
    dfc_all["CompressionRatio"] = pd.to_numeric(dfc_all["CompressionRatio"], errors="coerce")
    dfc_all = dfc_all[pd.notna(dfc_all["CompressionRatio"])].copy()
    if dfc_all.empty:
        continue

    def _label(row):
        return f"TDT+{comp_name}" if str(row["RunType"]) == "TDT" else f"{comp_name} ({row['RunType']})"

    tmp = pd.DataFrame({
        "DatasetName": dfc_all["DatasetName"],
        "DatasetKey":  dfc_all["DatasetKey"],
        "CompressionRatio": dfc_all["CompressionRatio"],
        "tool_label": dfc_all.apply(_label, axis=1),
        "source": "Compressor",
        "run_type": dfc_all["RunType"],
        "compressor": comp_name,
    })
    ratio_frames.append(tmp)

if ratio_frames:
    all_ratios_long = pd.concat(ratio_frames, ignore_index=True)
    all_ratios_long = all_ratios_long[all_ratios_long["DatasetKey"].isin(complete_keys)].copy()
    all_ratios_long = all_ratios_long.sort_values(
        by=["source", "tool_label", "DatasetName"], kind="mergesort"
    ).reset_index(drop=True)

    all_long_path = OUT_DIR / "ALL_CompressionRatios_Long.csv"
    all_ratios_long.drop(columns=["DatasetKey"]).to_csv(all_long_path, index=False)

    all_ratios_wide = (
        all_ratios_long
        .pivot_table(index="DatasetName", columns="tool_label", values="CompressionRatio", aggfunc="mean")
        .reset_index()
    )
    all_wide_path = OUT_DIR / "ALL_CompressionRatios_Wide.csv"
    all_ratios_wide.to_csv(all_wide_path, index=False)

    print("[OK] Wrote all-ratio CSVs (FAIR SET only):")
    print(" ", all_long_path.as_posix())
    print(" ", all_wide_path.as_posix())
else:
    print("[INFO] No ratio rows found to export.")
