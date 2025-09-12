# %%writefile /mnt/data/tdt_vs_zstd_report.py
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# ---------- CONFIG ----------
INPUT = Path("/home/jamalids/Documents/Sep 6/measure.csv")  # merged file with SizeMB, zstd_SavedMB, tdt+zstd_SavedMB
OUT_DIR = Path("/home/jamalids/Documents/Sep 6/save")
OUT_DIR.mkdir(parents=True, exist_ok=True)

PER_DATASET_CSV = OUT_DIR / "tdt_vs_zstd_per_dataset.csv"
TOTALS_CSV = OUT_DIR / "tdt_vs_zstd_totals.csv"
PLOT_TOTAL_REL = OUT_DIR / "tdt_vs_zstd_total_relative_improvement.png"
PLOT_TOP15_ABS = OUT_DIR / "tdt_vs_zstd_top15_extra_saved_MB.png"
PLOT_TOP15_PCT = OUT_DIR / "tdt_vs_zstd_top15_relative_pct.png"

# ---------- LOAD ----------
df = pd.read_csv(INPUT)

# Expect columns: SizeMB, zstd_SavedMB, tdt+zstd_SavedMB (already present in user's file)
required_cols = {"SizeMB", "zstd_SavedMB", "tdt+zstd_SavedMB"}
missing = required_cols - set(df.columns)
if missing:
    raise ValueError(f"Input is missing required columns: {missing}")

# ---------- COMPUTE TOTALS ----------
total_size = pd.to_numeric(df["SizeMB"], errors="coerce").sum()
total_zstd_saved = pd.to_numeric(df["zstd_SavedMB"], errors="coerce").sum()
total_tdt_saved  = pd.to_numeric(df["tdt+zstd_SavedMB"], errors="coerce").sum()
extra_saved = total_tdt_saved - total_zstd_saved
rel_improvement_pct = (extra_saved / total_zstd_saved) * 100 if total_zstd_saved > 0 else float("nan")

totals = pd.DataFrame([{
    "total_original_MB": total_size,
    "total_saved_by_zstd_MB": total_zstd_saved,
    "total_saved_by_tdt_plus_zstd_MB": total_tdt_saved,
    "extra_saved_MB": extra_saved,
    "relative_improvement_percent": rel_improvement_pct
}])
totals.to_csv(TOTALS_CSV, index=False)

# ---------- PER-DATASET ----------
df["extra_saved_MB"] = pd.to_numeric(df["tdt+zstd_SavedMB"], errors="coerce") - pd.to_numeric(df["zstd_SavedMB"], errors="coerce")
df["extra_saved_pct"] = (df["extra_saved_MB"] / pd.to_numeric(df["zstd_SavedMB"], errors="coerce")) * 100

per_dataset_cols = ["dataset","Application","Domain","SizeMB","zstd_SavedMB","tdt+zstd_SavedMB","extra_saved_MB","extra_saved_pct"]
per_dataset = df[[c for c in per_dataset_cols if c in df.columns]].copy()
per_dataset.sort_values("extra_saved_MB", ascending=False, inplace=True)
per_dataset.to_csv(PER_DATASET_CSV, index=False)

# ---------- PLOTS ----------
# 1) Total relative improvement plot (simple 2-bar with annotation)
plt.figure(figsize=(6,6))
labels = ["Zstd", "TDT+Zstd"]
savings = [total_zstd_saved, total_tdt_saved]
plt.bar(labels, savings)
plt.ylabel("Total Storage Saved (MB)")
plt.title("Relative Improvement of TDT+Zstd vs Zstd")
# Absolute value labels
for i, v in enumerate(savings):
    plt.text(i, v + max(savings)*0.02, f"{v:,.0f} MB", ha="center", va="bottom")
# Annotation with delta and relative %
y_mid = (total_zstd_saved + total_tdt_saved)/2
plt.annotate(f"+{extra_saved:,.0f} MB\n(+{rel_improvement_pct:.1f}%)",
             xy=(0.5, y_mid), xytext=(1.15, y_mid),
             arrowprops=dict(arrowstyle="->", lw=2),
             ha="left", va="center")
plt.tight_layout()
plt.savefig(PLOT_TOTAL_REL, dpi=200)
plt.close()

# 2) Top-15 absolute extra saved (MB)
top15_abs = per_dataset.head(15)
plt.figure(figsize=(12,6))
plt.bar(top15_abs["dataset"], top15_abs["extra_saved_MB"])
plt.xticks(rotation=60, ha="right")
plt.ylabel("Extra Storage Saved (MB)")
plt.title("Per-Dataset Extra Storage Saved by TDT+Zstd vs Zstd (Top 15 by MB)")
for i, v in enumerate(top15_abs["extra_saved_MB"]):
    plt.text(i, v + max(top15_abs["extra_saved_MB"])*0.01, f"{v:,.1f}", ha="center", va="bottom")
plt.tight_layout()
plt.savefig(PLOT_TOP15_ABS, dpi=200)
plt.close()

# 3) Top-15 relative % improvement
top15_pct = per_dataset.sort_values("extra_saved_pct", ascending=False).head(15)
plt.figure(figsize=(12,6))
plt.bar(top15_pct["dataset"], top15_pct["extra_saved_pct"])
plt.xticks(rotation=60, ha="right")
plt.ylabel("Relative Improvement (%)")
plt.title("Per-Dataset Relative Improvement of TDT+Zstd vs Zstd (Top 15 by %)")
for i, v in enumerate(top15_pct["extra_saved_pct"]):
    plt.text(i, v + max(top15_pct["extra_saved_pct"])*0.01, f"{v:,.1f}%", ha="center", va="bottom")
plt.tight_layout()
plt.savefig(PLOT_TOP15_PCT, dpi=200)
plt.close()

print("WROTE:")
print(TOTALS_CSV)
print(PER_DATASET_CSV)
print(PLOT_TOTAL_REL)
print(PLOT_TOP15_ABS)
print(PLOT_TOP15_PCT)
