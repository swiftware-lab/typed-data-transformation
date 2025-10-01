# #!/usr/bin/env python3
# # -*- coding: utf-8 -*-
#
# import argparse
# import re
# from pathlib import Path
# from typing import Optional, List
#
# import pandas as pd
#
#
# # ----------------------------- IO helpers -----------------------------
#
# def smart_read_csv(path: Path) -> pd.DataFrame:
#     """
#     Try: pandas engine sniff (sep=None), then explicit '\t', then ','.
#     """
#     try:
#         return pd.read_csv(path, sep=None, engine="python")
#     except Exception:
#         pass
#     # Try tab
#     try:
#         return pd.read_csv(path, sep="\t")
#     except Exception:
#         pass
#     # Try comma
#     return pd.read_csv(path)
#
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
#
# # ----------------------------- Normalization helpers -----------------------------
#
# def normalize_dataset_name(name: str) -> str:
#     """Strip, take basename, drop common extensions."""
#     if pd.isna(name):
#         return ""
#     s = str(name).strip()
#     s = s.replace("\\", "/").lstrip("/")
#     if "/" in s:
#         s = s.split("/")[-1]
#     s = re.sub(r"\.(csv|tsv|bin|gz|txt)$", "", s, flags=re.IGNORECASE)
#     return s
#
#
# def normalize_compressor_name(name: str) -> str:
#     """Map ELF compressor variants to target names:
#     - *32OS -> *OS
#     - *32   -> *
#     """
#     s = str(name)
#     s = re.sub(r"32OS$", "OS", s)
#     s = re.sub(r"32$", "", s)
#     return s
#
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
#
# def find_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
#     """
#     Case-insensitive match for any of the candidate names.
#     """
#     lower_map = {str(c).lower(): c for c in df.columns}
#     for cand in candidates:
#         if cand.lower() in lower_map:
#             return lower_map[cand.lower()]
#     return None
#
#
# def norm_token(s: str) -> str:
#     """Lowercase and keep only letters/numbers/underscore for tolerant comparisons."""
#     return re.sub(r"[^a-z0-9_]+", "", str(s).lower().replace(" ", "").replace("-", "").replace("(", "").replace(")", ""))
#
#
# # ----------------------------- Loaders -----------------------------
#
# def load_zstd(zstd_path: Path) -> pd.DataFrame:
#     df = smart_read_csv(zstd_path)
#
#     # Dataset column: prefer explicit 'zstd' then common names else first text
#     dataset_col = find_column(df, ["zstd", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
#
#     # RunType column
#     runtype_col = find_column(df, ["RunType", "run_type", "type", "mode"])
#     if runtype_col is None:
#         # Create dummy col so filters produce empty result safely
#         df["__RunType_missing__"] = ""
#         runtype_col = "__RunType_missing__"
#
#     # Ratio column
#     ratio_col = find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("zstd.csv: could not find a compression ratio column.")
#
#     # Normalize runtype match: accept spelling/spacing/underscore variants
#     def is_plain(val: str) -> bool:
#         t = norm_token(val)
#         # e.g., "standardnonblocking"
#         return ("standard" in t) and ("nonblocking" in t)
#
#     def is_tdt(val: str) -> bool:
#         t = norm_token(val)
#         # e.g., "chunked_tdt_parallel" / "chunkedtdtparallel"
#         return ("chunked" in t) and ("tdt" in t) and ("parallel" in t)
#
#     plain_mask = df[runtype_col].astype(str).map(is_plain)
#     tdt_mask   = df[runtype_col].astype(str).map(is_tdt)
#
#     plain = (
#         df.loc[plain_mask, [dataset_col, ratio_col]]
#         .rename(columns={dataset_col: "dataset", ratio_col: "zstd"})
#     )
#     tdt = (
#         df.loc[tdt_mask, [dataset_col, ratio_col]]
#         .rename(columns={dataset_col: "dataset", ratio_col: "tdt+zstd"})
#     )
#
#     # Normalize names & dedupe
#     for part in (plain, tdt):
#         part["dataset"] = part["dataset"].map(normalize_dataset_name)
#         part.dropna(subset=["dataset"], inplace=True)
#         part.drop_duplicates(subset=["dataset"], keep="last", inplace=True)
#
#     return plain, tdt
#
#
# def load_alp(alp_path: Path) -> pd.DataFrame:
#     df = smart_read_csv(alp_path)
#     dataset_col = find_column(df, ["alp_all", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
#     ratio_col = find_ratio_column(df)
#     if ratio_col is None:
#         raise RuntimeError("alp_all.csv: could not find a compression ratio column.")
#     out = (
#         df[[dataset_col, ratio_col]]
#         .rename(columns={dataset_col: "dataset", ratio_col: "alp"})
#     )
#     out["dataset"] = out["dataset"].map(normalize_dataset_name)
#     out.dropna(subset=["dataset"], inplace=True)
#     out.drop_duplicates(subset=["dataset"], keep="last", inplace=True)
#     return out
#
#
# def load_elf(elf_path: Path, desired: List[str]) -> pd.DataFrame:
#     df = smart_read_csv(elf_path)
#
#     # Required columns: dataset-like + CompressorName + ratio-like
#     dataset_col = find_column(df, [
#         "FileName", "Filename", "File", "Path", "Input", "Dataset", "DatasetName", "Name"
#     ]) or first_text_column(df)
#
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
#         .dropna(subset=["dataset"])
#         .drop_duplicates(subset=["dataset", "CompressorNameNorm"], keep="last")
#         .rename(columns={"CompressorNameNorm": "CompressorName"})
#     )
#
#     if filtered.empty:
#         # Helpful hint if names had suffixes like "Compressor32"
#         possibles = sorted(set(df[comp_col].astype(str).map(normalize_compressor_name)))
#         raise RuntimeError(
#             "elf_all.csv: after normalizing names no desired compressors were found.\n"
#             f"Found compressors: {', '.join(possibles[:20])}{' ...' if len(possibles) > 20 else ''}"
#         )
#
#     pivoted = filtered.pivot(index="dataset", columns="CompressorName", values=ratio_col).reset_index()
#     return pivoted
#
#
# # ----------------------------- Build & Merge -----------------------------
#
# def build_table(zstd_path: Path, alp_path: Path, elf_path: Path, out_path: Path) -> pd.DataFrame:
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
#     zstd_plain, zstd_tdt = load_zstd(zstd_path)
#     alp = load_alp(alp_path)
#     elf = load_elf(elf_path, desired_elf_cols)
#
#     # Merge all by union of datasets
#     datasets = pd.Index([]) \
#         .union(pd.Index(zstd_plain["dataset"])) \
#         .union(pd.Index(zstd_tdt["dataset"])) \
#         .union(pd.Index(alp["dataset"])) \
#         .union(pd.Index(elf["dataset"]))
#
#     merged = pd.DataFrame({"dataset": datasets})
#     merged = merged.merge(zstd_plain, on="dataset", how="left")
#     merged = merged.merge(zstd_tdt, on="dataset", how="left")
#     merged = merged.merge(alp, on="dataset", how="left")
#     merged = merged.merge(elf, on="dataset", how="left")
#
#     ordered = ["dataset", "zstd", "tdt+zstd", "alp"] + desired_elf_cols
#     ordered = [c for c in ordered if c in merged.columns]
#     merged = merged[ordered].sort_values("dataset").reset_index(drop=True)
#
#     merged.to_csv(out_path, index=False)
#     return merged
#
#
# # ----------------------------- CLI -----------------------------
#
# def main():
#     parser = argparse.ArgumentParser(description="Merge Zstd + ALP + ELF compression ratios into one CSV.")
#     parser.add_argument("--zstd", type=Path, required=True, help="Path to zstd.csv")
#     parser.add_argument("--alp",  type=Path, required=True, help="Path to alp_all.csv")
#     parser.add_argument("--elf",  type=Path, required=True, help="Path to elf_all.csv (tab or comma OK)")
#     parser.add_argument("--out",  type=Path, required=True, help="Output CSV path")
#     args = parser.parse_args()
#
#     merged = build_table(args.zstd, args.alp, args.elf, args.out)
#     print(f"Wrote merged table with {len(merged)} rows to: {args.out.resolve()}")
#     print("Columns:", ", ".join(merged.columns))
#
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import re
from pathlib import Path
from typing import Optional, List

