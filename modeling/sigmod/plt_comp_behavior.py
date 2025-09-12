# import pandas as pd
# import numpy as np
# from io import StringIO
# from pathlib import Path
# import matplotlib
# matplotlib.use('Agg')
# import matplotlib.pyplot as plt
#
# # ---------- Load inputs ----------
# comb = pd.read_csv("/home/jamalids/Documents/Sep 6/combine_all2.csv", sep=None, engine="python")
# fp   = pd.read_csv("/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all1.csv", sep=None, engine="python")
# #extra = pd.read_csv("/mnt/data/5a549783-3ea1-4874-b5f3-2b0a75016204.csv", sep=None, engine="python")
#
# # ---------- Build meta from your D1..D41 list ----------
# meta_txt = """ID,Application,Type,Size,Entropy,Domain
# D1,astro-mhd,D,548M,0.97,HPC
# D2,rsim,S,94M,18.5,HPC
# D3,turbulence,S,67M,23.73,HPC
# D4,wave,S,537M,25.27,HPC
# D5,num-brain,D,142M,23.97,HPC
# D6,num-control,D,160M,24.14,HPC
# D7,astro-pt,D,671M,26.32,HPC
# D8,msg-bt,D,266M,23.67,HPC
# D9,citytemp,S,12M,9.43,TS
# D10,wesad-chest,D,272M,13.85,TS
# D11,solar-wind,S,424M,14.06,TS
# D12,hdr-night,S,537M,9.03,OBS
# D13,hdr-palermo,S,843M,9.34,OBS
# D14,hst-wfc3-ir,S,24M,15.04,OBS
# D15,hst-wfc3-uvis,S,109M,15.61,OBS
# D16,acs-wht,S,225M,20.13,OBS
# D17,spitzer-irac,S,165M,20.54,OBS
# D18,g24-78-usb,S,1.3G,26.02,OBS
# D19,jws-mirimage,S,169M,23.16,OBS
# D20,tpcxBB-store,D,790M,16.73,DB
# D21,tpcxBB-web,D,987M,17.64,DB
# D22,tpcH-order,D,120M,23.4,DB
# D23,tpcDS-catalog,S,173M,17.34,DB
# D24,tpcDS-store,S,277M,15.17,DB
# D25,tpcDS-web,S,86M,17.33,DB
# D26,Llama [38],H,48G,4.88,ML
# D27,bitcoin_f_f_tw,D,2.129993,11.391195,TS
# D28,cms1_tw,D,1.76167,13.350709,TS
# D29,cms9_tw,D,1.422529,7.333079,TS
# D30,gov30_tw,D,1.347008,3.418913,TS
# D31,gov40_tw,D,1.309226,1.230159,TS
# D32,medicare1_tw,D,1.741656,13.628731,TS
# D33,medicare9_tw,D,1.425268,7.486938,TS
# D34,neon_bio_temp_c_tw,D,1.416523,10.695901,TS
# D35,neon_pm10_dust_tw,D,1.500757,5.874703,TS
# D36,nyc29_tw,D,3.005434,14.594199,TS
# D37,poi_lat_tw,D,3.151327,15.833522,TS
# D38,poi_lon_tw,D,3.196602,16.261003,TS
# D39,stocks_de_tw,D,1.560572,11.543539,TS
# D40,stocks_uk_tw,D,1.629977,12.187972,TS
# D41,stocks_usa_c_tw,D,1.550088,10.249688,TS
# """
# meta = pd.read_csv(StringIO(meta_txt))
#
# # Compute DatasetName key from meta
# def make_dsname(app, typ):
#     # Replace '-' with '_'
#     base = str(app).replace('-', '_')
#     if typ == 'S':
#         return f"{base}_f32"
#     elif typ == 'D':
#         return f"{base}_f64"
#     else:
#         # For 'H' etc, leave as base (no numeric suffix)
#         return base
#
# meta["DatasetName"] = [make_dsname(a, t) for a, t in zip(meta["Application"], meta["Type"])]
# # TW rows should not get _f64; override to plain names where app already ends with _tw
# mask_tw = meta["Application"].astype(str).str.endswith("_tw")
# meta.loc[mask_tw, "DatasetName"] = meta.loc[mask_tw, "Application"].astype(str)
#
# # ---------- Build tool-long data ----------
# def norm_ds(s: str) -> str:
#     s = str(s).strip().replace("\\","/").lstrip("/")
#     if "/" in s: s = s.split("/")[-1]
#     for ext in (".csv",".tsv",".bin",".gz",".txt"):
#         if s.lower().endswith(ext):
#             s = s[:-len(ext)]
#             break
#     return s
#
# # combine_all: zstd, tdt+zstd, alp, elf (ElfCompressor column)
# required_cols = ["dataset"]
# for rc in required_cols:
#     if rc not in comb.columns:
#         raise RuntimeError(f"combine_all.csv missing required column: {rc}")
#
# long_frames = []
#
# if "zstd" in comb.columns:
#     sub = comb[["dataset","zstd"]].rename(columns={"dataset":"DatasetName","zstd":"CompressionRatio"}).copy()
#     sub["tool"] = "zstd"
#     long_frames.append(sub)
#
# # tdt+zstd
# tdt_candidates = [c for c in comb.columns if c.lower().replace("_","") in {"tdt+zstd","tdtzstd","tdtpluszstd"}]
# if tdt_candidates:
#     tc = tdt_candidates[0]
#     sub = comb[["dataset", tc]].rename(columns={"dataset":"DatasetName", tc:"CompressionRatio"}).copy()
#     sub["tool"] = "TDT+zstd"
#     long_frames.append(sub)
#
# # alp
# if "alp" in comb.columns:
#     sub = comb[["dataset","alp"]].rename(columns={"dataset":"DatasetName","alp":"CompressionRatio"}).copy()
#     sub["tool"] = "alp"
#     long_frames.append(sub)
#
# # elf: use ElfCompressor if present, else best available elf-like column
# elf_col = None
# if "ElfCompressor" in comb.columns:
#     elf_col = "ElfCompressor"
# else:
#     # pick any column containing 'elf' (case-insensitive)
#     for c in comb.columns:
#         if "elf" in c.lower():
#             elf_col = c
#             break
# if elf_col:
#     sub = comb[["dataset", elf_col]].rename(columns={"dataset":"DatasetName", elf_col:"CompressionRatio"}).copy()
#     sub["tool"] = "elf"
#     long_frames.append(sub)
#
# tools_from_comb = pd.concat(long_frames, ignore_index=True) if long_frames else pd.DataFrame(columns=["DatasetName","CompressionRatio","tool"])
# tools_from_comb["DatasetName"] = tools_from_comb["DatasetName"].map(norm_ds)
#
# # fpzip
# fp_ds_col = "Dataset" if "Dataset" in fp.columns else "DatasetName"
# fp_ratio_col = "FPZIP_Ratio" if "FPZIP_Ratio" in fp.columns else "CompressionRatio"
# fp_long = fp[[fp_ds_col, fp_ratio_col]].rename(columns={fp_ds_col:"DatasetName", fp_ratio_col:"CompressionRatio"}).copy()
# fp_long["DatasetName"] = fp_long["DatasetName"].map(norm_ds)
# fp_long["tool"] = "fpzip"
#
# tools_long = pd.concat([tools_from_comb, fp_long], ignore_index=True)
#
# # ---------- Keep only datasets in meta D1..D41 ----------
# want = set(meta["DatasetName"].tolist())
# tools_long = tools_long[tools_long["DatasetName"].isin(want)].copy()
#
# # Merge Entropy for sorting
# tools_long = tools_long.merge(meta[["DatasetName","Entropy"]], on="DatasetName", how="left")
#
# # ---------- Compute 5-pt moving average per tool (sorted by Entropy) ----------
# window = 10
# ma_frames = []
# for tool, grp in tools_long.groupby("tool"):
#     g = grp.dropna(subset=["Entropy"]).sort_values("Entropy").reset_index(drop=True)
#     g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
#     g["Entropy_Sorted"] = g["Entropy"]
#     g["tool"] = tool
#     ma_frames.append(g)
# ma_df = pd.concat(ma_frames, ignore_index=True) if ma_frames else pd.DataFrame(columns=["tool","Entropy_Sorted","MA"])
#
# # ---------- Plot (matplotlib only, no custom colors) ----------
# plt.figure(figsize=(7.2, 3.6))
# for tool, grp in ma_df.groupby("tool"):
#     plt.plot(grp["Entropy_Sorted"], grp["MA"], linewidth=2, label=tool)
#
# plt.xlabel("Entropy")
# plt.ylabel("log(Compression ratio (5-pt MA))")
# #plt.yscale("log")
# plt.legend(loc="upper right")
# plt.tight_layout()
# out_pdf = Path("/home/jamalids/Documents/Sep 6/plot/entropy_5pt_selected_tools.pdf")
# out_jpg = Path("/home/jamalids/Documents/Sep 6/plot/entropy_5pt_selected_tools.jpg")
# plt.savefig(out_pdf, format="pdf")
# plt.savefig(out_jpg , format="jpg")
# plt.close()
#
# # Also save the long data used (for transparency)
# out_data = Path("/home/jamalids/Documents/Sep 6/plot/plot_data_selected_tools.csv")
# tools_long.to_csv(out_data, index=False)
#
# (out_pdf.as_posix(), out_data.as_posix(), sorted(tools_long["tool"].unique()))
#!/usr/bin/env python3
import pandas as pd
import numpy as np
from io import StringIO
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os
import sys

