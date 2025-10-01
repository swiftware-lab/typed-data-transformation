# # Build three box plots (Ratio, CompThroughput, DecompThroughput) grouped by Method on the x-axis,
# # with separate boxes per Mode inside each method group. Then stitch them into a single panel image.
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# from matplotlib.patches import Patch
# from pathlib import Path
# import re
# from PIL import Image
#
# # --- Inputs: three CSVs (method inferred from filename) ---
# files = [
#     ("/home/jamalids/Documents/gpuff/gdeflate.csv", "GDEFLATE"),
#     ("/home/jamalids/Documents/gpuff/lz4.csv", "LZ4"),
#     ("/home/jamalids/Documents/gpuff/zstd.csv", "ZSTD"),
# ]
#
# # --- Helpers ---
# def detect_col(df, primary, patterns):
#     if primary in df.columns:
#         return primary
#     for c in df.columns:
#         if c.lower() == primary.lower():
#             return c
#     for c in df.columns:
#         low = c.lower()
#         for pat in patterns:
#             if pat in low:
#                 return c
#     return None
#
# def clean_mode(val):
#     if isinstance(val, str):
#         m = re.match(r"\s*([^(\[]+)", val)
#         if m:
#             return m.group(1).strip()
#     return str(val)
#
# # --- Load data and collect arrays ---
# metrics = ["Ratio", "CompThroughput", "DecompThroughput"]
# metric_labels = {
#     "Ratio": "Compression Ratio (Orig/Compressed)",
#     "CompThroughput": "Compression Throughput (GB/s)",
#     "DecompThroughput": "Decompression Throughput (GB/s)",
# }
#
# # structure: data[metric][method][mode] -> np.array
# data = {m: {} for m in metrics}
# all_modes = set()
# methods = [name for _, name in files]
#
# for path, method in files:
#     try:
#         df = pd.read_csv(path)
#     except Exception as e:
#         print(f"[WARN] Failed to read {path}: {e}")
#         continue
#
#     mode_col = detect_col(df, "Mode", ["mode"])
#     cr_col = detect_col(df, "Ratio", ["comp_ratio","compressionratio","compression_ratio","cr","ratio"])
#     ct_col = detect_col(df, "CompThroughput", ["comp_throughput","compression_throughput","ct_gb","ct","compress_throughput","compression throughput"])
#     dt_col = detect_col(df, "DecompThroughput", ["decomp_throughput","decompression_throughput","dt_gb","dt","decompress_throughput","decompression throughput"])
#
#     cols = {"Ratio": cr_col, "CompThroughput": ct_col, "DecompThroughput": dt_col}
#     if mode_col is None:
#         print(f"[WARN] No 'Mode' in {method}, skipping.")
#         continue
#
#     df["_mode"] = df[mode_col].apply(clean_mode)
#     for k, col in cols.items():
#         if col is None or col not in df.columns:
#             continue
#         vals = pd.to_numeric(df[col], errors="coerce")
#         # For log scale, drop non-positive values (log undefined)
#         mask_pos = vals > 0
#         dropped = (~mask_pos & vals.notna()).sum()
#         if dropped:
#             print(f"[WARN] Dropped {dropped} non-positive values for {k} in {method} due to log scale.")
#         vals = vals.where(mask_pos)
#         for mode_name, grp in df.assign(_val=vals).dropna(subset=["_val"]).groupby("_mode"):
#             all_modes.add(mode_name)
#             data[k].setdefault(method, {}).setdefault(mode_name, np.array(grp["_val"].values))
#
# # Normalize order of modes (consistent across plots)
# mode_list = sorted(all_modes)
#
# # --- Function to create a grouped boxplot per metric (y-axis on log scale) ---
# def plot_grouped_box(metric_key, outpath):
#     fig, ax = plt.subplots(figsize=(9, 5.5))
#     # Build positions
#     group_width = len(mode_list) + 1  # +1 gap between groups
#     positions = []
#     box_data = []
#
#     for i, method in enumerate(methods):
#         for j, mode_name in enumerate(mode_list):
#             series = data[metric_key].get(method, {}).get(mode_name, None)
#             if series is None or len(series) == 0:
#                 continue
#             x = i * group_width + j + 1  # +1 so first box isn't at 0
#             positions.append(x)
#             box_data.append(series)
#
#     # Map each box to a mode for legend
#     mode_for_box = []
#     for i, method in enumerate(methods):
#         for j, mode_name in enumerate(mode_list):
#             series = data[metric_key].get(method, {}).get(mode_name, None)
#             if series is None or len(series) == 0:
#                 continue
#             mode_for_box.append(mode_name)
#
#     if not box_data:
#         print(f"[WARN] No data for {metric_key}; skip making chart.")
#         plt.close(fig)
#         return None
#
#     # Exactly two colors: Whole vs Component (use default color cycle)
#     cycle = plt.rcParams['axes.prop_cycle'].by_key().get('color', ['#1f77b4', '#ff7f0e'])
#     whole_color, component_color = cycle[0], cycle[1]
#
#     def is_component(mode_name: str) -> bool:
#         s = str(mode_name).lower()
#         # treat anything containing 'component' or 'tdt' as component
#         return ('component' in s) or ('tdt' in s)
#
#     bp = ax.boxplot(
#         box_data,
#         positions=positions,
#         widths=0.6,
#         showmeans=True,
#         patch_artist=True  # enable facecolor fill for coloring
#     )
#
#     # Apply colors per box (only change)
#     for box, m in zip(bp["boxes"], mode_for_box):
#         box.set_facecolor(component_color if is_component(m) else whole_color)
#         box.set_alpha(0.85)
#         box.set_edgecolor("black")
#
#     # Keep default styles but ensure visibility
#     for median in bp["medians"]:
#         median.set_color("black")
#         median.set_linewidth(1.2)
#     for whisker in bp["whiskers"]:
#         whisker.set_color("black")
#     for cap in bp["caps"]:
#         cap.set_color("black")
#     for mean in bp["means"]:
#         mean.set_marker("o")
#         mean.set_markerfacecolor("white")
#         mean.set_markeredgecolor("black")
#         mean.set_markersize(4)
#
#     # X ticks at the center of each method group
#     centers = [i * group_width + (len(mode_list)-1)/2 + 1 for i in range(len(methods))]
#     ax.set_xticks(centers)
#     ax.set_xticklabels(methods)
#     ax.set_title(f"{' '.join(metric_key.split())} by Method (grouped by Mode)")
#     ax.set_xlabel("Method")
#     ax.set_ylabel(metric_labels.get(metric_key, metric_key))
#
#     # Log scale on Y
#     ax.set_yscale("log")
#
#     # Light grid for readability
#     ax.grid(True, which="both", axis="y", linestyle="--", alpha=0.4)
#
#     # Legend: exactly two entries if present
#     has_component = any(is_component(m) for m in mode_for_box)
#     has_whole = any(not is_component(m) for m in mode_for_box)
#     handles = []
#     if has_whole:
#         handles.append(Patch(facecolor=whole_color, edgecolor="black", alpha=0.85, label="Whole"))
#     if has_component:
#         handles.append(Patch(facecolor=component_color, edgecolor="black", alpha=0.85, label="Component"))
#     if handles:
#         ax.legend(handles=handles, title="Mode")
#
#     fig.tight_layout()
#     out = Path(outpath)
#     fig.savefig(out, dpi=150)
#     plt.close(fig)
#     print(f"[OK] Saved: {out}")
#     return out
#
# # Create the three separate boxplot images
# out1 = plot_grouped_box("Ratio", "/home/jamalids/Documents/gpuff/box_panel_ratio.png")
# out2 = plot_grouped_box("CompThroughput", "/home/jamalids/Documents/gpuff/box_panel_comp.png")  # fixed path
# out3 = plot_grouped_box("DecompThroughput", "/home/jamalids/Documents/gpuff/box_panel_decomp.png")
#
# # --- Stitch the three images vertically into a single panel without using subplots for charts ---
# paths = [p for p in [out1, out2, out3] if p is not None]
# if paths:
#     imgs = [Image.open(p) for p in paths]
#     max_w = max(img.width for img in imgs)
#     total_h = sum(img.height for img in imgs)
#     panel = Image.new("RGB", (max_w, total_h), (255, 255, 255))
#     y = 0
#     for img in imgs:
#         x = (max_w - img.width) // 2
#         panel.paste(img, (x, y))
#         y += img.height
#     panel_path = "/home/jamalids/Documents/gpuff/boxplots_panel_methods_modes.png"
#     panel.save(panel_path)
#     print(f"[OK] Combined panel saved: {panel_path}")
# else:
#     print("[WARN] No charts were created; cannot build panel.")
# Build three box plots (Ratio, CompThroughput, DecompThroughput) grouped by Method on the x-axis,
# with separate boxes per Mode inside each method group. Then stitch them into a single panel image.
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from pathlib import Path
import re
from PIL import Image

