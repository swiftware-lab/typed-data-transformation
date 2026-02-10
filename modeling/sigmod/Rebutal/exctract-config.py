#
# # import pandas as pd
# # import ast
# #
# # # -----------------------------
# # # 1. Load your big CSV
# # # -----------------------------
# # in_path = "/home/jamalids/Documents/all-config-cluster/logs-zstd/result/combine.csv"
# # df = pd.read_csv(in_path)
# #
# # # -----------------------------
# # # 2. Helper functions
# # # -----------------------------
# # def parse_decomposition(s: str):
# #     """
# #     Parse strings like '((1,0,2,), (3,), )'
# #     into: ((1, 0, 2), (3,))
# #     """
# #     return tuple(tuple(int(x) for x in inner) for inner in ast.literal_eval(s))
# #
# #
# # def clustering_id_from_string(s: str):
# #     """
# #     Order-invariant ID for a decomposition (for rows, 0-based indices):
# #
# #       - sort indices inside each cluster  (so (1,0,2) == (2,1,0))
# #       - ignore order between clusters     (so ((1,0,2),(3,)) == ((3,),(1,0,2)))
# #
# #     Works for ALL datasets, ANY cluster pattern.
# #
# #     Returns: frozenset of frozensets, e.g. {{0,1,2}, {3}}
# #     """
# #     groups = parse_decomposition(s)
# #     groups_sorted_inside = [tuple(sorted(g)) for g in groups]
# #     return frozenset(frozenset(g) for g in groups_sorted_inside)
# #
# #
# # def clustering_id_from_1based(clusters_1b):
# #     """
# #     Order-invariant ID for your target config (1-based indices).
# #
# #     Example cfg_1b: [[1,2,3], [4]]
# #     -> frozenset({frozenset({0,1,2}), frozenset({3})})
# #     """
# #     return frozenset(
# #         frozenset(i - 1 for i in cluster)  # 1-based -> 0-based
# #         for cluster in clusters_1b
# #     )
# #
# #
# # def format_1based_string(clusters_1b):
# #     """
# #     Pretty string like '{{1,2}, {3}, {4}}'
# #     from [[1,2],[3],[4]].
# #     """
# #     parts = []
# #     for cl in clusters_1b:
# #         parts.append("{" + ",".join(str(i) for i in cl) + "}")
# #     return "{" + ", ".join(parts) + "}"
# #
# #
# # # -----------------------------
# # # 3. Your chosen configs (1-based)
# # # -----------------------------
# # configs_1based = {
# #     "acs_wht_f32":        [[1,2], [3], [4]],
# #     "astro_mhd_f64":      [[1,3,4], [5], [2], [6], [7], [8]],
# #     "astro_pt_f64":       [[4,5], [1,2,3], [6], [7], [8]],
# #     "citytemp_f32":       [[1,2], [3], [4]],
# #     "cms1_tw":            [[1,2,3,4,5,6,7], [8]],
# #     "cms9_tw":            [[1,2,3,4,5,6,8], [7]],
# #     "gov30_tw":           [[6,7], [1,2,3,4,5,8]],
# #     "hdr_night_f32":      [[1,2], [3], [4]],
# #     "hdr_palermo_f32":    [[1,2], [3], [4]],
# #     "hst_wfc3_ir_f32":    [[1,2,3], [4]],
# #     "hst_wfc3_uvis_f32":  [[1,2], [3], [4]],
# #     "jw_mirimage_f32":    [[1,2,3], [4]],
# #     "msg_bt_f64":         [[2,3], [1], [4], [5], [6], [7], [8]],
# #     "num_brain_f64":      [[2,5], [1,3,4], [6], [7], [8]],
# #     "num_control_f64":    [[1,2], [3,6], [4], [5], [7], [8]],
# #     "poi_lat_tw":         [[1,2,3,4,5,6], [7], [8]],
# #     "poi_lon_tw":         [[1,2,3,4,5,6,7], [8]],
# #     "rsim_f32":           [[1,2,3], [4]],
# #     "solar_wind_f32":     [[1,2], [3], [4]],
# #     "spitzer_irac_f32":   [[1,2,3], [4]],
# #     "tpcds_catalog_f32":  [[2,3], [1], [4]],
# #     "tpcds_store_f32":    [[2,3], [1], [4]],
# #     "tpcds_web_f32":      [[2,3], [1], [4]],
# #     "tpch_order_f64":     [[5], [6], [1,2,3,4], [7], [8]],
# #     "tpcxbb_store_f64":   [[6,7], [1,2,3,4,5], [8]],
# #     "tpcxbb_web_f64":     [[6,7], [1,2,3,4,5], [8]],
# #     "turbulence_f32":     [[1,2], [3], [4]],
# #     "wave_f32":           [[1,2], [3], [4]],
# #     "wesad_chest_f64":    [[2,3], [4], [8], [1], [5], [7], [6]],
# # }
# #
# # # Convert configs to order-invariant signatures
# # target_signatures = {
# #     ds: clustering_id_from_1based(cfg)
# #     for ds, cfg in configs_1based.items()
# # }
# #
# # # Pretty strings for output column
# # config_strings = {
# #     ds: format_1based_string(cfg)
# #     for ds, cfg in configs_1based.items()
# # }
# #
# # # -----------------------------
# # # 4. Filter rows (ALL datasets, ALL permutations)
# # # -----------------------------
# # def row_matches(row):
# #     ds = row["dataset name"]
# #     if ds not in target_signatures:
# #         return False
# #     row_sig = clustering_id_from_string(row["decomposition"])
# #     return row_sig == target_signatures[ds]
# #
# # mask = df.apply(row_matches, axis=1)
# # filtered = df[mask].copy()
# #
# # # add the ConvertedClusterConfig column
# # filtered["ConvertedClusterConfig"] = filtered["dataset name"].map(config_strings)
# #
# # # -----------------------------
# # # 5. Save to new CSV
# # # -----------------------------
# # out_path = "/home/jamalids/Documents/filtered_rows_by_config.csv"
# # filtered.to_csv(out_path, index=False)
# #
# # print("Saved filtered rows to:", out_path)
# # print("Total matching rows:", len(filtered))
# #
# # # --- summary: how many matches per dataset? ---
# # print("\nMatches per dataset:")
# # print(filtered["dataset name"].value_counts().sort_index())
# #
# # # --- show which configs had ZERO matches in the CSV ---
# # missing = [ds for ds in configs_1based.keys()
# #            if ds not in filtered["dataset name"].unique()]
# # if missing:
# #     print("\nConfigs with 0 matching rows in combine.csv:")
# #     for ds in missing:
# #         print("  -", ds)
# # else:
# #     print("\nEvery config had at least one matching row.")
# import pandas as pd
# import ast
#
# # -----------------------------
# # 1. Load your big CSV
# # -----------------------------
# in_path = "/home/jamalids/Documents/all-config-cluster/logs-zstd/result/combine.csv"
# df = pd.read_csv(in_path)
#
# # -----------------------------
# # 2. Helper functions
# # -----------------------------
# def parse_decomposition(s: str):
#     """
#     Parse strings like '((1,0,), (2,), (3,),)'
#     into: ((1, 0), (2,), (3,))
#     """
#     return tuple(tuple(int(x) for x in inner) for inner in ast.literal_eval(s))
#
#
# def config_struct_from_1based(clusters_1b):
#     """
#     From 1-based config like [[1,2],[3],[4]] build:
#
#     - ordered_sets: [frozenset({0,1}), frozenset({2}), frozenset({3})]
#       (cluster order is preserved)
#
#     - multiset: frozenset({frozenset({0,1}), frozenset({2}), frozenset({3})})
#       (order between clusters is ignored)
#     """
#     ordered_sets = [frozenset(i - 1 for i in cl) for cl in clusters_1b]
#     multiset = frozenset(ordered_sets)
#     return ordered_sets, multiset
#
#
# def format_1based_string(clusters_1b):
#     """
#     Pretty string like '{{1,2}, {3}, {4}}' from [[1,2],[3],[4]].
#     """
#     parts = []
#     for cl in clusters_1b:
#         parts.append("{" + ",".join(str(i) for i in cl) + "}")
#     return "{" + ", ".join(parts) + "}"
#
#
# # -----------------------------
# # 3. Your chosen configs (1-based)
# # -----------------------------
# configs_1based = {
#     "acs_wht_f32":        [[1,2], [3], [4]],
#     "astro_mhd_f64":      [[1,3,4], [5], [2], [6], [7], [8]],
#     "astro_pt_f64":       [[4,5], [1,2,3], [6], [7], [8]],
#     "citytemp_f32":       [[1,2], [3], [4]],
#     "cms1_tw":            [[1,2,3,4,5,6,7], [8]],
#     "cms9_tw":            [[1,2,3,4,5,6,8], [7]],
#     "gov30_tw":           [[6,7], [1,2,3,4,5,8]],
#     "hdr_night_f32":      [[1,2], [3], [4]],
#     "hdr_palermo_f32":    [[1,2], [3], [4]],
#     "hst_wfc3_ir_f32":    [[1,2,3], [4]],
#     "hst_wfc3_uvis_f32":  [[1,2], [3], [4]],
#     "jw_mirimage_f32":    [[1,2,3], [4]],
#     "msg_bt_f64":         [[2,3], [1], [4], [5], [6], [7], [8]],
#     "num_brain_f64":      [[2,5], [1,3,4], [6], [7], [8]],
#     "num_control_f64":    [[1,2], [3,6], [4], [5], [7], [8]],
#     "poi_lat_tw":         [[1,2,3,4,5,6], [7], [8]],
#     "poi_lon_tw":         [[1,2,3,4,5,6,7], [8]],
#     "rsim_f32":           [[1,2,3], [4]],
#     "solar_wind_f32":     [[1,2], [3], [4]],
#     "spitzer_irac_f32":   [[1,2,3], [4]],
#     "tpcds_catalog_f32":  [[2,3], [1], [4]],
#     "tpcds_store_f32":    [[2,3], [1], [4]],
#     "tpcds_web_f32":      [[2,3], [1], [4]],
#     "tpch_order_f64":     [[5], [6], [1,2,3,4], [7], [8]],
#     "tpcxbb_store_f64":   [[6,7], [1,2,3,4,5], [8]],
#     "tpcxbb_web_f64":     [[6,7], [1,2,3,4,5], [8]],
#     "turbulence_f32":     [[1,2], [3], [4]],
#     "wave_f32":           [[1,2], [3], [4]],
#     "wesad_chest_f64":    [[2,3], [4], [8], [1], [5], [7], [6]],
# }
#
# # Precompute structures for each dataset
# cfg_ordered = {}   # dataset -> list of frozenset, order matters
# cfg_multiset = {}  # dataset -> frozenset of frozensets, order ignored
# config_strings = {}  # dataset -> pretty string
#
# for ds, cfg in configs_1based.items():
#     ordered_sets, multiset = config_struct_from_1based(cfg)
#     cfg_ordered[ds] = ordered_sets
#     cfg_multiset[ds] = multiset
#     config_strings[ds] = format_1based_string(cfg)
#
#
# # -----------------------------
# # 4. Classify each row:
# #    - "intra": only permutations inside clusters (order between clusters same)
# #    - "inter": permutations between clusters (cluster order differs)
# #    (both require same cluster multiset as config)
# # -----------------------------
# def classify_row(row):
#     ds = row["dataset name"]
#     if ds not in cfg_multiset:
#         return None  # no reference config
#
#     try:
#         groups = parse_decomposition(row["decomposition"])
#     except Exception:
#         return None
#
#     # row as sets
#     row_sets_ordered = [frozenset(g) for g in groups]
#     row_multiset = frozenset(row_sets_ordered)
#
#     # must match config clustering (same groups, ignoring order)
#     if row_multiset != cfg_multiset[ds]:
#         return None
#
#     # compare order of clusters (as sets)
#     if row_sets_ordered == cfg_ordered[ds]:
#         # cluster order same as config  -> intra-cluster permutations only
#         return "intra"
#     else:
#         # at least one cluster moved position -> between-cluster permutation
#         return "inter"
#
#
# df["perm_type"] = df.apply(classify_row, axis=1)
#
# # Add pretty config string where applicable
# df["ConvertedClusterConfig"] = df["dataset name"].map(config_strings)
#
# # -----------------------------
# # 5. Split into two CSVs
# # -----------------------------
# df_intra = df[df["perm_type"] == "intra"].copy()
# df_inter = df[df["perm_type"] == "inter"].copy()
#
# out_intra = "/home/jamalids/Documents/permutation_inside_clusters.csv"
# out_inter = "/home/jamalids/Documents/permutation_between_clusters.csv"
#
# df_intra.to_csv(out_intra, index=False)
# df_inter.to_csv(out_inter, index=False)
#
# print("Saved intra-cluster permutations to:", out_intra, "rows:", len(df_intra))
# print("Saved inter-cluster permutations to:", out_inter, "rows:", len(df_inter))
#
# # Optional: quick per-dataset summary
# print("\nIntra-cluster counts per dataset:")
# print(df_intra["dataset name"].value_counts().sort_index())
#
# print("\nInter-cluster counts per dataset:")
# print(df_inter["dataset name"].value_counts().sort_index())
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
    Parse strings like '((1,0,), (2,), (3,),)'
    into: ((1, 0), (2,), (3,))
    """
    return tuple(tuple(int(x) for x in inner) for inner in ast.literal_eval(s))


def config_struct_from_1based(clusters_1b):
    """
    From 1-based config like [[1,2],[3],[4]] build:

    - ordered_sets: [frozenset({0,1}), frozenset({2}), frozenset({3})]
      (cluster order is preserved)

    - multiset: frozenset({frozenset({0,1}), frozenset({2}), frozenset({3})})
      (order between clusters is ignored)
    """
    ordered_sets = [frozenset(i - 1 for i in cl) for cl in clusters_1b]
    multiset = frozenset(ordered_sets)
    return ordered_sets, multiset


def format_1based_string(clusters_1b):
    """
    Pretty string like '{{1,2}, {3}, {4}}' from [[1,2],[3],[4]].
    """
    parts = []
    for cl in clusters_1b:
        parts.append("{" + ",".join(str(i) for i in cl) + "}")
    return "{" + ", ".join(parts) + "}"


def format_0based_tuple_string(clusters_1b):
    """
    String like '((0,1), (2,), (3,))' from 1-based [[1,2],[3],[4]].
    Useful to see primary config in 0-based indices.
    """
    clusters_0b = []
    for cl in clusters_1b:
        clusters_0b.append(tuple(i - 1 for i in cl))
    parts = []
    for cl in clusters_0b:
        inner = ",".join(str(i) for i in cl)
        parts.append(f"({inner},)")
    return "(" + ", ".join(parts) + ")"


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

# Precompute structures + primary config strings for each dataset
cfg_ordered = {}              # dataset -> list of frozenset, order matters
cfg_multiset = {}             # dataset -> frozenset of frozensets, order ignored
primary_1based_str = {}       # dataset -> primary config in 1-based string form
primary_0based_str = {}       # dataset -> primary config in 0-based tuple string

for ds, cfg in configs_1based.items():
    ordered_sets, multiset = config_struct_from_1based(cfg)
    cfg_ordered[ds] = ordered_sets
    cfg_multiset[ds] = multiset
    primary_1based_str[ds] = format_1based_string(cfg)
    primary_0based_str[ds] = format_0based_tuple_string(cfg)


# -----------------------------
# 4. Classify each row:
#    - "intra": only permutations inside clusters (cluster order same as config)
#    - "inter": permutations between clusters (cluster order differs)
#    (both require same cluster multiset as config)
# -----------------------------
def classify_row(row):
    ds = row["dataset name"]
    if ds not in cfg_multiset:
        return None  # no reference config

    try:
        groups = parse_decomposition(row["decomposition"])
    except Exception:
        return None

    # row as sets
    row_sets_ordered = [frozenset(g) for g in groups]
    row_multiset = frozenset(row_sets_ordered)

    # must match config clustering (same groups, ignoring order)
    if row_multiset != cfg_multiset[ds]:
        return None

    # compare order of clusters (as sets)
    if row_sets_ordered == cfg_ordered[ds]:
        # cluster order same as config -> intra-cluster permutations only
        return "intra"
    else:
        # at least one cluster moved position -> between-cluster permutation
        return "inter"


df["perm_type"] = df.apply(classify_row, axis=1)

# Add primary config columns (will be NaN for datasets not in configs_1based)
df["PrimaryConfig_1based"] = df["dataset name"].map(primary_1based_str)
df["PrimaryConfig_0based"] = df["dataset name"].map(primary_0based_str)

# -----------------------------
# 5. Split into two CSVs
# -----------------------------
df_intra = df[df["perm_type"] == "intra"].copy()
df_inter = df[df["perm_type"] == "inter"].copy()

out_intra = "/home/jamalids/Documents/permutation_inside_clusters.csv"
out_inter = "/home/jamalids/Documents/permutation_between_clusters.csv"

df_intra.to_csv(out_intra, index=False)
df_inter.to_csv(out_inter, index=False)

print("Saved intra-cluster permutations to:", out_intra, "rows:", len(df_intra))
print("Saved inter-cluster permutations to:", out_inter, "rows:", len(df_inter))

# Optional: quick per-dataset summary
print("\nIntra-cluster counts per dataset:")
print(df_intra["dataset name"].value_counts().sort_index())

print("\nInter-cluster counts per dataset:")
print(df_inter["dataset name"].value_counts().sort_index())
