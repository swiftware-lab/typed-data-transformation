import os
import re
import glob
import math
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl

# ── Global font sizes ────────────────────────────────────────────────────────
FONT_SIZE        = 25   # base / tick labels
FONT_SIZE_LABEL  = 32  # axis labels
FONT_SIZE_TITLE  = 28   # subplot / figure titles
FONT_SIZE_LEGEND = 28   # legend text

mpl.rcParams.update({
    "font.size":           FONT_SIZE,
    "axes.titlesize":      FONT_SIZE_TITLE,
    "axes.labelsize":      FONT_SIZE_LABEL,
    "xtick.labelsize":     FONT_SIZE,
    "ytick.labelsize":     FONT_SIZE,
    "legend.fontsize":     FONT_SIZE_LEGEND,
    "legend.title_fontsize": FONT_SIZE_LEGEND,
})


FIXED_DATASET_CATEGORIES = [
    "EXASKY-HACC-data-medium-size",
    "SDRBENCH-CESM-ATM-1800x3600",
    "SDRBENCH-EXAFEL-10x32x185x388",
    "SDRBENCH-Hurricane-ISABEL-100x500x500",
    "SDRBENCH-QMCPack",
    "SDRBENCH-BROWN-33554433",
    "SDRBENCH-EXAALT-2869440",
    "SDRBENCH-EXASKY-NYX-512x512x512",
    "SDRBENCH-Miranda-256x384x384",
]


def aggregate_csv(csv_path, out_csv_path):
    """
    Load all CSV files from csv_path, group them by dataset (combining _split_XX files),
    aggregate metrics, and save one CSV per dataset to out_csv_path.

    Two-phase aggregation
    ─────────────────────
    Phase 1 – average repeated iterations WITHIN each split:
      Group by: benchmark (exact path), method, block_bytes/block_kb (if present),
                type_width, threads/cuda_streams/num_iter (if present)
      → mean of compress_seconds, decompress_seconds, compressed_size_bytes
        (input_size_bytes is fixed per split so take first value)

    Phase 2 – sum across splits that belong to the same dataset:
      Dataset key: basename of benchmark path, extensions stripped,
                   trailing '_split_XX' removed.
      Group by: dataset + same identity columns as Phase 1
      → sum input_size_bytes, compressed_size_bytes,
             compress_seconds, decompress_seconds

    Recomputed metrics (after Phase 2):
      input_size_mb      = sum(input_size_bytes) / 1e6
      compressed_size_mb = sum(compressed_size_bytes) / 1e6
      ratio              = sum(input_size_bytes) / sum(compressed_size_bytes)
      comp_mb_s          = sum(input_size_mb)   / sum(compress_seconds)
      decomp_mb_s        = sum(input_size_mb)   / sum(decompress_seconds)
    """
    os.makedirs(out_csv_path, exist_ok=True)

    # ── 1. Load all CSV files ────────────────────────────────────────────────
    csv_files = glob.glob(os.path.join(csv_path, "*.csv"))
    if not csv_files:
        print(f"[aggregate_csv] No CSV files found in: {csv_path}")
        return

    frames = []
    for f in csv_files:
        try:
            frames.append(pd.read_csv(f))
        except Exception as exc:
            print(f"[aggregate_csv] Warning – skipping {f}: {exc}")

    if not frames:
        print("[aggregate_csv] No valid CSV files could be loaded.")
        return

    all_data = pd.concat(frames, ignore_index=True)

    # ── 2. Column groups ─────────────────────────────────────────────────────
    BASE_ID   = ["benchmark", "method", "type_width", "clustering"]
    OPT_ID    = ["block_bytes", "block_kb", "threads", "cuda_streams", "num_iter"]
    SUM_COLS  = ["input_size_bytes", "compressed_size_bytes",
                 "compress_seconds", "decompress_seconds"]
    MEAN_COLS = ["compressed_size_bytes", "compress_seconds", "decompress_seconds"]

    # ── 3. Phase 1 – average iterations within each (benchmark × method × ...) ─
    id_cols_p1 = [c for c in BASE_ID + OPT_ID if c in all_data.columns]

    agg_p1 = {}
    if "input_size_bytes" in all_data.columns:
        agg_p1["input_size_bytes"] = "first"   # same value for every iteration
    for c in MEAN_COLS:
        if c in all_data.columns:
            agg_p1[c] = "mean"

    phase1 = all_data.groupby(id_cols_p1, as_index=False).agg(agg_p1)

    # ── 4. Derive dataset and fixed dataset_category from 'benchmark' ───────
    def _dataset_name(benchmark_path: str) -> str:
        name = os.path.basename(str(benchmark_path))
        while "." in name:
            name = os.path.splitext(name)[0]
        return re.sub(r"_split_\d+$", "", name)

    def _dataset_category(benchmark_path: str) -> str:
        b = str(benchmark_path)
        b_lower = b.lower()
        for cat in FIXED_DATASET_CATEGORIES:
            if cat.lower() in b_lower:
                return cat
        return ""

    phase1["dataset"] = phase1["benchmark"].apply(_dataset_name)
    phase1["dataset_category"] = phase1["benchmark"].apply(_dataset_category)
    phase1 = phase1[phase1["dataset_category"] != ""]

    if phase1.empty:
        print("[aggregate_csv] No rows matched the fixed dataset categories.")
        return

    # ── 5. Phase 2 – sum across splits within each category ─────────────────
    id_cols_p2 = ["dataset_category"] + [
        c for c in ["method", "type_width", "clustering"] + OPT_ID if c in phase1.columns
    ]

    agg_p2 = {c: "sum" for c in SUM_COLS if c in phase1.columns}
    phase2 = phase1.groupby(id_cols_p2, as_index=False).agg(agg_p2)

    # ── 6. Recompute derived metrics ─────────────────────────────────────────
    has_input = "input_size_bytes"      in phase2.columns
    has_comp  = "compressed_size_bytes" in phase2.columns
    has_csec  = "compress_seconds"      in phase2.columns
    has_dsec  = "decompress_seconds"    in phase2.columns

    if has_input:
        phase2["input_size_mb"] = phase2["input_size_bytes"] / 1e6
    if has_comp:
        phase2["compressed_size_mb"] = phase2["compressed_size_bytes"] / 1e6
    if has_input and has_comp:
        phase2["ratio"] = phase2["input_size_bytes"] / phase2["compressed_size_bytes"]
    if has_input and has_csec:
        phase2["comp_mb_s"] = (
            phase2["input_size_bytes"] / 1e6 / phase2["compress_seconds"]
        )
    if has_input and has_dsec:
        phase2["decomp_mb_s"] = (
            phase2["input_size_bytes"] / 1e6 / phase2["decompress_seconds"]
        )

    # Use category as benchmark so bar plots show the requested 9 category bars.
    phase2["benchmark"] = phase2["dataset_category"]

    # ── 7. Save one CSV per dataset ──────────────────────────────────────────
    PREFERRED_ORDER = [
        "dataset_category",
        "benchmark", "method",
        "block_bytes", "block_kb",
        "input_size_bytes", "input_size_mb",
        "type_width", "threads", "cuda_streams", "num_iter",
        "clustering",
        "compressed_size_bytes", "compressed_size_mb",
        "ratio", "comp_mb_s", "decomp_mb_s",
        "compress_seconds", "decompress_seconds",
    ]

    for dataset_category in FIXED_DATASET_CATEGORIES:
        ds_df = phase2[phase2["dataset_category"] == dataset_category].copy()
        ordered = [c for c in PREFERRED_ORDER if c in ds_df.columns]
        ordered += [c for c in ds_df.columns if c not in ordered]
        if ordered:
            ds_df = ds_df[ordered].reset_index(drop=True)

        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "__", str(dataset_category)).strip("_")
        if not safe_name:
            safe_name = "unknown_dataset_category"
        out_file = os.path.join(out_csv_path, f"{safe_name}.csv")
        ds_df.to_csv(out_file, index=False)
        print(
            f"[aggregate_csv] {str(dataset_category):50s} -> {len(ds_df):3d} rows  =>  {out_file}"
        )

    print("[aggregate_csv] Done.")


