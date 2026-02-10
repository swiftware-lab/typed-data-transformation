# import pandas as pd
# import matplotlib.pyplot as plt
#
# # Load file
# df = pd.read_csv("/home/jamalids/Documents/logs/hst_wfc3_ir_f32_reorderd.csv")
#
# # Compute min/max reordered values and TDT per dataset
# summary = df.groupby("dataset name").agg(
#     min_reordered=("Reordered-ratio", "min"),
#     max_reordered=("Reordered-ratio", "max"),
#     #tdt=("TDT-ratio", "first")   # TDT is constant per dataset
# ).reset_index()
#
# # Plot
# plt.figure(figsize=(12,6))
#
# x = range(len(summary))
#
# plt.scatter(x, summary["min_reordered"], label="Min Inter-Cluster", marker="o")
# plt.scatter(x, summary["max_reordered"], label="Max Inter-Cluster", marker="s")
# #plt.scatter(x, summary["tdt"], label="TDT", marker="^")
#
# plt.xticks(x, summary["dataset name"], rotation=45, ha='right')
# plt.ylabel("Compression Ratio")
# plt.title("TDT vs Min/Max Inter-Cluster Permutations")
# plt.legend()
# plt.grid(axis='y', linestyle='--', alpha=0.4)
#
# plt.tight_layout()
# plt.savefig("/home/jamalids/Documents/logs/hst_wfc3_ir_f32.jpg")
# # Compute summary
# summary = df.groupby("dataset name").agg(
#     min_reordered=("Reordered-ratio", "min"),
#     max_reordered=("Reordered-ratio", "max"),
#     tdt=("TDT-ratio", "first")
# ).reset_index()
#
# # Compute percent variation
# summary["percent_variation"] = (
#     (summary["max_reordered"] - summary["min_reordered"])
#     #/ summary["tdt"] * 100
# )
#
# # Plot
# plt.figure(figsize=(12,6))
# plt.bar(summary["dataset name"], summary["percent_variation"], color="steelblue")
#
# plt.xticks(rotation=45, ha='right')
# plt.ylabel("Inter-Cluster Variation (%)")
# plt.title("Inter-Cluster Order Effect on Compression Ratio (Percent Variation)")
# plt.grid(axis='y', linestyle='--', alpha=0.4)
# plt.tight_layout()
# plt.savefig("/home/jamalids/Documents/logs/variation.jpg")
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl

# ── SIGMOD-style figure setup (only style, legend unchanged) ───────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 7,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# Load file
df = pd.read_csv("/home/jamalids/Documents/logs/hst_wfc3_ir_f32_reorderd.csv")

# Compute min/max reordered values and TDT per dataset
summary = df.groupby("dataset name").agg(
    min_reordered=("Reordered-ratio", "min"),
    max_reordered=("Reordered-ratio", "max"),
    # TDT is constant per dataset
    # if you want it in the first plot, keep this line:
    tdt=("TDT-ratio", "first")
).reset_index()

# (optional) sort for nicer x-axis
summary = summary.sort_values("dataset name").reset_index(drop=True)

# ── Plot 1: Min / Max (and optional TDT) ───────────────────────────
plt.figure(figsize=(3.4, 2.2))   # SIGMOD-friendly small figure

x = range(len(summary))

plt.scatter(x, summary["min_reordered"],
            label="Min Inter-Cluster", marker="o", s=12)
plt.scatter(x, summary["max_reordered"],
            label="Max Inter-Cluster", marker="s", s=12)

# If you want TDT in the same plot, uncomment:
# plt.scatter(x, summary["tdt"], label="TDT", marker="^", s=14)

plt.xticks(x, summary["dataset name"], rotation=45, ha='right')
plt.ylabel("Compression Ratio")
#plt.title("TDT vs Min/Max Inter-Cluster Permutations", pad=4)
plt.legend()  # legend text unchanged
plt.grid(axis='y', linestyle='--', alpha=0.4, linewidth=0.4)

plt.tight_layout()
plt.savefig("/home/jamalids/Documents/logs/hst_wfc3_ir_f32.pdf",
            dpi=300, bbox_inches="tight")

# ── Compute summary again (if needed) ───────────────────────────────
summary = df.groupby("dataset name").agg(
    min_reordered=("Reordered-ratio", "min"),
    max_reordered=("Reordered-ratio", "max"),
    tdt=("TDT-ratio", "first")
).reset_index()

summary = summary.sort_values("dataset name").reset_index(drop=True)

# Define variation (here: relative to TDT, in %)
summary["percent_variation"] = (
    (summary["max_reordered"] - summary["min_reordered"])
    / summary["tdt"] * 100.0
)

# ── Plot 2: Inter-cluster variation (%) ────────────────────────────
plt.figure(figsize=(3.4, 2.2))

plt.bar(summary["dataset name"], summary["percent_variation"])
plt.xticks(rotation=45, ha='right')
plt.ylabel("Inter-Cluster Variation (%)")
plt.title("Inter-Cluster Order Effect on Compression Ratio", pad=4)
plt.grid(axis='y', linestyle='--', alpha=0.4, linewidth=0.4)

plt.tight_layout()
plt.savefig("/home/jamalids/Documents/logs/variation.jpg",
            dpi=300, bbox_inches="tight")
