import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from pathlib import Path

# =======================================================
# PATHS
# =======================================================
CSV = "/home/jamalids/Documents/Sep6-1/taco/final_new.csv"
OUT = "/home/jamalids/Documents/fig1-1.pdf"

# =======================================================
# CPU COMPRESSORS
# =======================================================
cpu_order = ["snappy", "lz4", "zstd", "zlib", "bzip"]

display_name = {
    "snappy": "Snappy",
    "lz4": "LZ4",
    "zstd": "Zstd",
    "zlib": "Zlib",
    "bzip": "Bzip2",
}

df = pd.read_csv(CSV)
df = df[df["compression_tool"].isin(cpu_order)].copy()

# =======================================================
# GEOMETRIC MEAN
# =======================================================
def gmean_positive(series):
    x = pd.to_numeric(series, errors="coerce")
    x = x[np.isfinite(x) & (x > 0)]

    if len(x) == 0:
        return np.nan

    return float(np.exp(np.mean(np.log(x))))


summary = (
    df.groupby(
        ["compression_tool", "RunType"],
        as_index=False
    )
    .agg(
        CR=("CompressionRatio", gmean_positive),
        CT=("CompressionThroughput", gmean_positive),
        DT=("DecompressionThroughput", gmean_positive),
        N=("DatasetName", "nunique"),
    )
)

print("\nCPU geometric means:")
print(summary.to_string(index=False))

# =======================================================
# COLORS
# =======================================================
colors = {
    "zstd": "#74a9cf",
    "bzip": "#74c476",
    "zlib": "#5bc0de",
    "snappy": "#b39ddb",
    "lz4": "#b07d6d",
}

tdt_colors = {
    "zstd": "#2171b5",
    "bzip": "#2ca02c",
    "zlib": "#008a9b",
    "snappy": "#6a3d9a",
    "lz4": "#8c564b",
}

# =======================================================
# VLDB STYLE
# =======================================================
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": [
        "Times New Roman",
        "Times",
        "DejaVu Serif"
    ],
    "font.size": 8,
    "axes.labelsize": 8.5,
    "axes.titlesize": 9,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, axes = plt.subplots(
    1, 2,
    figsize=(7.1, 3.2)
)

panels = [
    (
        axes[0],
        "CT",
        "(a) Compression",
        "Compression Throughput (GB/s)"
    ),
    (
        axes[1],
        "DT",
        "(b) Decompression",
        "Decompression Throughput (GB/s)"
    ),
]

# =======================================================
# LABEL POSITIONS
#
# Coordinates are fractions of each panel:
# (0, 0) = bottom-left
# (1, 1) = top-right
#
# Each label has:
# Compressor name
# Throughput improvement (%)
# =======================================================
label_positions = {
    "CT": {
        "snappy": (0.44, 0.92),
        "lz4":    (0.53, 0.62),
        "zstd":   (0.73, 0.76),
        "zlib":   (0.78, 0.50),
        "bzip":   (0.81, 0.38),
    },
    "DT": {
        "snappy": (0.29, 0.96),
        "lz4":    (0.5, 0.94),
        "zstd":   (0.70, 0.94),
        "zlib":   (0.73, 0.79),
        "bzip":   (0.79, 0.40),
    },
}

