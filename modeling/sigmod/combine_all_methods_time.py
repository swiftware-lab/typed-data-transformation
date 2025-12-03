# #!/usr/bin/env python3
# import argparse
# import re
# from pathlib import Path
# from typing import Optional, List, Tuple
#
# import pandas as pd
# import numpy as np
#
# # ============================= IO helpers =============================
#
# def smart_read_csv(path: Path) -> pd.DataFrame:
#     """Try pandas engine sniff (sep=None), then explicit '\t', then ','."""
#     try:
#         return pd.read_csv(path, sep=None, engine="python")
#     except Exception:
#         pass
#     try:
#         return pd.read_csv(path, sep="\t")
#     except Exception:
#         pass
#     return pd.read_csv(path)
#
# def first_text_column(df: pd.DataFrame) -> str:
#     for c in df.columns:
#         try:
#             if not pd.api.types.is_numeric_dtype(df[c]):
#                 return c
#         except Exception:
#             continue
#     return df.columns[0]
#
# # ======================== Normalization helpers =======================
#
# def normalize_dataset_name(name: str) -> str:
#     """Strip, take basename, drop common extensions."""
#     if pd.isna(name):
#         return ""
#     s = str(name).strip()
#     s = s.replace("\\", "/").lstrip("/")
#     if "/" in s:
#         s = s.split("/")[-1]
#     s = re.sub(r"\.(csv|tsv|bin|gz|txt|npy|npz|dat)$", "", s, flags=re.IGNORECASE)
#     return s
#
# def normalize_compressor_name(name: str) -> str:
#     """Map ELF compressor variants to target names: *32OS -> *OS, *32 -> *."""
#     s = str(name)
#     s = re.sub(r"32OS$", "OS", s)
#     s = re.sub(r"32$", "", s)
#     return s
#
# def norm_token(s: str) -> str:
#     """Lowercase and keep only letters/numbers/underscore for tolerant comparisons."""
#     return re.sub(r"[^a-z0-9_]+", "", str(s).lower().replace(" ", "").replace("-", "").replace("(", "").replace(")", ""))
#
# def find_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
#     """Case-insensitive exact-name match from candidates."""
#     lower_map = {str(c).lower(): c for c in df.columns}
#     for cand in candidates:
#         if cand.lower() in lower_map:
#             return lower_map[cand.lower()]
#     return None
#
# def find_like(df: pd.DataFrame, patterns: List[str]) -> Optional[str]:
#     """Case-insensitive substring/regex search for the first matching column."""
#     cols = [str(c) for c in df.columns]
#     for pat in patterns:
#         rx = re.compile(pat, re.IGNORECASE)
#         for c in cols:
#             if rx.search(c):
#                 return c
#     return None
#
# def find_ratio_column(df: pd.DataFrame) -> Optional[str]:
#     """Prefer columns with 'ratio' in their name; else first numeric column."""
#     for c in df.columns:
#         if "ratio" in str(c).lower():
#             return c
#     for c in df.columns:
#         try:
#             if pd.api.types.is_numeric_dtype(df[c]):
#                 return c
#         except Exception:
#             continue
#     return None
#
# # ========================= Throughput utilities =======================
#
# def compute_throughputs(
#     df: pd.DataFrame,
#     size_cols: List[str],
#     comp_time_cols: List[str],
#     decomp_time_cols: List[str],
#     comp_tput_cols: List[str],
#     decomp_tput_cols: List[str],
# ) -> Tuple[pd.Series, pd.Series]:
#     """
#     Returns (comp_GBs, decomp_GBs) as Series aligned to df.index.
#     Uses (a) explicit throughput columns if found; else (b) size/time -> GB/s.
#     Size interpreted in decimal GB (1e9).
#     """
#     comp = None
#     decomp = None
#
#     # (a) direct throughput columns
#     comp_col = find_column(df, comp_tput_cols) or find_like(df, [r"^compression.*(gb/s|throughput)", r"(gb/s).*compression"])
#     decomp_col = find_column(df, decomp_tput_cols) or find_like(df, [r"^decompression.*(gb/s|throughput)", r"(gb/s).*decompression"])
#
#     if comp_col is not None:
#         comp = pd.to_numeric(df[comp_col], errors="coerce")
#     if decomp_col is not None:
#         decomp = pd.to_numeric(df[decomp_col], errors="coerce")
#
#     # (b) derive from bytes/time if needed (assume seconds if not labeled)
#     if comp is None or comp.isna().all() or (decomp is None or decomp.isna().all()):
#         size_col = find_column(df, size_cols) or find_like(df, [r"(orig|input|file).*size.*byte", r"size.*bytes?"])
#         ctime_col = find_column(df, comp_time_cols) or find_like(df, [r"compression.*time", r"comp.*time"])
#         dtime_col = find_column(df, decomp_time_cols) or find_like(df, [r"decompression.*time", r"decomp.*time"])
#
#         size_gb = None
#         if size_col is not None:
#             size_gb = pd.to_numeric(df[size_col], errors="coerce") / 1e9
#
#         if comp is None or comp.isna().all():
#             if (size_gb is not None) and (ctime_col is not None):
#                 csec = pd.to_numeric(df[ctime_col], errors="coerce")
#                 comp = size_gb / csec
#         if decomp is None or decomp.isna().all():
#             if (size_gb is not None) and (dtime_col is not None):
#                 dsec = pd.to_numeric(df[dtime_col], errors="coerce")
#                 decomp = size_gb / dsec
#
#     if comp is None:   comp = pd.Series(np.nan, index=df.index)
#     if decomp is None: decomp = pd.Series(np.nan, index=df.index)
#     return comp, decomp
#
# # ============================== Loaders ===============================
#
# def load_sizes(size_path: Path) -> pd.DataFrame:
#     """
#     Load original sizes (and keep ALL extra columns) from a CSV like DatasetId.csv.
#     - Detect a dataset column and a size column (bytes preferred; KB/MB/GB also handled).
#     - Return: ['dataset', 'orig_size_bytes', 'orig_size_GB', <all other cols from size CSV>]
#     """
#     df = smart_read_csv(size_path)
#     dataset_col = find_column(df, ["dataset", "file", "filename", "name", "input", "path", "Dataset", "DatasetName"]) or first_text_column(df)
#
#     # Try several likely size column names (raw bytes preferred)
#     size_col = (find_column(df, ["orig_size_bytes", "OriginalSizeBytes", "SizeBytes", "size_bytes", "InputBytes", "Bytes"]) or
#                 find_like(df, [r"orig.*size.*byte", r"size.*bytes?"]))
#
#     unit = "bytes"
#     if size_col is None:
#         size_col = find_column(df, ["OriginalSizeGB", "SizeGB", "GB", "OriginalSizeMB", "SizeMB", "MB",
#                                     "OriginalSizeKB", "SizeKB", "KB"])
#         if size_col:
#             if "GB" in size_col.upper():
#                 unit = "gb"
#             elif "MB" in size_col.upper():
#                 unit = "mb"
#             elif "KB" in size_col.upper():
#                 unit = "kb"
#
#     if size_col is None:
#         # last resort: first numeric column
#         for c in df.columns:
#             if pd.api.types.is_numeric_dtype(df[c]):
#                 size_col = c
#                 break
#         if size_col is None:
#             raise RuntimeError("size CSV: could not find a size column.")
#
#     # Build output keeping all original columns (besides normalizing dataset)
#     out = df.copy()
#     out.insert(0, "dataset", out[dataset_col].map(normalize_dataset_name))  # normalized
#     if "dataset" != dataset_col:
#         # keep the original column too, untouched (useful for full path / 'place')
#         # but don't rename it; we just retain it as-is
#         pass
#
#     # Compute bytes + GB
#     raw = pd.to_numeric(out[size_col], errors="coerce")
#     if unit == "bytes":
#         out["orig_size_bytes"] = raw
#     elif unit == "kb":
#         out["orig_size_bytes"] = raw * 1_000
#     elif unit == "mb":
#         out["orig_size_bytes"] = raw * 1_000_000
#     elif unit == "gb":
#         out["orig_size_bytes"] = raw * 1_000_000_000
#     else:
#         out["orig_size_bytes"] = raw
#     out["orig_size_GB"] = out["orig_size_bytes"] / 1e9
#
#     # Drop duplicates by normalized dataset; keep the last row so metadata travels with it
#     out = (out.dropna(subset=["dataset"])
#               .drop_duplicates(subset=["dataset"], keep="last"))
#
#     return out
#
# def load_zstd(zstd_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
#     """Split plain vs TDT; return ratios and throughputs."""
#     df = smart_read_csv(zstd_path)
#     dataset_col = find_column(df, ["zstd", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
#     runtype_col = find_column(df, ["RunType", "run_type", "type", "mode"])
#     if runtype_col is None:
#         df["__RunType_missing__"] = ""
#         runtype_col = "__RunType_missing__"
#
#     ratio_col = find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("zstd.csv: could not find a compression ratio column.")
#
#     def is_plain(val: str) -> bool:
#         t = norm_token(val)
#         return ("standard" in t) and ("nonblocking" in t)
#
#     def is_tdt(val: str) -> bool:
#         t = norm_token(val)
#         return ("chunked" in t) and ("tdt" in t) and ("parallel" in t)
#
#     plain_mask = df[runtype_col].astype(str).map(is_plain)
#     tdt_mask   = df[runtype_col].astype(str).map(is_tdt)
#
#     plain_r = df.loc[plain_mask, [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "zstd"})
#     tdt_r   = df.loc[tdt_mask,   [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "tdt+zstd"})
#
#     comp, decomp = compute_throughputs(
#         df,
#         size_cols=["orig_size_bytes", "input_bytes", "size_bytes"],
#         comp_time_cols=["compression_time_s", "CompTime", "CompressTime", "CompressionTime"],
#         decomp_time_cols=["decompression_time_s", "DecompTime", "DecompressTime", "DecompressionTime"],
#         comp_tput_cols=["CompressionThroughput", "Compression throughput (GB/s)", "CompThroughputGBs"],
#         decomp_tput_cols=["DecompressionThroughput", "Decompression throughput (GB/s)", "DecompThroughputGBs"],
#     )
#     df = df.copy()
#     df["__comp_GBs"] = comp
#     df["__decomp_GBs"] = decomp
#
#     plain_t = df.loc[plain_mask, [dataset_col, "__comp_GBs", "__decomp_GBs"]].rename(
#         columns={dataset_col: "dataset", "__comp_GBs": "zstd_comp_GBs", "__decomp_GBs": "zstd_decomp_GBs"}
#     )
#     tdt_t = df.loc[tdt_mask, [dataset_col, "__comp_GBs", "__decomp_GBs"]].rename(
#         columns={dataset_col: "dataset", "__comp_GBs": "tdt+zstd_comp_GBs", "__decomp_GBs": "tdt+zstd_decomp_GBs"}
#     )
#
#     for part in (plain_r, tdt_r, plain_t, tdt_t):
#         part["dataset"] = part["dataset"].map(normalize_dataset_name)
#
#     plain_r = plain_r.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")
#     tdt_r   = tdt_r.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")
#     plain_t = plain_t.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)
#     tdt_t   = tdt_t.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)
#
#     return plain_r, tdt_r, plain_t, tdt_t
#
# def load_alp(alp_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
#     """Return ALP ratios and throughputs."""
#     df = smart_read_csv(alp_path)
#     dataset_col = find_column(df, ["alp_all", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
#     ratio_col = find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("alp_all.csv: could not find a compression ratio column.")
#
#     ratios = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "alp"})
#     ratios["dataset"] = ratios["dataset"].map(normalize_dataset_name)
#     ratios = ratios.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")
#
#     comp, decomp = compute_throughputs(
#         df,
#         size_cols=["orig_size_bytes", "input_bytes", "size_bytes"],
#         comp_time_cols=["compression_time_s", "CompTime", "CompressTime", "CompressionTime"],
#         decomp_time_cols=["decompression_time_s", "DecompTime", "DecompressTime", "DecompressionTime"],
#         comp_tput_cols=["Compression throughput (GB/s)", "CompressionThroughput", "CompThroughputGBs"],
#         decomp_tput_cols=["Decompression throughput (GB/s)", "DecompressionThroughput", "DecompThroughputGBs"],
#     )
#     tputs = df[[dataset_col]].copy().rename(columns={dataset_col: "dataset"})
#     tputs["dataset"] = tputs["dataset"].map(normalize_dataset_name)
#     tputs["alp_comp_GBs"] = comp
#     tputs["alp_decomp_GBs"] = decomp
#     tputs = tputs.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)
#
#     return ratios, tputs
#
# def load_elf(elf_path: Path, desired: List[str]) -> Tuple[pd.DataFrame, pd.DataFrame]:
#     """
#     Returns (pivoted_ratios, times_per_compressor) where:
#       - pivoted_ratios: wide table with one column per desired compressor (ratios)
#       - times_per_compressor: per dataset, '<Comp>_MediaCompressTime' & '<Comp>_MediadeompressTime' (milliseconds)
#     """
#     df = smart_read_csv(elf_path)
#     dataset_col = find_column(df, ["FileName", "Filename", "File", "Path", "Input", "Dataset", "DatasetName", "Name"]) or first_text_column(df)
#     comp_col = find_column(df, ["CompressorName", "Compressor", "Codec", "Method", "Algorithm"])
#     if comp_col is None:
#         raise RuntimeError("elf_all.csv: missing compressor-name column (e.g., 'CompressorName').")
#
#     ratio_col = "CompressorRatio" if "CompressorRatio" in df.columns else find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("elf_all.csv: could not find 'CompressorRatio' or any numeric ratio column.")
#
#     df["dataset"] = df[dataset_col].map(normalize_dataset_name)
#     df["CompressorNameNorm"] = df[comp_col].map(normalize_compressor_name)
#
#     filtered = (
#         df.loc[df["CompressorNameNorm"].isin(desired), ["dataset", "CompressorNameNorm", ratio_col]]
#           .dropna(subset=["dataset"])
#           .drop_duplicates(subset=["dataset", "CompressorNameNorm"], keep="last")
#           .rename(columns={"CompressorNameNorm": "CompressorName"})
#     )
#     pivoted = filtered.pivot(index="dataset", columns="CompressorName", values=ratio_col).reset_index()
#
#     comp_time_col = (find_column(df, ["MedianCompressTime", "MediaCompressTime"]) or
#                      find_like(df, [r"median.*compress.*time", r"media.*compress.*time"]))
#     decomp_time_col = (find_column(df, ["MedianDecompressTime", "MediadeompressTime"]) or
#                        find_like(df, [r"median.*decompress.*time", r"media.*decompress.*time"]))
#
#     if comp_time_col is None and decomp_time_col is None:
#         return pivoted, pd.DataFrame(columns=["dataset"])
#
#     time_cols = ["dataset", "CompressorNameNorm"]
#     if comp_time_col is not None: time_cols.append(comp_time_col)
#     if decomp_time_col is not None: time_cols.append(decomp_time_col)
#
#     tdf = df.loc[df["CompressorNameNorm"].isin(desired), time_cols].copy()
#     if comp_time_col is not None: tdf["MediaCompressTime"] = pd.to_numeric(tdf[comp_time_col], errors="coerce")
#     if decomp_time_col is not None: tdf["MediadeompressTime"] = pd.to_numeric(tdf[decomp_time_col], errors="coerce")
#
#     agg = {}
#     if "MediaCompressTime" in tdf.columns: agg["MediaCompressTime"] = "median"
#     if "MediadeompressTime" in tdf.columns: agg["MediadeompressTime"] = "median"
#     tdf = tdf.groupby(["dataset", "CompressorNameNorm"], as_index=False).agg(agg)
#
#     out = pd.DataFrame({"dataset": sorted(tdf["dataset"].unique())})
#     if "MediaCompressTime" in tdf.columns:
#         tcomp = tdf.pivot(index="dataset", columns="CompressorNameNorm", values="MediaCompressTime")
#         tcomp = tcomp.rename(columns={c: f"{c}_MediaCompressTime" for c in tcomp.columns})
#         out = out.merge(tcomp.reset_index(), on="dataset", how="left")
#     if "MediadeompressTime" in tdf.columns:
#         tdecomp = tdf.pivot(index="dataset", columns="CompressorNameNorm", values="MediadeompressTime")
#         tdecomp = tdecomp.rename(columns={c: f"{c}_MediadeompressTime" for c in tdecomp.columns})
#         out = out.merge(tdecomp.reset_index(), on="dataset", how="left")
#
#     return pivoted, out
#
# def load_fpzip(fpzip_path: Path) -> pd.DataFrame:
#     """Load FPZIP ratios; ignore time/throughput by design."""
#     df = smart_read_csv(fpzip_path)
#     dataset_col = find_column(df, ["Dataset", "DatasetName", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
#     ratio_col = find_column(df, ["FPZIP_Ratio", "fpzip_ratio", "CompressionRatio", "compressionratio", "ratio", "cr"]) or find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("fpzip.csv: could not find FPZIP ratio column (looked for 'FPZIP_Ratio' or 'CompressionRatio').")
#     out = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "fpzip"})
#     out["dataset"] = out["dataset"].map(normalize_dataset_name)
#     out.dropna(subset=["dataset"], inplace=True)
#     out.drop_duplicates(subset=["dataset"], keep="last", inplace=True)
#     return out
#
# # ============================ Build & Merge ===========================
#
# def build_table(
#     zstd_path: Path,
#     alp_path: Path,
#     elf_path: Path,
#     size_path: Path,
#     out_path: Path,
#     fpzip_path: Optional[Path] = None
# ) -> pd.DataFrame:
#
#     desired_elf_cols = [
#         "ElfOnChimpNCompressor",
#         "ChimpNCompressor",
#         "GorillaCompressorOS",
#         "ElfCompressor",
#         "ChimpCompressor",
#         "ElfOnGorillaCompressorOS",
#         "ElfOnChimpCompressor",
#     ]
#
#     # Load sources
#     sizes = load_sizes(size_path)  # includes ALL extra columns (e.g., place)
#     zstd_plain_r, zstd_tdt_r, zstd_plain_t, zstd_tdt_t = load_zstd(zstd_path)
#     alp_r, alp_t = load_alp(alp_path)
#     elf_ratios, elf_times_per_comp = load_elf(elf_path, desired_elf_cols)
#     fpzip = load_fpzip(fpzip_path) if fpzip_path is not None else None
#
#     # Union of datasets (include any that only appear in sizes)
#     datasets = (pd.Index([])
#         .union(pd.Index(sizes["dataset"]))
#         .union(pd.Index(zstd_plain_r["dataset"]))
#         .union(pd.Index(zstd_tdt_r["dataset"]))
#         .union(pd.Index(alp_r["dataset"]))
#         .union(pd.Index(elf_ratios["dataset"])))
#     if fpzip is not None:
#         datasets = datasets.union(pd.Index(fpzip["dataset"]))
#     datasets = (datasets
#         .union(pd.Index(zstd_plain_t["dataset"]))
#         .union(pd.Index(zstd_tdt_t["dataset"]))
#         .union(pd.Index(alp_t["dataset"]))
#         .union(pd.Index(elf_times_per_comp["dataset"]))
#     )
#
#     merged = pd.DataFrame({"dataset": datasets})
#
#     # Attach all size columns first (so metadata like 'place' is kept)
#     merged = merged.merge(sizes, on="dataset", how="left")
#     size_meta_cols = [c for c in sizes.columns if c not in ("dataset", "orig_size_bytes", "orig_size_GB")]
#
#     # Ratios
#     merged = merged.merge(zstd_plain_r, on="dataset", how="left")
#     merged = merged.merge(zstd_tdt_r, on="dataset", how="left")
#     merged = merged.merge(alp_r, on="dataset", how="left")
#     merged = merged.merge(elf_ratios, on="dataset", how="left")
#     if fpzip is not None:
#         merged = merged.merge(fpzip, on="dataset", how="left")
#
#     # Throughputs (ALP/Zstd)
#     merged = merged.merge(zstd_plain_t, on="dataset", how="left")
#     merged = merged.merge(zstd_tdt_t, on="dataset", how="left")
#     merged = merged.merge(alp_t, on="dataset", how="left")
#
#     # ELF per-compressor median times (ms)
#     merged = merged.merge(elf_times_per_comp, on="dataset", how="left")
#
#     # Compute ELF per-compressor GB/s using median ms and original size
#     if "orig_size_GB" in merged.columns:
#         size_gb = merged["orig_size_GB"].astype(float)
#         for name in desired_elf_cols:
#             c_ms = f"{name}_MediaCompressTime"
#             d_ms = f"{name}_MediadeompressTime"
#             if c_ms in merged.columns:
#                 sec = pd.to_numeric(merged[c_ms], errors="coerce") / 1000.0
#                 merged[f"{name}_CompGBs"] = np.where(sec > 0, size_gb / sec, np.nan)
#             if d_ms in merged.columns:
#                 sec = pd.to_numeric(merged[d_ms], errors="coerce") / 1000.0
#                 merged[f"{name}_DecompGBs"] = np.where(sec > 0, size_gb / sec, np.nan)
#
#     # Column order: put dataset, sizes (incl. extra metadata), then ratios/throughputs/times
#     base_order = ["dataset", "orig_size_bytes", "orig_size_GB"] + size_meta_cols + ["zstd", "tdt+zstd", "alp", "fpzip"]
#     elf_ratio_order = [c for c in ["ElfOnChimpNCompressor","ChimpNCompressor","GorillaCompressorOS","ElfCompressor","ChimpCompressor","ElfOnGorillaCompressorOS","ElfOnChimpCompressor"] if c in merged.columns]
#     tput_order = ["zstd_comp_GBs", "zstd_decomp_GBs", "tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs", "alp_comp_GBs", "alp_decomp_GBs"]
#     time_and_tput = []
#     for name in ["ElfOnChimpNCompressor","ChimpNCompressor","GorillaCompressorOS","ElfCompressor","ChimpCompressor","ElfOnGorillaCompressorOS","ElfOnChimpCompressor"]:
#         for col in (f"{name}_MediaCompressTime", f"{name}_MediadeompressTime", f"{name}_CompGBs", f"{name}_DecompGBs"):
#             if col in merged.columns:
#                 time_and_tput.append(col)
#
#     ordered = [c for c in base_order + elf_ratio_order + tput_order + time_and_tput if c in merged.columns]
#     # Append any remaining columns we didn’t list explicitly (to be thorough)
#     remaining = [c for c in merged.columns if c not in ordered]
#     merged = merged[ordered + remaining].sort_values("dataset").reset_index(drop=True)
#
#     merged.to_csv(out_path, index=False)
#     return merged
#
# # ================================ CLI =================================
#
# def main():
#     parser = argparse.ArgumentParser(
#         description=("Merge Zstd(+TDT), ALP, ELF (+optional FPZIP) ratios; "
#                      "add ALP/Zstd throughputs; read dataset original sizes (and keep its extra columns); "
#                      "and compute ELF per-compressor GB/s from median times (ms).")
#     )
#     parser.add_argument("--zstd",  type=Path, required=True, help="Path to zstd.csv (with RunType to split plain vs TDT)")
#     parser.add_argument("--alp",   type=Path, required=True, help="Path to alp_all.csv")
#     parser.add_argument("--elf",   type=Path, required=True, help="Path to elf_all.csv (tab or comma OK)")
#     parser.add_argument("--size",  type=Path, required=True, help="Path to dataset-size CSV (e.g., DatasetId.csv). All its columns are kept.")
#     parser.add_argument("--fpzip", type=Path, required=False, help="Path to fpzip_all.csv (optional, ratio only)")
#     parser.add_argument("--out",   type=Path, required=True, help="Output CSV path")
#     args = parser.parse_args()
#
#     merged = build_table(args.zstd, args.alp, args.elf, args.size, args.out, fpzip_path=args.fpzip)
#     print(f"Wrote merged table with {len(merged)} rows to: {args.out.resolve()}")
#     print("Columns:", ", ".join(merged.columns))
#
# if __name__ == "__main__":
#     main()
# # --zstd
# # "/home/jamalids/Documents/Sep 6/zstd/zstd.csv"
# # --alp
# # "/home/jamalids/Documents/Sep 6/alp/alp_all.csv"
# # --elf
# # "/home/jamalids/Documents/Sep 6/elf/elf_all.csv"
# # --size
# # "/home/jamalids/Documents/Sep 6/DatasetId.csv"
# # --out
# # "/home/jamalids/Documents/Sep 6/throughput.csv"

