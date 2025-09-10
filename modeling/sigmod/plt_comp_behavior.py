import pandas as pd
import numpy as np
from io import StringIO
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# ---------- Load inputs ----------
comb = pd.read_csv("/home/jamalids/Documents/Sep 6/combine_all.csv", sep=None, engine="python")
fp   = pd.read_csv("/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all.csv", sep=None, engine="python")
#extra = pd.read_csv("/mnt/data/5a549783-3ea1-4874-b5f3-2b0a75016204.csv", sep=None, engine="python")

# ---------- Build meta from your D1..D41 list ----------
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

# Compute DatasetName key from meta
def make_dsname(app, typ):
    # Replace '-' with '_'
    base = str(app).replace('-', '_')
    if typ == 'S':
        return f"{base}_f32"
    elif typ == 'D':
        return f"{base}_f64"
    else:
        # For 'H' etc, leave as base (no numeric suffix)
        return base

meta["DatasetName"] = [make_dsname(a, t) for a, t in zip(meta["Application"], meta["Type"])]
# TW rows should not get _f64; override to plain names where app already ends with _tw
mask_tw = meta["Application"].astype(str).str.endswith("_tw")
meta.loc[mask_tw, "DatasetName"] = meta.loc[mask_tw, "Application"].astype(str)

# ---------- Build tool-long data ----------
def norm_ds(s: str) -> str:
    s = str(s).strip().replace("\\","/").lstrip("/")
    if "/" in s: s = s.split("/")[-1]
    for ext in (".csv",".tsv",".bin",".gz",".txt"):
        if s.lower().endswith(ext):
            s = s[:-len(ext)]
            break
    return s

# combine_all: zstd, tdt+zstd, alp, elf (ElfCompressor column)
required_cols = ["dataset"]
for rc in required_cols:
    if rc not in comb.columns:
        raise RuntimeError(f"combine_all.csv missing required column: {rc}")

long_frames = []

if "zstd" in comb.columns:
    sub = comb[["dataset","zstd"]].rename(columns={"dataset":"DatasetName","zstd":"CompressionRatio"}).copy()
    sub["tool"] = "zstd"
    long_frames.append(sub)

# tdt+zstd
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

# elf: use ElfCompressor if present, else best available elf-like column
elf_col = None
if "ElfCompressor" in comb.columns:
    elf_col = "ElfCompressor"
else:
    # pick any column containing 'elf' (case-insensitive)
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

# fpzip
fp_ds_col = "Dataset" if "Dataset" in fp.columns else "DatasetName"
fp_ratio_col = "FPZIP_Ratio" if "FPZIP_Ratio" in fp.columns else "CompressionRatio"
fp_long = fp[[fp_ds_col, fp_ratio_col]].rename(columns={fp_ds_col:"DatasetName", fp_ratio_col:"CompressionRatio"}).copy()
fp_long["DatasetName"] = fp_long["DatasetName"].map(norm_ds)
fp_long["tool"] = "fpzip"

tools_long = pd.concat([tools_from_comb, fp_long], ignore_index=True)

# ---------- Keep only datasets in meta D1..D41 ----------
want = set(meta["DatasetName"].tolist())
tools_long = tools_long[tools_long["DatasetName"].isin(want)].copy()

# Merge Entropy for sorting
tools_long = tools_long.merge(meta[["DatasetName","Entropy"]], on="DatasetName", how="left")

# ---------- Compute 5-pt moving average per tool (sorted by Entropy) ----------
window = 5
ma_frames = []
for tool, grp in tools_long.groupby("tool"):
    g = grp.dropna(subset=["Entropy"]).sort_values("Entropy").reset_index(drop=True)
    g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
    g["Entropy_Sorted"] = g["Entropy"]
    g["tool"] = tool
    ma_frames.append(g)
ma_df = pd.concat(ma_frames, ignore_index=True) if ma_frames else pd.DataFrame(columns=["tool","Entropy_Sorted","MA"])

# ---------- Plot (matplotlib only, no custom colors) ----------
plt.figure(figsize=(7.2, 3.6))
for tool, grp in ma_df.groupby("tool"):
    plt.plot(grp["Entropy_Sorted"], grp["MA"], linewidth=2, label=tool)

plt.xlabel("Entropy")
plt.ylabel("log(Compression ratio (5-pt MA))")
plt.yscale("log")
plt.legend(loc="upper right")
plt.tight_layout()
out_pdf = Path("/home/jamalids/Documents/Sep 6/plot/entropy_5pt_selected_tools.pdf")
out_jpg = Path("/home/jamalids/Documents/Sep 6/plot/entropy_5pt_selected_tools.jpg")
plt.savefig(out_pdf, format="pdf")
plt.savefig(out_jpg , format="jpg")
plt.close()

# Also save the long data used (for transparency)
out_data = Path("/home/jamalids/Documents/Sep 6/plot/plot_data_selected_tools.csv")
tools_long.to_csv(out_data, index=False)

(out_pdf.as_posix(), out_data.as_posix(), sorted(tools_long["tool"].unique()))
