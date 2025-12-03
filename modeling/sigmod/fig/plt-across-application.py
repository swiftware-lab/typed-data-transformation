# # import pandas as pd
# # import matplotlib.pyplot as plt
# # import numpy as np
# # import seaborn as sns
# # from scipy.stats import gmean
# # import matplotlib as mpl
# #
# # # ── VLDB Font Setup ────────────────────────────────────────────────
# # mpl.rcParams.update({
# #     "text.usetex": False,
# #     "font.family": "serif",
# #     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
# #     "font.size": 11,
# #     "axes.labelsize": 10,
# #     "xtick.labelsize": 10,
# #     "ytick.labelsize": 10,
# #     "legend.fontsize": 10,
# #     "pdf.fonttype": 42,
# #     "ps.fonttype": 42,
# # })
# #
# # # === Load data ===
# # df = pd.read_csv("/home/jamalids/Documents/Sep 6/all/nwrge.csv")
# #
# # # === Compute geometric mean of CompressionRatio grouped by RunType, Domain, and compression_tool ===
# # gmean_df = (
# #     df.groupby(['Domain', 'compression_tool', 'RunType'])['CompressionRatio']
# #     .agg(gmean)
# #     .reset_index()
# #     .rename(columns={'CompressionRatio': 'GeometricMeanCR'})
# # )
# #
# # # === ONLY ZSTD: filter to zstd rows (case-insensitive) ===
# # gmean_df = gmean_df[gmean_df['compression_tool'].str.lower() == 'zstd'].copy()
# #
# # # === Color palette for ONLY zstd ===
# # base_colors = {
# #     'zstd': '#1f77b4',
# # }
# # final_palette = {
# #     'TDT+zstd': base_colors['zstd'],
# #     'zstd': sns.light_palette(base_colors['zstd'], n_colors=6, input="hex")[3],
# # }
# #
# # # Label as requested: TDT+tool vs tool
# # def format_tool_label(row):
# #     return f"TDT+{row['compression_tool']}" if row['RunType'] == 'TDT' else row['compression_tool']
# #
# # gmean_df['Tool_RunType'] = gmean_df.apply(format_tool_label, axis=1)
# #
# # # Define order for hue (TDT+zstd first, then zstd)
# # hue_order = ['TDT+zstd', 'zstd']
# #
# # # === PLOT ===
# # fig, ax = plt.subplots(figsize=(6.8, 3))  # VLDB preferred figure size
# #
# # sns.barplot(
# #     data=gmean_df,
# #     x='Domain',
# #     y='GeometricMeanCR',
# #     hue='Tool_RunType',
# #     hue_order=hue_order,
# #     palette=final_palette,
# #     dodge=True,
# #     ax=ax
# # )
# #
# # ax.set_ylabel("Geometric Mean CR", labelpad=4)
# # ax.set_xlabel("Application", labelpad=4)
# # ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha='right')
# #
# # # Clean up spines
# # ax.spines['top'].set_visible(False)
# # ax.spines['right'].set_visible(False)
# #
# # # Legend (only two entries now)
# # ax.legend(title="Compression Tool", bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False)
# #
# # fig.tight_layout(pad=0.5)
# #
# # # Save
# # fig.savefig('/home/jamalids/Documents/Sep 6/all/gmean-zstd-only.png', dpi=300, bbox_inches="tight")
# # fig.savefig('/home/jamalids/Documents/Sep 6/all/gmean-zstd-only.pdf', dpi=300, bbox_inches="tight")
# # plt.close(fig)
# #
# # print("✅ Zstd-only figure saved (shows TDT+zstd and zstd).")
# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# import os
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import seaborn as sns
# from scipy.stats import gmean
# import matplotlib as mpl
#
# # ────────── VLDB font / figure defaults ──────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
#     "font.size": 11,
#     "axes.labelsize": 10,
#     "xtick.labelsize": 10,
#     "ytick.labelsize": 10,
#     "legend.fontsize": 10,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ────────── INPUTS (Zstd only) ──────────
# ZSTD_CSV   = "/home/jamalids/Documents/Sep 6/all/zstd.csv"
# META_CSV   = "/home/jamalids/Documents/Sep 6/DatasetId.csv"
# OUT_PNG    = "/home/jamalids/Documents/Sep 6/gmean-zstd-merged.png"
# OUT_PDF    = "/home/jamalids/Documents/Sep 6/gmean-zstd-merged.pdf"
#
# if not os.path.exists(ZSTD_CSV):
#     raise FileNotFoundError(f"Missing file: {ZSTD_CSV}")
# if not os.path.exists(META_CSV):
#     raise FileNotFoundError(f"Missing file: {META_CSV}")
#
# # ────────── Load Zstd measurements & meta ──────────
# df = pd.read_csv(ZSTD_CSV)
# df["compression_tool"] = "zstd"  # ensure uniform tool label
#
# # Normalize RunType to {TDT, standard}
# df["RunType"] = df["RunType"].replace({
#     "Component(LZ4)": "TDT",
#     "Component(GDeflate)": "TDT",
#     "Component(Zstd)": "TDT",
#     "Chunked_TDT_Parallel": "TDT",
#     "Chunk-TDT_Parallel":  "TDT",
#     "TDT_Chunk_Parallel":  "TDT",
#     "Whole(Zstd)": "standard",
#     "Whole(LZ4)": "standard",
#     "Whole(GDeflate)":"standard",
#     "Standard(Non-blocking)": "standard",
# })
#
# # Normalize dataset names
# df["DatasetName"] = df["DatasetName"].replace({
#     "LLama": "Llama_f16",
#     "gov30_tw": "gov30_f64",
#     "gov40_tw": "gov30_f64",
#     "cms1_tw": "cms1_f64",
#     "cms9_tw": "cms1_f64",
#     "poi_lat_tw": "poi_lat_f64",
#     "poi_lon_tw": "poi_lon_f64",
# })
#
# # Meta (Domain)
# meta = pd.read_csv(META_CSV)
# meta["DatasetName"] = meta["DatasetName"].replace({
#     "Llama": "Llama_f16",
#     "gov30_tw": "gov30_f64",
#     "gov40_tw": "gov30_f64",
#     "cms1_tw": "cms1_f64",
#     "cms9_tw": "cms1_f64",
#     "poi_lat_tw": "poi_lat_f64",
#     "poi_lon_tw": "poi_lon_f64",
# })
#
# # Keep only rows we need
# need_cols_main = {"DatasetName", "CompressionRatio", "RunType"}
# need_cols_meta = {"DatasetName", "Domain"}
# if not need_cols_main.issubset(df.columns):
#     missing = need_cols_main - set(df.columns)
#     raise ValueError(f"Missing columns in zstd data: {missing}")
# if not need_cols_meta.issubset(meta.columns):
#     missing = need_cols_meta - set(meta.columns)
#     raise ValueError(f"Missing columns in DatasetId.csv: {missing}")
#
# # Merge domain info
# df = pd.merge(df, meta[["DatasetName", "Domain"]], on="DatasetName", how="inner")
#
# # Keep only zstd + (TDT/standard)
# df = df[(df["compression_tool"].str.lower() == "zstd") &
#         (df["RunType"].isin(["TDT", "standard"]))].copy()
#
# # ────────── Helpers ──────────
# def safe_gmean(series):
#     arr = pd.to_numeric(series, errors="coerce").astype(float)
#     arr = arr[arr > 0]  # gmean requires strictly positive
#     if len(arr) == 0:
#         return np.nan
#     return gmean(arr)
#
# def dataset_suffix_to_precision(name: str):
#     """Map dataset suffix {16,32,64} -> {half,single,double}; else None."""
#     if isinstance(name, str) and len(name) >= 2 and name[-2:] in {"16","32","64"}:
#         return {"16": "half", "32": "single", "64": "double"}[name[-2:]]
#     return None
#
# # ────────── Panel (a): Domain × (TDT+zstd, zstd) Geometric Mean CR ──────────
# gmean_domain = (
#     df.groupby(["Domain", "RunType"])["CompressionRatio"]
#       .agg(safe_gmean)
#       .reset_index()
# )
# gmean_domain["Tool_RunType"] = gmean_domain["RunType"].map({"TDT": "TDT+zstd", "standard": "zstd"})
#
# # Remove any Domain named "FP" (case-insensitive)
# gmean_domain = gmean_domain[~gmean_domain["Domain"].str.lower().eq("fp")].copy()
#
# # Colors (consistent hue)
# zstd_dark  = "#1f77b4"  # zstd base
# zstd_light = sns.light_palette(zstd_dark, n_colors=6, input="hex")[3]
# palette_dom  = {"TDT+zstd": zstd_dark, "zstd": zstd_light}
# palette_prec = {"TDT+zstd": zstd_dark, "zstd": zstd_light}
#
# # Order domains alphabetically (customize if needed)
# domain_order = sorted(gmean_domain["Domain"].unique())
# gmean_domain["Domain"] = pd.Categorical(gmean_domain["Domain"], categories=domain_order, ordered=True)
#
# # ────────── Panel (b): Precision × (TDT+zstd, zstd) Geometric Mean CR ──────────
# df_prec = df.copy()
# df_prec["Precision"] = df_prec["DatasetName"].apply(dataset_suffix_to_precision)
# df_prec = df_prec[df_prec["Precision"].notna()]
#
# gm_prec = (
#     df_prec.groupby(["Precision", "RunType"])["CompressionRatio"]
#            .agg(safe_gmean)
#            .reset_index()
# )
# gm_prec["Tool_RunType"] = gm_prec["RunType"].map({"TDT": "TDT+zstd", "standard": "zstd"})
# prec_order = ["half", "single", "double"]
# gm_prec["Precision"] = pd.Categorical(gm_prec["Precision"], categories=prec_order, ordered=True)
#
# # ────────── Single figure with two panels (SAME Y-AXIS & BAR SIZE) ──────────
# fig, (ax1, ax2) = plt.subplots(
#     1, 2, figsize=(6.8, 3),
#     gridspec_kw={"wspace": 0.45},
#     sharey=True  # share y-axis so bar heights are directly comparable
# )
#
# bar_width = 0.8  # common bar width
#
# # Panel (a): Domain-wise
# sns.barplot(
#     data=gmean_domain,
#     x="Domain", y="CompressionRatio",
#     hue="Tool_RunType", palette=palette_dom,
#     hue_order=["TDT+zstd", "zstd"],
#     dodge=True, ax=ax1, width=bar_width
# )
# ax1.set_ylabel("Compression Ratio", labelpad=4)
# #ax1.set_xlabel("Application", labelpad=4)
# plt.setp(ax1.get_xticklabels(), rotation=45, ha="right")  # rotate safely (no warning)
# ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)
# ax1.legend(
#      frameon=False,
#     loc="upper left", bbox_to_anchor=(0.0, 1.14), ncol=2
# )
# ax1.text(-0.12, 1.05, "(a)", transform=ax1.transAxes, fontsize=11, fontweight="bold", va="bottom")
#
# # Panel (b): Precision-wise (both series)
# sns.barplot(
#     data=gm_prec,
#     x="Precision", y="CompressionRatio",
#     hue="Tool_RunType",
#     hue_order=["TDT+zstd", "zstd"],
#     palette=palette_prec,
#     dodge=True, ax=ax2, width=bar_width
# )
# ax2.set_ylabel("Compression Ratio", labelpad=4)
# #ax2.set_xlabel("Precision", labelpad=4)
# ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)
# ax2.legend(
#      frameon=False,
#     loc="upper left", bbox_to_anchor=(0.0, 1.14), ncol=2
# )
# ax2.text(-0.18, 1.05, "(b)", transform=ax2.transAxes, fontsize=11, fontweight="bold", va="bottom")
#
# # ────────── Safe shared y-limit (no nanmax shape error) ──────────
# vals = []
# if not gmean_domain.empty:
#     vals.append(gmean_domain["CompressionRatio"].to_numpy(dtype=float))
# if not gm_prec.empty:
#     vals.append(gm_prec["CompressionRatio"].to_numpy(dtype=float))
#
# if vals:
#     all_vals = np.hstack(vals)
#     all_vals = all_vals[np.isfinite(all_vals)]
#     if all_vals.size:
#         ymax = all_vals.max()
#         ax1.set_ylim(0, ymax * 1.10)
#         ax2.set_ylim(0, ymax * 1.10)
#
# fig.tight_layout(pad=0.5)
#
# # Save one combined figure
# fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
# fig.savefig(OUT_PDF, dpi=300, bbox_inches="tight")
# plt.close(fig)
#
# print("✅ Saved merged Zstd-only figure (same bar size, 'FP' removed from Application, horizontal legends):")
# print("   ", OUT_PNG)
# print("   ", OUT_PDF)
# ######################################################
# # --- GMean CRI (TDT over zstd) by precision: double / single / half ---
# dfp = df.copy()
# dfp["Precision"] = dfp["DatasetName"].apply(dataset_suffix_to_precision)
# dfp = dfp[dfp["Precision"].notna() & dfp["RunType"].isin(["TDT", "standard"])]
#
# # Aggregate per (DatasetName, Precision, RunType) in case of repeats
# agg = (
#     dfp.groupby(["DatasetName", "Precision", "RunType"])["CompressionRatio"]
#        .apply(safe_gmean)
#        .reset_index()
# )
#
# # Pivot to have columns: ["TDT", "standard"]
# wide = agg.pivot_table(
#     index=["DatasetName", "Precision"],
#     columns="RunType",
#     values="CompressionRatio",
#     aggfunc="first"
# )
#
# # Valid pairs only (strictly positive to allow logs/gmean)
# wide = wide.replace([np.inf, -np.inf], np.nan).dropna(subset=["TDT", "standard"])
# wide = wide.loc[(wide["TDT"] > 0) & (wide["standard"] > 0)]
#
# # Per-dataset CRI, then geometric mean per precision
# wide["CRI"] = wide["TDT"] / wide["standard"]
# res = (
#     wide.reset_index()
#         .groupby("Precision")["CRI"]
#         .apply(lambda x: float(gmean(pd.to_numeric(x, errors="coerce").dropna().values)))
#         .reindex(["double", "single", "half"])
# )
#
# # Print ONLY the three values (skip any other prints above if you want silence)
# for prec, val in res.items():
#     if pd.notna(val):
#         print(f"{prec}: {val:.4f}x")
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import gmean
import matplotlib as mpl