# -------------------- Paths --------------------
comb_path = Path("/home/jamalids/Documents/Sep 6/combine_all.csv")
fp_path   = Path("/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all.csv")
out_dir   = Path("/home/jamalids/Documents/Sep 6/plot")
out_dir.mkdir(parents=True, exist_ok=True)

# -------------------- Load inputs --------------------
try:
    comb = pd.read_csv(comb_path, sep=None, engine="python")
except Exception as e:
    print(f"[ERROR] Failed to read {comb_path}: {e}", file=sys.stderr)
    raise

try:
    fp   = pd.read_csv(fp_path, sep=None, engine="python")
except Exception as e:
    print(f"[ERROR] Failed to read {fp_path}: {e}", file=sys.stderr)
    raise

# -------------------- Build meta from your D1..D41 list --------------------
meta_txt = """ID,Application,Type,Size,Entropy,Domain
D1,astro-mhd,D,548M,0.97,HPC
D2,rsim,S,94M,18.5,HPC
D3,turbulence,S,67M,23.73,HPC
D4,wave,S,537M,25.27,HPC
D5,num-brain,D,142M,23.97,HPC
D6,num-control,D,160M,24.14,HPC
D7,astro-pt,D,671M,26.32,HPC
D8,msg-bt,D,266M,23.67,HPC
D9,citytemp,S,12M,9.43,TS
D10,wesad-chest,D,272M,13.85,TS
D11,solar-wind,S,424M,14.06,TS
D12,hdr-night,S,537M,9.03,OBS
D13,hdr-palermo,S,843M,9.34,OBS
D14,hst-wfc3-ir,S,24M,15.04,OBS
D15,hst-wfc3-uvis,S,109M,15.61,OBS
D16,acs-wht,S,225M,20.13,OBS
D17,spitzer-irac,S,165M,20.54,OBS
D18,g24-78-usb,S,1.3G,26.02,OBS
D19,jws-mirimage,S,169M,23.16,OBS
D20,tpcxBB-store,D,790M,16.73,DB
D21,tpcxBB-web,D,987M,17.64,DB
D22,tpcH-order,D,120M,23.4,DB
D23,tpcDS-catalog,S,173M,17.34,DB
D24,tpcDS-store,S,277M,15.17,DB
D25,tpcDS-web,S,86M,17.33,DB
D26,Llama [38],H,48G,4.88,ML
D27,bitcoin_f_f_tw,D,2.129993,11.391195,TS
D28,cms1_tw,D,1.76167,13.350709,TS
D29,cms9_tw,D,1.422529,7.333079,TS
D30,gov30_tw,D,1.347008,3.418913,TS
D31,gov40_tw,D,1.309226,1.230159,TS
D32,medicare1_tw,D,1.741656,13.628731,TS
D33,medicare9_tw,D,1.425268,7.486938,TS
D34,neon_bio_temp_c_tw,D,1.416523,10.695901,TS
D35,neon_pm10_dust_tw,D,1.500757,5.874703,TS
D36,nyc29_tw,D,3.005434,14.594199,TS
D37,poi_lat_tw,D,3.151327,15.833522,TS
D38,poi_lon_tw,D,3.196602,16.261003,TS
D39,stocks_de_tw,D,1.560572,11.543539,TS
D40,stocks_uk_tw,D,1.629977,12.187972,TS
D41,stocks_usa_c_tw,D,1.550088,10.249688,TS
"""
meta = pd.read_csv(StringIO(meta_txt))