def plot_cpu():
    aggregate_csv(csv_path=CPU_LOG_PATH, out_csv_path=CPU_LOG_AGG_PATH)
    bar_plot_dataset(csv_path=CPU_LOG_AGG_PATH, out_path=CPU_LOG_AGG_PATH, prefix="cpu")
    box_plot(
        csv_path=CPU_LOG_AGG_PATH,
        out_path=CPU_LOG_AGG_PATH,
        prefix="cpu",
        apply_method_filter=True,
    )


def plot_gpu():
    aggregate_csv(csv_path=GPU_LOG_PATH, out_csv_path=GPU_LOG_AGG_PATH)
    bar_plot_dataset(
        csv_path=GPU_LOG_AGG_PATH,
        out_path=GPU_LOG_AGG_PATH,
        prefix="gpu",
        apply_method_filter=False,
    )
    box_plot(
        csv_path=GPU_LOG_AGG_PATH,
        out_path=GPU_LOG_AGG_PATH,
        prefix="gpu",
        apply_method_filter=False,
    )


def _is_tdt_method(method: str) -> bool:
    return bool(re.match(r"^\s*TDT\s*\+", str(method), flags=re.IGNORECASE))


def _is_native_mt_method(method: str) -> bool:
    return "native mt" in str(method).lower()


def _is_tdt_blocked_method(method: str) -> bool:
    return bool(
        re.match(r"^\s*TDT\s*\+\s*.+\bBlocked\b", str(method), flags=re.IGNORECASE)
    )


def _gmean_throughput(comp_mb_s: float, decomp_mb_s: float) -> float:
    if pd.isna(comp_mb_s) or pd.isna(decomp_mb_s):
        return float("nan")
    if comp_mb_s <= 0 or decomp_mb_s <= 0:
        return float("nan")
    return math.sqrt(comp_mb_s * decomp_mb_s)


