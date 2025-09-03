# #!/usr/bin/env python3
# # No-args converter for ALP results:
# # - Reads 'results.csv' (cycles/value) in current directory
# # - Adds tuples-per-cycle and throughput using system min/avg/max CPU freq
# # - Caps throughput by MEM_BW_GBS (edit below) if not None
# # - Writes 'results_with_tpc_and_freq.csv'
#
# import os, re, math, subprocess
# from pathlib import Path
# import pandas as pd
#
# # ====== EDIT THIS IF NEEDED ======
# INPUT_CSV  = "/home/jamalids/Documents/alp-fork/ALP/benchmarks/your_own_dataset_result.csv"
#
# OUTPUT_CSV = "/home/jamalids/Documents/results11.csv"
# MEM_BW_GBS = 76.8   # set to None to disable capping; DDR5-4800 ≈ 76.8 GB/s
# BYTES_PER_VALUE_OVERRIDE = None  # 4 for f32, 8 for f64, or None to infer from data_type
# # =================================
#
# COL_ALIASES = {
#     "decomp_cpv": [
#         "decompression_speed(cycles_per_value)",
#         "decompression_speed", "decomp_cpv", "decomp_cycles_per_value",
#         "decompress_cpv", "decompress_cycles_per_value"
#     ],
#     "comp_cpv": [
#         "compression_speed(cycles_per_value)",
#         "compression_speed", "comp_cpv", "comp_cycles_per_value",
#         "compress_cpv", "compress_cycles_per_value"
#     ],
#     "data_type": ["data_type", "dtype", "type"],
# }
#
# def find_col(df, candidates):
#     lower = {c.lower(): c for c in df.columns}
#     for cand in candidates:
#         if cand.lower() in lower:
#             return lower[cand.lower()]
#     # soft match: strip non-alnum/underscore
#     def norm(s): return "".join(ch for ch in s.lower() if ch.isalnum() or ch == "_")
#     relaxed = {norm(c): c for c in df.columns}
#     for cand in candidates:
#         key = norm(cand)
#         if key in relaxed:
#             return relaxed[key]
#     return None
#
# def read_lines(path):
#     try:
#         return Path(path).read_text().splitlines()
#     except Exception:
#         return []
#
# def try_cmd(cmd):
#     try:
#         out = subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL)
#         return out
#     except Exception:
#         return ""
#
# def detect_freqs_ghz():
#     """
#     Returns (min_GHz, avg_GHz, max_GHz)
#     Tries /sys cpufreq, then /proc/cpuinfo, then lscpu.
#     """
#     mins = []
#     maxs = []
#     curs = []
#
#     # Try /sys cpufreq (best)
#     cpu_dirs = sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*"))
#     for c in cpu_dirs:
#         cf = c / "cpufreq"
#         if cf.is_dir():
#             minp = cf / "cpuinfo_min_freq"
#             maxp = cf / "cpuinfo_max_freq"
#             curp = cf / "scaling_cur_freq"
#             if minp.exists():
#                 try: mins.append(float(minp.read_text().strip())/1e6)  # kHz -> GHz
#                 except: pass
#             if maxp.exists():
#                 try: maxs.append(float(maxp.read_text().strip())/1e6)
#                 except: pass
#             if curp.exists():
#                 try: curs.append(float(curp.read_text().strip())/1e6)
#                 except: pass
#
#     if not mins or not maxs:
#         # Fallback: /proc/cpuinfo
#         lines = read_lines("/proc/cpuinfo")
#         mhz = []
#         for ln in lines:
#             if "cpu MHz" in ln:
#                 m = re.search(r"([\d.]+)", ln)
#                 if m: mhz.append(float(m.group(1)))
#         if mhz:
#             # assume min/max not available; use min/avg/max of current readings
#             g = [x/1000.0 for x in mhz]
#             avg = sum(g)/len(g)
#             return (min(g), avg, max(g))
#
#     # Another fallback: lscpu
#     if not mins or not maxs:
#         out = try_cmd("lscpu")
#         def grab(k):
#             m = re.search(fr"^{re.escape(k)}:\s*([\d.]+)", out, flags=re.I|re.M)
#             return float(m.group(1)) if m else None
#         min_mhz = grab("CPU min MHz")
#         max_mhz = grab("CPU max MHz")
#         cur_mhz = grab("CPU MHz")
#         # Build results with what we have
#         mins = [min_mhz/1000.0] if min_mhz else []
#         maxs = [max_mhz/1000.0] if max_mhz else []
#         curs = [cur_mhz/1000.0] if cur_mhz else curs
#
#     # Aggregate
#     min_g = min(mins) if mins else None
#     max_g = max(maxs) if maxs else None
#     avg_g = (sum(curs)/len(curs)) if curs else None
#
#     # Last resort: guess
#     if min_g is None and max_g is None and avg_g is None:
#         return (0.8, 3.6, 5.2)  # generic fallback
#
#     # Fill missing from others if needed
#     if avg_g is None and curs:
#         avg_g = sum(curs)/len(curs)
#     if min_g is None and max_g is not None:
#         min_g = max_g  # weak fallback
#     if max_g is None and min_g is not None:
#         max_g = min_g
#
#     return (min_g, avg_g, max_g)
#
# def bytes_per_value(row):
#     if BYTES_PER_VALUE_OVERRIDE in (4, 8):
#         return BYTES_PER_VALUE_OVERRIDE
#     dt = str(row.get("data_type", "")).lower()
#     if "double" in dt or "f64" in dt or dt == "float64":
#         return 8
#     return 4
#
# def main():
#     inp = Path(INPUT_CSV)
#     if not inp.exists():
#         raise SystemExit(f"ERROR: '{INPUT_CSV}' not found in {Path.cwd()}")
#
#     df = pd.read_csv(inp)
#
#     decomp_col = find_col(df, COL_ALIASES["decomp_cpv"])
#     comp_col   = find_col(df, COL_ALIASES["comp_cpv"])
#     dtype_col  = find_col(df, COL_ALIASES["data_type"])
#
#     if decomp_col is None or comp_col is None:
#         raise SystemExit("ERROR: Could not find cycles-per-value columns in CSV.")
#
#     # Ensure we have a data_type column if no override
#     if dtype_col is None and BYTES_PER_VALUE_OVERRIDE is None:
#         dtype_col = "data_type"
#         df[dtype_col] = "float"
#
#     out = df.copy()
#
#     # Add tuples-per-cycle
#     out["decomp_tpc"] = out[decomp_col].apply(lambda x: (1.0/x) if (pd.notna(x) and x > 0) else math.nan)
#     out["comp_tpc"]   = out[comp_col].apply(lambda x: (1.0/x) if (pd.notna(x) and x > 0) else math.nan)
#
#     # Detect CPU min/avg/max frequencies (GHz)
#     f_min, f_avg, f_max = detect_freqs_ghz()
#
#     # Add frequency columns (same for all rows; snapshot)
#     out["cpu_freq_min_ghz"] = f_min
#     out["cpu_freq_avg_ghz"] = f_avg
#     out["cpu_freq_max_ghz"] = f_max
#
#     def th_gbs(freq_ghz, cpv, bps):
#         # values/sec = (freq*1e9)/cpv ; bytes/sec = values/sec * bps
#         return (freq_ghz * 1e9 / cpv) * bps / 1e9
#
#     # Compute throughput at min/avg/max freqs
#     for label, f in [("min", f_min), ("avg", f_avg), ("max", f_max)]:
#         theo_d = []
#         eff_d  = []
#         theo_c = []
#         eff_c  = []
#         for _, row in out.iterrows():
#             bps = bytes_per_value(row)
#             # decomp
#             cpv_d = row[decomp_col]
#             if pd.notna(cpv_d) and cpv_d > 0 and f:
#                 t = th_gbs(f, cpv_d, bps)
#                 theo_d.append(t)
#                 eff_d.append(min(t, MEM_BW_GBS) if MEM_BW_GBS is not None else t)
#             else:
#                 theo_d.append(math.nan); eff_d.append(math.nan)
#             # comp
#             cpv_c = row[comp_col]
#             if pd.notna(cpv_c) and cpv_c > 0 and f:
#                 t = th_gbs(f, cpv_c, bps)
#                 theo_c.append(t)
#                 eff_c.append(min(t, MEM_BW_GBS) if MEM_BW_GBS is not None else t)
#             else:
#                 theo_c.append(math.nan); eff_c.append(math.nan)
#
#         out[f"decomp_gbs_{label}_theoretical"] = theo_d
#         out[f"comp_gbs_{label}_theoretical"]   = theo_c
#         if MEM_BW_GBS is not None:
#             out[f"decomp_gbs_{label}_effective"] = eff_d
#             out[f"comp_gbs_{label}_effective"]   = eff_c
#
#     out.to_csv(OUTPUT_CSV, index=False)
#
#     # Print a tiny summary
#     print(f"Wrote: {OUTPUT_CSV}")
#     print(f"Detected CPU frequencies (GHz): min={f_min:.3f}, avg={f_avg:.3f}, max={f_max:.3f}")
#     if "decomp_tpc" in out and "comp_tpc" in out:
#         print(f"Avg tuples/cycle — Decompression: {out['decomp_tpc'].mean():.3f} | Compression: {out['comp_tpc'].mean():.3f}")
#     if MEM_BW_GBS is not None:
#         print(f"Throughput capped at memory bandwidth: {MEM_BW_GBS} GB/s")
#
# if __name__ == "__main__":
#     main()
import pandas as pd
import numpy as np

