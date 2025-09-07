#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import math
import time
import gc
import numpy as np
import pandas as pd

from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.metrics import silhouette_score, davies_bouldin_score
from concurrent.futures import ThreadPoolExecutor

# ---------------- CPU / BLAS controls (avoid oversubscription) ----------------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== USER CONFIG: 32-bit or 64-bit floats ==================
FLOAT_BITS = 64  # <<< set to 32 for float32, or 64 for float64
FLOAT_DTYPE = np.float64 if FLOAT_BITS == 64 else np.float32
BYTES_PER_SAMPLE = np.dtype(FLOAT_DTYPE).itemsize  # 8 for f64, 4 for f32

# ================== SELECTION POLICY ==================
#  - 64-bit: choose k with MAX Silhouette (median across fractions)
#  - 32-bit: choose k with MIN Davies–Bouldin (median across fractions)
SELECT_POLICY = "max_sil_if_64_min_db_if_32"

# ================== GLOBAL TUNABLES ==================
USE_AUTOTUNE     = True                    # autotune THREADS only (window stays 65536)
MAX_TUNE_THREADS = os.cpu_count() or 4
TUNE_REPEATS     = 3

PROGRESSIVE_FRACS = [0.01]                 # progressive sampling fractions
FINAL_FRAC        = 1.0
BUDGET_MS         = 10_000

WINDOW_SIZE       = 65536                  # fixed window size
N_FEATURE_THREADS = 16                     # upper bound; autotune may lower

# -------------------- Timing helpers --------------------
def _now_ns(): return time.perf_counter_ns()

class Timer:
    __slots__ = ("name", "records", "t0")
    def __init__(self, name, records): self.name, self.records = name, records
    def __enter__(self): self.t0 = _now_ns(); return self
    def __exit__(self, exc_type, exc, tb):
        t1 = _now_ns()
        self.records.append((self.name, (t1 - self.t0) / 1e6))  # ms

# ================== FAST ENTROPY CORE ==================
_LOG2_LUT = np.zeros((1 << 20) + 1, dtype=np.float64)
_idx = np.arange(1, _LOG2_LUT.size, dtype=np.int64)
_LOG2_LUT[_idx] = np.log2(_idx)

def _entropy_from_counts(counts: np.ndarray) -> float:
    counts_int = counts.astype(np.int64, copy=False)
    L = int(counts_int.sum())
    if L == 0:
        return 0.0
    nz = counts_int > 0
    if L < _LOG2_LUT.size:
        idx = counts_int[nz]
        s = (idx * _LOG2_LUT[idx]).sum()
        return float(_LOG2_LUT[L] - s / L)
    else:
        s = (counts_int[nz] * np.log2(counts_int[nz])).sum()
        return float(math.log2(L) - s / L)

def _entropy_windows_blocked(byte_group: np.ndarray, window_size: int, n_threads: int) -> np.ndarray:
    n = len(byte_group)
    if n == 0:
        return np.empty(0, dtype=np.float64)
    nwin = (n + window_size - 1) // window_size

    if nwin <= 1 or n_threads <= 1:
        out = np.empty(nwin, np.float64)
        for w in range(nwin):
            s = w * window_size; e = min(s + window_size, n)
            out[w] = _entropy_from_counts(np.bincount(byte_group[s:e], minlength=256))
        return out

    n_threads = min(int(n_threads), nwin)
    per = (nwin + n_threads - 1) // n_threads
    tasks = [(t * per, min((t + 1) * per, nwin)) for t in range(n_threads) if t * per < nwin]

    def _block(w0_w1):
        w0, w1 = w0_w1
        local = np.empty(w1 - w0, np.float64)
        j = 0
        for w in range(w0, w1):
            s = w * window_size; e = min(s + window_size, n)
            local[j] = _entropy_from_counts(np.bincount(byte_group[s:e], minlength=256))
            j += 1
        return local

    blocks = [None] * len(tasks)
    with ThreadPoolExecutor(max_workers=n_threads) as ex:
        futs = []
        for i, tsk in enumerate(tasks):
            f = ex.submit(_block, tsk); f._slot = i
            futs.append(f)
        for f in futs:
            blocks[f._slot] = f.result()
    return np.concatenate(blocks, dtype=np.float64)