# --- Inputs: three CSVs (method inferred from filename) ---
files = [
    ("/home/jamalids/Documents/gpuff/new/GDeflate.csv", "GDEFLATE"),
    ("/home/jamalids/Documents/gpuff/new/lz4.csv", "LZ4"),
    ("/home/jamalids/Documents/gpuff/new/zstd.csv", "ZSTD"),
]

# --- Helpers ---
def detect_col(df, primary, patterns):
    if primary in df.columns:
        return primary
    for c in df.columns:
        if c.lower() == primary.lower():
            return c
    for c in df.columns:
        low = c.lower()
        for pat in patterns:
            if pat in low:
                return c
    return None

def clean_mode(val):
    if isinstance(val, str):
        m = re.match(r"\s*([^(\[]+)", val)
        if m:
            return m.group(1).strip()
    return str(val)

# --- Load data and collect arrays ---
metrics = ["Ratio", "CompThroughput", "DecompThroughput"]
metric_labels = {
    "Ratio": "Compression Ratio (Orig/Compressed)",
    "CompThroughput": "Compression Throughput (GB/s)",
    "DecompThroughput": "Decompression Throughput (GB/s)",
}

# structure: data[metric][method][mode] -> np.array
data = {m: {} for m in metrics}
all_modes = set()
methods = [name for _, name in files]