def make_dsname(app, typ):
    base = str(app).replace('-', '_')
    if typ == 'S':
        return f"{base}_f32"
    elif typ == 'D':
        return f"{base}_f64"
    else:
        return base

meta["DatasetName"] = [make_dsname(a, t) for a, t in zip(meta["Application"], meta["Type"])]
mask_tw = meta["Application"].astype(str).str.endswith("_tw")
meta.loc[mask_tw, "DatasetName"] = meta.loc[mask_tw, "Application"].astype(str)

# -------------------- Helpers --------------------
def norm_ds(s: str) -> str:
    s = str(s).strip().replace("\\","/").lstrip("/")
    if "/" in s:
        s = s.split("/")[-1]
    for ext in (".csv",".tsv",".bin",".gz",".txt"):
        if s.lower().endswith(ext):
            s = s[:-len(ext)]
            break
    return s

# -------------------- Build long data from 'comb' --------------------
if "dataset" not in comb.columns:
    raise RuntimeError(f"{comb_path.name} missing required column: 'dataset'")

long_frames = []

# zstd
if "zstd" in comb.columns:
    sub = comb[["dataset","zstd"]].rename(columns={"dataset":"DatasetName","zstd":"CompressionRatio"}).copy()
    sub["tool"] = "zstd"
    long_frames.append(sub)

