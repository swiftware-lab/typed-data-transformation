import os
import math
import time
import gc
import numpy as np
import pandas as pd

from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score

# Import custom compression utilities
from modeling.compression_tools import zstd_comp  # add others if needed

from concurrent.futures import ThreadPoolExecutor

# -------- Avoid BLAS oversubscription (important when we use threads) --------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== GLOBAL TUNABLES ==================
USE_AUTOTUNE = True
MAX_TUNE_THREADS = os.cpu_count() or 4
TUNE_REPEATS = 3

# selection policy
K_CANDIDATES = (2, 3, 4)               # candidate k
PROGRESSIVE_FRACS = [0.01, 0.05, 0.20]  # cheap -> richer; early-stop if stable
FINAL_FRAC = 0.30                       # confirm winner on this fraction
SIL_TOL = 0.01                          # stop if same (k,scenario) & score change < tol
STABLE_STAGES = 1
BUDGET_MS = 10_000                      # per-dataset wall-clock budget for selection

# These are set per dataset by tuner/heuristic:
WINDOW_SIZE = 65536
N_FEATURE_THREADS = 1

# -------------------- Timing helpers --------------------
def _now_ns():
    return time.perf_counter_ns()

class Timer:
    __slots__ = ("name", "records", "t0")
    def __init__(self, name, records): self.name, self.records = name, records
    def __enter__(self): self.t0 = _now_ns(); return self
    def __exit__(self, exc_type, exc, tb):
        t1 = _now_ns()
        self.records.append((self.name, (t1 - self.t0) / 1e6))  # ms

def ratio_or_inf(orig_size, comp_size):
    return float(orig_size) / comp_size if comp_size else float('inf')

# ================== FAST ENTROPY CORE ==================
_LOG2_LUT = np.zeros((1 << 20) + 1, dtype=np.float64)
_idx = np.arange(1, _LOG2_LUT.size, dtype=np.int64)
_LOG2_LUT[_idx] = np.log2(_idx)

def _entropy_from_counts(counts: np.ndarray) -> float:
    """Shannon entropy (bits) from uint8 counts (len 256)."""
    # counts must be integer for LUT indexing; cast defensively (no copy if already int)
    counts_int = counts.astype(np.int64, copy=False)

    L = int(counts_int.sum())
    if L == 0:
        return 0.0
    nz = counts_int > 0
    if L < _LOG2_LUT.size:
        # IMPORTANT: index LUT with integer array
        idx = counts_int[nz]
        s = (idx * _LOG2_LUT[idx]).sum()
        return float(_LOG2_LUT[L] - s / L)
    else:
        s = (counts_int[nz] * np.log2(counts_int[nz])).sum()
        return float(math.log2(L) - s / L)

def compute_group_primitives(byte_group: np.ndarray, window_size: int, n_threads: int):
    """
    Compute all low-level stats ONCE per group, then reuse for all feature scenarios.
    Keep integer counts for entropy; use float for probabilities.
    """
    # 1) Windowed entropies (for mean/std/min/max)
    ent_vec = _entropy_windows_blocked(byte_group, window_size, n_threads)
    if ent_vec.size:
        ent_mean = float(ent_vec.mean())
        ent_std  = float(ent_vec.std(ddof=0))
        ent_max  = float(ent_vec.max())
        ent_min  = float(ent_vec.min())
    else:
        ent_mean = ent_std = ent_max = ent_min = 0.0

    # 2) Histogram counts
    counts_int = np.bincount(byte_group, minlength=256)        # integer counts
    counts_f64 = counts_int.astype(np.float64, copy=False)     # float for probabilities

    # 3) Overall entropy (use integer counts so LUT indexing is valid)
    overall_entropy = _entropy_from_counts(counts_int)

    # 4) Frequency std (vectorized)
    S = counts_f64.sum()
    if S > 0:
        p = counts_f64 / S
        freq_std = float(p.std(ddof=0))
    else:
        freq_std = 0.0

    return {
        "ent_mean": ent_mean,
        "ent_std":  ent_std,
        "ent_max":  ent_max,
        "ent_min":  ent_min,
        "freq_std": freq_std,
        "overall_entropy": float(overall_entropy),
    }