# =======================================================
# DRAW PANELS
# =======================================================
for ax, metric, title, ylabel in panels:

    plot_data = []

    for compressor in cpu_order:

        sub = summary[
            summary["compression_tool"] == compressor
        ].set_index("RunType")

        required = {"standard", "block", "TDT"}

        if not required.issubset(sub.index):
            print(
                f"Skipping {compressor} in {metric}: "
                "missing standard/block/TDT"
            )
            continue

        x_s = sub.loc["standard", "CR"]
        y_s = sub.loc["standard", metric]

        x_b = sub.loc["block", "CR"]
        y_b = sub.loc["block", metric]

        x_t = sub.loc["TDT", "CR"]
        y_t = sub.loc["TDT", metric]

        values = np.array(
            [x_s, y_s, x_b, y_b, x_t, y_t],
            dtype=float
        )

        if not np.isfinite(values).all():
            continue

        if (values <= 0).any():
            continue

        # Throughput improvement relative to Block
        throughput_pct = 100.0 * (
            y_t / y_b - 1.0
        )

        plot_data.append({
            "compressor": compressor,
            "x_s": x_s,
            "y_s": y_s,
            "x_b": x_b,
            "y_b": y_b,
            "x_t": x_t,
            "y_t": y_t,
            "throughput_pct": throughput_pct,
        })

    # ---------------------------------------------------
    # LINES AND MARKERS
    # ---------------------------------------------------
    for d in plot_data:

        c = d["compressor"]
        base = colors[c]
        dark = tdt_colors[c]

        # Connecting line
        ax.plot(
            [d["x_s"], d["x_b"], d["x_t"]],
            [d["y_s"], d["y_b"], d["y_t"]],
            color=base,
            linewidth=1.2,
            zorder=2,
        )

        # Sequential
        ax.scatter(
            d["x_s"],
            d["y_s"],
            marker="s",
            s=30,
            facecolors="white",
            edgecolors=dark,
            linewidths=1.0,
            zorder=4,
        )

        # Block
        ax.scatter(
            d["x_b"],
            d["y_b"],
            marker="^",
            s=40,
            facecolors="white",
            edgecolors=dark,
            linewidths=1.0,
            zorder=5,
        )

        # TDT
        ax.scatter(
            d["x_t"],
            d["y_t"],
            marker="o",
            s=43,
            facecolors=dark,
            edgecolors="black",
            linewidths=0.35,
            zorder=6,
        )

    # ---------------------------------------------------
    # AXIS SETTINGS
    # ---------------------------------------------------
    ax.set_title(
        title,
        loc="left",
        pad=4,
        fontweight="bold",
    )

    ax.set_xlabel("Compression Ratio (×)")
    ax.set_ylabel(ylabel)

    ax.set_yscale("log")
    ax.set_xlim(1.25, 2.42)

    if plot_data:
        all_y = [
            value
            for d in plot_data
            for value in [
                d["y_s"],
                d["y_b"],
                d["y_t"]
            ]
        ]

        ax.set_ylim(
            min(all_y) / 2.1,
            max(all_y) * 2.0
        )

    ax.grid(False)
    ax.minorticks_off()

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)

    ax.tick_params(
        axis="both",
        direction="out",
        length=2.5,
        width=0.7,
        pad=2,
        top=False,
        right=False,
    )

    # ---------------------------------------------------
    # LABELS: ONLY THROUGHPUT IMPROVEMENT
    # ---------------------------------------------------
    for d in plot_data:

        c = d["compressor"]
        dark = tdt_colors[c]

        lx, ly = label_positions[metric][c]

        label = (
            f"{display_name[c]}\n"
            f"({d['throughput_pct']:+.1f}%)"
        )

        ax.text(
            lx,
            ly,
            label,
            transform=ax.transAxes,
            fontsize=7.0,
            color=dark,
            ha="center",
            va="center",
            linespacing=1.25,
            zorder=10,
            clip_on=False,
        )

# =======================================================
# SHARED LEGEND
# =======================================================
legend_elements = [
    Line2D(
        [0], [0],
        marker="s",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.0,
        markersize=4.7,
        label="Compressor (Sequential)",
    ),

    Line2D(
        [0], [0],
        marker="^",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.0,
        markersize=5.2,
        label="Compressor + Block",
    ),

    Line2D(
        [0], [0],
        marker="o",
        linestyle="None",
        markerfacecolor="black",
        markeredgecolor="black",
        markersize=4.7,
        label="Compressor + Block + TDT",
    ),
]

fig.legend(
    handles=legend_elements,
    loc="lower center",
    ncol=3,
    frameon=False,
    fontsize=7,
    bbox_to_anchor=(0.5, 0.025),
    columnspacing=1.3,
    handletextpad=0.5,
)

# =======================================================
# LAYOUT
# =======================================================
plt.tight_layout(
    rect=[0, 0.12, 1, 1],
    w_pad=1.7,
)

# =======================================================
# SAVE
# =======================================================
Path(OUT).parent.mkdir(parents=True, exist_ok=True)

plt.savefig(
    OUT,
    format="pdf",
    dpi=600,
    bbox_inches="tight",
    pad_inches=0.05,
)

print(f"\nSaved to: {OUT}")