# TDT+zstd (hunt for variants)
tdt_candidates = [c for c in comb.columns if c.lower().replace("_","") in {"tdt+zstd","tdtzstd","tdtpluszstd"}]
if tdt_candidates:
    tc = tdt_candidates[0]
    sub = comb[["dataset", tc]].rename(columns={"dataset":"DatasetName", tc:"CompressionRatio"}).copy()
    sub["tool"] = "TDT+zstd"
    long_frames.append(sub)

# alp
if "alp" in comb.columns:
    sub = comb[["dataset","alp"]].rename(columns={"dataset":"DatasetName","alp":"CompressionRatio"}).copy()
    sub["tool"] = "alp"
    long_frames.append(sub)

# elf (prefer 'ElfCompressor' if present; else any 'elf' column)
elf_col = None
if "ElfCompressor" in comb.columns:
    elf_col = "ElfCompressor"
else:
    for c in comb.columns:
        if "elf" in c.lower():
            elf_col = c
            break
if elf_col:
    sub = comb[["dataset", elf_col]].rename(columns={"dataset":"DatasetName", elf_col:"CompressionRatio"}).copy()
    sub["tool"] = "elf"
    long_frames.append(sub)

tools_from_comb = pd.concat(long_frames, ignore_index=True) if long_frames else pd.DataFrame(columns=["DatasetName","CompressionRatio","tool"])
tools_from_comb["DatasetName"] = tools_from_comb["DatasetName"].map(norm_ds)

