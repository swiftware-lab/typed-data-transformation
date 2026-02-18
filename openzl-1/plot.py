import pandas as pd
import matplotlib.pyplot as plt

in_path = "/home/jamalids/Documents/4/tdt_merged.csv"
df = pd.read_csv(in_path)

# Normalize dataset name column
if "dataset name" not in df.columns:
    for alt in ["dataset", "dataset_name", "name"]:
        if alt in df.columns:
            df = df.rename(columns={alt: "dataset name"})
            break
if "dataset name" not in df.columns:
    raise KeyError("Could not find 'dataset name' column.")

df = df.sort_values("dataset name").reset_index(drop=True)

def _save_line_plot(x, plot_df, out_png, title):
    plt.figure(figsize=(12, 5))
    for c in plot_df.columns:
        if c == "dataset name":
            continue
        y = pd.to_numeric(plot_df[c], errors="coerce")
        plt.plot(x, y, marker="o", linewidth=1.5, label=c.replace(" ratio", ""))
    plt.title(title)
    plt.xlabel("dataset name")
    plt.ylabel("compression ratio")
    plt.xticks(rotation=45, ha="right")
    plt.grid(True, which="both", linestyle=":", linewidth=0.6)
    plt.legend(fontsize=8, ncols=1, loc="best")
    plt.tight_layout()
    plt.savefig(out_png, dpi=220)
    plt.close()

# Standard (baseline) columns (kept as "standard ..." in legend)
std_cols = sorted(
    c for c in df.columns
    if isinstance(c, str) and c.startswith("standard openzl_") and c.endswith(" ratio")
)

# 1) TDT col-order + standard (standard labels unchanged)
tdt_col_cols = sorted(
    c for c in df.columns
    if isinstance(c, str) and c.startswith("TDT_") and "col-order ratio" in c
)

out_col = "/home/jamalids/Documents/4/ratios_TDT_col_order_lines.png"
if tdt_col_cols:
    plot_df = df[["dataset name"] + tdt_col_cols + std_cols]
    _save_line_plot(
        x=df["dataset name"].astype(str).tolist(),
        plot_df=plot_df,
        out_png=out_col,
        title="OpenZL ratios by dataset",
    )

# 2) TDT row-order + standard (standard labels unchanged)
tdt_row_cols = sorted(
    c for c in df.columns
    if isinstance(c, str) and c.startswith("TDT_") and "row-order ratio" in c
)

out_row = "/home/jamalids/Documents/4/ratios_TDT_row_order_lines.png"
if tdt_row_cols:
    plot_df = df[["dataset name"] + tdt_row_cols + std_cols]
    _save_line_plot(
        x=df["dataset name"].astype(str).tolist(),
        plot_df=plot_df,
        out_png=out_row,
        title="OpenZL ratios by dataset",
    )

print("Wrote:")
print(out_col)
print(out_row)