def _pick_row_for_method(group: pd.DataFrame) -> pd.Series:
    g = group.copy()
    g["gmean_mb_s"] = g.apply(
        lambda r: _gmean_throughput(r["comp_mb_s"], r["decomp_mb_s"]), axis=1
    )
    g = g.dropna(subset=["ratio", "gmean_mb_s"])
    if g.empty:
        return pd.Series(dtype="object")

    method_name = str(g["method"].iloc[0])
    if _is_tdt_method(method_name):
        # For each TDT+ method: top 5% by ratio, then best gmean throughput.
        k = max(1, math.ceil(0.05 * len(g)))
        top_ratio = g.sort_values(["ratio", "gmean_mb_s"], ascending=[False, False]).head(k)
        chosen = top_ratio.sort_values(["gmean_mb_s", "ratio"], ascending=[False, False]).iloc[0]
        chosen["selection_mode"] = "tdt_top5_ratio_best_gmean"
        return chosen

    # For non-TDT methods: row nearest median gmean throughput.
    median_gmean = g["gmean_mb_s"].median()
    g["_dist_to_median"] = (g["gmean_mb_s"] - median_gmean).abs()
    chosen = g.sort_values(["_dist_to_median", "ratio"], ascending=[True, False]).iloc[0]
    chosen["selection_mode"] = "non_tdt_median_gmean"
    return chosen


def _load_plot_data(csv_path, apply_method_filter=True):
    csv_files = sorted(glob.glob(os.path.join(csv_path, "*.csv")))
    if not csv_files:
        print(f"[plot_data] No CSV files found in: {csv_path}")
        return pd.DataFrame()

    frames = []
    for f in csv_files:
        try:
            df = pd.read_csv(f)
            if "benchmark" not in df.columns:
                df["benchmark"] = os.path.splitext(os.path.basename(f))[0]
            frames.append(df)
        except Exception as exc:
            print(f"[plot_data] Warning - skipping {f}: {exc}")

    if not frames:
        return pd.DataFrame()

    data = pd.concat(frames, ignore_index=True)
    for col in ["ratio", "comp_mb_s", "decomp_mb_s"]:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors="coerce")

    need_cols = {"benchmark", "method", "ratio", "comp_mb_s", "decomp_mb_s"}
    missing = [c for c in need_cols if c not in data.columns]
    if missing:
        print(f"[plot_data] Missing required columns: {missing}")
        return pd.DataFrame()

    data = data[(data["ratio"] > 0) & (data["comp_mb_s"] > 0) & (data["decomp_mb_s"] > 0)]
    if apply_method_filter:
        data = data[
            data["method"].apply(
                lambda m: _is_native_mt_method(m) or _is_tdt_blocked_method(m)
            )
        ]
    if data.empty:
        return pd.DataFrame()

    selected_rows = []
    for (_, _), grp in data.groupby(["benchmark", "method"], sort=True):
        chosen = _pick_row_for_method(grp)
        if not chosen.empty:
            selected_rows.append(chosen)

    if not selected_rows:
        return pd.DataFrame()
    return pd.DataFrame(selected_rows).reset_index(drop=True)


def _canonical_tool_name(method: str):
    m = str(method).strip()
    is_tdt = bool(re.match(r"^\s*TDT\s*\+", m, flags=re.IGNORECASE))

    if is_tdt:
        m = re.sub(r"^\s*TDT\s*\+\s*", "", m, flags=re.IGNORECASE)

    m = re.sub(r"\(.*?\)", "", m)
    m = re.sub(r"\b(Native\s*MT|Standalone|Blocked|NoBlock|FB)\b", "", m, flags=re.IGNORECASE)
    m = re.sub(r"\s+", " ", m).strip(" +-")

    if m.lower().startswith("nvcomp "):
        m = m.split(" ", 1)[1].strip()

    if not m:
        m = str(method).strip()
    return m, is_tdt


def bar_plot_dataset(csv_path, out_path, prefix="summary", apply_method_filter=True):
    """
    Build dataset-level bar plots and summary CSV using selected representative rows.

    Selection per (dataset, method):
      - TDT+ methods: top 5% by ratio, then max gmean(comp_mb_s, decomp_mb_s)
      - Other methods: row closest to median gmean(comp_mb_s, decomp_mb_s)

    Filtering:
      - If apply_method_filter=True: keep only Native MT methods and TDT+...Blocked.
      - If apply_method_filter=False: keep all methods in CSV (GPU use-case).
    """
    os.makedirs(out_path, exist_ok=True)
    selected = _load_plot_data(csv_path, apply_method_filter=apply_method_filter)
    if selected.empty:
        print("[bar_plot_dataset] No rows selected after applying filters/rules.")
        return
    selected = selected.sort_values(["benchmark", "method"]).reset_index(drop=True)

    out_selected = os.path.join(out_path, f"{prefix}_selected_rows.csv")
    selected.to_csv(out_selected, index=False)

    table_cols = ["benchmark", "method", "ratio", "comp_mb_s", "decomp_mb_s", "selection_mode"]
    out_table = os.path.join(out_path, f"{prefix}_barplot_table.csv")
    selected[[c for c in table_cols if c in selected.columns]].to_csv(out_table, index=False)

    metrics = [
        ("ratio", "Compression Ratio"),
        ("comp_mb_s", "Compression Throughput (MB/s)"),
        ("decomp_mb_s", "Decompression Throughput (MB/s)"),
    ]

    fig_width = max(14.0, len(selected["benchmark"].unique()) * 0.5)
    fig, axes = plt.subplots(3, 1, figsize=(fig_width, 22.0))
    for ax, (metric, ylabel) in zip(axes, metrics):
        pivot = selected.pivot(index="benchmark", columns="method", values=metric).fillna(0.0)
        pivot = pivot.sort_index()
        pivot.plot(kind="bar", ax=ax, width=0.85)
        ax.set_xlabel("Dataset", fontsize=FONT_SIZE_LABEL)
        ax.set_ylabel(ylabel, fontsize=FONT_SIZE_LABEL)
        ax.set_title(f"{ylabel} per Dataset", fontsize=FONT_SIZE_TITLE)
        ax.tick_params(axis="both", labelsize=FONT_SIZE)
        if metric == "ratio":
            ax.set_ylim(top=5)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(title="Method", fontsize=FONT_SIZE_LEGEND, title_fontsize=FONT_SIZE_LEGEND, ncol=2, loc="upper right")

    plt.tight_layout()
    out_png = os.path.join(out_path, f"{prefix}_dataset_barplots.png")
    plt.savefig(out_png, dpi=180)
    plt.close(fig)

    print(f"[bar_plot_dataset] Wrote: {out_selected}")
    print(f"[bar_plot_dataset] Wrote: {out_table}")
    print(f"[bar_plot_dataset] Wrote: {out_png}")