#!/usr/bin/env python3
import argparse
import re
from pathlib import Path
from typing import Optional, List, Tuple

import pandas as pd
import numpy as np

# ============================= IO helpers =============================

def smart_read_csv(path: Path) -> pd.DataFrame:
    """Try pandas engine sniff (sep=None), then explicit '\t', then ','."""
    try:
        return pd.read_csv(path, sep=None, engine="python")
    except Exception:
        pass
    try:
        return pd.read_csv(path, sep="\t")
    except Exception:
        pass
    return pd.read_csv(path)

def first_text_column(df: pd.DataFrame) -> str:
    for c in df.columns:
        try:
            if not pd.api.types.is_numeric_dtype(df[c]):
                return c
        except Exception:
            continue
    return df.columns[0]

# ======================== Normalization helpers =======================

def normalize_dataset_name(name: str) -> str:
    """Strip, take basename, drop common extensions."""
    if pd.isna(name):
        return ""
    s = str(name).strip()
    s = s.replace("\\", "/").lstrip("/")
    if "/" in s:
        s = s.split("/")[-1]
    s = re.sub(r"\.(csv|tsv|bin|gz|txt|npy|npz|dat)$", "", s, flags=re.IGNORECASE)
    return s

def normalize_compressor_name(name: str) -> str:
    """Map ELF compressor variants to target names: *32OS -> *OS, *32 -> *."""
    s = str(name)
    s = re.sub(r"32OS$", "OS", s)
    s = re.sub(r"32$", "", s)
    return s

