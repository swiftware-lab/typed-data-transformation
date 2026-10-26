
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from pathlib import Path

# ============================================================
# VLDB font setup
# ============================================================
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": [
        "Times New Roman",
        "Latin Modern Roman",
        "Times",
        "DejaVu Serif",
    ],
    "font.size": 16,
    "axes.labelsize": 16,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "legend.fontsize": 14,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

# ============================================================
# 1. Input files
# ============================================================
BASE_DIR = Path("/home/jamalids/Documents/Sep6-1/gpu-f")

files = {
    "nvCOMP::lz4": BASE_DIR / "nvcomp::lz4.csv",
    "nvCOMP::zstd": BASE_DIR / "nvcomp::zstd.csv",
    "nvCOMP::GDeflate": BASE_DIR / "nvcomp::GDeflate.csv",
}

dfs = []

for tool, path in files.items():
    df = pd.read_csv(path)
    df["compression_tool"] = tool
    dfs.append(df)

combined_df = pd.concat(dfs, ignore_index=True)

# ============================================================
# 2. Normalize mode names
# ============================================================
combined_df["Mode"] = combined_df["Mode"].replace({
    "Component(LZ4)": "TDT",
    "Component(GDeflate)": "TDT",
    "Component(Zstd)": "TDT",
    "Whole(Zstd)": "standard",
    "Whole(LZ4)": "standard",
    "Whole(GDeflate)": "standard",
})

combined_df.to_csv(
    BASE_DIR / "combined_df.csv",
    index=False,
)

df_filtered = combined_df[
    combined_df["Mode"].isin(["standard", "TDT"])
].copy()

# ============================================================
# 3. Compressor order and colors
# ============================================================
tool_order = [
    "nvCOMP::zstd",
    "nvCOMP::lz4",
    "nvCOMP::GDeflate",
]

display_names = {
    "nvCOMP::zstd": "nvCOMP::Zstd",
    "nvCOMP::lz4": "nvCOMP::Lz4",
    "nvCOMP::GDeflate": "nvCOMP::GDeflate",
}

# Same color for Seq and TDT
tool_colors = {
    "nvCOMP::zstd": "#1f77b4",
    "nvCOMP::lz4": "#d62728",
    "nvCOMP::GDeflate": "#bcbd22",
}

# ============================================================
# 4. Helpers
# ============================================================
def clean_values(values):

    values = pd.to_numeric(
        values,
        errors="coerce"
    )

    return values[
        values.notna() & (values > 0)
    ].to_numpy(dtype=float)


def geometric_mean(values):

    values = np.asarray(values, dtype=float)

    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    return np.exp(np.mean(np.log(values)))


def visible_top(values):

    values = np.asarray(values, dtype=float)

    values = values[
        np.isfinite(values) & (values > 0)
    ]

    if len(values) == 0:
        return np.nan

    q1 = np.percentile(values, 25)
    q3 = np.percentile(values, 75)

    upper_fence = q3 + 1.5 * (q3 - q1)

    visible_values = values[
        values <= upper_fence
    ]

    if len(visible_values) == 0:
        return q3

    return np.max(visible_values)