# -------------------- FPZIP long --------------------
fp_ds_col    = "Dataset" if "Dataset" in fp.columns else ("DatasetName" if "DatasetName" in fp.columns else None)
fp_ratio_col = "FPZIP_Ratio" if "FPZIP_Ratio" in fp.columns else ("CompressionRatio" if "CompressionRatio" in fp.columns else None)
if fp_ds_col is None or fp_ratio_col is None:
    raise RuntimeError(f"{fp_path.name} missing dataset/ratio columns (looked for 'Dataset'/'DatasetName' and 'FPZIP_Ratio'/'CompressionRatio').")

fp_long = fp[[fp_ds_col, fp_ratio_col]].rename(columns={fp_ds_col:"DatasetName", fp_ratio_col:"CompressionRatio"}).copy()
fp_long["DatasetName"] = fp_long["DatasetName"].map(norm_ds)
fp_long["tool"] = "fpzip"

# -------------------- Overlap (datasets present in BOTH files) --------------------
comb_ds = set(tools_from_comb["DatasetName"].dropna().unique())
fp_ds   = set(fp_long["DatasetName"].dropna().unique())
both_ds = sorted(comb_ds & fp_ds)

print(f"[INFO] datasets in comb: {len(comb_ds)}")
print(f"[INFO] datasets in fp  : {len(fp_ds)}")
print(f"[INFO] datasets in BOTH: {len(both_ds)}")
for name in both_ds:
    print("  -", name)

both_out = out_dir / "datasets_in_both.csv"
pd.Series(both_ds, name="DatasetName").to_csv(both_out, index=False)
print(f"[INFO] wrote: {both_out}")

# -------------------- Combine all tools, then keep meta ∩ overlap --------------------
tools_long = pd.concat([tools_from_comb, fp_long], ignore_index=True)
tools_long["DatasetName"] = tools_long["DatasetName"].map(norm_ds)

want_meta = set(meta["DatasetName"].tolist())
want_both = set(both_ds)
tools_long = tools_long[tools_long["DatasetName"].isin(want_meta & want_both)].copy()

# Merge Entropy for sorting
tools_long = tools_long.merge(meta[["DatasetName","Entropy"]], on="DatasetName", how="left")

# -------------------- Moving average per tool (sorted by Entropy) --------------------
window = 10  # 10-point MA
ma_frames = []
for tool, grp in tools_long.groupby("tool"):
    g = grp.dropna(subset=["Entropy", "CompressionRatio"]).sort_values("Entropy").reset_index(drop=True)
    if len(g) == 0:
        continue
    g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
    g["Entropy_Sorted"] = g["Entropy"]
    g["tool"] = tool
    ma_frames.append(g)

ma_df = pd.concat(ma_frames, ignore_index=True) if ma_frames else pd.DataFrame(columns=["tool","Entropy_Sorted","MA"])
#
# # -------------------- Plot --------------------
# plt.figure(figsize=(7.6, 4.0))
# for tool, grp in ma_df.groupby("tool"):
#     plt.plot(grp["Entropy_Sorted"], grp["MA"], linewidth=2, label=tool)
# plt.yscale("log")
# plt.xlabel("Entropy")
# plt.ylabel(f"Compression ratio ({window}-pt MA)")
# plt.legend(loc="upper right")
# plt.tight_layout()
#
# out_pdf = out_dir / "entropy_mavg_selected_tools.pdf"
# out_jpg = out_dir / "entropy_mavg_selected_tools.jpg"
# plt.savefig(out_pdf, format="pdf")
# plt.savefig(out_jpg, format="jpg")
# plt.close()
#
# # -------------------- Save long data used --------------------
# out_data = out_dir / "plot_data_selected_tools.csv"
# tools_long.to_csv(out_data, index=False)
#
# print("[OK]", out_pdf.as_posix(), out_jpg.as_posix(), out_data.as_posix())
# print("[OK] Tools included:", sorted(tools_long["tool"].dropna().unique()))
#!/usr/bin/env python3
import pandas as pd
import numpy as np
from io import StringIO
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import os
import sys

# -------------------- Paths --------------------
comb_path = Path("/home/jamalids/Documents/Sep 6/combine_all.csv")
fp_path   = Path("/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all.csv")
out_dir   = Path("/home/jamalids/Documents/Sep 6/plot")
out_dir.mkdir(parents=True, exist_ok=True)