def norm_token(s: str) -> str:
    """Lowercase and keep only letters/numbers/underscore for tolerant comparisons."""
    return re.sub(r"[^a-z0-9_]+", "", str(s).lower().replace(" ", "").replace("-", "").replace("(", "").replace(")", ""))

def find_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """Case-insensitive exact-name match from candidates."""
    lower_map = {str(c).lower(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None

def find_like(df: pd.DataFrame, patterns: List[str]) -> Optional[str]:
    """Case-insensitive substring/regex search for the first matching column."""
    cols = [str(c) for c in df.columns]
    for pat in patterns:
        rx = re.compile(pat, re.IGNORECASE)
        for c in cols:
            if rx.search(c):
                return c
    return None

def find_ratio_column(df: pd.DataFrame) -> Optional[str]:
    """Prefer columns with 'ratio' in their name; else first numeric column."""
    for c in df.columns:
        if "ratio" in str(c).lower():
            return c
    for c in df.columns:
        try:
            if pd.api.types.is_numeric_dtype(df[c]):
                return c
        except Exception:
            continue
    return None

# ========================= Throughput utilities =======================

def compute_throughputs(
    df: pd.DataFrame,
    size_cols: List[str],
    comp_time_cols: List[str],
    decomp_time_cols: List[str],
    comp_tput_cols: List[str],
    decomp_tput_cols: List[str],
) -> Tuple[pd.Series, pd.Series]:
    """
    Returns (comp_GBs, decomp_GBs) as Series aligned to df.index.
    Uses (a) explicit throughput columns if found; else (b) size/time -> GB/s.
    Size interpreted in decimal GB (1e9).
    """
    comp = None
    decomp = None

    # (a) direct throughput columns
    comp_col = find_column(df, comp_tput_cols) or find_like(df, [r"^compression.*(gb/s|throughput)", r"(gb/s).*compression"])
    decomp_col = find_column(df, decomp_tput_cols) or find_like(df, [r"^decompression.*(gb/s|throughput)", r"(gb/s).*decompression"])

    if comp_col is not None:
        comp = pd.to_numeric(df[comp_col], errors="coerce")
    if decomp_col is not None:
        decomp = pd.to_numeric(df[decomp_col], errors="coerce")

    # (b) derive from bytes/time if needed (assume seconds if not labeled)
    if comp is None or comp.isna().all() or (decomp is None or decomp.isna().all()):
        size_col = find_column(df, size_cols) or find_like(df, [r"(orig|input|file).*size.*byte", r"size.*bytes?"])
        ctime_col = find_column(df, comp_time_cols) or find_like(df, [r"compression.*time", r"comp.*time"])
        dtime_col = find_column(df, decomp_time_cols) or find_like(df, [r"decompression.*time", r"decomp.*time"])

        size_gb = None
        if size_col is not None:
            size_gb = pd.to_numeric(df[size_col], errors="coerce") / 1e9

        if comp is None or comp.isna().all():
            if (size_gb is not None) and (ctime_col is not None):
                csec = pd.to_numeric(df[ctime_col], errors="coerce")
                comp = size_gb / csec
        if decomp is None or decomp.isna().all():
            if (size_gb is not None) and (dtime_col is not None):
                dsec = pd.to_numeric(df[dtime_col], errors="coerce")
                decomp = size_gb / dsec

    if comp is None:   comp = pd.Series(np.nan, index=df.index)
    if decomp is None: decomp = pd.Series(np.nan, index=df.index)
    return comp, decomp

# ============================== Loaders ===============================

def load_sizes(size_path: Path) -> pd.DataFrame:
    """
    Load original sizes (and keep ALL extra columns) from a CSV like DatasetId.csv.
    - Detect a dataset column and a size column (bytes preferred; KB/MB/GB also handled).
    - Return: ['dataset', 'orig_size_bytes', 'orig_size_GB', <all other cols from size CSV>]
    """
    df = smart_read_csv(size_path)
    dataset_col = find_column(df, ["dataset", "file", "filename", "name", "input", "path", "Dataset", "DatasetName"]) or first_text_column(df)

    # Try several likely size column names (raw bytes preferred)
    size_col = (find_column(df, ["orig_size_bytes", "OriginalSizeBytes", "SizeBytes", "size_bytes", "InputBytes", "Bytes"]) or
                find_like(df, [r"orig.*size.*byte", r"size.*bytes?"]))

    unit = "bytes"
    if size_col is None:
        size_col = find_column(df, ["OriginalSizeGB", "SizeGB", "GB", "OriginalSizeMB", "SizeMB", "MB",
                                    "OriginalSizeKB", "SizeKB", "KB"])
        if size_col:
            if "GB" in size_col.upper():
                unit = "gb"
            elif "MB" in size_col.upper():
                unit = "mb"
            elif "KB" in size_col.upper():
                unit = "kb"

    if size_col is None:
        # last resort: first numeric column
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]):
                size_col = c
                break
        if size_col is None:
            raise RuntimeError("size CSV: could not find a size column.")

    # Build output keeping all original columns (besides normalizing dataset)
    out = df.copy()
    out.insert(0, "dataset", out[dataset_col].map(normalize_dataset_name))  # normalized

    # Compute bytes + GB
    raw = pd.to_numeric(out[size_col], errors="coerce")
    if unit == "bytes":
        out["orig_size_bytes"] = raw
    elif unit == "kb":
        out["orig_size_bytes"] = raw * 1_000
    elif unit == "mb":
        out["orig_size_bytes"] = raw * 1_000_000
    elif unit == "gb":
        out["orig_size_bytes"] = raw * 1_000_000_000
    else:
        out["orig_size_bytes"] = raw
    out["orig_size_GB"] = out["orig_size_bytes"] / 1e9

    # Drop duplicates by normalized dataset; keep the last row so metadata travels with it
    out = (out.dropna(subset=["dataset"])
              .drop_duplicates(subset=["dataset"], keep="last"))

    return out

