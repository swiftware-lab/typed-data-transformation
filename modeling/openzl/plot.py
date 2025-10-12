#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# -------- helpers --------

def load_openzl(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    # expected columns in openzl file
    need = ["Dataset", "CompressionRatio", "Comp_GBps", "Decomp_GBps"]
    for c in need:
        if c not in df.columns:
            raise ValueError(f"OpenZL CSV missing column: {c}")
    out = pd.DataFrame({
        "Dataset": df["Dataset"].astype(str),
        "Algo": "OpenZL",
        "CR": pd.to_numeric(df["CompressionRatio"], errors="coerce"),
        "Comp_GBps": pd.to_numeric(df["Comp_GBps"], errors="coerce"),
        "Decomp_GBps": pd.to_numeric(df["Decomp_GBps"], errors="coerce"),
    })
    return out

def load_zstd(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    # expected baseline columns
    need_base = ["DatasetName", "RunType"]
    for c in need_base:
        if c not in df.columns:
            raise ValueError(f"zstd CSV missing column: {c}")

    # Throughput columns MUST be GB/s already (per your note).
    # Accept either explicit *GBps names or generic names; no conversion applied.
    # You can rename here if your file uses different headers.
    comp_col   = "CompressionThroughputGBps" if "CompressionThroughputGBps" in df.columns else "CompressionThroughput"
    decomp_col = "DecompressionThroughputGBps" if "DecompressionThroughputGBps" in df.columns else "DecompressionThroughput"

    for c in [comp_col, decomp_col]:
        if c not in df.columns:
            raise ValueError(f"zstd CSV missing throughput column (GB/s expected): {c}")

    cr_col = "CompressionRatio" if "CompressionRatio" in df.columns else None

    # map runtype
    rt = df["RunType"].astype(str).str.strip()
    algo = np.where(rt == "Chunked_TDT_Parallel", "TDT+ZSTD",
            np.where(rt == "Standard(Non-blocking)", "ZSTD", ""))

    keep = df[algo != ""].copy()
    keep["Algo"] = algo[algo != ""]
    out = pd.DataFrame({
        "Dataset": keep["DatasetName"].astype(str),
        "Algo": keep["Algo"],
        "CR": pd.to_numeric(keep[cr_col], errors="coerce") if cr_col else np.nan,
        # use throughputs directly as GB/s (no unit conversion)
        "Comp_GBps": pd.to_numeric(keep[comp_col], errors="coerce"),
        "Decomp_GBps": pd.to_numeric(keep[decomp_col], errors="coerce"),
    })
    return out

def plot_cr(cr_wide: pd.DataFrame, outpath: Path):
    plt.figure(figsize=(14, 6))
    cr_wide.plot(kind="bar", rot=45)
    plt.yscale("log")
    plt.title("Compression Ratio (log scale) — OpenZL vs TDT+ZSTD vs ZSTD")
    plt.ylabel("Compression Ratio (input_bytes / compressed_bytes)")
    plt.xlabel("Dataset")
    plt.legend(title="Algorithm")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()

def plot_throughput_gbps(wide: pd.DataFrame, title: str, ylabel: str, outpath: Path):
    plt.figure(figsize=(14, 6))
    wide.plot(kind="bar", rot=45)
    plt.title(title)
    plt.ylabel(ylabel)
    plt.xlabel("Dataset")
    plt.legend(title="Algorithm")
    plt.tight_layout()
    plt.savefig(outpath)
    plt.close()

# -------- main --------

def main():
    ap = argparse.ArgumentParser(description="Plots for OpenZL vs TDT+ZSTD vs ZSTD (GB/s throughput, log-CR).")
    ap.add_argument("--openzl", type=Path, required=True, help="Path to openzl32.csv (OpenZL results)")
    ap.add_argument("--zstd", type=Path, required=True, help="Path to zstd.csv (ZSTD/TDT+ZSTD baselines)")
    ap.add_argument("--outdir", type=Path, required=True, help="Directory to write plots/merged CSV")
    args = ap.parse_args()

    args.outdir.mkdir(parents=True, exist_ok=True)

    openzl = load_openzl(args.openzl)
    zstd   = load_zstd(args.zstd)

    all_df = pd.concat([openzl, zstd], ignore_index=True)
    algos = [a for a in ["OpenZL", "TDT+ZSTD", "ZSTD"] if a in all_df["Algo"].unique()]

    # Wide tables
    cr_wide = all_df.pivot_table(index="Dataset", columns="Algo", values="CR", aggfunc="mean")
    cr_wide = cr_wide.reindex(columns=algos).sort_index()

    ct_wide = all_df.pivot_table(index="Dataset", columns="Algo", values="Comp_GBps", aggfunc="mean")
    ct_wide = ct_wide.reindex(columns=algos).reindex(cr_wide.index)

    dt_wide = all_df.pivot_table(index="Dataset", columns="Algo", values="Decomp_GBps", aggfunc="mean")
    dt_wide = dt_wide.reindex(columns=algos).reindex(cr_wide.index)

    # Save aligned data used in plots
    aligned_csv = args.outdir / "aligned_openzl_tdtzstd_zstd_GBps.csv"
    all_df.sort_values(["Dataset", "Algo"]).to_csv(aligned_csv, index=False)

    # Plots
    plot_cr(cr_wide, args.outdir / "plot_cr_log_by_dataset.png")
    plot_throughput_gbps(ct_wide,
        "Compression Throughput (GB/s) — OpenZL vs TDT+ZSTD vs ZSTD",
        "Compression Throughput (GB/s)",
        args.outdir / "plot_comp_throughput_GBps_by_dataset.png")
    plot_throughput_gbps(dt_wide,
        "Decompression Throughput (GB/s) — OpenZL vs TDT+ZSTD vs ZSTD",
        "Decompression Throughput (GB/s)",
        args.outdir / "plot_decomp_throughput_GBps_by_dataset.png")

    print("Wrote:")
    print("  CSV:", aligned_csv)
    print("  CR plot:", args.outdir / "plot_cr_log_by_dataset.png")
    print("  Comp GB/s:", args.outdir / "plot_comp_throughput_GBps_by_dataset.png")
    print("  Decomp GB/s:", args.outdir / "plot_decomp_throughput_GBps_by_dataset.png")

if __name__ == "__main__":
    main()