# -------------------- Load inputs --------------------
try:
    comb = pd.read_csv(comb_path, sep=None, engine="python")
except Exception as e:
    print(f"[ERROR] Failed to read {comb_path}: {e}", file=sys.stderr)
    raise

try:
    fp   = pd.read_csv(fp_path, sep=None, engine="python")
except Exception as e:
    print(f"[ERROR] Failed to read {fp_path}: {e}", file=sys.stderr)
    raise

# -------------------- Build meta from your D1..D41 list --------------------
meta_txt = """ID,Application,Type,Size,Entropy,Domain
D1,astro-mhd,D,548M,0.97,HPC
D2,rsim,S,94M,18.5,HPC
D3,turbulence,S,67M,23.73,HPC
D4,wave,S,537M,25.27,HPC
D5,num-brain,D,142M,23.97,HPC
D6,num-control,D,160M,24.14,HPC
D7,astro-pt,D,671M,26.32,HPC
D8,msg-bt,D,266M,23.67,HPC
D9,citytemp,S,12M,9.43,TS
D10,wesad-chest,D,272M,13.85,TS
D11,solar-wind,S,424M,14.06,TS
D12,hdr-night,S,537M,9.03,OBS
D13,hdr-palermo,S,843M,9.34,OBS
D14,hst-wfc3-ir,S,24M,15.04,OBS
D15,hst-wfc3-uvis,S,109M,15.61,OBS
D16,acs-wht,S,225M,20.13,OBS
D17,spitzer-irac,S,165M,20.54,OBS
D18,g24-78-usb,S,1.3G,26.02,OBS
D19,jws-mirimage,S,169M,23.16,OBS
D20,tpcxBB-store,D,790M,16.73,DB
D21,tpcxBB-web,D,987M,17.64,DB
D22,tpcH-order,D,120M,23.4,DB
D23,tpcDS-catalog,S,173M,17.34,DB
D24,tpcDS-store,S,277M,15.17,DB
D25,tpcDS-web,S,86M,17.33,DB
D26,Llama [38],H,48G,4.88,ML
D27,bitcoin_f_f_tw,D,2.129993,11.391195,TS
D28,cms1_tw,D,1.76167,13.350709,TS
D29,cms9_tw,D,1.422529,7.333079,TS
D30,gov30_tw,D,1.347008,3.418913,TS
D31,gov40_tw,D,1.309226,1.230159,TS
D32,medicare1_tw,D,1.741656,13.628731,TS
D33,medicare9_tw,D,1.425268,7.486938,TS
D34,neon_bio_temp_c_tw,D,1.416523,10.695901,TS
D35,neon_pm10_dust_tw,D,1.500757,5.874703,TS
D36,nyc29_tw,D,3.005434,14.594199,TS
D37,poi_lat_tw,D,3.151327,15.833522,TS
D38,poi_lon_tw,D,3.196602,16.261003,TS
D39,stocks_de_tw,D,1.560572,11.543539,TS
D40,stocks_uk_tw,D,1.629977,12.187972,TS
D41,stocks_usa_c_tw,D,1.550088,10.249688,TS
"""
meta = pd.read_csv(StringIO(meta_txt))

def make_dsname(app, typ):
    base = str(app).replace('-', '_')
    if typ == 'S':
        return f"{base}_f32"
    elif typ == 'D':
        return f"{base}_f64"
    else:
        return base

meta["DatasetName"] = [make_dsname(a, t) for a, t in zip(meta["Application"], meta["Type"])]
mask_tw = meta["Application"].astype(str).str.endswith("_tw")
meta.loc[mask_tw, "DatasetName"] = meta.loc[mask_tw, "Application"].astype(str)

# -------------------- Helpers --------------------
def norm_ds(s: str) -> str:
    s = str(s).strip().replace("\\","/").lstrip("/")
    if "/" in s:
        s = s.split("/")[-1]
    for ext in (".csv",".tsv",".bin",".gz",".txt"):
        if s.lower().endswith(ext):
            s = s[:-len(ext)]
            break
    return s

