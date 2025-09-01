import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
import re

# VLDB‐style formatting
mpl.rcParams.update({
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Latin Modern Roman", "Times", "DejaVu Serif"],
    "font.size": 11,
    "axes.labelsize": 11,
    "xtick.labelsize": 11,
    "ytick.labelsize": 12,
    "legend.fontsize": 8,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

def parse_clusterconfig(s: str) -> str:
    """
    Convert strings like "(0)|(1,2,3)" or "(0,1)|(2,3)" into
    a normalized display string like "[(0),(1,2,3)]", sorted by subset size.
    """
    groups = s.split('|')
    parsed = []
    for g in groups:
        content = g.strip().strip('()')
        nums = sorted(int(x) for x in content.split(',') if x.strip().isdigit())
        parsed.append(nums)
    parsed.sort(key=lambda grp: (len(grp), grp))
    return "[" + ",".join(f"({','.join(map(str, grp))})" for grp in parsed) + "]"

def increment_and_simplify_label(parsed: str) -> str:
    """
    Takes a string like "[(0,1),(2,3)]", increments each integer by 1,
    and removes commas between groups so that "(0,1),(2,3)" → "(1,2)(3,4)".
    """
    inner = parsed.strip("[]")
    def repl(match):
        return str(int(match.group(0)) + 1)
    incremented = re.sub(r"\d+", repl, inner)
    simplified = incremented.replace("),(", ")(")
    return simplified

def process_and_plot(folder: str, window_size: int = 3):
    """
    - Reads all CSVs in 'folder'
    - Computes improvement = decomposed_zstd / standard_zstd
    - Calculates a moving average of 'improvement' with the given window_size
    - Sorts each dataset by BetweenEntropySTD
    - Plots:
        • Raw points (all)
        • Moving‐average curve
    - y‐axis starts at 0.95 to focus on values ≥ 0.95
    - X‐axis labels are cluster IDs (1,2,3,...) in order of increasing BetweenEntropySTD
    """
    # 1) Gather all valid CSVs
    df_list = []
    required_cols = [
        'Dataset',
        'StandardRatio',
        'decomposed zstd compression ratio',
        'WithinEntropySTD',
        'BetweenEntropySTD',
        'ClusterConfig'
    ]
    for fname in os.listdir(folder):
        if not fname.lower().endswith('.csv'):
            continue
        path = os.path.join(folder, fname)
        df = pd.read_csv(path)
        if any(col not in df.columns for col in required_cols):
            print(f"Skipping '{fname}': missing one of {required_cols}")
            continue
        df_list.append(df)

    if not df_list:
        print("No valid CSVs found in folder.")
        return

    # 2) Combine into a single DataFrame
    df = pd.concat(df_list, ignore_index=True)

    # 3) Compute improvement ratio
    df['improvement'] = df['decomposed zstd compression ratio'] / df['StandardRatio']

    # 4) Parse ClusterConfig → normalized label
    df['parsed_decomp'] = df['ClusterConfig'].astype(str).apply(parse_clusterconfig)

    # 5) Start plotting
    plt.figure(figsize=(6.9, 3.1))
    datasets = df['Dataset'].unique()
    cmap = plt.get_cmap('tab10', len(datasets))

    # Prepare xticks and xtick_labels once from the first dataset
    xticks = None
    xtick_labels = None

    for i, ds in enumerate(datasets):
        sub = df[df['Dataset'] == ds].copy()
        # Sort by BetweenEntropySTD (ascending)
        sub = sub.sort_values('BetweenEntropySTD').reset_index(drop=True)

        # X positions = 1, 2, ..., len(sub)
        x = np.arange(1, len(sub) + 1)
        y = sub['improvement'].values
        color = cmap(i)

        # 5a) Compute moving average (centered, min_periods=1)
        y_series = pd.Series(y)
        y_smooth = y_series.rolling(window=window_size, center=True, min_periods=1).mean().values

        # 5b) Plot the moving‐average curve
        plt.plot(
            x, y_smooth,
            linestyle='-', color=color, linewidth=2,
            label=f"{ds} (MA window={window_size})"
        )

        # 5c) Plot all raw points
        plt.scatter(
            x, y,
            marker='o', s=40, color=color, edgecolor='black', zorder=4
        )

        # 5d) (Removed fill_between; no shading)

        # Capture xticks/labels from the first dataset
        if xticks is None:
            xticks = x
            xtick_labels = [
                increment_and_simplify_label(label)
                for label in sub['parsed_decomp'].values
            ]

    # 6) Set x‐ticks & labels using cluster ID (1,2,3,...)
    plt.xticks(xticks, xtick_labels, rotation=45, ha='right')

    # 7) Y‐axis styling: begin at 0.95
    y_min = 0.85
    y_max = df['improvement'].max() * 1.05
    plt.ylim(y_min, y_max)
    plt.ylabel("Compression Ratio Improvement")
    plt.xlabel("Possible Clusterings (sorted based on STD entropy of clusters)")

    # 8) Legend & layout
   # plt.legend(title="Dataset (moving‐avg)", loc='upper left', fontsize=9)
    plt.tight_layout()

    out_file = os.path.join(folder, "improvement_sorted_by_betweenEntropySTD.pdf")
    plt.savefig(out_file, bbox_inches='tight')
    plt.close()
    print(f"Plot saved to {out_file}")

def main():
    folder = r"C:\Users\jamalids\Downloads\solar-wind"
    # Adjust window_size for desired smoothing
    process_and_plot(folder, window_size=3)

if __name__ == '__main__':
    main()