def extract_entropy(byte_group: np.ndarray) -> np.ndarray:
    counts = np.bincount(byte_group, minlength=256)
    return np.array([_entropy_from_counts(counts)], dtype=np.float64)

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
            f = ex.submit(_block, tsk)
            f._slot = i
            futs.append(f)
        for f in futs:
            blocks[f._slot] = f.result()
    return np.concatenate(blocks, dtype=np.float64)

# ----- primitives computed once per byte-group -----
def compute_group_primitives1(byte_group: np.ndarray, window_size: int, n_threads: int):
    ent_vec = _entropy_windows_blocked(byte_group, window_size, n_threads)
    if ent_vec.size:
        ent_mean = ent_vec.mean(); ent_std = ent_vec.std(ddof=0)
        ent_max = ent_vec.max();   ent_min = ent_vec.min()
    else:
        ent_mean = ent_std = ent_max = ent_min = 0.0
    counts = np.bincount(byte_group, minlength=256).astype(np.float64)
    S = counts.sum()
    p = counts / S if S > 0 else np.zeros_like(counts)
    freq_std = p.std(ddof=0)
    # overall entropy (exact)
    overall_entropy = _entropy_from_counts(counts)
    return {
        "ent_mean": ent_mean, "ent_std": ent_std, "ent_max": ent_max, "ent_min": ent_min,
        "freq_std": freq_std, "overall_entropy": overall_entropy
    }

def features_from_primitives(prims_list, scenario: str) -> np.ndarray:
    if scenario == "Entropy":
        vec = [[p["overall_entropy"]] for p in prims_list]
    elif scenario == "Entropy_Mean":
        vec = [[p["ent_mean"]] for p in prims_list]
    elif scenario == "Entropy_Std":
        vec = [[p["ent_std"]] for p in prims_list]
    elif scenario == "Entropy_Max":
        vec = [[p["ent_max"]] for p in prims_list]
    elif scenario == "Entropy_Min":
        vec = [[p["ent_min"]] for p in prims_list]
    elif scenario == "Frequency":
        vec = [[p["freq_std"]] for p in prims_list]
    elif scenario == "All_Features":
        vec = [[p["ent_mean"], p["ent_std"], p["ent_max"], p["ent_min"], p["freq_std"]] for p in prims_list]
    else:
        raise ValueError(f"Unknown scenario: {scenario}")
    return np.asarray(vec, dtype=np.float64)

# ================== AUTOTUNE / HEURISTIC ==================
def _round_pow2(x: int) -> int:
    x = max(1, int(x)); return 1 << int(round(math.log2(x)))

def choose_window_threads(n_bytes_group: int, max_threads: int) -> tuple[int, int]:
    if n_bytes_group <= 256 * 1024:
        return 65536, 1
    threads = max(1, min(max_threads, os.cpu_count() or 1))
    target_windows_per_thread = 8
    desired_windows = threads * target_windows_per_thread
    ws = int(n_bytes_group / max(1, desired_windows))
    ws = max(4096, min(131072, _round_pow2(ws)))
    return ws, threads

