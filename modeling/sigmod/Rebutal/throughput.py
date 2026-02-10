import pandas as pd
import numpy as np

# ─────────────────────────────────────────────
# 1. Paths to your files
# ─────────────────────────────────────────────
BASELINE_CSV = "/home/jamalids/Documents/Sep 6/all/all/comp/zstd.csv"  # old / baseline
NEW_CSV = "/home/jamalids/Documents/Sep 6/avx/max_compression_new1.csv"  # new configs

OUTPUT_ALL = "/home/jamalids/Documents/throughput_ratio_blocksize_diff_by_dataset_runtype.csv"
OUTPUT_BS_DIFF = "/home/jamalids/Documents/blocksize_mismatch_by_dataset_runtype.csv"
OUTPUT_MISSING = "/home/jamalids/Documents/pairs_missing_in_new.csv"
OUTPUT_EXTRA = "/home/jamalids/Documents/pairs_extra_in_new.csv"
OUTPUT_DS_DIFF = "/home/jamalids/Documents/dataset_name_set_diff.csv"
OUTPUT_GMEAN = "/home/jamalids/Documents/throughput_ratio_gmean_by_runtype.csv"

# ─────────────────────────────────────────────
# 2. Load data
# ─────────────────────────────────────────────
df_base = pd.read_csv(BASELINE_CSV)
df_new = pd.read_csv(NEW_CSV)

# Make sure the key columns exist
required_cols = [
    "DatasetName",
    "RunType",
    "CompressionRatio",
    "CompressionThroughput",
    "DecompressionThroughput",
    "BlockSize",
]
for c in required_cols:
    if c not in df_base.columns:
        raise ValueError(f"Column {c} missing from baseline CSV")
    if c not in df_new.columns:
        raise ValueError(f"Column {c} missing from new CSV")

# ─────────────────────────────────────────────
# 3. Check DatasetName + RunType alignment
# ─────────────────────────────────────────────
base_pairs = set(zip(df_base["DatasetName"], df_base["RunType"]))
new_pairs = set(zip(df_new["DatasetName"], df_new["RunType"]))

missing_in_new = base_pairs - new_pairs  # present in base, NOT in new
extra_in_new = new_pairs - base_pairs    # present in new, NOT in base

# Save (DatasetName, RunType) pairs that do not match
if missing_in_new:
    df_missing = pd.DataFrame(list(missing_in_new), columns=["DatasetName", "RunType"])
    df_missing.sort_values(["DatasetName", "RunType"], inplace=True)
    df_missing.to_csv(OUTPUT_MISSING, index=False)
else:
    df_missing = pd.DataFrame(columns=["DatasetName", "RunType"])

if extra_in_new:
    df_extra = pd.DataFrame(list(extra_in_new), columns=["DatasetName", "RunType"])
    df_extra.sort_values(["DatasetName", "RunType"], inplace=True)
    df_extra.to_csv(OUTPUT_EXTRA, index=False)
else:
    df_extra = pd.DataFrame(columns=["DatasetName", "RunType"])

# Also compare just DatasetName sets (ignoring RunType)
base_ds = set(df_base["DatasetName"])
new_ds = set(df_new["DatasetName"])

ds_missing_in_new = base_ds - new_ds
ds_extra_in_new = new_ds - base_ds

# Use Series so lengths may differ safely
if ds_missing_in_new or ds_extra_in_new:
    df_ds_diff = pd.DataFrame({
        "MissingInNew": pd.Series(sorted(ds_missing_in_new)) if ds_missing_in_new else pd.Series(dtype=object),
        "ExtraInNew":   pd.Series(sorted(ds_extra_in_new))   if ds_extra_in_new   else pd.Series(dtype=object),
    })
else:
    df_ds_diff = pd.DataFrame(columns=["MissingInNew", "ExtraInNew"])

df_ds_diff.to_csv(OUTPUT_DS_DIFF, index=False)

# ─────────────────────────────────────────────
# 4. Merge on DatasetName + RunType (baseline vs new)
# ─────────────────────────────────────────────
merged = df_base.merge(
    df_new,
    on=["DatasetName", "RunType"],
    suffixes=("_base", "_new")
)

# ─────────────────────────────────────────────
# 5. Compute differences & % change
# ─────────────────────────────────────────────

# --- Compression ratio ---
merged["RatioDiff"] = (
    merged["CompressionRatio_new"] - merged["CompressionRatio_base"]
)
merged["RatioPct"] = (
    100.0 * merged["RatioDiff"] / merged["CompressionRatio_base"]
)

# --- Compression throughput ---
merged["CompDiff"] = (
    merged["CompressionThroughput_new"] - merged["CompressionThroughput_base"]
)
merged["CompPct"] = (
    100.0 * merged["CompDiff"] / merged["CompressionThroughput_base"]
)

