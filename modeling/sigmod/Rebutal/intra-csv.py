import pandas as pd
import ast
import itertools as it

# --------------------------------------------------
# 1) Load CSV
# --------------------------------------------------
in_path = "/home/jamalids/Downloads/combine32.csv"
df = pd.read_csv(in_path)

df = df.rename(columns={
    "dataset name": "dataset",
    "decomposition": "decomp",
    "decomposed zstd compression ratio": "zstd",
})

# --------------------------------------------------
# 2) Parse decomposition -> tuple-of-tuples (hashable)
# --------------------------------------------------
def parse_decomposition(s):
    t = ast.literal_eval(s)
    # force tuple-of-tuples so we can compare / use as keys
    return tuple(tuple(cluster) for cluster in t)

df["decomp_parsed"] = df["decomp"].apply(parse_decomposition)

# --------------------------------------------------
# 3) Your chosen clustering_config per dataset
#    (cluster boundaries fixed, only inside-cluster permutes)
# --------------------------------------------------
chosen_configs = {
    "acs_wht_f32":       ((0, 1,), (2,), (3,)),
    "citytemp_f32":      ((0, 1,), (2,), (3,)),
    "hdr_night_f32":     ((0, 1,), (2,), (3,)),
    "hdr_palermo_f32":   ((0, 1,), (3,), (2,)),
    "hst_wfc3_ir_f32":   ((0, 1, 2,), (3,)),
    "hst_wfc3_uvis_f32": ((0, 1,), (2,), (3,)),
    "jw_mirimage_f32":   ((0, 1, 2,), (3,)),
    "num_control_f64":   ((0, 1, 2, 3, 4, 5,), (6,), (7,)),
    "rsim_f32":          ((0, 1, 2,), (3,)),
    "solar_wind_f32":    ((0, 1,), (2,), (3,)),
    "spitzer_irac_f32":  ((0, 1, 2,), (3,)),
    "tpcds_catalog_f32": ((1, 2,), (0,), (3,)),
    "tpcds_store_f32":   ((1, 2,), (0,), (3,)),
    "tpcds_web_f32":     ((1, 2,), (0,), (3,)),
    "tpch_lineitem_f32": ((0, 1, 3,), (2,)),
}

# Pre-split df by dataset for faster lookup
df_by_ds = {ds: sub.copy() for ds, sub in df.groupby("dataset")}

# --------------------------------------------------
# 4) Generate ALL intra-cluster permutations for each dataset
#    and join with zstd if it exists in the CSV
# --------------------------------------------------
rows = []

for ds, base_cfg in chosen_configs.items():
    # list of permutations for each cluster
    per_cluster_perms = [
        list(it.permutations(cluster)) for cluster in base_cfg
    ]
    # cartesian product over clusters => all intra-cluster configs
    for perm_combo in it.product(*per_cluster_perms):
        # perm_combo is a tuple of clusters (already in order)
        decomp_tuple = tuple(tuple(c) for c in perm_combo)

        # default: no measurement
        zstd_val = float("nan")

        # if this dataset exists in the CSV, try to find matching row(s)
        if ds in df_by_ds:
            sub = df_by_ds[ds]
            match = sub[sub["decomp_parsed"] == decomp_tuple]["zstd"]
            if not match.empty:
                # if multiple rows, keep max (you can change to .mean() etc.)
                zstd_val = match.max()

        rows.append({
            "dataset": ds,
            "intra_cluster_config": decomp_tuple,
            "zstd": zstd_val,
        })

# --------------------------------------------------
# 5) Build DataFrame and save to CSV
# --------------------------------------------------
out_df = pd.DataFrame(rows)

# (optional) sort for nicer view
out_df = out_df.sort_values(["dataset", "intra_cluster_config"])

out_path = "/home/jamalids/Downloads/intra_cluster_all_configs.csv"
out_df.to_csv(out_path, index=False)

print("Saved all intra-cluster configs to:", out_path)
print(out_df.head())
