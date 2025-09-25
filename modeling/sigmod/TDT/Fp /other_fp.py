
import os
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from scipy.stats import gmean, sem

# ── helper to load any CSV and tag it with tool + RunType ────────────────────
def load_tool(path, tool, dataset_col, ratio_col):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    df = pd.read_csv(path)
    df = df.rename(columns={dataset_col: "DatasetName",
                            ratio_col:    "CompressionRatio"})
    df["compression_tool"] = tool
    # normalise RunType names
    df["RunType"] = df["RunType"].replace({
        "Chunked_TDT_Parallel": "TDT",
        "Chunk-TDT_Parallel":   "TDT",
        "TDT_Chunk_Parallel":   "TDT",
        "Component":                  "TDT",
        "Whole":                      "standard",
        "Full":                       "standard",
        "Chunked_parallel":           "standard"
    })

    df = df[df["RunType"].isin(["standard", "TDT"])]
    return df[["DatasetName", "compression_tool", "RunType", "CompressionRatio"]]

# ── 1) Load each tool’s CSV ─────────────────────────────────────────────────
zstd   = load_tool("/home/jamalids/Documents/Sep 6/all/zstd.csv",    "zstd",   "DatasetName", "CompressionRatio")
lz4    = load_tool("/home/jamalids/Documents/Sep 6/all/lz4.csv",     "lz4",    "DatasetName", "CompressionRatio")
snappy = load_tool("/home/jamalids/Documents/Sep 6/all/snappy.csv",  "snappy", "DatasetName", "CompressionRatio")
bzip   = load_tool("/home/jamalids/Documents/Sep 6/all/bzip.csv",    "bzip",   "DatasetName", "CompressionRatio")
#nvcomp = load_tool("/home/jamalids/Documents/Sep 6/all/nvcomp.csv",  "nvCOMP", "DatasetName", "CompressionRatio")
zlib   = load_tool("/home/jamalids/Documents/Sep 6/all/zlib.csv",    "zlib",   "DatasetName", "CompressionRatio")

# fpzip only has "standard"
fpzip = pd.read_csv("/home/jamalids/Documents/Sep 6/combine_fp.csv")
fpzip = fpzip.rename(columns={"dataset": "DatasetName",
                              "Elf": "CompressionRatio"})
fpzip["compression_tool"] = "Elf"
fpzip["RunType"]          = "standard"
fpzip = fpzip[["DatasetName", "compression_tool", "RunType", "CompressionRatio"]]


# ── 2) Keep only datasets that exist in fpzip (baseline fairness) ───────────
baseline = set(fpzip["DatasetName"])          # fpzip has these datasets
all_dfs  = [               # filter every other tool to that same set
    fpzip,
    zstd   [zstd   ["DatasetName"].isin(baseline)],
    lz4    [lz4    ["DatasetName"].isin(baseline)],
    snappy [snappy ["DatasetName"].isin(baseline)],
    bzip   [bzip   ["DatasetName"].isin(baseline)],
   # nvcomp [nvcomp ["DatasetName"].isin(baseline)],
    zlib   [zlib   ["DatasetName"].isin(baseline)],
]


# ── 3) Build wide table, compute CRI = (TDT+tool) / fpzip ───────────────────
df_long = pd.concat(all_dfs, ignore_index=True)
df_long["col_key"] = df_long.apply(
    lambda r: f"TDT+{r.compression_tool}" if r.RunType == "TDT"
              else r.compression_tool,
    axis=1
)

wide = (df_long
        .pivot_table(index="DatasetName",
                     columns="col_key",
                     values="CompressionRatio")
        .dropna(subset=["Elf"])                 # need fpzip baseline
)

# one CRI column per TDT variant
cri_cols = {}
for col in wide.columns:
    if col.startswith("TDT+"):
        tool = col.replace("TDT+", "")
        cri_cols[f"TDT+{tool} / Elf"] = wide[col] / wide["Elf"]

cri = pd.DataFrame(cri_cols, index=wide.index)    # rows = datasets

# ── 3b) Aggregate: geometric mean (+SEM) across datasets ────────────────────
labels, means, errs = [], [], []
for col in cri.columns:
    vals = cri[col].dropna()
    labels.append(col)          # already “TDT+tool / fpzip”
    means.append(gmean(vals))
    errs.append(sem(vals))

# ── 4) Plot (VLDB style) ────────────────────────────────────────────────────
import matplotlib as mpl
sns.set_style("ticks")

# ── VLDB-style rcParams ─────────────────────────────────────────────────────
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times",
                   "DejaVu Serif"],
    "font.size": 14,
    "axes.labelsize": 14,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,      # embed TrueType, not Type 3
    "ps.fonttype": 42,
})

PINK = "#004D4D"#elf
#PINK = "#d62728"#"Gorilla"
#PINK= "#CC7722" #chimp128
#PINK="#FFE5B4"#9966CC #chimp
colors = [PINK] * len(means)

fig, ax = plt.subplots(figsize=(6.8, 3.8))   # a bit smaller for 1-column width
y_pos = range(len(labels))

bars = ax.barh(
    y_pos, means, xerr=errs, height=0.48,
    color=colors, capsize=3.0, alpha=0.88
)

ax.set_yticks(y_pos)
ax.set_yticklabels(labels)
ax.set_xlabel(
    r"CRI $=\frac{\mathrm{TDT\,(geometric\ mean)}}{\mathrm{fpzip\,(geometric\ mean)}}$"
)



ax.axvline(1.0, ls="--", lw=0.8, color="black")
ax.set_xlim(0, max(means) * 1.15)
sns.despine(left=True, bottom=False)

# annotate each bar
for bar, m in zip(bars, means):
    ax.text(bar.get_width() + 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{m:.2f}",
            va="center", ha="left", fontsize=14)

fig.tight_layout(pad=0.6)

out_path_pdf = "/home/jamalids/Documents/CRI-TDT_vs_elf.pdf"
fig.savefig(out_path_pdf, dpi=300)
print(f"VLDB-formatted figure saved → {out_path_pdf}")
