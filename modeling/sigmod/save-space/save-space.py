# %%writefile /mnt/data/savings_pipeline.py
import re
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

META_PATH = Path("/home/jamalids/Documents/Sep 6/map_id.csv")
RESULTS_PATH = Path("/home/jamalids/Documents/Sep 6/combine_all.csv")
OUT_PER_DATASET = Path("/home/jamalids/Documents/Sep 6/storage_savings_per_dataset.csv")
OUT_TOTALS = Path("/home/jamalids/Documents/Sep 6/storage_savings_totals.csv")
FIG_TOTALS = Path("/home/jamalids/Documents/Sep 6/plot_total_savings.png")
FIG_PER_DATASET = Path("/home/jamalids/Documents/Sep 6/plot_per_dataset_top10.png")

# -------------------------------
# Helpers
# -------------------------------
def size_to_mb(size_str: str) -> float:
    s = str(size_str).strip().upper()
    if s.endswith("M"):
        return float(s[:-1])
    if s.endswith("G"):
        return float(s[:-1]) * 1024.0
    if s.endswith("K"):
        return float(s[:-1]) / 1024.0
    return float(s)  # assume already MB

def norm_key(name: str) -> str:
    """
    Normalize dataset names so metadata 'Application' and results 'dataset' can join.
    - Lowercase
    - Replace non-alnum with underscore
    - Drop trailing fp dtype tokens (f32/f64)
    """
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).lower()).strip("_")
    parts = [p for p in s.split("_") if p]
    # drop trailing dtype if present
    if parts and parts[-1] in {"f32", "f64"}:
        parts = parts[:-1]
    return "_".join(parts)

def compute_savings(df):
    """
    From merged df with SizeMB and compression ratio columns,
    compute compressed size and saved MB for each compressor.
    """
    compressors = [c for c in df.columns
                   if c not in {"dataset","Application","ID","Type","Size","Entropy","Domain","SizeMB","norm_name_x","norm_name_y"}
                   and not c.endswith("_CompressedMB")
                   and not c.endswith("_SavedMB")]
    # The list above will still include metadata fields if they share names;
    # We'll restrict to known compressors that appear in the results file:
    known = [
        "zstd","tdt+zstd","alp","fpzip","ElfOnChimpNCompressor","ChimpNCompressor",
        "GorillaCompressorOS","ElfCompressor","ChimpCompressor",
        "ElfOnGorillaCompressorOS","ElfOnChimpCompressor"
    ]
    compressors = [c for c in known if c in df.columns]
    for comp in compressors:
        cr = pd.to_numeric(df[comp], errors="coerce")
        comp_size = df["SizeMB"] / cr
        df[f"{comp}_CompressedMB"] = comp_size
        df[f"{comp}_SavedMB"] = df["SizeMB"] - comp_size
    return df, compressors

# -------------------------------
# Load data
# -------------------------------
df_meta = pd.read_csv(META_PATH)
df_res = pd.read_csv(RESULTS_PATH)

# Parse sizes and create join keys
df_meta["SizeMB"] = df_meta["Size"].apply(size_to_mb)
df_meta["norm_name"] = df_meta["Application"].apply(norm_key)
df_res["norm_name"] = df_res["dataset"].apply(norm_key)

# Merge
dfm = pd.merge(df_res, df_meta, on="norm_name", how="inner", suffixes=("_res","_meta"))

# Compute savings
dfm, compressors = compute_savings(dfm)

# Save per-dataset savings (only the key columns + savings)
base_cols = ["dataset","Application","Domain","SizeMB"]
save_cols = []
for comp in compressors:
    save_cols.extend([f"{comp}_CompressedMB", f"{comp}_SavedMB"])
per_dataset = dfm[base_cols + save_cols].copy()
per_dataset.to_csv(OUT_PER_DATASET, index=False)

# Compute totals per compressor
# totals = []
# for comp in compressors:
#     saved = pd.to_numeric(dfm[f"{comp}_SavedMB"], errors="coerce").sum()
#     compd = pd.to_numeric(dfm[f"{comp}_CompressedMB"], errors="coerce").sum()
#     orig = pd.to_numeric(dfm["SizeMB"], errors="coerce").sum()
#     totals.append({"compressor": comp, "total_original_MB": orig, "total_compressed_MB": compd, "total_saved_MB": saved})
# totals_df = pd.DataFrame(totals)
# totals_df.to_csv(OUT_TOTALS, index=False)
# Compute totals per compressor  (FAIR: only where that compressor is present)
totals = []
for comp in compressors:
    cr = pd.to_numeric(dfm.get(comp), errors="coerce")
    mask = cr.notna() & (cr > 0)  # rows where this compressor actually has a measured CR

    orig  = pd.to_numeric(dfm.loc[mask, "SizeMB"], errors="coerce").sum()
    compd = pd.to_numeric(dfm.loc[mask, f"{comp}_CompressedMB"], errors="coerce").sum()
    saved = pd.to_numeric(dfm.loc[mask, f"{comp}_SavedMB"], errors="coerce").sum()

    totals.append({
        "compressor": comp,
        "total_original_MB": orig,
        "total_compressed_MB": compd,
        "total_saved_MB": saved
    })

totals_df = pd.DataFrame(totals)
totals_df.to_csv(OUT_TOTALS, index=False)

# Plots
plt.figure(figsize=(10,6))
plt.bar(totals_df["compressor"], totals_df["total_saved_MB"])
plt.ylabel("Total Storage Saved (MB)")
plt.title("Total Storage Saved by Compressor Across All Datasets")
plt.xticks(rotation=45, ha="right")
plt.tight_layout()
plt.savefig(FIG_TOTALS)
plt.close()

# Per-dataset stacked (Top 10 by SizeMB)
top10 = per_dataset.sort_values("SizeMB", ascending=False).head(10)
plt.figure(figsize=(12,7))
bottom = None
for comp in compressors:
    vals = pd.to_numeric(top10[f"{comp}_SavedMB"], errors="coerce")
    if bottom is None:
        plt.bar(top10["dataset"], vals, label=comp)
        bottom = vals.copy()
    else:
        plt.bar(top10["dataset"], vals, label=comp, bottom=0)  # not cumulative sum; we want overlapping bars
plt.ylabel("Storage Saved (MB)")
plt.title("Per-Dataset Storage Savings (Top 10 Largest Datasets)")
plt.xticks(rotation=60, ha="right")
plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
plt.tight_layout()
plt.savefig(FIG_PER_DATASET)
plt.close()

print("WROTE:", OUT_PER_DATASET, OUT_TOTALS, FIG_TOTALS, FIG_PER_DATASET)
