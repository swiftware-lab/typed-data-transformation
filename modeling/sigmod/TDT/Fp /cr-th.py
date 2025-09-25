
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

TDT_SYNONYMS = {
    "Chunked_TDT_Parallel",
    "Chunk-TDT_Parallel",
    "TDT_Chunk_Parallel",
    "Chunked_parallel",
    "Component",
    "TDT"
}

def _rename_cols(df: pd.DataFrame, mapping_pairs):
    ren = {}
    for a, b in mapping_pairs:
        if a in df.columns and b not in df.columns:
            ren[a] = b
    return df.rename(columns=ren) if ren else df

def _unify_dataset_col(df: pd.DataFrame) -> pd.DataFrame:
    # Treat 'Application' or common variants as dataset name (case-insensitive)
    if "column" in df.columns:
        return df
    lmap = {c.lower(): c for c in df.columns}
    for key in ["column","application","datasetname","dataset","name","id"]:
        if key in lmap:
            return df.rename(columns={lmap[key]:"column"})
    df = df.copy()
    df["column"] = [f"row{i}" for i in range(len(df))]
    return df

def _add_norm(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["column_norm"] = df["column"].astype(str).str.strip().str.lower()
    return df

def load_alp_csv(p: Path) -> pd.DataFrame:
    df = pd.read_csv(p)
    df = _rename_cols(df, [
        ("Comp-ratio","comp_ratio"),
        ("CompressionRatio","comp_ratio"),
        ("Compression throughput (GB/s)", "comp_throughput_GBs"),
        ("Decompression throughput (GB/s)", "decomp_throughput_GBs"),
    ])
    df = _unify_dataset_col(df)
    # If needed, derive throughput using decimal GB
    if ("comp_throughput_GBs" not in df.columns or "decomp_throughput_GBs" not in df.columns) and \
       all(c in df.columns for c in ["orig_size_bytes","compression_time_s","decompression_time_s"]):
        gb = df["orig_size_bytes"]/1e9
        if "comp_throughput_GBs" not in df.columns:
            df["comp_throughput_GBs"] = gb/df["compression_time_s"]
        if "decomp_throughput_GBs" not in df.columns:
            df["decomp_throughput_GBs"] = gb/df["decompression_time_s"]
    req = ["column","comp_ratio","comp_throughput_GBs","decomp_throughput_GBs"]
    miss = [c for c in req if c not in df.columns]
    if miss:
        raise SystemExit(f"ALP CSV missing required columns: {miss}")
    return _add_norm(df[req].copy())

def load_zstd_csv(p: Path) -> pd.DataFrame:
    df = pd.read_csv(p)
    df = _rename_cols(df, [
        ("CompressionRatio","comp_ratio"),
        ("Comp-ratio","comp_ratio"),
        ("CompressionThroughput","comp_throughput_GBs"),
        ("DecompressionThroughput","decomp_throughput_GBs"),
        ("Compression throughput (GB/s)", "comp_throughput_GBs"),
        ("Decompression throughput (GB/s)", "decomp_throughput_GBs"),
    ])
    df = _unify_dataset_col(df)
    if "RunType" in df.columns:
        def norm_rt(x):
            xs = str(x).strip()
            return "Chunked_TDT_Parallel" if xs in TDT_SYNONYMS else xs
        df["RunType_norm"] = df["RunType"].map(norm_rt)
        df = df[df["RunType_norm"] == "Chunked_TDT_Parallel"].copy()
    req = ["column","comp_ratio","comp_throughput_GBs","decomp_throughput_GBs"]
    miss = [c for c in req if c not in df.columns]
    if miss:
        raise SystemExit(f"Zstd CSV missing required columns after normalization: {miss}")
    return _add_norm(df[req].copy())

def load_filter_csv(p: Path) -> pd.DataFrame:
    df = pd.read_csv(p)
    df = _unify_dataset_col(df)
    return _add_norm(df[["column"]].copy())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alp_csv", type=str, required=True)
    ap.add_argument("--zstd_csv", type=str, required=True)
    ap.add_argument("--filter_csv", type=str, required=True, help="CSV listing datasets to include (e.g., Application column)")
    ap.add_argument("--out_base", type=str, default="overlay_filter_common_subplots")
    ap.add_argument("--title", type=str, default="Compression Ratio vs Throughput (Filtered Common Datasets)")
    args = ap.parse_args()

    alp = load_alp_csv(Path(args.alp_csv))
    zst = load_zstd_csv(Path(args.zstd_csv))
    flt = load_filter_csv(Path(args.filter_csv))

    # First restrict to datasets from filter list
    alp_f = alp[alp["column_norm"].isin(flt["column_norm"])]
    zst_f = zst[zst["column_norm"].isin(flt["column_norm"])]
    # Then keep only intersection between ALP & Zstd
    common = sorted(set(alp_f["column_norm"]).intersection(set(zst_f["column_norm"])))
    if not common:
        raise SystemExit("No common datasets between ALP and Zstd after applying the filter list.")
    alp_c = alp_f[alp_f["column_norm"].isin(common)]
    zst_c = zst_f[zst_f["column_norm"].isin(common)]

    # Merge side-by-side for convenience / outputs (prefer ALP names)
    alp_m = alp_c.rename(columns={
        "comp_ratio":"alp_comp_ratio",
        "comp_throughput_GBs":"alp_comp_throughput_GBs",
        "decomp_throughput_GBs":"alp_decomp_throughput_GBs"
    })[["column_norm","column","alp_comp_ratio","alp_comp_throughput_GBs","alp_decomp_throughput_GBs"]]

    zst_m = zst_c.rename(columns={
        "comp_ratio":"zstd_comp_ratio",
        "comp_throughput_GBs":"zstd_comp_throughput_GBs",
        "decomp_throughput_GBs":"zstd_decomp_throughput_GBs"
    })[["column_norm","column","zstd_comp_ratio","zstd_comp_throughput_GBs","zstd_decomp_throughput_GBs"]]

    merged = pd.merge(alp_m, zst_m, on="column_norm", how="inner", suffixes=("_alp","_zstd"))
    merged["dataset"] = np.where(merged["column_alp"].notna(), merged["column_alp"], merged["column_zstd"])

    out_base = args.out_base
    # Save side-by-side
    merged_out = f"{out_base}_common_side_by_side.csv"
    merged[["dataset","alp_comp_ratio","zstd_comp_ratio","alp_comp_throughput_GBs","zstd_comp_throughput_GBs",
            "alp_decomp_throughput_GBs","zstd_decomp_throughput_GBs"]].to_csv(merged_out, index=False)

    # ---- ONE FIGURE with TWO SUBPLOTS ----
    fig = plt.figure(figsize=(12,6))

    # Left subplot: Compression throughput vs Ratio
    ax1 = fig.add_subplot(1,2,1)
    ax1.scatter(merged["zstd_comp_throughput_GBs"], merged["zstd_comp_ratio"], alpha=0.9, label="Zstd (TDT)", color="blue")
    ax1.scatter(merged["alp_comp_throughput_GBs"],  merged["alp_comp_ratio"],  alpha=0.9, label="ALP",       color="red")
    ax1.axhline(1.0, linestyle="--", linewidth=1.0, color="gray")
    ax1.set_xscale("log"); ax1.set_yscale("log")
    ax1.set_xlabel("Compression Throughput (GB/s, log)")
    ax1.set_ylabel("Compression Ratio (log)")
    ax1.set_title(f"{args.title} — Compression")
    ax1.legend()

    # Right subplot: Decompression throughput vs Ratio
    ax2 = fig.add_subplot(1,2,2)
    ax2.scatter(merged["zstd_decomp_throughput_GBs"], merged["zstd_comp_ratio"], alpha=0.9, label="Zstd (TDT)", color="blue")
    ax2.scatter(merged["alp_decomp_throughput_GBs"],  merged["alp_comp_ratio"],  alpha=0.9, label="ALP",       color="red")
    ax2.axhline(1.0, linestyle="--", linewidth=1.0, color="gray")
    ax2.set_xscale("log"); ax2.set_yscale("log")
    ax2.set_xlabel("Decompression Throughput (GB/s, log)")
    ax2.set_ylabel("Compression Ratio (log)")
    ax2.set_title(f"{args.title} — Decompression")
    ax2.legend()

    fig.tight_layout()
    fig_png = f"{out_base}.png"
    fig_pdf = f"{out_base}.pdf"
    fig.savefig(fig_png, dpi=300)
    fig.savefig(fig_pdf)

    # Also write the exact set of plotted datasets
    pd.DataFrame({"dataset": merged["dataset"].tolist()}).to_csv(f"{out_base}_datasets_plotted.csv", index=False)

if __name__ == "__main__":
    main()