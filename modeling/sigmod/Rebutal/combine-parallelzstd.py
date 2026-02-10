import pandas as pd
import numpy as np

# ─────────────────────────────────────────────
# 1. Paths
# ─────────────────────────────────────────────
BASELINE_CSV = "/home/jamalids/Documents/Sep 6/all/all/comp/zstd.csv"
NEW_CSV      = "/home/jamalids/Documents/Sep 6/avx/max_compression_new1.csv"

OUTPUT_COMBINED = "/home/jamalids/Documents/zstd_with_standard_parallel_from_new.csv"
OUTPUT_GMEAN    = "/home/jamalids/Documents/zstd_baseline_gmean_by_runtype.csv"

# ─────────────────────────────────────────────
# 2. Load data
# ─────────────────────────────────────────────
df_base = pd.read_csv(BASELINE_CSV)
df_new  = pd.read_csv(NEW_CSV)

# ─────────────────────────────────────────────
# 3. Select rows from NEW with RunType = "Standard(Non-blocking)"
# ─────────────────────────────────────────────
mask_std = df_new["RunType"] == "Standard(Non-blocking)"
df_std_from_new = df_new[mask_std].copy()

print(f"Rows in NEW with RunType='Standard(Non-blocking)': {len(df_std_from_new)}")

# ─────────────────────────────────────────────
# 4. Rename their RunType to "Standard-parallel(Non-blocking)"
# ─────────────────────────────────────────────
df_std_from_new["RunType"] = "Standard-parallel(Non-blocking)"

# ─────────────────────────────────────────────
# 5. Append these rows to the BASE file
# ─────────────────────────────────────────────
df_combined = pd.concat([df_base, df_std_from_new], ignore_index=True)

# Optional: sort for nicer view
if "DatasetName" in df_combined.columns:
    df_combined = df_combined.sort_values(["DatasetName", "RunType"])

# ─────────────────────────────────────────────
# 6. Save combined CSV
# ─────────────────────────────────────────────
df_combined.to_csv(OUTPUT_COMBINED, index=False)
print("Saved combined CSV to:", OUTPUT_COMBINED)

# ─────────────────────────────────────────────
# 7. Geometric mean by RunType (baseline-style metrics)
# ─────────────────────────────────────────────
def gmean_pos(series: pd.Series) -> float:
    """Geometric mean over positive values only."""
    s = series[series > 0]
    if len(s) == 0:
        return np.nan
    return float(np.exp(np.log(s).mean()))

# Check required columns exist
for c in ["RunType", "CompressionRatio", "CompressionThroughput", "DecompressionThroughput"]:
    if c not in df_combined.columns:
        raise ValueError(f"Column {c} missing from combined CSV")

gmean_by_rt = df_combined.groupby("RunType").agg(
    CompressionRatio_gmean            = ("CompressionRatio", gmean_pos),
    CompressionThroughput_gmean       = ("CompressionThroughput", gmean_pos),
    DecompressionThroughput_gmean     = ("DecompressionThroughput", gmean_pos),
).reset_index()

gmean_by_rt.to_csv(OUTPUT_GMEAN, index=False)
print("Saved baseline gmean by RunType to:", OUTPUT_GMEAN)

print("\nGmean by RunType:")
print(gmean_by_rt.to_string(index=False))


# ─────────────────────────────────────────────
# 1. Paths
# ─────────────────────────────────────────────
BASELINE_CSV = "/home/jamalids/Documents/Sep 6/all/all/comp/zstd.csv"
NEW_CSV      = "/home/jamalids/Documents/Sep 6/avx/max_compression_new.csv"

OUTPUT_COMBINED = "/home/jamalids/Documents/zstd_with_standard_parallel_from_new.csv"

# ─────────────────────────────────────────────
# 2. Load data
# ─────────────────────────────────────────────
df_base = pd.read_csv(BASELINE_CSV)
df_new  = pd.read_csv(NEW_CSV)

# ─────────────────────────────────────────────
# 3. Select rows from NEW with RunType = "Standard(Non-blocking)"
# ─────────────────────────────────────────────
mask_std = df_new["RunType"] == "Standard(Non-blocking)"
df_std_from_new = df_new[mask_std].copy()

print(f"Rows in NEW with RunType='Standard(Non-blocking)': {len(df_std_from_new)}")

# ─────────────────────────────────────────────
# 4. Rename their RunType to "Standard-parallel(Non-blocking)"
# ─────────────────────────────────────────────
df_std_from_new["RunType"] = "Standard-parallel(Non-blocking)"

# ─────────────────────────────────────────────
# 5. Append these rows to the BASE file
# ─────────────────────────────────────────────
df_combined = pd.concat([df_base, df_std_from_new], ignore_index=True)

# Optional: sort for nicer view
if "DatasetName" in df_combined.columns:
    df_combined = df_combined.sort_values(["DatasetName", "RunType"])

# ─────────────────────────────────────────────
# 6. Save
# ─────────────────────────────────────────────
df_combined.to_csv(OUTPUT_COMBINED, index=False)
print("Saved combined CSV to:", OUTPUT_COMBINED)
####################################################### ─────────────────────────────────────────────
# 7. Geometric mean by RunType (baseline-style metrics)
# ─────────────────────────────────────────────
def gmean_pos(series: pd.Series) -> float:
    """Geometric mean over positive values only."""
    s = series[series > 0]
    if len(s) == 0:
        return np.nan
    return float(np.exp(np.log(s).mean()))

# Check required columns exist
for c in ["RunType", "CompressionRatio", "CompressionThroughput", "DecompressionThroughput"]:
    if c not in df_combined.columns:
        raise ValueError(f"Column {c} missing from combined CSV")

gmean_by_rt = df_combined.groupby("RunType").agg(
    CompressionRatio_gmean            = ("CompressionRatio", gmean_pos),
    CompressionThroughput_gmean       = ("CompressionThroughput", gmean_pos),
    DecompressionThroughput_gmean     = ("DecompressionThroughput", gmean_pos),
).reset_index()

gmean_by_rt.to_csv(OUTPUT_GMEAN, index=False)
print("Saved baseline gmean by RunType to:", OUTPUT_GMEAN)

print("\nGmean by RunType:")
print(gmean_by_rt.to_string(index=False))