# --- Decompression throughput ---
merged["DecompDiff"] = (
    merged["DecompressionThroughput_new"] - merged["DecompressionThroughput_base"]
)
merged["DecompPct"] = (
    100.0 * merged["DecompDiff"] / merged["DecompressionThroughput_base"]
)

# --- Block size diff ---
merged["BlockSizeDiff"] = (
    merged["BlockSize_new"] - merged["BlockSize_base"]
)

# ─────────────────────────────────────────────
# 6. Keep the most important columns
# ─────────────────────────────────────────────
result = merged[[
    "DatasetName",
    "RunType",

    # Block size
    "BlockSize_base",
    "BlockSize_new",
    "BlockSizeDiff",

    # Compression ratio
    "CompressionRatio_base",
    "CompressionRatio_new",
    "RatioDiff",
    "RatioPct",

    # Compression throughput
    "CompressionThroughput_base",
    "CompressionThroughput_new",
    "CompDiff",
    "CompPct",

    # Decompression throughput
    "DecompressionThroughput_base",
    "DecompressionThroughput_new",
    "DecompDiff",
    "DecompPct",
]]

result = result.sort_values(["DatasetName", "RunType"])

# ─────────────────────────────────────────────
# 7. Save full table + only blocksize mismatches
# ─────────────────────────────────────────────
result.to_csv(OUTPUT_ALL, index=False)

bs_mismatch = result[result["BlockSizeDiff"] != 0]
bs_mismatch.to_csv(OUTPUT_BS_DIFF, index=False)

print("Saved full comparison to:", OUTPUT_ALL)
print("Saved blocksize mismatches to:", OUTPUT_BS_DIFF)
print("Saved (DatasetName, RunType) pairs missing in new to:", OUTPUT_MISSING)
print("Saved (DatasetName, RunType) pairs extra in new to:", OUTPUT_EXTRA)
print("Saved dataset name set diff to:", OUTPUT_DS_DIFF)

# ─────────────────────────────────────────────
# 8. Geometric means (baseline vs new) by RunType
# ─────────────────────────────────────────────
def gmean_pos(series: pd.Series) -> float:
    """Geometric mean over positive values only."""
    s = series[series > 0]
    if len(s) == 0:
        return np.nan
    return float(np.exp(np.log(s).mean()))

gmean_by_rt = merged.groupby("RunType").agg(
    CompressionRatio_base_gmean=(
        "CompressionRatio_base", gmean_pos
    ),
    CompressionRatio_new_gmean=(
        "CompressionRatio_new", gmean_pos
    ),
    CompressionThroughput_base_gmean=(
        "CompressionThroughput_base", gmean_pos
    ),
    CompressionThroughput_new_gmean=(
        "CompressionThroughput_new", gmean_pos
    ),
    DecompressionThroughput_base_gmean=(
        "DecompressionThroughput_base", gmean_pos
    ),
    DecompressionThroughput_new_gmean=(
        "DecompressionThroughput_new", gmean_pos
    ),
)

# Optional: speedup factors (new / base)
gmean_by_rt["CompThroughput_speedup_new_over_base"] = (
    gmean_by_rt["CompressionThroughput_new_gmean"]
    / gmean_by_rt["CompressionThroughput_base_gmean"]
)

gmean_by_rt["DecompThroughput_speedup_new_over_base"] = (
    gmean_by_rt["DecompressionThroughput_new_gmean"]
    / gmean_by_rt["DecompressionThroughput_base_gmean"]
)

gmean_by_rt["Ratio_improvement_new_over_base"] = (
    gmean_by_rt["CompressionRatio_new_gmean"]
    / gmean_by_rt["CompressionRatio_base_gmean"]
)

gmean_by_rt = gmean_by_rt.reset_index()
gmean_by_rt.to_csv(OUTPUT_GMEAN, index=False)
print("Saved gmean summary by RunType to:", OUTPUT_GMEAN)

# ── Console summary ──────────────────────────
if not missing_in_new and not extra_in_new:
    print("\n✓ DatasetName + RunType sets are identical in base and new.")
else:
    print("\n⚠ DatasetName + RunType sets differ:")
    if missing_in_new:
        print("  - Pairs present in BASE but missing in NEW:", len(missing_in_new))
    if extra_in_new:
        print("  - Pairs present in NEW but not in BASE:", len(extra_in_new))

if ds_missing_in_new or ds_extra_in_new:
    print("\n⚠ DatasetName sets differ (ignoring RunType). See:", OUTPUT_DS_DIFF)
else:
    print("\n✓ DatasetName sets (ignoring RunType) are identical.")

if bs_mismatch.empty:
    print("\n✓ All BlockSize values are equal between baseline and new for matching pairs.")
else:
    print("\n⚠ BlockSize differs for some (DatasetName, RunType). See:", OUTPUT_BS_DIFF)

print("\nGmean summary by RunType:")
print(gmean_by_rt.to_string(index=False))
