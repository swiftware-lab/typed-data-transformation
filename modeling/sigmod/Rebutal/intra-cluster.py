
import pandas as pd
import matplotlib.pyplot as plt
import ast

# --------------------------------------------------
# 1) Load CSV
# --------------------------------------------------
csv_path = "/home/jamalids/Downloads/combine32.csv"  # <- change if needed
df = pd.read_csv(csv_path)

# Rename columns to something easier to type
df = df.rename(columns={
    "dataset name": "dataset",
    "decomposition": "decomp",
    "decomposed zstd compression ratio": "zstd",
})

# --------------------------------------------------
# 2) Parse decomposition strings into Python tuples
# --------------------------------------------------
def parse_decomposition(s):
    return ast.literal_eval(s)

df["decomp_parsed"] = df["decomp"].apply(parse_decomposition)

# --------------------------------------------------
# 3) Your selected clustering_config for each dataset
#    (intra-cluster analysis keeps these clusters fixed)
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

# --------------------------------------------------
# 4) Helper to check "same clusters, same positions"
#    (only internal order inside each cluster may vary)
# --------------------------------------------------
def matches_intra_config(decomp, config):
    # same number of clusters
    if len(decomp) != len(config):
        return False
    # compare each cluster position-wise, ignoring order within cluster
    for d_cluster, cfg_cluster in zip(decomp, config):
        if sorted(d_cluster) != sorted(cfg_cluster):
            return False
    return True

# --------------------------------------------------
# 5) Compute intra-cluster ordering effect per dataset
# --------------------------------------------------
rows = []

for ds, cfg in chosen_configs.items():
    sub = df[df["dataset"] == ds]
    mask = sub["decomp_parsed"].apply(lambda d: matches_intra_config(d, cfg))
    sub_cfg = sub[mask]

    if len(sub_cfg) > 1:
        max_r = sub_cfg["zstd"].max()
        min_r = sub_cfg["zstd"].min()
        rel = (max_r - min_r) / max_r * 100 if max_r > 0 else 0.0
    else:
        # Only one configuration found -> no intra-cluster variation visible
        rel = 0.0

    rows.append((ds, rel, len(sub_cfg)))

intra_df = pd.DataFrame(rows,
                        columns=["dataset", "rel_intra_effect", "num_configs"])

print(intra_df)

# --------------------------------------------------
# 6) Plot: Max Δ from intra-cluster order only
# --------------------------------------------------
datasets = intra_df["dataset"].tolist()
values = intra_df["rel_intra_effect"].tolist()

plt.figure(figsize=(8, 4.2))
plt.bar(datasets, values)
plt.xticks(rotation=60, ha="right")
plt.ylabel("Max Δ from intra-cluster order only (%)")
plt.xlabel("Dataset")
plt.title("Intra-cluster Ordering Effect (Float32)")
plt.tight_layout()

out_path = "/home/jamalids/Downloads/intra_cluster_effect.png"
plt.savefig(out_path)
print("Saved plot to:", out_path)