# -------------------- Build long data from 'comb' --------------------
if "dataset" not in comb.columns:
    raise RuntimeError(f"{comb_path.name} missing required column: 'dataset'")

long_frames = []

# zstd
if "zstd" in comb.columns:
    sub = comb[["dataset","zstd"]].rename(columns={"dataset":"DatasetName","zstd":"CompressionRatio"}).copy()
    sub["tool"] = "zstd"
    long_frames.append(sub)

# TDT+zstd (hunt for variants)
tdt_candidates = [c for c in comb.columns if c.lower().replace("_","") in {"tdt+zstd","tdtzstd","tdtpluszstd"}]
if tdt_candidates:
    tc = tdt_candidates[0]
    sub = comb[["dataset", tc]].rename(columns={"dataset":"DatasetName", tc:"CompressionRatio"}).copy()
    sub["tool"] = "TDT+zstd"
    long_frames.append(sub)

# alp
if "alp" in comb.columns:
    sub = comb[["dataset","alp"]].rename(columns={"dataset":"DatasetName","alp":"CompressionRatio"}).copy()
    sub["tool"] = "alp"
    long_frames.append(sub)

# elf (prefer 'ElfCompressor' if present; else any 'elf' column)
elf_col = None
if "ElfCompressor" in comb.columns:
    elf_col = "ElfCompressor"
else:
    for c in comb.columns:
        if "elf" in c.lower():
            elf_col = c
            break
if elf_col:
    sub = comb[["dataset", elf_col]].rename(columns={"dataset":"DatasetName", elf_col:"CompressionRatio"}).copy()
    sub["tool"] = "elf"
    long_frames.append(sub)

tools_from_comb = pd.concat(long_frames, ignore_index=True) if long_frames else pd.DataFrame(columns=["DatasetName","CompressionRatio","tool"])
tools_from_comb["DatasetName"] = tools_from_comb["DatasetName"].map(norm_ds)

# -------------------- FPZIP long --------------------
fp_ds_col    = "Dataset" if "Dataset" in fp.columns else ("DatasetName" if "DatasetName" in fp.columns else None)
fp_ratio_col = "FPZIP_Ratio" if "FPZIP_Ratio" in fp.columns else ("CompressionRatio" if "CompressionRatio" in fp.columns else None)
if fp_ds_col is None or fp_ratio_col is None:
    raise RuntimeError(f"{fp_path.name} missing dataset/ratio columns (looked for 'Dataset'/'DatasetName' and 'FPZIP_Ratio'/'CompressionRatio').")

fp_long = fp[[fp_ds_col, fp_ratio_col]].rename(columns={fp_ds_col:"DatasetName", fp_ratio_col:"CompressionRatio"}).copy()
fp_long["DatasetName"] = fp_long["DatasetName"].map(norm_ds)
fp_long["tool"] = "fpzip"

# -------------------- Overlap (datasets present in BOTH files) --------------------
comb_ds = set(tools_from_comb["DatasetName"].dropna().unique())
fp_ds   = set(fp_long["DatasetName"].dropna().unique())
both_ds = sorted(comb_ds & fp_ds)

print(f"[INFO] datasets in comb: {len(comb_ds)}")
print(f"[INFO] datasets in fp  : {len(fp_ds)}")
print(f"[INFO] datasets in BOTH: {len(both_ds)}")
for name in both_ds:
    print("  -", name)

both_out = out_dir / "datasets_in_both.csv"
pd.Series(both_ds, name="DatasetName").to_csv(both_out, index=False)
print(f"[INFO] wrote: {both_out}")

# -------------------- Combine all tools, then keep meta ∩ overlap --------------------
tools_long = pd.concat([tools_from_comb, fp_long], ignore_index=True)
tools_long["DatasetName"] = tools_long["DatasetName"].map(norm_ds)

want_meta = set(meta["DatasetName"].tolist())
want_both = set(both_ds)
tools_long = tools_long[tools_long["DatasetName"].isin(want_meta & want_both)].copy()