# ────────── VLDB font / figure defaults ──────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ────────── INPUTS (Zstd only) ──────────
ZSTD_CSV   = "/home/jamalids/Documents/Sep 6/all/zstd.csv"
META_CSV   = "/home/jamalids/Documents/Sep 6/DatasetId.csv"
OUT_PNG    = "/home/jamalids/Documents/Sep 6/gmean-zstd-merged.png"
OUT_PDF    = "/home/jamalids/Documents/Sep 6/gmean-zstd-merged.pdf"

if not os.path.exists(ZSTD_CSV):
    raise FileNotFoundError(f"Missing file: {ZSTD_CSV}")
if not os.path.exists(META_CSV):
    raise FileNotFoundError(f"Missing file: {META_CSV}")

# ────────── Load Zstd measurements & meta ──────────
df = pd.read_csv(ZSTD_CSV)
df["compression_tool"] = "zstd"  # ensure uniform tool label

# Normalize RunType to {TDT, standard}
df["RunType"] = df["RunType"].replace({
    "Component(LZ4)": "TDT",
    "Component(GDeflate)": "TDT",
    "Component(Zstd)": "TDT",
    "Chunked_TDT_Parallel": "TDT",
    "Chunk-TDT_Parallel":  "TDT",
    "TDT_Chunk_Parallel":  "TDT",
    "Whole(Zstd)": "standard",
    "Whole(LZ4)": "standard",
    "Whole(GDeflate)":"standard",
    "Standard(Non-blocking)": "standard",
})