def box_plot(csv_path, out_path, prefix="summary", apply_method_filter=True):
    """
    Draw box plots where x-axis is tool pair (tool, TDT+tool) and y-axis is:
    ratio, comp_mb_s, and decomp_mb_s. CPU/GPU can be generated separately.
    """
    os.makedirs(out_path, exist_ok=True)
    selected = _load_plot_data(csv_path, apply_method_filter=apply_method_filter)
    if selected.empty:
        print("[box_plot] No rows selected after applying filters/rules.")
        return

    tool_info = selected["method"].apply(_canonical_tool_name)
    selected["tool"] = tool_info.apply(lambda x: x[0])
    selected["is_tdt"] = tool_info.apply(lambda x: x[1])
    selected["variant"] = selected["is_tdt"].map({False: "Tool", True: "TDT+Tool"})

    pair_counts = selected.groupby(["tool", "is_tdt"]).size().unstack(fill_value=0)
    valid_tools = [
        t for t in pair_counts.index
        if bool(pair_counts.loc[t].get(False, 0)) and bool(pair_counts.loc[t].get(True, 0))
    ]
    if not valid_tools:
        print("[box_plot] No (tool, TDT+tool) pairs found.")
        return

    pair_df = selected[selected["tool"].isin(valid_tools)].copy()
    pair_df = pair_df.sort_values(["tool", "benchmark", "is_tdt"])

    out_pair_csv = os.path.join(out_path, f"{prefix}_tool_pairs.csv")
    pair_df.to_csv(out_pair_csv, index=False)

    metrics = [
        ("ratio", "Compression Ratio"),
        ("comp_mb_s", "Compression Throughput (MB/s)"),
        ("decomp_mb_s", "Decompression Throughput (MB/s)"),
    ]

    tools = sorted(valid_tools)
    fig, axes = plt.subplots(3, 1, figsize=(max(12.0, len(tools) * 1.25), 20.0), sharex=True)

    for ax, (metric, ylabel) in zip(axes, metrics):
        left_data, right_data, left_pos, right_pos = [], [], [], []
        for i, tool in enumerate(tools):
            d0 = pair_df[(pair_df["tool"] == tool) & (~pair_df["is_tdt"])][metric].dropna().tolist()
            d1 = pair_df[(pair_df["tool"] == tool) & (pair_df["is_tdt"])][metric].dropna().tolist()
            if d0:
                left_data.append(d0)
                left_pos.append(i - 0.18)
            if d1:
                right_data.append(d1)
                right_pos.append(i + 0.18)

        if left_data:
            bp0 = ax.boxplot(left_data, positions=left_pos, widths=0.3, patch_artist=True)
            for b in bp0["boxes"]:
                b.set_facecolor("#4C78A8")
                b.set_alpha(0.65)
        if right_data:
            bp1 = ax.boxplot(right_data, positions=right_pos, widths=0.3, patch_artist=True)
            for b in bp1["boxes"]:
                b.set_facecolor("#F58518")
                b.set_alpha(0.65)

        ax.set_ylabel(ylabel, fontsize=FONT_SIZE_LABEL)
        ax.tick_params(axis="both", labelsize=FONT_SIZE)
        ax.grid(axis="y", alpha=0.3)
        if metric == "ratio":
            ax.set_ylim(top=5)

    axes[-1].set_xticks(list(range(len(tools))))
    axes[-1].set_xticklabels([f"({t}, TDT+{t})" for t in tools], rotation=25, ha="right", fontsize=FONT_SIZE)
    axes[-1].set_xlabel("Tool Pair", fontsize=FONT_SIZE_LABEL)
    axes[0].set_title(f"Tool Pair Box Plot ({prefix.upper()})", fontsize=FONT_SIZE_TITLE)

    handles = [
        plt.Line2D([0], [0], color="#4C78A8", lw=8, alpha=0.65),
        plt.Line2D([0], [0], color="#F58518", lw=8, alpha=0.65),
    ]
    axes[0].legend(handles, ["Tool", "TDT+Tool"], loc="upper right", fontsize=FONT_SIZE_LEGEND)

    plt.tight_layout()
    out_png = os.path.join(out_path, f"{prefix}_tool_pair_boxplots.png")
    plt.savefig(out_png, dpi=180)
    plt.close(fig)

    print(f"[box_plot] Wrote: {out_pair_csv}")
    print(f"[box_plot] Wrote: {out_png}")