def load_zstd(zstd_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split plain vs TDT; return ratios and throughputs."""
    df = smart_read_csv(zstd_path)
    dataset_col = find_column(df, ["zstd", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
    runtype_col = find_column(df, ["RunType", "run_type", "type", "mode"])
    if runtype_col is None:
        df["__RunType_missing__"] = ""
        runtype_col = "__RunType_missing__"

    ratio_col = find_ratio_column(df)
    if ratio_col is None:
        raise RuntimeError("zstd.csv: could not find a compression ratio column.")

    def is_plain(val: str) -> bool:
        t = norm_token(val)
        return ("standard" in t) and ("nonblocking" in t)

    def is_tdt(val: str) -> bool:
        t = norm_token(val)
        return ("chunked" in t) and ("tdt" in t) and ("parallel" in t)

    plain_mask = df[runtype_col].astype(str).map(is_plain)
    tdt_mask   = df[runtype_col].astype(str).map(is_tdt)

    plain_r = df.loc[plain_mask, [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "zstd"})
    tdt_r   = df.loc[tdt_mask,   [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "tdt+zstd"})

    comp, decomp = compute_throughputs(
        df,
        size_cols=["orig_size_bytes", "input_bytes", "size_bytes"],
        comp_time_cols=["compression_time_s", "CompTime", "CompressTime", "CompressionTime"],
        decomp_time_cols=["decompression_time_s", "DecompTime", "DecompressTime", "DecompressionTime"],
        comp_tput_cols=["CompressionThroughput", "Compression throughput (GB/s)", "CompThroughputGBs"],
        decomp_tput_cols=["DecompressionThroughput", "Decompression throughput (GB/s)", "DecompThroughputGBs"],
    )
    df = df.copy()
    df["__comp_GBs"] = comp
    df["__decomp_GBs"] = decomp

    plain_t = df.loc[plain_mask, [dataset_col, "__comp_GBs", "__decomp_GBs"]].rename(
        columns={dataset_col: "dataset", "__comp_GBs": "zstd_comp_GBs", "__decomp_GBs": "zstd_decomp_GBs"}
    )
    tdt_t = df.loc[tdt_mask, [dataset_col, "__comp_GBs", "__decomp_GBs"]].rename(
        columns={dataset_col: "dataset", "__comp_GBs": "tdt+zstd_comp_GBs", "__decomp_GBs": "tdt+zstd_decomp_GBs"}
    )

    for part in (plain_r, tdt_r, plain_t, tdt_t):
        part["dataset"] = part["dataset"].map(normalize_dataset_name)

    plain_r = plain_r.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")
    tdt_r   = tdt_r.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")
    plain_t = plain_t.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)
    tdt_t   = tdt_t.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)

    return plain_r, tdt_r, plain_t, tdt_t

def load_alp(alp_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return ALP ratios and throughputs."""
    df = smart_read_csv(alp_path)
    dataset_col = find_column(df, ["alp_all", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
    ratio_col = find_ratio_column(df)
    if ratio_col is None:
        raise RuntimeError("alp_all.csv: could not find a compression ratio column.")

    ratios = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "alp"})
    ratios["dataset"] = ratios["dataset"].map(normalize_dataset_name)
    ratios = ratios.dropna(subset=["dataset"]).drop_duplicates(subset=["dataset"], keep="last")

    comp, decomp = compute_throughputs(
        df,
        size_cols=["orig_size_bytes", "input_bytes", "size_bytes"],
        comp_time_cols=["compression_time_s", "CompTime", "CompressTime", "CompressionTime"],
        decomp_time_cols=["decompression_time_s", "DecompTime", "DecompressTime", "DecompressionTime"],
        comp_tput_cols=["Compression throughput (GB/s)", "CompressionThroughput", "CompThroughputGBs"],
        decomp_tput_cols=["Decompression throughput (GB/s)", "DecompressionThroughput", "DecompThroughputGBs"],
    )
    tputs = df[[dataset_col]].copy().rename(columns={dataset_col: "dataset"})
    tputs["dataset"] = tputs["dataset"].map(normalize_dataset_name)
    tputs["alp_comp_GBs"] = comp
    tputs["alp_decomp_GBs"] = decomp
    tputs = tputs.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)

    return ratios, tputs