# Normalize dataset names
df["DatasetName"] = df["DatasetName"].replace({
    "LLama": "Llama_f16",
    "gov30_tw": "gov30_f64",
    "gov40_tw": "gov30_f64",
    "cms1_tw": "cms1_f64",
    "cms9_tw": "cms1_f64",
    "poi_lat_tw": "poi_lat_f64",
    "poi_lon_tw": "poi_lon_f64",
})

# Meta (Domain)
meta = pd.read_csv(META_CSV)
meta["DatasetName"] = meta["DatasetName"].replace({
    "Llama": "Llama_f16",
    "gov30_tw": "gov30_f64",
    "gov40_tw": "gov30_f64",
    "cms1_tw": "cms1_f64",
    "cms9_tw": "cms1_f64",
    "poi_lat_tw": "poi_lat_f64",
    "poi_lon_tw": "poi_lon_f64",
})

# Keep only rows we need
need_cols_main = {"DatasetName", "CompressionRatio", "RunType"}
need_cols_meta = {"DatasetName", "Domain"}
if not need_cols_main.issubset(df.columns):
    missing = need_cols_main - set(df.columns)
    raise ValueError(f"Missing columns in zstd data: {missing}")
if not need_cols_meta.issubset(meta.columns):
    missing = need_cols_meta - set(meta.columns)
    raise ValueError(f"Missing columns in DatasetId.csv: {missing}")