def plot_throughput_by_input_size(csv_dir, out_path, metric="comp_mb_s", fixed_block_kb=16):
    """
    Plot compression or decompression throughput vs input data size.

    Parameters:
    - csv_dir: Directory containing random_sweep CSV files
    - out_path: Output directory for plots
    - metric: "comp_mb_s" for compression throughput or "decomp_mb_s" for decompression throughput
    - fixed_block_kb: Keep only rows with this block size (KB) for all variants

    Includes:
    - ZSTD Standalone
    - ZSTD Native MT
    - ZSTD Blocked
    - TDT + ZSTD Blocked (with 1, 2, 3, 4 clusters)
    - TDT + ZSTD NoBlock (with 1, 2, 3, 4 clusters)

    Total: 3 + 4 + 4 = 11 lines
    """
    os.makedirs(out_path, exist_ok=True)

    # Load all CSVs from random_sweep directory
    csv_files = sorted(glob.glob(os.path.join(csv_dir, "*.csv")))
    if not csv_files:
        print(f"[plot_throughput_by_input_size] No CSV files found in: {csv_dir}")
        return

    frames = []
    for f in csv_files:
        try:
            df = pd.read_csv(f)
            frames.append(df)
        except Exception as exc:
            print(f"[plot_throughput_by_input_size] Warning - skipping {f}: {exc}")

    if not frames:
        print("[plot_throughput_by_input_size] No valid CSV files could be loaded.")
        return

    all_data = pd.concat(frames, ignore_index=True)

    # Enforce one fixed block size across all variants.
    if "block_kb" in all_data.columns:
        all_data["block_kb"] = pd.to_numeric(all_data["block_kb"], errors="coerce")
        all_data = all_data[all_data["block_kb"] == float(fixed_block_kb)].copy()
    elif "block_bytes" in all_data.columns:
        all_data["block_bytes"] = pd.to_numeric(all_data["block_bytes"], errors="coerce")
        all_data = all_data[all_data["block_bytes"] == float(fixed_block_kb) * 1024.0].copy()
    else:
        print("[plot_throughput_by_input_size] Missing both block_kb and block_bytes columns.")
        return

    if all_data.empty:
        print(
            f"[plot_throughput_by_input_size] No rows found for fixed_block_kb={fixed_block_kb}."
        )
        return

    # Keep only requested ZSTD variants.
    zstd_methods = [
        "Zstd Standalone",
        "Zstd Native MT",
        "Zstd Blocked",
        "TDT + Zstd Blocked",
        "TDT+Zstd NoBlock",
    ]
    all_data = all_data[all_data["method"].isin(zstd_methods)].copy()
    if all_data.empty:
        print("[plot_throughput_by_input_size] No rows left after ZSTD method filtering.")
        return

    # Parse clustering information
    all_data["num_clusters"] = all_data["clustering"].apply(_parse_num_clusters)

    # Filter for TDT methods with 1, 2, 3, 4 clusters
    tdt_methods = ["TDT + Zstd Blocked", "TDT+Zstd NoBlock"]

    # For non-TDT methods, keep only baseline clustering (all in one cluster)
    non_tdt = all_data[~all_data["method"].isin(tdt_methods)].copy()
    non_tdt = non_tdt[non_tdt["num_clusters"] == 1].copy()

    # For TDT methods, keep only 1, 2, 3, 4 clusters
    tdt_data = all_data[all_data["method"].isin(tdt_methods)].copy()
    tdt_data = tdt_data[tdt_data["num_clusters"].isin([1, 2, 3, 4])].copy()

    # Combine
    plot_data = pd.concat([non_tdt, tdt_data], ignore_index=True)

    if plot_data.empty:
        print("[plot_throughput_by_input_size] No data available after filtering.")
        return

    # Check if metric exists
    if metric not in plot_data.columns:
        print(f"[plot_throughput_by_input_size] Metric '{metric}' not found in data.")
        return

    # Convert to numeric
    plot_data[metric] = pd.to_numeric(plot_data[metric], errors="coerce")
    plot_data["input_size_mb"] = pd.to_numeric(plot_data["input_size_mb"], errors="coerce")

    # Group by method and input size, take mean
    grouped = plot_data.groupby(["method", "num_clusters", "input_size_mb"], as_index=False)[metric].mean()

    # Create line label
    def _line_label(row):
        method = row["method"]
        if method in tdt_methods:
            return f"{method} (c={int(row['num_clusters'])})"
        else:
            return method

    grouped["label"] = grouped.apply(_line_label, axis=1)

    # Plot
    fig, ax = plt.subplots(figsize=(16, 10))

    # Plot each method/clustering combination
    for label in grouped["label"].unique():
        subset = grouped[grouped["label"] == label].sort_values("input_size_mb")
        ax.plot(subset["input_size_mb"], subset[metric], marker="o", label=label, linewidth=2)

    xlabel = "Input Data Size (MB)"
    ylabel_map = {
        "comp_mb_s": "Compression Throughput (MB/s)",
        "decomp_mb_s": "Decompression Throughput (MB/s)",
    }
    ylabel = ylabel_map.get(metric, metric)
    title_map = {
        "comp_mb_s": "Compression Throughput vs Input Size",
        "decomp_mb_s": "Decompression Throughput vs Input Size",
    }
    title = title_map.get(metric, f"{metric} vs Input Size")

    ax.set_xlabel(xlabel, fontsize=FONT_SIZE_LABEL)
    ax.set_ylabel(ylabel, fontsize=FONT_SIZE_LABEL)
    ax.set_title(title, fontsize=FONT_SIZE_TITLE, fontweight="bold")
    ax.tick_params(axis="both", labelsize=FONT_SIZE)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=FONT_SIZE_LEGEND, ncol=2, loc="upper right")

    plt.tight_layout()
    metric_name = metric.replace("_", "_")
    out_png = os.path.join(out_path, f"throughput_{metric_name}_bk{fixed_block_kb}.png")
    plt.savefig(out_png, dpi=180)
    plt.close(fig)

    # Also save the data
    out_csv = os.path.join(out_path, f"throughput_{metric}_bk{fixed_block_kb}.csv")
    grouped["fixed_block_kb"] = fixed_block_kb
    grouped.to_csv(out_csv, index=False)

    print(f"[plot_throughput_by_input_size] Using fixed_block_kb={fixed_block_kb}")
    print(f"[plot_throughput_by_input_size] Wrote: {out_png}")
    print(f"[plot_throughput_by_input_size] Wrote: {out_csv}")