for path, method in files:
    try:
        df = pd.read_csv(path)
    except Exception as e:
        print(f"[WARN] Failed to read {path}: {e}")
        continue

    mode_col = detect_col(df, "Mode", ["mode"])
    cr_col = detect_col(df, "Ratio", ["comp_ratio","compressionratio","compression_ratio","cr","ratio"])
    ct_col = detect_col(df, "CompThroughput", ["comp_throughput","compression_throughput","ct_gb","ct","compress_throughput","compression throughput"])
    dt_col = detect_col(df, "DecompThroughput", ["decomp_throughput","decompression_throughput","dt_gb","dt","decompress_throughput","decompression throughput"])

    cols = {"Ratio": cr_col, "CompThroughput": ct_col, "DecompThroughput": dt_col}
    if mode_col is None:
        print(f"[WARN] No 'Mode' in {method}, skipping.")
        continue

    df["_mode"] = df[mode_col].apply(clean_mode)
    for k, col in cols.items():
        if col is None or col not in df.columns:
            continue
        vals = pd.to_numeric(df[col], errors="coerce")
        # (No log scale) keep zeros/negatives; just drop NaNs
        for mode_name, grp in df.assign(_val=vals).dropna(subset=["_val"]).groupby("_mode"):
            all_modes.add(mode_name)
            data[k].setdefault(method, {}).setdefault(mode_name, np.array(grp["_val"].values))

# Normalize order of modes (consistent across plots)
mode_list = sorted(all_modes)