def compute_group_primitives(byte_group: np.ndarray, window_size: int, n_threads: int):
    ent_vec = _entropy_windows_blocked(byte_group, window_size, n_threads)
    if ent_vec.size:
        ent_mean = float(ent_vec.mean()); ent_std = float(ent_vec.std(ddof=0))
        ent_max = float(ent_vec.max());   ent_min = float(ent_vec.min())
    else:
        ent_mean = ent_std = ent_max = ent_min = 0.0

    counts_int = np.bincount(byte_group, minlength=256)
    overall_entropy = float(_entropy_from_counts(counts_int))

    counts_f64 = counts_int.astype(np.float64, copy=False)
    S = counts_f64.sum()
    freq_std = float((counts_f64 / S).std(ddof=0)) if S > 0 else 0.0

    return {
        "ent_mean": ent_mean, "ent_std": ent_std, "ent_max": ent_max, "ent_min": ent_min,
        "freq_std": freq_std, "overall_entropy": overall_entropy
    }

def features_from_primitives(prims_list) -> np.ndarray:
    return np.asarray(
        [[p["ent_mean"], p["ent_std"], p["ent_max"], p["ent_min"], p["freq_std"]]
         for p in prims_list],
        dtype=np.float64
    )

# ================== AUTOTUNE (threads only; ws fixed at 65536) ==================
def _median(xs):
    a = sorted(xs); m = len(a)//2
    return a[m] if len(a) % 2 else 0.5*(a[m-1]+a[m])

def autotune_entropy_params(byte_group: np.ndarray,
                            max_threads: int = MAX_TUNE_THREADS,
                            repeats: int = TUNE_REPEATS) -> tuple[int, int]:
    n = len(byte_group)
    if n <= 0:
        return 65536, 1

    ws = 65536
    nwin = (n + ws - 1) // ws
    th_cands = [1]
    if nwin >= 2: th_cands.append(2)
    if nwin >= 4: th_cands.append(4)
    if nwin >= 8: th_cands.append(8)
    th_cands = [t for t in dict.fromkeys(th_cands) if t <= (max_threads or 1)]

    # warmup once
    _ = _entropy_windows_blocked(byte_group, ws, 1)

    best_thr = 1
    best_speed = -1.0
    for th in th_cands:
        times = []
        for _ in range(repeats):
            t0 = time.perf_counter_ns()
            _ = _entropy_windows_blocked(byte_group, ws, th)
            t1 = time.perf_counter_ns()
            times.append((t1 - t0) / 1e9)
        t = _median(times)
        if t <= 0:
            continue
        speed = n / t  # bytes/sec processed
        if speed > best_speed:
            best_speed = speed
            best_thr = th

    return ws, best_thr

# -------------------- Data helpers --------------------
def _build_index_cache(n: int, fracs, final_frac, seed=42):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(n)
    need = sorted(set(int(max(1, frac * n)) for frac in list(fracs) + [final_frac]))
    cache = {}
    for k in need:
        idx = np.sort(perm[:k])
        cache[k] = idx
    return cache

def k_candidates_for_lanes(lanes: int) -> tuple[int, ...]:
    """For f32 lanes=4 -> k=2..4; for f64 lanes=8 -> k=2..8 (inclusive)."""
    return tuple(range(2, lanes + 1))

# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path); return

    final_rows = []
    timing_rows = []
    by_frac_rows = []

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.csv')]
    if not tsv_files:
        print("No .tsv files found in", folder_path); return

    print(f"[CONFIG] FLOAT_BITS={FLOAT_BITS}, dtype={FLOAT_DTYPE}, bytes/sample={BYTES_PER_SAMPLE}, policy={SELECT_POLICY}")

    for fname in sorted(tsv_files):
        dataset_t0 = time.perf_counter_ns()

        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            # Read 2nd column, skip first row (no header)
            # df = pd.read_csv(
            #     fpath, sep="\t", skiprows=1, header=None, usecols=[1],
            #     dtype=FLOAT_DTYPE, memory_map=True, engine="c"
            # )
            df = pd.read_csv(
                fpath, sep="\t",  header=None, usecols=[0],
                dtype=FLOAT_DTYPE, memory_map=True, engine="c"
            )
        except Exception as e:
            print("Failed to load", fname, e); continue

        col1 = df.values[:, 0]
        file_size_bytes = os.path.getsize(fpath)
        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | rows={len(col1):,}")

        n = len(col1)
        bytearray_total_B = int(n * BYTES_PER_SAMPLE)  # total float-bytes for the full dataset

        # --- tune threads on a small 1% sample of lane0 bytes ---
        idx_cache = _build_index_cache(n, PROGRESSIVE_FRACS, FINAL_FRAC, seed=7)
        tiny_idx  = idx_cache[max(1, int(0.01 * n))]
        tiny_vals = np.ascontiguousarray(col1[tiny_idx], dtype=FLOAT_DTYPE)
        tiny_arr  = tiny_vals.view(np.uint8)
        lane0     = tiny_arr[0::BYTES_PER_SAMPLE]

        global WINDOW_SIZE, N_FEATURE_THREADS
        if USE_AUTOTUNE:
            WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(lane0, MAX_TUNE_THREADS, TUNE_REPEATS)
        else:
            WINDOW_SIZE, N_FEATURE_THREADS = 65536, 1
        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # ---- progressive passes ----
        ds_budget_start   = _now_ns()
        selection_cost_ms = 0.0

        aggregated_db  = {}  # k -> list[db]  (used for f32)
        aggregated_sil = {}  # k -> list[sil] (used for f64)
        chosen_k_final = None
        last_K_candidates = None

        for frac in PROGRESSIVE_FRACS:
            if ((_now_ns() - ds_budget_start) / 1e6) > BUDGET_MS:
                print(f"[BUDGET] Stop selection early for {dataset_name}")
                break

            k_need = max(1, int(frac * n))
            idx = idx_cache[k_need]
            numeric_vals = np.ascontiguousarray(col1[idx], dtype=FLOAT_DTYPE)
            arr = numeric_vals.view(np.uint8)
            byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]
            K_CANDIDATES = k_candidates_for_lanes(len(byte_groups))
            last_K_candidates = K_CANDIDATES

            # --- feature extraction ---
            prims = []
            t_feat = []
            with Timer("t_feature_ms", t_feat):
                for g in byte_groups:
                    prims.append(compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS))
            t_feature_ms = dict(t_feat)["t_feature_ms"]

            feat_mat = features_from_primitives(prims)

            # --- hierarchical clustering ---
            link_times = []
            with Timer("t_linkage_ms", link_times):
                linked = linkage(feat_mat, method='complete')
            t_linkage_ms = dict(link_times)["t_linkage_ms"]

            # loop over ALL k candidates; compute ONLY the metric for this precision
            t_fcluster_sum = 0.0
            t_metric_sil_sum = 0.0
            t_metric_db_sum  = 0.0

            for k in K_CANDIDATES:
                t_fc = []; with_sil = []; with_db = []
                with Timer("t_fcluster_ms", t_fc):
                    labels_k = fcluster(linked, int(k), criterion='maxclust')
                n_labels = len(set(labels_k))

                sil = float("nan")
                db  = float("nan")
                t_sil = 0.0
                t_db  = 0.0

                # compute metric only if clustering is meaningful
                if (2 <= n_labels <= feat_mat.shape[0] - 1):
                    if FLOAT_BITS == 64:
                        with Timer("t_metric_sil_ms", with_sil):
                            sil = float(silhouette_score(feat_mat, labels_k))
                        t_sil = dict(with_sil).get("t_metric_sil_ms", 0.0)
                        aggregated_sil.setdefault(int(k), []).append(sil)
                        t_metric_sil_sum += t_sil
                    else:  # FLOAT_BITS == 32
                        with Timer("t_metric_db_ms", with_db):
                            db = float(davies_bouldin_score(feat_mat, labels_k))
                        t_db = dict(with_db).get("t_metric_db_ms", 0.0)
                        aggregated_db.setdefault(int(k), []).append(db)
                        t_metric_db_sum += t_db

                t_fcluster_ms = dict(t_fc)["t_fcluster_ms"]
                t_fcluster_sum += t_fcluster_ms

                # record per (frac,k)
                by_frac_rows.append({
                    "Dataset": dataset_name,
                    "StageFrac": frac,
                    "k": int(k),
                    "n_labels": int(n_labels),
                    "Silhouette": sil if FLOAT_BITS == 64 else float("nan"),
                    "DaviesBouldin": db if FLOAT_BITS == 32 else float("nan"),
                    "t_feature_ms": t_feature_ms,
                    "t_linkage_ms": t_linkage_ms,
                    "t_fcluster_ms": t_fcluster_ms,
                    "t_metric_sil_ms": t_sil if FLOAT_BITS == 64 else 0.0,
                    "t_metric_db_ms": t_db if FLOAT_BITS == 32 else 0.0,
                    "WinSize": WINDOW_SIZE,
                    "Threads": N_FEATURE_THREADS,
                    "FloatBits": FLOAT_BITS
                })

            # selection stage time: include only the metric used for this precision
            sel_ms = (
                t_feature_ms + t_linkage_ms + t_fcluster_sum +
                (t_metric_sil_sum if FLOAT_BITS == 64 else t_metric_db_sum)
            )
            selection_cost_ms += sel_ms

            timing_rows.append({
                "Dataset": dataset_name, "StageFrac": frac, "Scenario": "All_Features",
                "t_feature_ms": t_feature_ms, "t_linkage_ms": t_linkage_ms,
                "t_fcluster_sum_ms": t_fcluster_sum,
                "t_metric_sil_sum_ms": t_metric_sil_sum,
                "t_metric_db_sum_ms": t_metric_db_sum,
                "selection_stage_ms": sel_ms,
                "WinSize": WINDOW_SIZE, "Threads": N_FEATURE_THREADS,
                "FloatBits": FLOAT_BITS,
                # --- new fields (full dataset BEFORE any fractioning) ---
                "ByteArray_Total(B)": bytearray_total_B,
                "Rows_Total": n,
                "FileSize(B)": file_size_bytes
            })

        # ---- decide chosen_k according to policy ----
        if FLOAT_BITS == 64:
            # choose k with MAX median Silhouette
            best_k, best_med = None, None
            for k, vals in aggregated_sil.items():
                vals = [v for v in vals if not np.isnan(v)]
                if not vals: continue
                med = float(np.median(vals))
                if best_med is None or med > best_med:
                    best_med, best_k = med, int(k)
            chosen_k_final = int(best_k) if best_k is not None else int(max(last_K_candidates)) if last_K_candidates else 2
            selected_by = "max_silhouette_median"
        else:
            # choose k with MIN median DB
            best_k, best_med = None, None
            for k, vals in aggregated_db.items():
                vals = [v for v in vals if not np.isnan(v)]
                if not vals: continue
                med = float(np.median(vals))
                if best_med is None or med < best_med:
                    best_med, best_k = med, int(k)
            chosen_k_final = int(best_k) if best_k is not None else int(max(last_K_candidates)) if last_K_candidates else 2
            selected_by = "min_davies_bouldin_median"

        # ---- final confirmation on larger fraction (compute only relevant metric) ----
        k_need = max(1, int(FINAL_FRAC * n))
        idx = idx_cache[k_need]
        numeric_vals = np.ascontiguousarray(col1[idx], dtype=FLOAT_DTYPE)
        arr = numeric_vals.view(np.uint8)
        byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]
        prims = [compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS) for g in byte_groups]
        feat_mat = features_from_primitives(prims)

        t_link = []
        with Timer("t_linkage_ms", t_link):
            linked = linkage(feat_mat, method='complete')
        labels = fcluster(linked, int(chosen_k_final), criterion='maxclust')

        # compute metric on final fraction (only relevant one)
        if (2 <= len(set(labels)) <= feat_mat.shape[0] - 1):
            if FLOAT_BITS == 64:
                sil_final = float(silhouette_score(feat_mat, labels))
                db_final = float("nan")
                selected_metric = "Silhouette"
                selected_value  = sil_final
            else:
                sil_final = float("nan")
                db_final = float(davies_bouldin_score(feat_mat, labels))
                selected_metric = "DaviesBouldin"
                selected_value  = db_final
        else:
            sil_final = float("nan")
            db_final = float("nan")
            selected_metric = "N/A"
            selected_value  = float("nan")

        # ---- describe final cluster membership (lanes) ----
        uniq = sorted(set(labels))
        cluster_str = "|".join(
            "(" + ",".join(str(i) for i in np.where(labels == c)[0]) + ")"
            for c in uniq
        )

        k_cands_str = ",".join(str(k) for k in (last_K_candidates or ()))

        # record final summary
        final_rows.append({
            "Dataset": dataset_name,
            "ChosenScenario": "Entropy",
            "ChosenK": int(chosen_k_final),
            "SelectedBy": selected_by,
            "SelectedMetric": selected_metric,
            "SelectedMetricValue": selected_value,
            "ClusterConfig_Final": cluster_str,
            "K_Candidates": k_cands_str,
            "SelectionPolicy": SELECT_POLICY,
            "ProgressiveFracs": ",".join(str(f) for f in PROGRESSIVE_FRACS),
            "FinalFrac": FINAL_FRAC,

            "Silhouette_Final": sil_final,
            "DaviesBouldin_Final": db_final,
            "SelectionTime_ms": round(selection_cost_ms, 3),
            "WinSize": WINDOW_SIZE,
            "Threads": N_FEATURE_THREADS,
            "FloatBits": FLOAT_BITS,
            "FileSize(B)": file_size_bytes,
            "Rows_Total": len(col1),
            "Rows_FinalFrac": len(numeric_vals),
            "ByteArray_Final(B)": arr.nbytes,
        })

        dataset_ms = (time.perf_counter_ns() - dataset_t0) / 1e6
        print(f"[TIME] {dataset_name}: total {dataset_ms:,.2f} ms (selection {selection_cost_ms:,.2f} ms)")
        gc.collect()

    # ---- Write outputs ----
    out_dir = folder_path
    df_final = pd.DataFrame(final_rows)
    df_time  = pd.DataFrame(timing_rows)
    df_frac  = pd.DataFrame(by_frac_rows)

    out_final = os.path.join(out_dir, "tdt_final_choice.csv")
    out_time  = os.path.join(out_dir, "tdt_selection_timing.csv")
    out_frac  = os.path.join(out_dir, "tdt_selection_by_frac.csv")

    df_final.to_csv(out_final, index=False)
    df_time.to_csv(out_time, index=False)
    df_frac.to_csv(out_frac, index=False)

    print(f"[DONE] Final choices → {out_final}")
    print(f"[DONE] Selection timing detail → {out_time}")
    print(f"[DONE] Per-fraction per-k scores → {out_frac}")

if __name__ == "__main__":
    #folder_path = "/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/tsv"
    folder_path = "/home/jamalids/Documents/Sep 6/elf/dataset"
    run_analysis(folder_path)
