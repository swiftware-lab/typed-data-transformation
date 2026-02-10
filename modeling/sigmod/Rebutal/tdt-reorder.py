import pandas as pd
import ast

# -----------------------------
# 1. Load your big CSV
# -----------------------------
in_path = "/home/jamalids/Documents/all-config-cluster/logs-zstd/result/combine.csv"
df = pd.read_csv(in_path)

# -----------------------------
# 2. Helper functions
# -----------------------------
def parse_decomposition(s: str):
    """
    Parse strings like '((1,0,2,), (3,), )'
    into: ((1, 0, 2), (3,))
    """
    return tuple(tuple(int(x) for x in inner) for inner in ast.literal_eval(s))


def config_ordered_sets_from_1based(clusters_1b):
    """
    From 1-based config like [[1,2],[3],[4]] build the ordered sequence
    of sets in 0-based indices:

      [[1,2],[3],[4]]  ->  [ {0,1}, {2}, {3} ]
    """
    return [frozenset(i - 1 for i in cl) for cl in clusters_1b]


def format_1based_string(clusters_1b):
    """
    Pretty string like '{{1,2}, {3}, {4}}'
    from [[1,2],[3],[4]].
    """
    parts = []
    for cl in clusters_1b:
        parts.append("{" + ",".join(str(i) for i in cl) + "}")
    return "{" + ", ".join(parts) + "}"


# -----------------------------
# 3. Your chosen configs (1-based)
# -----------------------------
configs_1based = {
    "acs_wht_f32":        [[1,2], [3], [4]],
    "astro_mhd_f64":      [[1,3,4], [5], [2], [6], [7], [8]],
    "astro_pt_f64":       [[4,5], [1,2,3], [6], [7], [8]],
    "citytemp_f32":       [[1,2], [3], [4]],
    "cms1_tw":            [[1,2,3,4,5,6,7], [8]],
    "cms9_tw":            [[1,2,3,4,5,6,8], [7]],
    "gov30_tw":           [[6,7], [1,2,3,4,5,8]],
    "hdr_night_f32":      [[1,2], [3], [4]],
    "hdr_palermo_f32":    [[1,2], [3], [4]],
    "hst_wfc3_ir_f32":    [[1,2,3], [4]],
    "hst_wfc3_uvis_f32":  [[1,2], [3], [4]],
    "jw_mirimage_f32":    [[1,2,3], [4]],
    "msg_bt_f64":         [[2,3], [1], [4], [5], [6], [7], [8]],
    "num_brain_f64":      [[2,5], [1,3,4], [6], [7], [8]],
    "num_control_f64":    [[1,2], [3,6], [4], [5], [7], [8]],
    "poi_lat_tw":         [[1,2,3,4,5,6], [7], [8]],
    "poi_lon_tw":         [[1,2,3,4,5,6,7], [8]],
    "rsim_f32":           [[1,2,3], [4]],
    "solar_wind_f32":     [[1,2], [3], [4]],
    "spitzer_irac_f32":   [[1,2,3], [4]],
    "tpcds_catalog_f32":  [[2,3], [1], [4]],
    "tpcds_store_f32":    [[2,3], [1], [4]],
    "tpcds_web_f32":      [[2,3], [1], [4]],
    "tpch_order_f64":     [[5], [6], [1,2,3,4], [7], [8]],
    "tpcxbb_store_f64":   [[6,7], [1,2,3,4,5], [8]],
    "tpcxbb_web_f64":     [[6,7], [1,2,3,4,5], [8]],
    "turbulence_f32":     [[1,2], [3], [4]],
    "wave_f32":           [[1,2], [3], [4]],
    "wesad_chest_f64":    [[2,3], [4], [8], [1], [5], [7], [6]],
}

# Convert configs to ordered sequences of sets (0-based)
target_ordered_sets = {
    ds: config_ordered_sets_from_1based(cfg)
    for ds, cfg in configs_1based.items()
}

# Pretty strings for output column
config_strings = {
    ds: format_1based_string(cfg)
    for ds, cfg in configs_1based.items()
}

# -----------------------------
# 4. Filter rows (ONLY exact config, no permutations between clusters)
# -----------------------------
def row_matches_exact(row):
    ds = row["dataset name"]
    if ds not in target_ordered_sets:
        return False

    try:
        groups = parse_decomposition(row["decomposition"])
    except Exception:
        return False

    # Row as ordered list of sets (0-based)
    row_sets_ordered = [frozenset(g) for g in groups]

    # Exact config means:
    #   - same number of clusters
    #   - same sets in the same positions
    return row_sets_ordered == target_ordered_sets[ds]

mask = df.apply(row_matches_exact, axis=1)
filtered = df[mask].copy()

# add the ConvertedClusterConfig column (your primary config in 1-based form)
filtered["ConvertedClusterConfig"] = filtered["dataset name"].map(config_strings)

# -----------------------------
# 5. Save to new CSV
# -----------------------------
out_path = "/home/jamalids/Documents/filtered_rows_exact_config11.csv"
filtered.to_csv(out_path, index=False)

print("Saved filtered rows to:", out_path)
print("Total matching rows:", len(filtered))

print("\nMatches per dataset:")
print(filtered["dataset name"].value_counts().sort_index())