def _parse_num_clusters(clustering_str):
    """
    Parse the clustering string to extract number of clusters.
    Examples:
    "[[0,1,2,3]]" -> 1 cluster
    "[[0],[1,2,3]]" -> 2 clusters
    "[[0],[1],[2,3]]" -> 3 clusters
    "[[0],[1],[2],[3]]" -> 4 clusters
    """
    try:
        if pd.isna(clustering_str):
            return 0
        clustering_str = str(clustering_str).strip()
        # Count number of groups (separated by ],[)
        num_clusters = clustering_str.count("],[") + 1
        return num_clusters
    except:
        return 0

CPU_LOG_PATH = "/home/kazem/development/big-data-compression/new_tdt/bench_results_cpu/"
GPU_LOG_PATH = "/home/kazem/development/big-data-compression/new_tdt/bench_results_gpu/"
CPU_LOG_AGG_PATH = "/home/kazem/development/big-data-compression/new_tdt/aggregated_cpu/"
GPU_LOG_AGG_PATH = "/home/kazem/development/big-data-compression/new_tdt/aggregated_gpu/"

def plot_throughput_paper_style(csv_dir, out_path, metric="comp_mb_s", fixed_block_kb=16):
    """
    Plot paper-style throughput curves for ZSTD variants and export as PDF.

    Styling:
    - no title
    - no grid
    - hide top/right spines

    Method lines:
    - ZSTD Sequential                    (Zstd Standalone)
    - ZSTD Parallel                      (Zstd Native MT)
    - ZSTD + Parallel Blocking           (Zstd Blocked)
    - Zstd + TDT                         (TDT+Zstd NoBlock with c=4 only)
    - ZSTD + Parallel Blocking + TDT     (TDT + Zstd Blocked with c=4 only)
    """
    os.makedirs(out_path, exist_ok=True)

    csv_files = sorted(glob.glob(os.path.join(csv_dir, "*.csv")))
    if not csv_files:
        print(f"[plot_throughput_paper_style] No CSV files found in: {csv_dir}")
        return

    frames = []
    for f in csv_files:
        try:
            frames.append(pd.read_csv(f))
        except Exception as exc:
            print(f"[plot_throughput_paper_style] Warning - skipping {f}: {exc}")

    if not frames:
        print("[plot_throughput_paper_style] No valid CSV files could be loaded.")
        return

    data = pd.concat(frames, ignore_index=True)

    # Enforce one fixed block size for all compared variants.
    if "block_kb" in data.columns:
        data["block_kb"] = pd.to_numeric(data["block_kb"], errors="coerce")
        data = data[data["block_kb"] == float(fixed_block_kb)].copy()
    elif "block_bytes" in data.columns:
        data["block_bytes"] = pd.to_numeric(data["block_bytes"], errors="coerce")
        data = data[data["block_bytes"] == float(fixed_block_kb) * 1024.0].copy()
    else:
        print("[plot_throughput_paper_style] Missing both block_kb and block_bytes columns.")
        return

    if data.empty:
        print(f"[plot_throughput_paper_style] No rows found for fixed_block_kb={fixed_block_kb}.")
        return

    if metric not in data.columns:
        print(f"[plot_throughput_paper_style] Metric '{metric}' not found in data.")
        return

    keep_methods = [
        "Zstd Standalone",
        "Zstd Native MT",
        "Zstd Blocked",
        "TDT+Zstd NoBlock",
        "TDT + Zstd Blocked",
    ]
    data = data[data["method"].isin(keep_methods)].copy()
    if data.empty:
        print("[plot_throughput_paper_style] No rows left after method filtering.")
        return

    data["num_clusters"] = data["clustering"].apply(_parse_num_clusters)
    data[metric] = pd.to_numeric(data[metric], errors="coerce")
    data["input_size_mb"] = pd.to_numeric(data["input_size_mb"], errors="coerce")
    data = data.dropna(subset=[metric, "input_size_mb"])

    # Non-TDT baselines: keep baseline clustering only.
    non_tdt = data[data["method"].isin(["Zstd Standalone", "Zstd Native MT", "Zstd Blocked"])].copy()
    non_tdt = non_tdt[non_tdt["num_clusters"] == 1].copy()
    non_tdt = non_tdt.groupby(["method", "input_size_mb"], as_index=False)[metric].mean()

    # TDT NoBlock line: select c=4 only.
    tdt = data[data["method"] == "TDT+Zstd NoBlock"].copy()
    tdt = tdt[tdt["num_clusters"] == 4].copy()
    tdt_avg = tdt.groupby(["input_size_mb"], as_index=False)[metric].mean()
    tdt_avg["method"] = "TDT+Zstd NoBlock (c4)"

    # TDT Blocked line: select c=4 only.
    tdt_blocked = data[data["method"] == "TDT + Zstd Blocked"].copy()
    tdt_blocked = tdt_blocked[tdt_blocked["num_clusters"] == 4].copy()
    tdt_blocked_avg = tdt_blocked.groupby(["input_size_mb"], as_index=False)[metric].mean()
    tdt_blocked_avg["method"] = "TDT + Zstd Blocked (c4)"

    plot_df = pd.concat([non_tdt, tdt_avg, tdt_blocked_avg], ignore_index=True)
    if plot_df.empty:
        print("[plot_throughput_paper_style] No data available after aggregation.")
        return

    display_map = {
        "Zstd Standalone": "zstd (sequential)",
        "Zstd Native MT": "zstd (parallel)",
        "TDT+Zstd NoBlock (c4)": "zstd + TDT",
        "Zstd Blocked": "zstd + parallel blocking",
        "TDT + Zstd Blocked (c4)": "zstd + parallel blocking + TDT",
    }
    plot_df["display_method"] = plot_df["method"].map(display_map)
    plot_df = plot_df.dropna(subset=["display_method"]).copy()

    # Normalize by ZSTD Sequential at each input size.
    baseline = (
        plot_df[plot_df["display_method"] == "zstd (sequential)"]
        [["input_size_mb", metric]]
        .rename(columns={metric: "baseline_value"})
    )
    baseline = baseline.drop_duplicates(subset=["input_size_mb"])
    plot_df = plot_df.merge(baseline, on="input_size_mb", how="left")
    plot_df = plot_df[(plot_df["baseline_value"] > 0)].copy()
    plot_df["speedup"] = plot_df[metric] / plot_df["baseline_value"]
    plot_df = plot_df.dropna(subset=["speedup"])

    draw_order = [
        "zstd (sequential)",
        "zstd (parallel)",
        "zstd + TDT",
        "zstd + parallel blocking",
        "zstd + parallel blocking + TDT",
    ]

    fig, ax = plt.subplots(figsize=(12, 8))
    for name in draw_order:
        d = plot_df[plot_df["display_method"] == name].sort_values("input_size_mb")
        if d.empty:
            continue
        ax.plot(d["input_size_mb"], d["speedup"], marker="o", linewidth=2, label=name)

    ax.set_xlabel("Input Data Size (MB)", fontsize=FONT_SIZE_LABEL)
    if metric == "comp_mb_s":
        ax.set_ylabel("Compression Speedup", fontsize=FONT_SIZE_LABEL)
    elif metric == "decomp_mb_s":
        ax.set_ylabel("Decompression Speedup", fontsize=FONT_SIZE_LABEL)
    else:
        ax.set_ylabel("Speedup", fontsize=FONT_SIZE_LABEL)

    ax.tick_params(axis="both", labelsize=FONT_SIZE)
    # Paper-style axes (minimal frame).
    ax.grid(False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=FONT_SIZE_LEGEND, loc="upper right")

    plt.tight_layout()
    out_pdf = os.path.join(out_path, f"throughput_{metric}_paper_bk{fixed_block_kb}.pdf")
    plt.savefig(out_pdf)
    plt.close(fig)

    out_csv = os.path.join(out_path, f"throughput_{metric}_paper_bk{fixed_block_kb}.csv")
    csv_df = plot_df[["display_method", "input_size_mb", metric, "speedup"]].copy()
    csv_df["fixed_block_kb"] = fixed_block_kb
    csv_df.to_csv(out_csv, index=False)

    print(f"[plot_throughput_paper_style] Using fixed_block_kb={fixed_block_kb}")
    print(f"[plot_throughput_paper_style] Wrote: {out_pdf}")
    print(f"[plot_throughput_paper_style] Wrote: {out_csv}")