# --- Input ---
path = "/home/jamalids/Documents/alp-fork/ALP/benchmarks/your_own_dataset_result_1.csv"
df = pd.read_csv(path)

# --- Parameters ---
CPU_FREQ_HZ = 3.6e9       # your measured sustained clock (e.g., 3.6 GHz)
BYTES_PER_VALUE = 4.0     # float32

# mbw outputs are MiB/s; convert to MB/s (1 MiB = 1.048576 MB)
MIB_TO_MB = 1.048576
BW_MEMCPY_MiB = 9255.836
BW_DUMB_MiB   = 14845.959
BW_MCBLK_MiB  = 13800.130
BW_MEMCPY_MB = BW_MEMCPY_MiB * MIB_TO_MB
BW_DUMB_MB   = BW_DUMB_MiB   * MIB_TO_MB
BW_MCBLK_MB  = BW_MCBLK_MiB  * MIB_TO_MB

def cpv_to_MBps(cpv, f_hz=CPU_FREQ_HZ, bpv=BYTES_PER_VALUE):
    if pd.isna(cpv) or cpv <= 0:
        return np.nan
    # MB/s where MB = 1e6 bytes
    return (f_hz * bpv) / (cpv * 1e6)

# --- Throughput (MB/s) ---
df["decomp_MBps_theoretical"] = df["decompression_speed(cycles_per_value)"].apply(cpv_to_MBps)
df["comp_MBps_theoretical"]   = df["compression_speed(cycles_per_value)"].apply(cpv_to_MBps)