# Merge domain info
df = pd.merge(df, meta[["DatasetName", "Domain"]], on="DatasetName", how="inner")

# Keep only zstd + (TDT/standard)
df = df[(df["compression_tool"].str.lower() == "zstd") &
        (df["RunType"].isin(["TDT", "standard"]))].copy()

# ────────── Helpers ──────────
def safe_gmean(series):
    arr = pd.to_numeric(series, errors="coerce").astype(float)
    arr = arr[arr > 0]  # gmean requires strictly positive
    if len(arr) == 0:
        return np.nan
    return gmean(arr)

def dataset_suffix_to_precision(name: str):
    """Map dataset suffix {16,32,64} -> {half,single,double}; else None."""
    if isinstance(name, str) and len(name) >= 2 and name[-2:] in {"16","32","64"}:
        return {"16": "half", "32": "single", "64": "double"}[name[-2:]]
    return None

# ────────── Panel (a): Domain × (TDT+zstd, zstd) Geometric Mean CR ──────────
gmean_domain = (
    df.groupby(["Domain", "RunType"])["CompressionRatio"]
      .agg(safe_gmean)
      .reset_index()
)
gmean_domain["Tool_RunType"] = gmean_domain["RunType"].map({"TDT": "TDT+zstd", "standard": "zstd"})

