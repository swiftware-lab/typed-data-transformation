#!/usr/bin/env python3
import argparse
import pandas as pd
import numpy as np
from io import StringIO
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import os
import sys
import matplotlib.ticker as mticker


def main():
    ap = argparse.ArgumentParser(description="Entropy-moving-average plot with meta read from file (no hard-coded D1..D41).")
    ap.add_argument("--comb", required=True, help="Path to combine_all.csv (merged tools)")
    ap.add_argument("--fpzip", required=True, help="Path to fpzip_all.csv")
    ap.add_argument("--meta", required=True, help="Path to DatasetId.csv (must contain Entropy and either DatasetName or (Application,Type))")
    ap.add_argument("--out-dir", required=True, help="Output directory for plots and CSVs")
    ap.add_argument("--window", type=int, default=10, help="Moving average window (default: 10)")
    args = ap.parse_args()

    comb_path = Path(args.comb)
    fp_path   = Path(args.fpzip)
    meta_path = Path(args.meta)
    out_dir   = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # -------------------- Load inputs --------------------
    def smart_read_csv(p: Path) -> pd.DataFrame:
        try:
            return pd.read_csv(p, sep=None, engine="python")
        except Exception:
            pass
        try:
            return pd.read_csv(p, sep="\t")
        except Exception:
            pass
        return pd.read_csv(p)

    try:
        comb = smart_read_csv(comb_path)
    except Exception as e:
        print(f"[ERROR] Failed to read {comb_path}: {e}", file=sys.stderr)
        raise

    try:
        fp = smart_read_csv(fp_path)
    except Exception as e:
        print(f"[ERROR] Failed to read {fp_path}: {e}", file=sys.stderr)
        raise

    try:
        meta = smart_read_csv(meta_path)
    except Exception as e:
        print(f"[ERROR] Failed to read {meta_path}: {e}", file=sys.stderr)
        raise

    # -------------------- Build meta from your file --------------------
    # Expect either a 'DatasetName' column, or ('Application','Type') pair to build names.
    def make_dsname(app, typ):
        base = str(app).replace('-', '_')
        if typ == 'S':
            return f"{base}_f32"
        elif typ == 'D':
            return f"{base}_f64"
        else:
            return base

    if "DatasetName" in meta.columns:
        # Normalize the provided DatasetName if needed (keep the original content)
        meta["DatasetName"] = meta["DatasetName"].astype(str)
    elif "Application" in meta.columns and "Type" in meta.columns:
        meta["DatasetName"] = [make_dsname(a, t) for a, t in zip(meta["Application"], meta["Type"])]
    else:
        raise RuntimeError(f"{meta_path.name} must contain 'DatasetName' or both 'Application' and 'Type' columns.")

    # Special case for *_tw datasets (use raw 'Application' as the DatasetName)
    if "Application" in meta.columns:
        mask_tw = meta["Application"].astype(str).str.endswith("_tw")
        meta.loc[mask_tw, "DatasetName"] = meta.loc[mask_tw, "Application"].astype(str)

    if "Entropy" not in meta.columns:
        raise RuntimeError(f"{meta_path.name} must contain 'Entropy' column.")

    # -------------------- Helpers --------------------
    def norm_ds(s: str) -> str:
        s = str(s).strip().replace("\\","/").lstrip("/")
        if "/" in s:
            s = s.split("/")[-1]
        for ext in (".csv",".tsv",".bin",".gz",".txt"):
            if s.lower().endswith(ext):
                s = s[:-len(ext)]
                break
        return s

    # -------------------- Build long data from 'comb' --------------------
    if "dataset" not in comb.columns:
        raise RuntimeError(f"{comb_path.name} missing required column: 'dataset'")

    long_frames = []

    # zstd
    if "zstd" in comb.columns:
        sub = comb[["dataset","zstd"]].rename(columns={"dataset":"DatasetName","zstd":"CompressionRatio"}).copy()
        sub["tool"] = "zstd"
        long_frames.append(sub)

    # TDT+zstd (hunt for variants)
    tdt_candidates = [c for c in comb.columns if c.lower().replace("_","") in {"tdt+zstd","tdtzstd","tdtpluszstd"}]
    if tdt_candidates:
        tc = tdt_candidates[0]
        sub = comb[["dataset", tc]].rename(columns={"dataset":"DatasetName", tc:"CompressionRatio"}).copy()
        sub["tool"] = "TDT+zstd"
        long_frames.append(sub)

    # alp
    if "alp" in comb.columns:
        sub = comb[["dataset","alp"]].rename(columns={"dataset":"DatasetName","alp":"CompressionRatio"}).copy()
        sub["tool"] = "alp"
        long_frames.append(sub)

    # elf (prefer 'ElfCompressor' if present; else any 'elf' column)
    elf_col = None
    if "ElfCompressor" in comb.columns:
        elf_col = "ElfCompressor"
    else:
        for c in comb.columns:
            if "elf" in c.lower():
                elf_col = c
                break
    if elf_col:
        sub = comb[["dataset", elf_col]].rename(columns={"dataset":"DatasetName", elf_col:"CompressionRatio"}).copy()
        sub["tool"] = "elf"
        long_frames.append(sub)

    tools_from_comb = pd.concat(long_frames, ignore_index=True) if long_frames else pd.DataFrame(columns=["DatasetName","CompressionRatio","tool"])
    tools_from_comb["DatasetName"] = tools_from_comb["DatasetName"].map(norm_ds)

    # -------------------- FPZIP long --------------------
    fp_ds_col    = "Dataset" if "Dataset" in fp.columns else ("DatasetName" if "DatasetName" in fp.columns else None)
    fp_ratio_col = "FPZIP_Ratio" if "FPZIP_Ratio" in fp.columns else ("CompressionRatio" if "CompressionRatio" in fp.columns else None)
    if fp_ds_col is None or fp_ratio_col is None:
        raise RuntimeError(f"{fp_path.name} missing dataset/ratio columns (looked for 'Dataset'/'DatasetName' and 'FPZIP_Ratio'/'CompressionRatio').")

    fp_long = fp[[fp_ds_col, fp_ratio_col]].rename(columns={fp_ds_col:"DatasetName", fp_ratio_col:"CompressionRatio"}).copy()
    fp_long["DatasetName"] = fp_long["DatasetName"].map(norm_ds)
    fp_long["tool"] = "fpzip"

    # -------------------- Overlap (datasets present in BOTH files) --------------------
    comb_ds = set(tools_from_comb["DatasetName"].dropna().unique())
    fp_ds   = set(fp_long["DatasetName"].dropna().unique())
    both_ds = sorted(comb_ds & fp_ds)

    print(f"[INFO] datasets in comb: {len(comb_ds)}")
    print(f"[INFO] datasets in fp  : {len(fp_ds)}")
    print(f"[INFO] datasets in BOTH: {len(both_ds)}")
    for name in both_ds[:30]:
        print("  -", name)
    if len(both_ds) > 30:
        print("  ...")

    both_out = out_dir / "datasets_in_both.csv"
    pd.Series(both_ds, name="DatasetName").to_csv(both_out, index=False)
    print(f"[INFO] wrote: {both_out}")

    # -------------------- Combine all tools, then keep meta ∩ overlap --------------------
    tools_long = pd.concat([tools_from_comb, fp_long], ignore_index=True)
    tools_long["DatasetName"] = tools_long["DatasetName"].map(norm_ds)

    want_meta = set(meta["DatasetName"].astype(str).tolist())
    want_both = set(both_ds)
    tools_long = tools_long[tools_long["DatasetName"].isin(want_meta & want_both)].copy()

    # Merge Entropy for sorting
    tools_long = tools_long.merge(meta[["DatasetName","Entropy"]], on="DatasetName", how="left")

    # -------------------- Moving average per tool (sorted by Entropy) --------------------
    window = int(args.window)
    ma_frames = []
    for tool, grp in tools_long.groupby("tool"):
        g = grp.dropna(subset=["Entropy", "CompressionRatio"]).sort_values("Entropy").reset_index(drop=True)
        if len(g) == 0:
            continue
        g["MA"] = g["CompressionRatio"].rolling(window, min_periods=1).mean()
        g["Entropy_Sorted"] = g["Entropy"]
        g["tool"] = tool
        ma_frames.append(g)

    ma_df = pd.concat(ma_frames, ignore_index=True) if ma_frames else pd.DataFrame(columns=["tool","Entropy_Sorted","MA"])

    # ---------- Color helpers & palette ----------
    def lighten_hex(hex_color: str, amount: float = 0.40) -> str:
        r, g, b = mcolors.to_rgb(hex_color)
        r = r + (1.0 - r) * amount
        g = g + (1.0 - g) * amount
        b = b + (1.0 - b) * amount
        return mcolors.to_hex((r, g, b), keep_alpha=False)

    BASE_BLUE   = "#1f77b4"                    # TDT+Zstd
    _ZSTD_LIGHT = lighten_hex(BASE_BLUE, 0.40) # Zstd (lighter shade)

    def pretty_label(raw: str) -> str:
        r = str(raw).strip()
        low = r.lower()
        if low == "tdt+zstd": return "TDT+Zstd"
        if low == "zstd":     return "Zstd"
        if low == "alp":      return "ALP"
        if low == "elf":      return "ELF"
        if low == "chimpn":   return "ChimpN"
        if low == "gorilla":  return "Gorilla"
        if low == "chimp":    return "Chimp"
        if low == "fpzip":    return "fpzip"
        return r

    base_colors = {
        "TDT+Zstd": BASE_BLUE,
        "Zstd":     _ZSTD_LIGHT,
        "ALP":      "#ff7f0e",
        "ELF":      "#2ca02c",
        "ChimpN":   "#9467bd",
        "Gorilla":  "#d62728",
        "Chimp":    "#e377c2",
        "fpzip":    "#e377c2",
        "ELF on ChimpN":  lighten_hex("#2ca02c", 0.25),
        "ELF on Gorilla": lighten_hex("#2ca02c", 0.40),
        "ELF on Chimp":   lighten_hex("#2ca02c", 0.55),
    }
    fallback_cycle = ["tab:blue","tab:orange","tab:green","tab:red","tab:purple",
                      "tab:brown","tab:pink","tab:gray","tab:olive","tab:cyan"]

    def color_for(label: str) -> str:
        if label in base_colors:
            return base_colors[label]
        idx = abs(hash(label)) % len(fallback_cycle)
        return fallback_cycle[idx]

    # -------------------- Plot --------------------
    plt.figure(figsize=(7.6, 4.0))
    for tool, grp in ma_df.groupby("tool"):
        lbl = pretty_label(tool)
        col = color_for(lbl)
        plt.plot(grp["Entropy_Sorted"], grp["MA"], linewidth=2, label=lbl, color=col)

    #plt.yscale("log")
    plt.xlabel("Entropy")
    plt.ylabel(f"Compression ratio ({window}-pt MA)")
    plt.legend(loc="upper right")
    ax = plt.gca()

    # Turn off scientific notation and offset on the y-axis
    ax.ticklabel_format(axis="y", style="plain", useOffset=False)
    ax.yaxis.set_major_formatter(mticker.ScalarFormatter(useMathText=False))
    ax.yaxis.get_major_formatter().set_scientific(False)
    ax.yaxis.get_major_formatter().set_useOffset(False)
    ax.get_yaxis().get_offset_text().set_visible(False)

    plt.tight_layout()

    out_pdf = out_dir / "entropy_mavg_selected_tools.pdf"
    out_jpg = out_dir / "entropy_mavg_selected_tools.jpg"
    plt.savefig(out_pdf, format="pdf")
    plt.savefig(out_jpg, format="jpg")
    plt.close()

    # -------------------- Save long data used --------------------
    out_data = out_dir / "plot_data_selected_tools.csv"
    tools_long.to_csv(out_data, index=False)

    print("[OK]", out_pdf.as_posix(), out_jpg.as_posix(), out_data.as_posix())
    print("[OK] Tools included:", sorted(tools_long["tool"].dropna().unique()))

if __name__ == "__main__":
    main()

# --comb
# "/home/jamalids/Documents/Sep 6/combine-all_f.csv"
# --fpzip
# "/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all.csv"
# --meta
# "/home/jamalids/Documents/Sep 6/DatasetId.csv"
# --out-dir
# "/home/jamalids/Documents/Sep 6"