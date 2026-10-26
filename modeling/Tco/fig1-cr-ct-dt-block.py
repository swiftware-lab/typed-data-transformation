import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

CSV = "/home/jamalids/Documents/Sep6-1/taco/final-3.csv"
OUT = "/home/jamalids/Documents/Sep6-1/taco/fig1.pdf"

df = pd.read_csv(CSV)

# -------------------------------------------------------
# Names / order
# -------------------------------------------------------
cpu_order = [
    "snappy",
    "lz4",
    "zstd",
    "zlib",
    "bzip",
]

gpu_order = [
    "nvCOMP::GDeflate",
    "nvCOMP::lz4",
    "nvCOMP::zstd",
]

all_order = cpu_order + gpu_order

display_name = {
    "snappy": "Snappy",
    "lz4": "LZ4",
    "zstd": "Zstd",
    "zlib": "Zlib",
    "bzip": "Bzip2",
    "nvCOMP::GDeflate": "nvCOMP-GDeflate",
    "nvCOMP::lz4": "nvCOMP-LZ4",
    "nvCOMP::zstd": "nvCOMP-Zstd",
}

# Fixed color for each compressor
compressor_colors = {
    "snappy": "C0",
    "lz4": "C1",
    "zstd": "C2",
    "zlib": "C3",
    "bzip": "C4",
    "nvCOMP::GDeflate": "C5",
    "nvCOMP::lz4": "C6",
    "nvCOMP::zstd": "C7",
}


# -------------------------------------------------------
# Geometric mean
# -------------------------------------------------------
def gmean_positive(series):
    x = pd.to_numeric(series, errors="coerce")
    x = x[np.isfinite(x) & (x > 0)]

    if len(x) == 0:
        return np.nan

    return np.exp(np.mean(np.log(x)))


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

print("\nGeometric-mean results:")
print(summary.to_string(index=False))