def plot_throughput_paper_style_both(csv_dir, out_path, fixed_block_kb=16):
    """
    Generate both compression and decompression paper-style throughput plots
    side by side in a single 1x2 figure.
    """
    os.makedirs(out_path, exist_ok=True)

    csv_files = sorted(glob.glob(os.path.join(csv_dir, "*.csv")))
    if not csv_files:
        print(f"[plot_throughput_paper_style_both] No CSV files found in: {csv_dir}")
        return

    frames = []
    for f in csv_files:
        try:
            frames.append(pd.read_csv(f))
        except Exception as exc:
            print(f"[plot_throughput_paper_style_both] Warning - skipping {f}: {exc}")

    if not frames:
        print("[plot_throughput_paper_style_both] No valid CSV files could be loaded.")
        return

    data = pd.concat(frames, ignore_index=True)

    # Enforce fixed block size.
    if "block_kb" in data.columns:
        data["block_kb"] = pd.to_numeric(data["block_kb"], errors="coerce")
        data = data[data["block_kb"] == float(fixed_block_kb)].copy()
    elif "block_bytes" in data.columns:
        data["block_bytes"] = pd.to_numeric(data["block_bytes"], errors="coerce")
        data = data[data["block_bytes"] == float(fixed_block_kb) * 1024.0].copy()
    else:
        print("[plot_throughput_paper_style_both] Missing both block_kb and block_bytes columns.")
        return

    if data.empty:
        print(f"[plot_throughput_paper_style_both] No rows found for fixed_block_kb={fixed_block_kb}.")
        return

    keep_methods = [
        "Zstd Standalone",
        "Zstd Native MT",
        "Zstd Blocked",
        "TDT+Zstd NoBlock",
        "TDT + Zstd Blocked",
    ]
    data = data[data["method"].isin(keep_methods)].copy()
    if data.empty:
        print("[plot_throughput_paper_style_both] No rows left after method filtering.")
        return

    data["num_clusters"] = data["clustering"].apply(_parse_num_clusters)
    data["input_size_mb"] = pd.to_numeric(data["input_size_mb"], errors="coerce")

    display_map = {
        "Zstd Standalone": "zstd (sequential)",
        "Zstd Native MT": "zstd (parallel)",
        "TDT+Zstd NoBlock (c4)": "zstd + TDT",
        "Zstd Blocked": "zstd + parallel blocking",
        "TDT + Zstd Blocked (c4)": "zstd + parallel blocking + TDT",
    }
    draw_order = [
        "zstd (sequential)",
        "zstd (parallel)",
        "zstd + TDT",
        "zstd + parallel blocking",
        "zstd + parallel blocking + TDT",
    ]

    metrics = [
        ("comp_mb_s",   "Compression Speedup"),
        ("decomp_mb_s", "Decompression Speedup"),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(22, 8))

    for ax, (metric, ylabel) in zip(axes, metrics):
        if metric not in data.columns:
            print(f"[plot_throughput_paper_style_both] Metric '{metric}' not found.")
            continue

        d = data.copy()
        d[metric] = pd.to_numeric(d[metric], errors="coerce")
        d = d.dropna(subset=[metric, "input_size_mb"])

        # Non-TDT baselines.
        non_tdt = d[d["method"].isin(["Zstd Standalone", "Zstd Native MT", "Zstd Blocked"])].copy()
        non_tdt = non_tdt[non_tdt["num_clusters"] == 1].copy()
        non_tdt = non_tdt.groupby(["method", "input_size_mb"], as_index=False)[metric].mean()

        # TDT NoBlock c=4.
        tdt_nb = d[(d["method"] == "TDT+Zstd NoBlock") & (d["num_clusters"] == 4)].copy()
        tdt_nb = tdt_nb.groupby("input_size_mb", as_index=False)[metric].mean()
        tdt_nb["method"] = "TDT+Zstd NoBlock (c4)"

        # TDT Blocked c=4.
        tdt_bl = d[(d["method"] == "TDT + Zstd Blocked") & (d["num_clusters"] == 4)].copy()
        tdt_bl = tdt_bl.groupby("input_size_mb", as_index=False)[metric].mean()
        tdt_bl["method"] = "TDT + Zstd Blocked (c4)"

        plot_df = pd.concat([non_tdt, tdt_nb, tdt_bl], ignore_index=True)
        plot_df["display_method"] = plot_df["method"].map(display_map)
        plot_df = plot_df.dropna(subset=["display_method"]).copy()

        # Normalize by ZSTD Sequential.
        baseline = (
            plot_df[plot_df["display_method"] == "zstd (sequential)"]
            [["input_size_mb", metric]]
            .rename(columns={metric: "baseline_value"})
            .drop_duplicates(subset=["input_size_mb"])
        )
        plot_df = plot_df.merge(baseline, on="input_size_mb", how="left")
        plot_df = plot_df[plot_df["baseline_value"] > 0].copy()
        plot_df["speedup"] = plot_df[metric] / plot_df["baseline_value"]
        plot_df = plot_df.dropna(subset=["speedup"])

        for name in draw_order:
            subset = plot_df[plot_df["display_method"] == name].sort_values("input_size_mb")
            if subset.empty:
                continue
            ax.plot(subset["input_size_mb"], subset["speedup"], marker="o", linewidth=2, label=name)

        ax.set_xlabel("Input Data Size (MB)", fontsize=FONT_SIZE_LABEL)
        ax.set_ylabel(ylabel, fontsize=FONT_SIZE_LABEL)
        ax.tick_params(axis="both", labelsize=FONT_SIZE)
        ax.grid(False)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        # Show legend only on the right (decompression) subplot
        if metric == "decomp_mb_s":
            ax.legend(frameon=False, fontsize=FONT_SIZE_LEGEND, loc="lower right")
        else:
            ax.get_legend().remove() if ax.get_legend() else None

    plt.tight_layout()
    out_pdf = os.path.join(out_path, f"throughput_both_paper_bk{fixed_block_kb}.pdf")
    plt.savefig(out_pdf)
    plt.close(fig)
    print(f"[plot_throughput_paper_style_both] Wrote: {out_pdf}")


if __name__ == "__main__":
    plot_cpu()
    plot_gpu()