import pandas as pd

# ----------------------------- IO helpers -----------------------------

def smart_read_csv(path: Path) -> pd.DataFrame:
    """
    Try: pandas engine sniff (sep=None), then explicit '\t', then ','.
    """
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

# ----------------------------- Normalization helpers -----------------------------

def normalize_dataset_name(name: str) -> str:
    """Strip, take basename, drop common extensions."""
    if pd.isna(name):
        return ""
    s = str(name).strip()
    s = s.replace("\\", "/").lstrip("/")
    if "/" in s:
        s = s.split("/")[-1]
    s = re.sub(r"\.(csv|tsv|bin|gz|txt)$", "", s, flags=re.IGNORECASE)
    return s

def normalize_compressor_name(name: str) -> str:
    """Map ELF compressor variants to target names:
    - *32OS -> *OS
    - *32   -> *
    """
    s = str(name)
    s = re.sub(r"32OS$", "OS", s)
    s = re.sub(r"32$", "", s)
    return s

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

def find_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """Case-insensitive match for any of the candidate names."""
    lower_map = {str(c).lower(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None

def norm_token(s: str) -> str:
    """Lowercase and keep only letters/numbers/underscore for tolerant comparisons."""
    return re.sub(r"[^a-z0-9_]+", "", str(s).lower().replace(" ", "").replace("-", "").replace("(", "").replace(")", ""))

# ----------------------------- Loaders -----------------------------

def load_zstd(zstd_path: Path) -> pd.DataFrame:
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

    plain = df.loc[plain_mask, [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "zstd"})
    tdt   = df.loc[tdt_mask,   [dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "tdt+zstd"})

    for part in (plain, tdt):
        part["dataset"] = part["dataset"].map(normalize_dataset_name)
        part.dropna(subset=["dataset"], inplace=True)
        part.drop_duplicates(subset=["dataset"], keep="last", inplace=True)

    return plain, tdt

def load_alp(alp_path: Path) -> pd.DataFrame:
    df = smart_read_csv(alp_path)
    dataset_col = find_column(df, ["alp_all", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
    ratio_col = find_ratio_column(df)
    if ratio_col is None:
        raise RuntimeError("alp_all.csv: could not find a compression ratio column.")
    out = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "alp"})
    out["dataset"] = out["dataset"].map(normalize_dataset_name)
    out.dropna(subset=["dataset"], inplace=True)
    out.drop_duplicates(subset=["dataset"], keep="last", inplace=True)
    return out

def load_elf(elf_path: Path, desired: List[str]) -> pd.DataFrame:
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

    if filtered.empty:
        possibles = sorted(set(df[comp_col].astype(str).map(normalize_compressor_name)))
        raise RuntimeError(
            "elf_all.csv: after normalizing names no desired compressors were found.\n"
            f"Found compressors: {', '.join(possibles[:20])}{' ...' if len(possibles) > 20 else ''}"
        )

    pivoted = filtered.pivot(index="dataset", columns="CompressorName", values=ratio_col).reset_index()
    return pivoted

def load_fpzip(fpzip_path: Path) -> pd.DataFrame:
    """Load FPZIP ratios; prefer ('Dataset'/'DatasetName') and ('FPZIP_Ratio' or 'CompressionRatio')."""
    df = smart_read_csv(fpzip_path)
    dataset_col = find_column(df, ["Dataset", "DatasetName", "dataset", "file", "filename", "name", "input", "path"]) or first_text_column(df)
    ratio_col = find_column(df, ["FPZIP_Ratio", "fpzip_ratio", "CompressionRatio", "compressionratio", "ratio", "cr"]) or find_ratio_column(df)
    if ratio_col is None:
        raise RuntimeError("fpzip.csv: could not find FPZIP ratio column (looked for 'FPZIP_Ratio' or 'CompressionRatio').")

    out = df[[dataset_col, ratio_col]].rename(columns={dataset_col: "dataset", ratio_col: "fpzip"})
    out["dataset"] = out["dataset"].map(normalize_dataset_name)
    out.dropna(subset=["dataset"], inplace=True)
    out.drop_duplicates(subset=["dataset"], keep="last", inplace=True)
    return out

# ----------------------------- Build & Merge -----------------------------

def build_table(zstd_path: Path, alp_path: Path, elf_path: Path, out_path: Path, fpzip_path: Optional[Path] = None) -> pd.DataFrame:
    desired_elf_cols = [
        "ElfOnChimpNCompressor",
        "ChimpNCompressor",
        "GorillaCompressorOS",
        "ElfCompressor",
        "ChimpCompressor",
        "ElfOnGorillaCompressorOS",
        "ElfOnChimpCompressor",
    ]

    zstd_plain, zstd_tdt = load_zstd(zstd_path)
    alp = load_alp(alp_path)
    elf = load_elf(elf_path, desired_elf_cols)
    fpzip = load_fpzip(fpzip_path) if fpzip_path is not None else None

    # Merge all by union of datasets
    datasets = pd.Index([]) \
        .union(pd.Index(zstd_plain["dataset"])) \
        .union(pd.Index(zstd_tdt["dataset"])) \
        .union(pd.Index(alp["dataset"])) \
        .union(pd.Index(elf["dataset"]))
    if fpzip is not None:
        datasets = datasets.union(pd.Index(fpzip["dataset"]))

    merged = pd.DataFrame({"dataset": datasets})
    merged = merged.merge(zstd_plain, on="dataset", how="left")
    merged = merged.merge(zstd_tdt, on="dataset", how="left")
    merged = merged.merge(alp, on="dataset", how="left")
    merged = merged.merge(elf, on="dataset", how="left")
    if fpzip is not None:
        merged = merged.merge(fpzip, on="dataset", how="left")

    ordered = ["dataset", "zstd", "tdt+zstd", "alp", "fpzip"] + desired_elf_cols
    ordered = [c for c in ordered if c in merged.columns]
    merged = merged[ordered].sort_values("dataset").reset_index(drop=True)

    merged.to_csv(out_path, index=False)
    return merged

# ----------------------------- CLI -----------------------------

def main():
    parser = argparse.ArgumentParser(description="Merge Zstd + ALP + ELF (+ optional FPZIP) compression ratios into one CSV.")
    parser.add_argument("--zstd",  type=Path, required=True, help="Path to zstd.csv")
    parser.add_argument("--alp",   type=Path, required=True, help="Path to alp_all.csv")
    parser.add_argument("--elf",   type=Path, required=True, help="Path to elf_all.csv (tab or comma OK)")
    parser.add_argument("--fpzip", type=Path, required=False, help="Path to fpzip_all.csv (optional)")
    parser.add_argument("--out",   type=Path, required=True, help="Output CSV path")
    args = parser.parse_args()

    merged = build_table(args.zstd, args.alp, args.elf, args.out, fpzip_path=args.fpzip)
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
# --fpzip
# "/home/jamalids/Documents/Sep 6/fpzip-all/fpzip_all.csv"
# --out
# "/home/jamalids/Documents/Sep 6/combine-all.csv"