# --- Apply bandwidth caps (MB/s) ---
df["decomp_MBps_capped_memcpy"] = np.minimum(df["decomp_MBps_theoretical"], BW_MEMCPY_MB)
df["comp_MBps_capped_memcpy"]   = np.minimum(df["comp_MBps_theoretical"],  BW_MEMCPY_MB)

df["decomp_MBps_capped_dumb"] = np.minimum(df["decomp_MBps_theoretical"], BW_DUMB_MB)
df["comp_MBps_capped_dumb"]   = np.minimum(df["comp_MBps_theoretical"],  BW_DUMB_MB)

df["decomp_MBps_capped_mcblock"] = np.minimum(df["decomp_MBps_theoretical"], BW_MCBLK_MB)
df["comp_MBps_capped_mcblock"]   = np.minimum(df["comp_MBps_theoretical"],  BW_MCBLK_MB)

# --- Also provide GB/s (decimal: 1 GB = 1000 MB) ---
def MB_to_GB(x):
    return np.nan if pd.isna(x) else x / 1000.0

for col in [
    "decomp_MBps_theoretical","comp_MBps_theoretical",
    "decomp_MBps_capped_memcpy","comp_MBps_capped_memcpy",
    "decomp_MBps_capped_dumb","comp_MBps_capped_dumb",
    "decomp_MBps_capped_mcblock","comp_MBps_capped_mcblock"
]:
    df[col.replace("MBps", "GBps")] = df[col].apply(MB_to_GB)

