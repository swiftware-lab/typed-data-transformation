# # import pandas as pd
# # import matplotlib.pyplot as plt
# # import matplotlib as mpl
# #
# # # ── SIGMOD-style figure setup ─────────────────────────────────────
# # mpl.rcParams.update({
# #     "text.usetex": False,
# #     "font.family": "serif",
# #     "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
# #     "font.size": 8,          # base font
# #     "axes.labelsize": 8,
# #     "xtick.labelsize": 8,
# #     "ytick.labelsize": 8,
# #     "legend.fontsize": 7,
# #     "pdf.fonttype": 42,      # TrueType fonts in PDF
# #     "ps.fonttype": 42,
# # })
# #
# # # ── Load data ─────────────────────────────────────────────────────
# # df = pd.read_csv(
# #   "/home/jamalids/Documents/Sep 6/all1.csv"
# # )
# #
# # # Frequency of each configuration over ALL datasets
# # freq = df["ConvertedClusterConfig"].value_counts()
# #
# # # Short labels: Cluster 1, Cluster 2, ...
# # short_labels = [f"Cluster {i+1}" for i in range(len(freq))]
# # full_configs = list(freq.index)
# # sizes = freq.values
# #
# # # ── Build a unique color per slice ────────────────────────────────
# # # You can switch 'tab20' to 'viridis', 'plasma', etc. if you prefer.
# # cmap = plt.get_cmap("tab20")  # good for discrete categories
# # n = len(sizes)
# # colors = [cmap(i / max(1, n-1)) for i in range(n)]
# #
# # # ── Plot (single-column SIGMOD figure) ────────────────────────────
# # plt.figure(figsize=(4.3, 4.8))
# #
# # # Only show percentages inside the pie; names go to legend
# # wedges, texts, autotexts = plt.pie(
# #     sizes,
# #     labels=None,                # no labels on slices (clean)
# #     autopct="%1.1f%%",
# #     startangle=90,
# #     counterclock=False,
# #     pctdistance=0.75,
# #     textprops={"fontsize": 6},
# #     colors=colors               # <<< enforce unique-ish colors
# # )
# #
# # plt.axis("equal")  # Make the pie circular
# #
# # # Legend: Cluster i → actual configuration string
# # legend_labels = [
# #     f"{short_labels[i]}: {full_configs[i]}"
# #     for i in range(len(freq))
# # ]
# #
# # plt.legend(
# #     wedges,
# #     legend_labels,
# #     title="Configurations",
# #     loc="upper center",
# #     bbox_to_anchor=(0.5, -0.15),  # below the plot
# #     ncol=2,
# #     frameon=False,
# # )
# #
# # plt.tight_layout(rect=[0, 0.05, 1, 1])
# #
# # out_base = "/home/jamalids/Documents/Sep 6/all1"
# # plt.savefig(out_base + ".pdf", bbox_inches="tight")
# # plt.savefig(out_base + ".png", dpi=300, bbox_inches="tight")
# #
# # plt.close()
# import pandas as pd
# import matplotlib.pyplot as plt
# import matplotlib as mpl
#
# # ── SIGMOD-style figure setup ─────────────────────────────────────
# mpl.rcParams.update({
#     "text.usetex": False,
#     "font.family": "serif",
#     "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
#     "font.size": 12,
#     "axes.labelsize": 12,
#     "xtick.labelsize": 12,
#     "ytick.labelsize": 14,
#     "legend.fontsize": 10,
#     "pdf.fonttype": 42,
#     "ps.fonttype": 42,
# })
#
# # ── Load data ─────────────────────────────────────────────────────
# df = pd.read_csv("/home/jamalids/Documents/Sep 6/all1.csv")
#
# freq = df["ConvertedClusterConfig"].value_counts()
# short_labels = [f"Cluster {i+1}" for i in range(len(freq))]
# full_configs = list(freq.index)
# sizes = freq.values
#
# cmap = plt.get_cmap("tab20")
# n = len(sizes)
# colors = [cmap(i / max(1, n - 1)) for i in range(n)]
#
# # ── Plot (single-column SIGMOD figure) ────────────────────────────
# fig, ax = plt.subplots(figsize=(4.3, 4.8))
#
# wedges, texts, autotexts = ax.pie(
#     sizes,
#     labels=None,
#     autopct="%1.1f%%",
#     startangle=90,
#     counterclock=False,
#     pctdistance=0.85,
#     textprops={"fontsize": 8},
#     colors=colors,
# )
# ax.axis("equal")
#
# legend_labels = [f"{short_labels[i]}: {full_configs[i]}" for i in range(len(freq))]
#
# # Put legend to the right, no extra bottom whitespace
# ax.legend(
#     wedges,
#     legend_labels,
#     title="Configurations",
#     loc="center left",
#     bbox_to_anchor=(1.02, 0.5),   # right side, vertically centered
#     frameon=False,
# )
#
# # Reserve space on the right for the legend
# fig.subplots_adjust(right=0.72)
#
# out_base = "/home/jamalids/Documents/Sep 6/all1"
# fig.savefig(out_base + ".pdf", bbox_inches="tight")
# fig.savefig(out_base + ".png", dpi=300, bbox_inches="tight")
# plt.close(fig)
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl

mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 10,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 14,
    "legend.fontsize": 10,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

df = pd.read_csv("/home/jamalids/Documents/Sep6-1/all-new.csv")

freq = df["ConvertedClusterConfig"].value_counts()
short_labels = [f"Cluster {i+1}" for i in range(len(freq))]
full_configs = list(freq.index)
sizes = freq.values

cmap = plt.get_cmap("tab20")
n = len(sizes)
colors = [cmap(i / max(1, n - 1)) for i in range(n)]

fig, ax = plt.subplots(figsize=(3.3, 3.8))

wedges, texts, autotexts = ax.pie(
    sizes,
    labels=None,
    autopct="%1.1f%%",
    startangle=90,
    counterclock=False,
    pctdistance=0.85,
    textprops={"fontsize": 6},
    colors=colors,
    radius=2,                 # <<< bigger pie
)
ax.axis("equal")

legend_labels = [f"{short_labels[i]}: {full_configs[i]}" for i in range(len(freq))]

ax.legend(
    wedges,
    legend_labels,
    title="Configurations",
    loc="center left",
    bbox_to_anchor=(1.18, 0.5),   # <<< move legend farther right
    frameon=False,
)

fig.subplots_adjust(right=0.86)   # <<< reserve less space; pie grows

out_base = "/home/jamalids/Documents/Sep6-1/all2"
fig.savefig(out_base + ".pdf", bbox_inches="tight")
fig.savefig(out_base + ".png", dpi=300, bbox_inches="tight")
plt.close(fig)