def _candidate_windows(n_bytes: int, max_ws=1<<20) -> list[int]:
    cands = {4096, 8192, 16384, 32768, 65536, 131072}
    cands.add(min(max_ws, _round_pow2(n_bytes)))
    cands.add(min(max_ws, _round_pow2(max(n_bytes//2, 1))))
    cands.add(min(max_ws, _round_pow2(max(n_bytes//4, 1))))
    return sorted(cands)

def _median(xs):
    a = sorted(xs); m = len(a)//2
    return a[m] if len(a) % 2 else 0.5*(a[m-1]+a[m])

def autotune_entropy_params(byte_group: np.ndarray,
                            max_threads: int = MAX_TUNE_THREADS,
                            repeats: int = TUNE_REPEATS) -> tuple[int, int]:
    n = len(byte_group)
    if n == 0: return 65536, 1
    win_cands = _candidate_windows(n)
    best = (None, None, -1.0)  # (ws, th, bytes/sec)
    _ = _entropy_windows_blocked(byte_group, 32768, 1)  # warmup
    for ws in win_cands:
        nwin = (n + ws - 1)//ws
        th_cands = [1]
        if nwin >= 2: th_cands += [2]
        if nwin >= 4: th_cands += [4]
        if nwin >= 8: th_cands += [8]
        th_cands = [t for t in dict.fromkeys(th_cands) if t <= (max_threads or 1)]
        for th in th_cands:
            times = []
            for _ in range(repeats):
                t0 = time.perf_counter_ns()
                _ = _entropy_windows_blocked(byte_group, ws, th)
                t1 = time.perf_counter_ns()
                times.append((t1 - t0)/1e9)
            t = _median(times)
            if t <= 0: continue
            thr = n / t
            if thr > best[2]:
                best = (ws, th, thr)
    return best[0], best[1]

# -------------------- Gap statistic (final only) --------------------
def compute_gap_statistic(feature_matrix, labels_k, k_val, n_refs=5):
    actual_disp = np.sum([
        np.mean(cdist(feature_matrix[labels_k == c],
                      np.mean(feature_matrix[labels_k == c], axis=0, keepdims=True)))
        for c in np.unique(labels_k)
    ])
    lo = np.min(feature_matrix, axis=0)
    hi = np.max(feature_matrix, axis=0)
    random_disps = []
    for _ in range(n_refs):
        random_ref = np.random.uniform(lo, hi, feature_matrix.shape)
        random_kmeans = KMeans(n_clusters=k_val, n_init=5, random_state=42)
        random_labels = random_kmeans.fit_predict(random_ref)
        ref_disp = np.sum([
            np.mean(cdist(random_ref[random_labels == c],
                          np.mean(random_ref[random_labels == c], axis=0, keepdims=True)))
            for c in np.unique(random_labels)
        ])
        random_disps.append(ref_disp)
    return float(np.log(np.mean(random_disps)) - np.log(actual_disp))

# -------------------- Data helpers --------------------
def _downsample_series(col1: np.ndarray, frac: float, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(col1)
    k = max(1, int(frac * n))
    idx = rng.choice(n, size=k, replace=False); idx.sort()
    return col1[idx]

def build_comp_list_from_clusters(byte_groups, labels):
    from collections import defaultdict
    cluster_dict = defaultdict(list)
    for i, lab in enumerate(labels):
        cluster_dict[lab].append(i)
    comp_list = []
    for lab in sorted(cluster_dict.keys()):
        idxs = cluster_dict[lab]
        if not idxs: continue
        min_length = min(len(byte_groups[i]) for i in idxs)
        arr2d = np.zeros((len(idxs), min_length), dtype=np.uint8)
        for row_idx, gi in enumerate(idxs):
            arr2d[row_idx] = byte_groups[gi][:min_length]
        comp_list.append(arr2d)
    return comp_list

def compress_data(data_set_list, compress_method, order='F'):
    total_size = 0
    for cmp in data_set_list:
        bytes_arr = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        c_ = compress_method(bytes_arr)
        total_size += len(c_)
    return total_size

# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path); return

    final_rows = []     # final choice per dataset
    timing_rows = []    # per stage/scenario selection timing details

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.tsv')]
    if not tsv_files:
        print("No .tsv files found in", folder_path); return

    for fname in sorted(tsv_files):
        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            df = pd.read_csv(fpath, sep='\t', header=None)
        except Exception as e:
            print("Failed to load", fname, e); continue

        col1 = df.values[:, 1].astype(np.float32)
        file_size_bytes = os.path.getsize(fpath)
        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | rows={len(col1):,}")

        # --- tune window_size/threads on a tiny sample of lane 0 bytes ---
        sample_vals = _downsample_series(col1, 0.01, seed=7)
        sample_arr = np.frombuffer(sample_vals.tobytes(), dtype=np.uint8)
        lane0 = sample_arr[0::4]
        global WINDOW_SIZE, N_FEATURE_THREADS
        if USE_AUTOTUNE:
            WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(lane0, MAX_TUNE_THREADS, TUNE_REPEATS)
        else:
            WINDOW_SIZE, N_FEATURE_THREADS = choose_window_threads(len(lane0), MAX_TUNE_THREADS)
        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # ---- progressive selection (silhouette only) ----
        ds_budget_start = _now_ns()
        selection_cost_ms = 0.0
        best_overall = None  # (score, k, scenario, frac, t_feature, t_linkage)
        prev_key = None; stable = 0

        FEATURE_SCENARIOS = [
            "Entropy", "Entropy_Mean", "Entropy_Std", "Entropy_Max",
            "Entropy_Min", "Frequency", "All_Features"
        ]

        for frac in PROGRESSIVE_FRACS:
            if ((_now_ns() - ds_budget_start) / 1e6) > BUDGET_MS:
                print(f"[BUDGET] Stop selection early for {dataset_name}")
                break

            numeric_vals = _downsample_series(col1, frac, seed=int(1000*frac)+42)
            arr = np.frombuffer(numeric_vals.tobytes(), dtype=np.uint8)
            byte_groups = [arr[i::4] for i in range(4)]

            # primitives per group (once)
            prims = []
            t_feat = []
            with Timer("t_feature_ms", t_feat):
                for g in byte_groups:
                    prims.append(compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS))
            t_feature_ms = dict(t_feat)["t_feature_ms"]

            for scenario in FEATURE_SCENARIOS:
                feat_mat = features_from_primitives(prims, scenario)

                link_times = []
                with Timer("t_linkage_ms", link_times):
                    linked = linkage(feat_mat, method='complete')
                t_linkage_ms = dict(link_times)["t_linkage_ms"]

                # evaluate k candidates (silhouette only)
                best_score_scen, best_k_scen = -1e18, None
                t_fcluster_sum = 0.0; t_metric_sum = 0.0
                for k in K_CANDIDATES:
                    t_fc = []; t_ms = []
                    with Timer("t_fcluster_ms", t_fc):
                        labels_k = fcluster(linked, k, criterion='maxclust')
                    if len(set(labels_k)) < 2 or len(set(labels_k)) == len(labels_k):
                        sil = -1.0; t_sil = 0.0
                    else:
                        with Timer("t_metric_sil_ms", t_ms):
                            sil = silhouette_score(feat_mat, labels_k)
                        t_sil = dict(t_ms)["t_metric_sil_ms"] if "t_metric_sil_ms" in dict(t_ms) else 0.0

                    t_fcluster_sum += dict(t_fc)["t_fcluster_ms"]
                    t_metric_sum   += t_sil
                    if sil > best_score_scen:
                        best_score_scen, best_k_scen = sil, k

                sel_ms = t_feature_ms + t_linkage_ms + t_fcluster_sum + t_metric_sum
                selection_cost_ms += sel_ms
                timing_rows.append({
                    "Dataset": dataset_name, "StageFrac": frac, "Scenario": scenario,
                    "t_feature_ms": t_feature_ms, "t_linkage_ms": t_linkage_ms,
                    "t_fcluster_sum_ms": t_fcluster_sum, "t_metric_sil_sum_ms": t_metric_sum,
                    "selection_stage_ms": sel_ms,
                    "WinSize": WINDOW_SIZE, "Threads": N_FEATURE_THREADS
                })

                cur = (best_score_scen, best_k_scen, scenario, frac, t_feature_ms, t_linkage_ms)
                if (best_overall is None) or (cur[0] > best_overall[0]):
                    best_overall = cur

            # early stop if same (k,scenario) and score change < SIL_TOL
            key = (best_overall[1], best_overall[2])
            score = best_overall[0]
            if prev_key is not None and key == prev_key and abs(score - prev_score) < SIL_TOL:
                stable += 1
                if stable >= STABLE_STAGES:
                    print(f"[EARLY-STOP] {dataset_name}: stable at k={key[0]} ({key[1]}) on frac={best_overall[3]}")
                    break
            else:
                stable = 0
            prev_key, prev_score = key, score

        # ---- final confirmation on larger fraction (compute all metrics & compression) ----
        chosen_k, chosen_scen = best_overall[1], best_overall[2]
        numeric_vals = _downsample_series(col1, FINAL_FRAC, seed=1337)
        arr = np.frombuffer(numeric_vals.tobytes(), dtype=np.uint8)
        byte_groups = [arr[i::4] for i in range(4)]
        prims = [compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS) for g in byte_groups]
        feat_mat = features_from_primitives(prims, chosen_scen)

        t_link = []
        with Timer("t_linkage_ms", t_link):
            linked = linkage(feat_mat, method='complete')
        labels = fcluster(linked, chosen_k, criterion='maxclust')

        # all metrics (final)
        if len(set(labels)) >= 2 and len(set(labels)) < len(labels):
            sil_final = float(silhouette_score(feat_mat, labels))
            db_final  = float(davies_bouldin_score(feat_mat, labels))
            ch_final  = float(calinski_harabasz_score(feat_mat, labels))
            gap_final = float(compute_gap_statistic(feat_mat, labels, chosen_k, n_refs=5))
        else:
            sil_final = db_final = ch_final = gap_final = float("nan")

        # compression (final)
        comp_list = build_comp_list_from_clusters(byte_groups, labels)
        # standard compression over all bytes
        entire_arr_2d = [arr.reshape(1, -1)]
        std_size = compress_data(entire_arr_2d, zstd_comp, order='F')
        dec_col  = compress_data(comp_list, zstd_comp, order='F')
        dec_row  = compress_data(comp_list, zstd_comp, order='C')
        std_ratio = ratio_or_inf(len(arr), std_size)
        dec_ratio_col = ratio_or_inf(len(arr), dec_col)
        dec_ratio_row = ratio_or_inf(len(arr), dec_row)

        final_rows.append({
            "Dataset": dataset_name,
            "ChosenScenario": chosen_scen,
            "ChosenK": chosen_k,
            "Silhouette_Final": sil_final,
            "DaviesBouldin_Final": db_final,
            "CalinskiHarabasz_Final": ch_final,
            "Gap_Final": gap_final,
            "SelectionTime_ms": round(selection_cost_ms, 3),
            "WinSize": WINDOW_SIZE,
            "Threads": N_FEATURE_THREADS,
            "FileSize(B)": file_size_bytes,
            "Rows_Total": len(col1),
            "Rows_FinalFrac": len(numeric_vals),
            "ByteArray_Final(B)": arr.nbytes,
            "StdSize(B)": std_size,
            "DecColSize(B)": dec_col,
            "DecRowSize(B)": dec_row,
            "StdRatio": std_ratio,
            "DecRatio_Col": dec_ratio_col,
            "DecRatio_Row": dec_ratio_row,
        })

        gc.collect()

    # ---- Write outputs ----
    out_dir = folder_path
    df_final = pd.DataFrame(final_rows)
    df_time  = pd.DataFrame(timing_rows)

    out_final = os.path.join(out_dir, "tdt_final_choice.csv")
    out_time  = os.path.join(out_dir, "tdt_selection_timing.csv")
    df_final.to_csv(out_final, index=False)
    df_time.to_csv(out_time, index=False)

    print(f"[DONE] Final choices → {out_final}")
    print(f"[DONE] Selection timing detail → {out_time}")

if __name__ == "__main__":
    folder_path = r"C:\Users\jamalids\Downloads\dataset\TS"
    run_analysis(folder_path)