# -------------------------------------------------------
# Figure settings
# -------------------------------------------------------
plt.rcParams.update({
    "font.size": 8,
    "axes.titlesize": 9,
    "axes.labelsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, axes = plt.subplots(
    1,
    2,
    figsize=(7.1, 3.35),
)

panels = [
    (
        axes[0],
        "CT",
        "(a) Compression",
        "Compression Throughput (GB/s)",
    ),
    (
        axes[1],
        "DT",
        "(b) Decompression",
        "Decompression Throughput (GB/s)",
    ),
]


# -------------------------------------------------------
# Plot
# -------------------------------------------------------
for ax, metric, title, ylabel in panels:

    for compressor in all_order:

        sub = summary[
            summary["compression_tool"] == compressor
        ].set_index("RunType")

        # Need standard and TDT
        if not {"standard", "TDT"}.issubset(sub.index):
            continue

        color = compressor_colors[compressor]

        # ---------------------------------------------------
        # Serialized
        # ---------------------------------------------------
        x_serial = sub.loc["standard", "CR"]
        y_serial = sub.loc["standard", metric]

        # ---------------------------------------------------
        # TDT
        # ---------------------------------------------------
        x_tdt = sub.loc["TDT", "CR"]
        y_tdt = sub.loc["TDT", metric]

        is_cpu = compressor in cpu_order
        has_block = is_cpu and "block" in sub.index

        # ---------------------------------------------------
        # Connecting line
        # ---------------------------------------------------
        if has_block:

            x_block = sub.loc["block", "CR"]
            y_block = sub.loc["block", metric]

            ax.plot(
                [x_serial, x_block, x_tdt],
                [y_serial, y_block, y_tdt],
                color=color,
                linewidth=1.4,
                zorder=2,
            )

        else:

            ax.plot(
                [x_serial, x_tdt],
                [y_serial, y_tdt],
                color=color,
                linewidth=1.4,
                zorder=2,
            )

        # ---------------------------------------------------
        # Serialized marker
        # ---------------------------------------------------
        ax.scatter(
            x_serial,
            y_serial,
            marker="s",
            s=38,
            facecolors="white",
            edgecolors=color,
            linewidths=1.2,
            zorder=4,
        )

        # ---------------------------------------------------
        # CPU block marker
        # ---------------------------------------------------
        if has_block:
            ax.scatter(
                x_block,
                y_block,
                marker="^",
                s=46,
                facecolors="white",
                edgecolors=color,
                linewidths=1.2,
                zorder=4,
            )

        # ---------------------------------------------------
        # TDT marker
        # ---------------------------------------------------
        ax.scatter(
            x_tdt,
            y_tdt,
            marker="o",
            s=46,
            facecolors=color,
            edgecolors=color,
            linewidths=1.0,
            zorder=5,
        )

    # ---------------------------------------------------
    # Axis formatting
    # ---------------------------------------------------
    ax.set_title(
        title,
        loc="left",
        fontsize=9,
        fontweight="bold",
        pad=4,
    )

    ax.set_xlabel(
        "Compression Ratio (×)",
        fontsize=8,
    )

    ax.set_ylabel(
        ylabel,
        fontsize=8,
    )

    # ax.set_yscale("log")
    ax.set_yscale("linear")
    ax.set_ylim(bottom=0)

    ax.grid(
        True,
        which="major",
        linewidth=0.5,
        alpha=0.25,
        zorder=0,
    )

    ax.grid(
        True,
        which="minor",
        linewidth=0.3,
        alpha=0.10,
        zorder=0,
    )

    ax.tick_params(
        axis="both",
        which="major",
        labelsize=7,
        width=0.7,
        length=3,
    )

    ax.tick_params(
        axis="both",
        which="minor",
        width=0.5,
        length=2,
    )

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.spines["left"].set_linewidth(0.7)
    ax.spines["bottom"].set_linewidth(0.7)


# -------------------------------------------------------
# Method legend
# -------------------------------------------------------
method_legend = [

    Line2D(
        [0],
        [0],
        marker="s",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.1,
        markersize=5.5,
        label="Compressor (Sequential)",
    ),

    Line2D(
        [0],
        [0],
        marker="^",
        linestyle="None",
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=1.1,
        markersize=6,
        label="Compressor + Block",
    ),

    Line2D(
        [0],
        [0],
        marker="o",
        linestyle="None",
        markerfacecolor="black",
        markeredgecolor="black",
        markersize=5.5,
        label="Compressor + Block + TDT",
    ),
]


# -------------------------------------------------------
# Compressor legend
# -------------------------------------------------------
compressor_legend = [
    Line2D(
        [0],
        [0],
        color=compressor_colors[c],
        linewidth=2.0,
        label=display_name[c],
    )
    for c in all_order
]


# -------------------------------------------------------
# First legend: methods
# -------------------------------------------------------
fig.legend(
    handles=method_legend,
    loc="lower center",
    ncol=3,
    frameon=False,
    fontsize=7,
    bbox_to_anchor=(0.5, 0.075),
    columnspacing=1.8,
    handletextpad=0.5,
)


# -------------------------------------------------------
# Second legend: compressors
# -------------------------------------------------------
fig.legend(
    handles=compressor_legend,
    loc="lower center",
    ncol=4,
    frameon=False,
    fontsize=6.5,
    bbox_to_anchor=(0.5, 0.005),
    columnspacing=1.2,
    handlelength=1.6,
    handletextpad=0.4,
)


# -------------------------------------------------------
# Layout
# -------------------------------------------------------
plt.tight_layout(
    rect=[0, 0.20, 1, 1],
    w_pad=1.6,
)


# -------------------------------------------------------
# Save PDF
# -------------------------------------------------------
plt.savefig(
    OUT,
    format="pdf",
    bbox_inches="tight",
    pad_inches=0.02,
)

print(f"\nSaved figure to:\n{OUT}")