# Remove any Domain named "FP" (case-insensitive)
gmean_domain = gmean_domain[~gmean_domain["Domain"].str.lower().eq("fp")].copy()

# Colors (consistent hue)
zstd_dark  = "#1f77b4"  # zstd base
zstd_light = sns.light_palette(zstd_dark, n_colors=6, input="hex")[3]
palette_dom  = {"TDT+zstd": zstd_dark, "zstd": zstd_light}
palette_prec = {"TDT+zstd": zstd_dark, "zstd": zstd_light}

# Order domains alphabetically (customize if needed)
domain_order = sorted(gmean_domain["Domain"].unique())
gmean_domain["Domain"] = pd.Categorical(gmean_domain["Domain"], categories=domain_order, ordered=True)

# ────────── Panel (b): Precision × (TDT+zstd, zstd) Geometric Mean CR ──────────
df_prec = df.copy()
df_prec["Precision"] = df_prec["DatasetName"].apply(dataset_suffix_to_precision)
df_prec = df_prec[df_prec["Precision"].notna()]

gm_prec = (
    df_prec.groupby(["Precision", "RunType"])["CompressionRatio"]
           .agg(safe_gmean)
           .reset_index()
)
gm_prec["Tool_RunType"] = gm_prec["RunType"].map({"TDT": "TDT+zstd", "standard": "zstd"})
prec_order = ["half", "single", "double"]
gm_prec["Precision"] = pd.Categorical(gm_prec["Precision"], categories=prec_order, ordered=True)

# ────────── Single figure with two panels ──────────
fig, (ax1, ax2) = plt.subplots(
    1, 2, figsize=(6.8, 3),
    gridspec_kw={"wspace": 0.45},
    sharey=True  # share y-axis so bar heights are directly comparable
)

# --- compute category counts and matched widths (MINIMAL CHANGE) ---
n_dom  = gmean_domain["Domain"].nunique()
n_prec = gm_prec["Precision"].nunique()