# ============================================================
# 5. Plot function
# ============================================================
def plot_log_throughput(
    metric_column,
    metric_label,
    output_path,
):

    data = []
    positions = []
    box_colors = []
    x_labels = []
    group_centers = []

    within_gap = 0.50
    group_gap = 1.80

    # ========================================================
    # Build grouped data
    # ========================================================
    for i, tool in enumerate(tool_order):

        sub = df_filtered[
            df_filtered["compression_tool"] == tool
        ]

        base_position = 1.0 + i * group_gap

        seq_position = base_position
        tdt_position = base_position + within_gap

        positions.extend([
            seq_position,
            tdt_position,
        ])

        group_centers.append(
            (seq_position + tdt_position) / 2
        )

        x_labels.extend([
            "Block",
            "TDT",
        ])

        box_colors.extend([
            tool_colors[tool],
            tool_colors[tool],
        ])

        for mode in ["standard", "TDT"]:

            subset = sub[
                sub["Mode"] == mode
            ]

            values = clean_values(
                subset[metric_column]
            )

            data.append(values)

            print(
                f"{display_names[tool]:10s} | "
                f"{mode:8s} | "
                f"{metric_column}: "
                f"GMean={geometric_mean(values):.3f}"
            )

    # ========================================================
    # Create figure
    # ========================================================
    fig, ax = plt.subplots(
        figsize=(6.8, 5.0)
    )

    valid_indices = [
        i for i, values in enumerate(data)
        if len(values) > 0
    ]

    if valid_indices:

        bp = ax.boxplot(
            [data[i] for i in valid_indices],
            positions=[
                positions[i] for i in valid_indices
            ],
            widths=0.38,
            patch_artist=True,
            showfliers=False,

            medianprops={
                "color": "black",
                "linewidth": 1.1,
            },

            whiskerprops={
                "color": "black",
                "linewidth": 0.8,
            },

            capprops={
                "color": "black",
                "linewidth": 0.8,
            },

            boxprops={
                "edgecolor": "black",
                "linewidth": 0.8,
            },
        )

        for patch, index in zip(
            bp["boxes"],
            valid_indices,
        ):
            patch.set_facecolor(
                box_colors[index]
            )

    # ========================================================
    # Geometric mean annotations
    # ========================================================
    # for pos, values in zip(positions, data):
    #
    #     gm = geometric_mean(values)
    #
    #     if not np.isfinite(gm):
    #         continue
    #
    #     y = visible_top(values)
    #
    #     if not np.isfinite(y):
    #         continue
    #
    #     ax.text(
    #         pos,
    #         y * 1.15,
    #         f"{gm:.2f}",
    #         ha="center",
    #         va="bottom",
    #         fontsize=12,
    #         clip_on=False,
    #     )

    # ========================================================
    # Axes
    # ========================================================
    ax.set_ylabel(metric_label, labelpad=6)
    ax.set_yscale("log")

    ax.set_xticks(positions)

    ax.set_xticklabels(
        x_labels,
        rotation=0,
        ha="center",
        fontsize=14,
    )

    ax.set_xlim(
        min(positions) - 0.45,
        max(positions) + 0.45,
    )

    ax.grid(
        axis="y",
        linestyle=":",
        linewidth=0.5,
        alpha=0.25,
    )

    ax.set_axisbelow(True)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # ========================================================
    # Compressor names INSIDE the plot
    # Aligned with each compressor group
    # ========================================================
    for tool, center in zip(
        tool_order,
        group_centers,
    ):

        ax.text(
            center,
            0.04,
            display_names[tool],
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="bottom",
            fontsize=13,
            fontweight="bold",
            color=tool_colors[tool],
            clip_on=True,
        )

    # ========================================================
    # Layout
    # ========================================================
    fig.subplots_adjust(
        left=0.18,
        right=0.98,
        bottom=0.12,
        top=0.96,
    )

    # ========================================================
    # Save
    # ========================================================
    fig.savefig(
        output_path.with_suffix(".pdf"),
        format="pdf",
        bbox_inches="tight",
        pad_inches=0.03,
    )

    fig.savefig(
        output_path.with_suffix(".png"),
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.03,
    )

    plt.close(fig)


# ============================================================
# 6. Compression throughput
# ============================================================
plot_log_throughput(
    "CompThroughput",
    "Compression Throughput",
    BASE_DIR / "compression_throughput_gpu1",
)

# ============================================================
# 7. Decompression throughput
# ============================================================
plot_log_throughput(
    "DecompThroughput",
    "Decompression Throughput",
    BASE_DIR / "decompression_throughput_gpu1",
)

print("GPU throughput plots saved.")