# --- Geometric mean helper ---
def gmean(series):
    vals = series.dropna()
    vals = vals[vals > 0]
    if len(vals) == 0:
        return np.nan
    return float(np.exp(np.mean(np.log(vals))))

# --- Compute gmeans (MB/s) ---
g_theor_de_mb = gmean(df["decomp_MBps_theoretical"])
g_theor_co_mb = gmean(df["comp_MBps_theoretical"])

g_memcpy_de_mb = gmean(df["decomp_MBps_capped_memcpy"])
g_memcpy_co_mb = gmean(df["comp_MBps_capped_memcpy"])

g_dumb_de_mb = gmean(df["decomp_MBps_capped_dumb"])
g_dumb_co_mb = gmean(df["comp_MBps_capped_dumb"])

g_mcblk_de_mb = gmean(df["decomp_MBps_capped_mcblock"])
g_mcblk_co_mb = gmean(df["comp_MBps_capped_mcblock"])

# --- Convert those gmeans to GB/s too (divide by 1000) ---
g_theor_de_gb = g_theor_de_mb / 1000.0
g_theor_co_gb = g_theor_co_mb / 1000.0

g_memcpy_de_gb = g_memcpy_de_mb / 1000.0
g_memcpy_co_gb = g_memcpy_co_mb / 1000.0

g_dumb_de_gb = g_dumb_de_mb / 1000.0
g_dumb_co_gb = g_dumb_co_mb / 1000.0

g_mcblk_de_gb = g_mcblk_de_mb / 1000.0
g_mcblk_co_gb = g_mcblk_co_mb / 1000.0

# --- Append summary rows (fill both MB/s and GB/s fields) ---
def make_summary_row(label, updates):
    row = {c: np.nan for c in df.columns}
    if "column" in df.columns:
        row["column"] = label
    elif "idx" in df.columns:
        row["idx"] = -1
    row.update(updates)
    return row

summary_rows = [
    make_summary_row("GEOMEAN_THEORETICAL", {
        "decomp_MBps_theoretical": g_theor_de_mb,
        "comp_MBps_theoretical":   g_theor_co_mb,
        "decomp_GBps_theoretical": g_theor_de_gb,
        "comp_GBps_theoretical":   g_theor_co_gb,
    }),
    make_summary_row("GEOMEAN_MEMCPY_CAP", {
        "decomp_MBps_capped_memcpy": g_memcpy_de_mb,
        "comp_MBps_capped_memcpy":   g_memcpy_co_mb,
        "decomp_GBps_capped_memcpy": g_memcpy_de_gb,
        "comp_GBps_capped_memcpy":   g_memcpy_co_gb,
    }),
    make_summary_row("GEOMEAN_DUMB_CAP", {
        "decomp_MBps_capped_dumb": g_dumb_de_mb,
        "comp_MBps_capped_dumb":   g_dumb_co_mb,
        "decomp_GBps_capped_dumb": g_dumb_de_gb,
        "comp_GBps_capped_dumb":   g_dumb_co_gb,
    }),
    make_summary_row("GEOMEAN_MCBLOCK_CAP", {
        "decomp_MBps_capped_mcblock": g_mcblk_de_mb,
        "comp_MBps_capped_mcblock":   g_mcblk_co_mb,
        "decomp_GBps_capped_mcblock": g_mcblk_de_gb,
        "comp_GBps_capped_mcblock":   g_mcblk_co_gb,
    }),
]

df_out = pd.concat([df, pd.DataFrame(summary_rows)], ignore_index=True)

# --- Save ---
out_path = "/home/jamalids/Downloads/mbw_afc.csv"
df_out.to_csv(out_path, index=False)
print(f"Wrote detailed results + summary rows to: {out_path}")