# Merge Entropy for sorting
tools_long = tools_long.merge(meta[["DatasetName","Entropy"]], on="DatasetName", how="left")

# -------------------- Moving average per tool (sorted by Entropy) --------------------
window = 10  # 10-point MA
ma_frames = []
for tool, grp in tools_long.groupby("tool"):
    g = grp.dropna(subset=["Entropy", "CompressionRatio"]).sort_values("Entropy").reset_index(drop=True)
    if len(g) == 0:
        continue
    g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
    g["Entropy_Sorted"] = g["Entropy"]
    g["tool"] = tool
    ma_frames.append(g)

ma_df = pd.concat(ma_frames, ignore_index=True) if ma_frames else pd.DataFrame(columns=["tool","Entropy_Sorted","MA"])

# ---------- Color helpers & palette ----------
def lighten_hex(hex_color: str, amount: float = 0.40) -> str:
    """Lighten color by mixing with white; amount in [0,1]."""
    r, g, b = mcolors.to_rgb(hex_color)
    r = r + (1.0 - r) * amount
    g = g + (1.0 - g) * amount
    b = b + (1.0 - b) * amount
    return mcolors.to_hex((r, g, b), keep_alpha=False)

BASE_BLUE   = "#1f77b4"                    # TDT+Zstd
_ZSTD_LIGHT = lighten_hex(BASE_BLUE, 0.40) # Zstd (lighter shade)

def pretty_label(raw: str) -> str:
    r = str(raw).strip()
    low = r.lower()
    if low == "tdt+zstd": return "TDT+Zstd"
    if low == "zstd":     return "Zstd"
    if low == "alp":      return "ALP"
    if low == "elf":      return "ELF"
    if low == "chimpn":   return "ChimpN"
    if low == "gorilla":  return "Gorilla"
    if low == "chimp":    return "Chimp"
    if low == "fpzip":    return "fpzip"
    return r

base_colors = {
    "TDT+Zstd": BASE_BLUE,
    "Zstd":     _ZSTD_LIGHT,
    "ALP":      "#ff7f0e",
    "ELF":      "#2ca02c",
    "ChimpN":   "#9467bd",
    "Gorilla":  "#d62728",
    "Chimp":    "#e377c2",
    "fpzip":    "#e377c2",
    "ELF on ChimpN":  lighten_hex("#2ca02c", 0.25),
    "ELF on Gorilla": lighten_hex("#2ca02c", 0.40),
    "ELF on Chimp":   lighten_hex("#2ca02c", 0.55),
}
fallback_cycle = ["tab:blue","tab:orange","tab:green","tab:red","tab:purple",
                  "tab:brown","tab:pink","tab:gray","tab:olive","tab:cyan"]

def color_for(label: str) -> str:
    if label in base_colors:
        return base_colors[label]
    idx = abs(hash(label)) % len(fallback_cycle)
    return fallback_cycle[idx]

# -------------------- Plot --------------------
plt.figure(figsize=(7.6, 4.0))
for tool, grp in ma_df.groupby("tool"):
    lbl = pretty_label(tool)
    col = color_for(lbl)
    plt.plot(grp["Entropy_Sorted"], grp["MA"], linewidth=2, label=lbl, color=col)

plt.yscale("log")
plt.xlabel("Entropy")
plt.ylabel(f"Compression ratio ({window}-pt MA)")
plt.legend(loc="upper right")
plt.tight_layout()

out_pdf = out_dir / "entropy_mavg_selected_tools.pdf"
out_jpg = out_dir / "entropy_mavg_selected_tools.jpg"
plt.savefig(out_pdf, format="pdf")
plt.savefig(out_jpg, format="jpg")
plt.close()

# -------------------- Save long data used --------------------
out_data = out_dir / "plot_data_selected_tools.csv"
tools_long.to_csv(out_data, index=False)

print("[OK]", out_pdf.as_posix(), out_jpg.as_posix(), out_data.as_posix())
print("[OK] Tools included:", sorted(tools_long["tool"].dropna().unique()))