def load_elf(elf_path: Path, desired: List[str]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Returns (pivoted_ratios, times_per_compressor) where:
      - pivoted_ratios: wide table with one column per desired compressor (ratios)
      - times_per_compressor: per dataset, '<Comp>_MediaCompressTime' & '<Comp>_MediadeompressTime' (milliseconds)
    """
    df = smart_read_csv(elf_path)
    dataset_col = find_column(df, ["FileName", "Filename", "File", "Path", "Input", "Dataset", "DatasetName", "Name"]) or first_text_column(df)
    comp_col = find_column(df, ["CompressorName", "Compressor", "Codec", "Method", "Algorithm"])
    if comp_col is None:
        raise RuntimeError("elf_all.csv: missing compressor-name column (e.g., 'CompressorName').")

    ratio_col = "CompressorRatio" if "CompressorRatio" in df.columns else find_ratio_column(df)
    if ratio_col is None:
        raise RuntimeError("elf_all.csv: could not find 'CompressorRatio' or any numeric ratio column.")

    df["dataset"] = df[dataset_col].map(normalize_dataset_name)
    df["CompressorNameNorm"] = df[comp_col].map(normalize_compressor_name)

    filtered = (
        df.loc[df["CompressorNameNorm"].isin(desired), ["dataset", "CompressorNameNorm", ratio_col]]
          .dropna(subset=["dataset"])
          .drop_duplicates(subset=["dataset", "CompressorNameNorm"], keep="last")
          .rename(columns={"CompressorNameNorm": "CompressorName"})
    )
    pivoted = filtered.pivot(index="dataset", columns="CompressorName", values=ratio_col).reset_index()

    comp_time_col = (find_column(df, ["MedianCompressTime", "MediaCompressTime"]) or
                     find_like(df, [r"median.*compress.*time", r"media.*compress.*time"]))
    decomp_time_col = (find_column(df, ["MedianDecompressTime", "MediadeompressTime"]) or
                       find_like(df, [r"median.*decompress.*time", r"media.*decompress.*time"]))

    if comp_time_col is None and decomp_time_col is None:
        return pivoted, pd.DataFrame(columns=["dataset"])

    time_cols = ["dataset", "CompressorNameNorm"]
    if comp_time_col is not None: time_cols.append(comp_time_col)
    if decomp_time_col is not None: time_cols.append(decomp_time_col)

    tdf = df.loc[df["CompressorNameNorm"].isin(desired), time_cols].copy()
    if comp_time_col is not None: tdf["MediaCompressTime"] = pd.to_numeric(tdf[comp_time_col], errors="coerce")
    if decomp_time_col is not None: tdf["MediadeompressTime"] = pd.to_numeric(tdf[decomp_time_col], errors="coerce")

    agg = {}
    if "MediaCompressTime" in tdf.columns: agg["MediaCompressTime"] = "median"
    if "MediadeompressTime" in tdf.columns: agg["MediadeompressTime"] = "median"
    tdf = tdf.groupby(["dataset", "CompressorNameNorm"], as_index=False).agg(agg)

    out = pd.DataFrame({"dataset": sorted(tdf["dataset"].unique())})
    if "MediaCompressTime" in tdf.columns:
        tcomp = tdf.pivot(index="dataset", columns="CompressorNameNorm", values="MediaCompressTime")
        tcomp = tcomp.rename(columns={c: f"{c}_MediaCompressTime" for c in tcomp.columns})
        out = out.merge(tcomp.reset_index(), on="dataset", how="left")
    if "MediadeompressTime" in tdf.columns:
        tdecomp = tdf.pivot(index="dataset", columns="CompressorNameNorm", values="MediadeompressTime")
        tdecomp = tdecomp.rename(columns={c: f"{c}_MediadeompressTime" for c in tdecomp.columns})
        out = out.merge(tdecomp.reset_index(), on="dataset", how="left")

    return pivoted, out

def load_fpzip(fpzip_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Load FPZIP ratio and (if present) comp/decomp throughput.
    Throughput columns expected (from your runner): 'FPZIP_Comp_GBps', 'FPZIP_Decomp_GBps'.
    Falls back to size/time columns if available; otherwise leaves NaN.
    Returns: (ratios_df, throughputs_df)
    """
    df = smart_read_csv(fpzip_path)
    dataset_col = find_column(df, ["Dataset", "DatasetName", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
    ratio_col = (find_column(df, ["FPZIP_Ratio", "fpzip_ratio", "CompressionRatio", "compressionratio", "ratio", "cr"])
                 or find_ratio_column(df))
    if ratio_col is None:
        raise RuntimeError("fpzip.csv: could not find FPZIP ratio column (looked for 'FPZIP_Ratio' or similar).")

    ratios = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "fpzip"})
    ratios["dataset"] = ratios["dataset"].map(normalize_dataset_name)
    ratios.dropna(subset=["dataset"], inplace=True)
    ratios.drop_duplicates(subset=["dataset"], keep="last", inplace=True)

    # Compute/collect throughputs if present
    comp, decomp = compute_throughputs(
        df,
        size_cols=["orig_size_bytes", "input_bytes", "size_bytes"],
        comp_time_cols=["compression_time_s", "CompTime", "CompressTime", "CompressionTime"],
        decomp_time_cols=["decompression_time_s", "DecompTime", "DecompressTime", "DecompressionTime"],
        comp_tput_cols=["FPZIP_Comp_GBps", "CompressionThroughput", "Compression throughput (GB/s)"],
        decomp_tput_cols=["FPZIP_Decomp_GBps", "DecompressionThroughput", "Decompression throughput (GB/s)"],
    )
    tputs = df[[dataset_col]].copy().rename(columns={dataset_col: "dataset"})
    tputs["dataset"] = tputs["dataset"].map(normalize_dataset_name)
    tputs["fpzip_comp_GBs"] = comp
    tputs["fpzip_decomp_GBs"] = decomp
    tputs = tputs.dropna(subset=["dataset"]).groupby("dataset", as_index=False).median(numeric_only=True)

    return ratios, tputs

# ============================ Build & Merge ===========================

def build_table(
    zstd_path: Path,
    alp_path: Path,
    elf_path: Path,
    size_path: Path,
    out_path: Path,
    fpzip_path: Optional[Path] = None
) -> pd.DataFrame:

    desired_elf_cols = [
        "ElfOnChimpNCompressor",
        "ChimpNCompressor",
        "GorillaCompressorOS",
        "ElfCompressor",
        "ChimpCompressor",
        "ElfOnGorillaCompressorOS",
        "ElfOnChimpCompressor",
    ]

    # Load sources
    sizes = load_sizes(size_path)  # includes ALL extra columns (e.g., place)
    zstd_plain_r, zstd_tdt_r, zstd_plain_t, zstd_tdt_t = load_zstd(zstd_path)
    alp_r, alp_t = load_alp(alp_path)
    elf_ratios, elf_times_per_comp = load_elf(elf_path, desired_elf_cols)
    if fpzip_path is not None:
        fpzip_r, fpzip_t = load_fpzip(fpzip_path)
    else:
        fpzip_r, fpzip_t = None, None

    # Union of datasets (include any that only appear in sizes)
    datasets = (pd.Index([])
        .union(pd.Index(sizes["dataset"]))
        .union(pd.Index(zstd_plain_r["dataset"]))
        .union(pd.Index(zstd_tdt_r["dataset"]))
        .union(pd.Index(alp_r["dataset"]))
        .union(pd.Index(elf_ratios["dataset"])))
    if fpzip_r is not None:
        datasets = datasets.union(pd.Index(fpzip_r["dataset"]))
    datasets = (datasets
        .union(pd.Index(zstd_plain_t["dataset"]))
        .union(pd.Index(zstd_tdt_t["dataset"]))
        .union(pd.Index(alp_t["dataset"]))
        .union(pd.Index(elf_times_per_comp["dataset"])))
    if fpzip_t is not None:
        datasets = datasets.union(pd.Index(fpzip_t["dataset"]))

    merged = pd.DataFrame({"dataset": datasets})

    # Attach all size columns first (so metadata like 'place' is kept)
    merged = merged.merge(sizes, on="dataset", how="left")
    size_meta_cols = [c for c in sizes.columns if c not in ("dataset", "orig_size_bytes", "orig_size_GB")]

    # Ratios
    merged = merged.merge(zstd_plain_r, on="dataset", how="left")
    merged = merged.merge(zstd_tdt_r, on="dataset", how="left")
    merged = merged.merge(alp_r, on="dataset", how="left")
    merged = merged.merge(elf_ratios, on="dataset", how="left")
    if fpzip_r is not None:
        merged = merged.merge(fpzip_r, on="dataset", how="left")

    # Throughputs (ALP/Zstd/FPZIP)
    merged = merged.merge(zstd_plain_t, on="dataset", how="left")
    merged = merged.merge(zstd_tdt_t, on="dataset", how="left")
    merged = merged.merge(alp_t, on="dataset", how="left")
    if fpzip_t is not None:
        merged = merged.merge(fpzip_t, on="dataset", how="left")

    # ELF per-compressor median times (ms)
    merged = merged.merge(elf_times_per_comp, on="dataset", how="left")

    # Compute ELF per-compressor GB/s using median ms and original size
    if "orig_size_GB" in merged.columns:
        size_gb = merged["orig_size_GB"].astype(float)
        for name in desired_elf_cols:
            c_ms = f"{name}_MediaCompressTime"
            d_ms = f"{name}_MediadeompressTime"
            if c_ms in merged.columns:
                sec = pd.to_numeric(merged[c_ms], errors="coerce") / 1000.0
                merged[f"{name}_CompGBs"] = np.where(sec > 0, size_gb / sec, np.nan)
            if d_ms in merged.columns:
                sec = pd.to_numeric(merged[d_ms], errors="coerce") / 1000.0
                merged[f"{name}_DecompGBs"] = np.where(sec > 0, size_gb / sec, np.nan)

    # Column order: dataset, sizes (incl. extra metadata), then ratios/throughputs/times
    base_order = ["dataset", "orig_size_bytes", "orig_size_GB"] + size_meta_cols + ["zstd", "tdt+zstd", "alp", "fpzip"]
    elf_ratio_order = [c for c in ["ElfOnChimpNCompressor","ChimpNCompressor","GorillaCompressorOS","ElfCompressor","ChimpCompressor","ElfOnGorillaCompressorOS","ElfOnChimpCompressor"] if c in merged.columns]
    tput_order = [
        "zstd_comp_GBs", "zstd_decomp_GBs",
        "tdt+zstd_comp_GBs", "tdt+zstd_decomp_GBs",
        "alp_comp_GBs", "alp_decomp_GBs",
        "fpzip_comp_GBs", "fpzip_decomp_GBs",
    ]
    time_and_tput = []
    for name in ["ElfOnChimpNCompressor","ChimpNCompressor","GorillaCompressorOS","ElfCompressor","ChimpCompressor","ElfOnGorillaCompressorOS","ElfOnChimpCompressor"]:
        for col in (f"{name}_MediaCompressTime", f"{name}_MediadeompressTime", f"{name}_CompGBs", f"{name}_DecompGBs"):
            if col in merged.columns:
                time_and_tput.append(col)

    ordered = [c for c in base_order + elf_ratio_order + tput_order + time_and_tput if c in merged.columns]
    # Append any remaining columns we didn’t list explicitly (to be thorough)
    remaining = [c for c in merged.columns if c not in ordered]
    merged = merged[ordered + remaining].sort_values("dataset").reset_index(drop=True)

    merged.to_csv(out_path, index=False)
    return merged

# ================================ CLI =================================

def main():
    parser = argparse.ArgumentParser(
        description=("Merge Zstd(+TDT), ALP, ELF (+optional FPZIP) ratios; "
                     "add ALP/Zstd/FPZIP throughputs; read dataset original sizes (and keep its extra columns); "
                     "and compute ELF per-compressor GB/s from median times (ms).")
    )
    parser.add_argument("--zstd",  type=Path, required=True, help="Path to zstd.csv (with RunType to split plain vs TDT)")
    parser.add_argument("--alp",   type=Path, required=True, help="Path to alp_all.csv")
    parser.add_argument("--elf",   type=Path, required=True, help="Path to elf_all.csv (tab or comma OK)")
    parser.add_argument("--size",  type=Path, required=True, help="Path to dataset-size CSV (e.g., DatasetId.csv). All its columns are kept.")
    parser.add_argument("--fpzip", type=Path, required=False, help="Path to fpzip_all.csv (optional; ratio + FPZIP_Comp_GBps/FPZIP_Decomp_GBps)")
    parser.add_argument("--out",   type=Path, required=True, help="Output CSV path")
    args = parser.parse_args()

    merged = build_table(args.zstd, args.alp, args.elf, args.size, args.out, fpzip_path=args.fpzip)
    print(f"Wrote merged table with {len(merged)} rows to: {args.out.resolve()}")
    print("Columns:", ", ".join(merged.columns))

if __name__ == "__main__":
    main()
# --zstd
# "/home/jamalids/Documents/Sep 6/zstd/zstd.csv"
# --alp
# "/home/jamalids/Documents/Sep 6/alp/alp_all.csv"
# --elf
# "/home/jamalids/Documents/Sep 6/elf/elf_all.csv"
# --size
# "/home/jamalids/Documents/Sep 6/DatasetId.csv"
# --fpzip
# "/home/jamalids/Documents/fpzip_alp64.csv"
# --out
# "/home/jamalids/Documents/Sep 6/throughput.csv"