bar_width_dom  = 0.80  # keep your original look for panel (a)
# Scale panel (b) so physical bar thickness matches panel (a)
bar_width_prec = bar_width_dom * (n_prec / max(n_dom, 1))
bar_width_prec = float(np.clip(bar_width_prec, 0.15, 0.90))

# Panel (a): Domain-wise
sns.barplot(
    data=gmean_domain,
    x="Domain", y="CompressionRatio",
    hue="Tool_RunType", palette=palette_dom,
    hue_order=["TDT+zstd", "zstd"],
    dodge=True, ax=ax1, width=bar_width_dom
)
ax1.set_ylabel("Compression Ratio", labelpad=4)
plt.setp(ax1.get_xticklabels(), rotation=45, ha="right")
ax1.spines["top"].set_visible(False); ax1.spines["right"].set_visible(False)
ax1.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 1.14), ncol=2)
ax1.text(-0.12, 1.05, "(a)", transform=ax1.transAxes, fontsize=11, fontweight="bold", va="bottom")

# Panel (b): Precision-wise
sns.barplot(
    data=gm_prec,
    x="Precision", y="CompressionRatio",
    hue="Tool_RunType",
    hue_order=["TDT+zstd", "zstd"],
    palette=palette_prec,
    dodge=True, ax=ax2, width=bar_width_prec
)
ax2.set_ylabel("Compression Ratio", labelpad=4)
ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)
ax2.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 1.14), ncol=2)
ax2.text(-0.18, 1.05, "(b)", transform=ax2.transAxes, fontsize=11, fontweight="bold", va="bottom")

# ensure identical side padding so widths read the same (MINIMAL CHANGE)
ax1.set_xmargin(0.08)
ax2.set_xmargin(0.08)

# ────────── Safe shared y-limit (no nanmax shape error) ──────────
vals = []
if not gmean_domain.empty:
    vals.append(gmean_domain["CompressionRatio"].to_numpy(dtype=float))
if not gm_prec.empty:
    vals.append(gm_prec["CompressionRatio"].to_numpy(dtype=float))

if vals:
    all_vals = np.hstack(vals)
    all_vals = all_vals[np.isfinite(all_vals)]
    if all_vals.size:
        ymax = all_vals.max()
        ax1.set_ylim(0, ymax * 1.10)
        ax2.set_ylim(0, ymax * 1.10)

fig.tight_layout(pad=0.5)

# Save one combined figure
fig.savefig(OUT_PNG, dpi=300, bbox_inches="tight")
fig.savefig(OUT_PDF, dpi=300, bbox_inches="tight")
plt.close(fig)

print("✅ Saved merged Zstd-only figure (same bar size, 'FP' removed from Application, horizontal legends):")
print("   ", OUT_PNG)
print("   ", OUT_PDF)

######################################################
# --- GMean CRI (TDT over zstd) by precision: double / single / half ---
dfp = df.copy()
dfp["Precision"] = dfp["DatasetName"].apply(dataset_suffix_to_precision)
dfp = dfp[dfp["Precision"].notna() & dfp["RunType"].isin(["TDT", "standard"])]

# Aggregate per (DatasetName, Precision, RunType) in case of repeats
agg = (
    dfp.groupby(["DatasetName", "Precision", "RunType"])["CompressionRatio"]
       .apply(safe_gmean)
       .reset_index()
)

# Pivot to have columns: ["TDT", "standard"]
wide = agg.pivot_table(
    index=["DatasetName", "Precision"],
    columns="RunType",
    values="CompressionRatio",
    aggfunc="first"
)

# Valid pairs only (strictly positive to allow logs/gmean)
wide = wide.replace([np.inf, -np.inf], np.nan).dropna(subset=["TDT", "standard"])
wide = wide.loc[(wide["TDT"] > 0) & (wide["standard"] > 0)]

# Per-dataset CRI, then geometric mean per precision
wide["CRI"] = wide["TDT"] / wide["standard"]
res = (
    wide.reset_index()
        .groupby("Precision")["CRI"]
        .apply(lambda x: float(gmean(pd.to_numeric(x, errors="coerce").dropna().values)))
        .reindex(["double", "single", "half"])
)

# Print ONLY the three values (skip any other prints above if you want silence)
for prec, val in res.items():
    if pd.notna(val):
        print(f"{prec}: {val:.4f}x")