# --- Function to create a grouped boxplot per metric (linear y-axis) ---
def plot_grouped_box(metric_key, outpath):
    fig, ax = plt.subplots(figsize=(9, 5.5))
    # Build positions
    group_width = len(mode_list) + 1  # +1 gap between groups
    positions = []
    box_data = []

    for i, method in enumerate(methods):
        for j, mode_name in enumerate(mode_list):
            series = data[metric_key].get(method, {}).get(mode_name, None)
            if series is None or len(series) == 0:
                continue
            x = i * group_width + j + 1  # +1 so first box isn't at 0
            positions.append(x)
            box_data.append(series)

    # Map each box to a mode for legend & coloring
    mode_for_box = []
    for i, method in enumerate(methods):
        for j, mode_name in enumerate(mode_list):
            series = data[metric_key].get(method, {}).get(mode_name, None)
            if series is None or len(series) == 0:
                continue
            mode_for_box.append(mode_name)

    if not box_data:
        print(f"[WARN] No data for {metric_key}; skip making chart.")
        plt.close(fig)
        return None

    # Exactly two colors: Whole vs Component (use default color cycle)
    cycle = plt.rcParams['axes.prop_cycle'].by_key().get('color', ['#1f77b4', '#ff7f0e'])
    whole_color, component_color = cycle[0], cycle[1]

    def is_component(mode_name: str) -> bool:
        s = str(mode_name).lower()
        # treat anything containing 'component' or 'tdt' as component
        return ('component' in s) or ('tdt' in s)

    bp = ax.boxplot(
        box_data,
        positions=positions,
        widths=0.6,
        showmeans=True,
        patch_artist=True  # enable facecolor fill for coloring
    )

    # Apply colors per box
    for box, m in zip(bp["boxes"], mode_for_box):
        box.set_facecolor(component_color if is_component(m) else whole_color)
        box.set_alpha(0.85)
        box.set_edgecolor("black")

    # Make key artists visible
    for median in bp["medians"]:
        median.set_color("black")
        median.set_linewidth(1.2)
    for whisker in bp["whiskers"]:
        whisker.set_color("black")
    for cap in bp["caps"]:
        cap.set_color("black")
    for mean in bp["means"]:
        mean.set_marker("o")
        mean.set_markerfacecolor("white")
        mean.set_markeredgecolor("black")
        mean.set_markersize(4)

    # X ticks at the center of each method group
    centers = [i * group_width + (len(mode_list)-1)/2 + 1 for i in range(len(methods))]
    ax.set_xticks(centers)
    ax.set_xticklabels(methods)
    ax.set_title(f"{' '.join(metric_key.split())} by Method (grouped by Mode)")
    ax.set_xlabel("Method")
    ax.set_ylabel(metric_labels.get(metric_key, metric_key))

    # Linear y-axis (default) — no log scale
    ax.set_yscale("linear")  # optional explicit

    # Light grid for readability
    ax.grid(True, which="both", axis="y", linestyle="--", alpha=0.4)

    # Legend: exactly two entries if present
    has_component = any(is_component(m) for m in mode_for_box)
    has_whole = any(not is_component(m) for m in mode_for_box)
    handles = []
    if has_whole:
        handles.append(Patch(facecolor=whole_color, edgecolor="black", alpha=0.85, label="Whole"))
    if has_component:
        handles.append(Patch(facecolor=component_color, edgecolor="black", alpha=0.85, label="Component"))
    if handles:
        ax.legend(handles=handles, title="Mode")

    fig.tight_layout()
    out = Path(outpath)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"[OK] Saved: {out}")
    return out

# Create the three separate boxplot images
out1 = plot_grouped_box("Ratio", "/home/jamalids/Documents/gpuff/new/box_panel_ratio.png")
out2 = plot_grouped_box("CompThroughput", "/home/jamalids/Documents/gpuff/new/box_panel_comp.png")
out3 = plot_grouped_box("DecompThroughput", "/home/jamalids/Documents/gpuff/new/box_panel_decomp.png")

# --- Stitch the three images vertically into a single panel without using subplots for charts ---
paths = [p for p in [out1, out2, out3] if p is not None]
if paths:
    imgs = [Image.open(p) for p in paths]
    max_w = max(img.width for img in imgs)
    total_h = sum(img.height for img in imgs)
    panel = Image.new("RGB", (max_w, total_h), (255, 255, 255))
    y = 0
    for img in imgs:
        x = (max_w - img.width) // 2
        panel.paste(img, (x, y))
        y += img.height
    panel_path = "/home/jamalids/Documents/gpuff/new/boxplots_panel_methods_modes1.png"
    panel.save(panel_path)
    print(f"[OK] Combined panel saved: {panel_path}")
else:
    print("[WARN] No charts were created; cannot build panel.")
