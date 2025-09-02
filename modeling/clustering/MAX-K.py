import os
import math
import time
import gc
import numpy as np
import pandas as pd

from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.metrics import silhouette_score, davies_bouldin_score

from modeling.compression_tools import zstd_comp
from concurrent.futures import ThreadPoolExecutor
from scipy.spatial.distance import cdist  # kept if you later want Gap

# ---------------- CPU / BLAS controls (avoid oversubscription) ----------------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== USER CONFIG: 32-bit or 64-bit floats ==================
FLOAT_BITS = 64  # <<< set to 32 for float32, or 64 for float64
FLOAT_DTYPE = np.float64 if FLOAT_BITS == 64 else np.float32
BYTES_PER_SAMPLE = np.dtype(FLOAT_DTYPE).itemsize  # 8 for f64, 4 for f32

# ================== SELECTION POLICY ==================
#  - if FLOAT_BITS == 64: choose k with MIN Davies–Bouldin (median across fractions)
#  - if FLOAT_BITS == 32: choose MAX k
SELECT_POLICY = "min_db_if_64_else_max_k"

# ================== GLOBAL TUNABLES ==================
USE_AUTOTUNE     = True
MAX_TUNE_THREADS = os.cpu_count() or 4
TUNE_REPEATS     = 3

PROGRESSIVE_FRACS = [0.01, 0.05, 0.20]
FINAL_FRAC        = 0.30
BUDGET_MS         = 10_000

WINDOW_SIZE       = 65536
N_FEATURE_THREADS = 1

# -------------------- Timing helpers --------------------
def _now_ns(): return time.perf_counter_ns()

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
    counts_int = counts.astype(np.int64, copy=False)   # ensure integer for LUT indexing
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

# ================== AUTOTUNE / HEURISTICS ==================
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
    best = (None, None, -1.0)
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

# -------------------- Data helpers --------------------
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
    by_frac_rows = []   # per (dataset, fraction, k)

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.tsv')]
    if not tsv_files:
        print("No .tsv files found in", folder_path); return

    print(f"[CONFIG] FLOAT_BITS={FLOAT_BITS}, dtype={FLOAT_DTYPE}, bytes/sample={BYTES_PER_SAMPLE}, policy={SELECT_POLICY}")

    for fname in sorted(tsv_files):
        dataset_t0 = time.perf_counter_ns()

        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            df = pd.read_csv(
                fpath, sep="\t", header=None, usecols=[1],
                dtype=FLOAT_DTYPE, memory_map=True, engine="c"
            )
        except Exception as e:
            print("Failed to load", fname, e); continue

        col1 = df.values[:, 0]
        file_size_bytes = os.path.getsize(fpath)
        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | rows={len(col1):,}")

        # --- tune window_size/threads on a small sample of lane0 bytes ---
        n = len(col1)
        idx_cache = _build_index_cache(n, PROGRESSIVE_FRACS, FINAL_FRAC, seed=7)
        tiny_idx  = idx_cache[max(1, int(0.01 * n))]
        tiny_vals = np.ascontiguousarray(col1[tiny_idx], dtype=FLOAT_DTYPE)
        tiny_arr  = tiny_vals.view(np.uint8)
        lane0     = tiny_arr[0::BYTES_PER_SAMPLE]

        global WINDOW_SIZE, N_FEATURE_THREADS
        if USE_AUTOTUNE:
            WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(lane0, MAX_TUNE_THREADS, TUNE_REPEATS)
        else:
            WINDOW_SIZE, N_FEATURE_THREADS = choose_window_threads(len(lane0), MAX_TUNE_THREADS)
        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # ---- progressive passes: compute silhouette & DB for EACH k ----
        ds_budget_start   = _now_ns()
        selection_cost_ms = 0.0

        # collect DB per k across fractions (for robust choice)
        aggregated_db = {}  # k -> list of DB values (valid only)

        chosen_k_final = None
        last_K_candidates = None

        for frac in PROGRESSIVE_FRACS:
            if ((_now_ns() - ds_budget_start) / 1e6) > BUDGET_MS:
                print(f"[BUDGET] Stop selection early for {dataset_name}")
                break

            k_need = max(1, int(frac * n))
            idx = idx_cache[k_need]
            numeric_vals = np.ascontiguousarray(col1[idx], dtype=FLOAT_DTYPE)
            arr = numeric_vals.view(np.uint8)  # zero-copy
            byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]
            K_CANDIDATES = k_candidates_for_lanes(len(byte_groups))  # includes the max
            last_K_candidates = K_CANDIDATES

            # primitives
            prims = []
            t_feat = []
            with Timer("t_feature_ms", t_feat):
                for g in byte_groups:
                    prims.append(compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS))
            t_feature_ms = dict(t_feat)["t_feature_ms"]

            feat_mat = features_from_primitives(prims)

            link_times = []
            with Timer("t_linkage_ms", link_times):
                linked = linkage(feat_mat, method='complete')
            t_linkage_ms = dict(link_times)["t_linkage_ms"]

            # loop over ALL k candidates; log per-k silhouette & DB & timings
            t_fcluster_sum = 0.0
            t_metric_sil_sum = 0.0
            t_metric_db_sum  = 0.0

            for k in K_CANDIDATES:
                t_fc = []; t_ms_sil = []; t_ms_db = []
                with Timer("t_fcluster_ms", t_fc):
                    labels_k = fcluster(linked, int(k), criterion='maxclust')
                n_labels = len(set(labels_k))

                # silhouette (valid when 2..n_samples-1)
                if (2 <= n_labels <= feat_mat.shape[0] - 1):
                    with Timer("t_metric_sil_ms", t_ms_sil):
                        sil = silhouette_score(feat_mat, labels_k)
                    t_sil = dict(t_ms_sil).get("t_metric_sil_ms", 0.0)
                else:
                    sil = float("nan"); t_sil = 0.0

                # Davies–Bouldin (valid when 2..n_samples-1)
                if (2 <= n_labels <= feat_mat.shape[0] - 1):
                    with Timer("t_metric_db_ms", t_ms_db):
                        db = davies_bouldin_score(feat_mat, labels_k)
                    t_db = dict(t_ms_db).get("t_metric_db_ms", 0.0)
                    aggregated_db.setdefault(int(k), []).append(float(db))
                else:
                    db = float("nan"); t_db = 0.0

                # accumulate per-fraction selection cost
                t_fcluster_ms = dict(t_fc)["t_fcluster_ms"]
                t_fcluster_sum   += t_fcluster_ms
                t_metric_sil_sum += t_sil
                t_metric_db_sum  += t_db

                # detailed row per (frac,k)
                by_frac_rows.append({
                    "Dataset": dataset_name,
                    "StageFrac": frac,
                    "k": int(k),
                    "n_labels": int(n_labels),
                    "Silhouette": sil,
                    "DaviesBouldin": db,
                    "t_feature_ms": t_feature_ms,
                    "t_linkage_ms": t_linkage_ms,
                    "t_fcluster_ms": t_fcluster_ms,
                    "t_metric_sil_ms": t_sil,
                    "t_metric_db_ms": t_db,
                    "WinSize": WINDOW_SIZE,
                    "Threads": N_FEATURE_THREADS,
                    "FloatBits": FLOAT_BITS
                })

            # total cost this fraction (we computed all k)
            sel_ms = t_feature_ms + t_linkage_ms + t_fcluster_sum + t_metric_sil_sum + t_metric_db_sum
            selection_cost_ms += sel_ms

            # compact timing table (summed across ks)
            timing_rows.append({
                "Dataset": dataset_name, "StageFrac": frac, "Scenario": "All_Features",
                "t_feature_ms": t_feature_ms, "t_linkage_ms": t_linkage_ms,
                "t_fcluster_sum_ms": t_fcluster_sum,
                "t_metric_sil_sum_ms": t_metric_sil_sum,
                "t_metric_db_sum_ms": t_metric_db_sum,
                "selection_stage_ms": sel_ms,
                "WinSize": WINDOW_SIZE, "Threads": N_FEATURE_THREADS,
                "FloatBits": FLOAT_BITS
            })

        # ---- decide chosen_k according to policy ----
        if SELECT_POLICY == "min_db_if_64_else_max_k" and FLOAT_BITS == 64:
            # choose k with minimum median DB across fractions; fallback to max k
            best_k, best_med = None, None
            for k, vals in aggregated_db.items():
                vals = [v for v in vals if not np.isnan(v)]
                if not vals:
                    continue
                med = float(np.median(vals))
                if best_med is None or med < best_med:
                    best_med, best_k = med, int(k)
            if best_k is None:
                # fallback if all DB invalid
                chosen_k_final = int(max(last_K_candidates)) if last_K_candidates else 2
            else:
                chosen_k_final = int(best_k)
            selected_by = "min_davies_bouldin_median"
        else:
            chosen_k_final = int(max(last_K_candidates)) if last_K_candidates else 2
            selected_by = "max_k"

        # ---- final confirmation on larger fraction (compression + report metrics) ----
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

        if (2 <= len(set(labels)) <= feat_mat.shape[0] - 1):
            sil_final = float(silhouette_score(feat_mat, labels))
            db_final  = float(davies_bouldin_score(feat_mat, labels))
        else:
            sil_final = float("nan")
            db_final  = float("nan")

        comp_list     = build_comp_list_from_clusters(byte_groups, labels)
        entire_arr_2d = [arr.reshape(1, -1)]
        std_size = compress_data(entire_arr_2d, zstd_comp, order='F')
        dec_col  = compress_data(comp_list,   zstd_comp, order='F')
        dec_row  = compress_data(comp_list,   zstd_comp, order='C')
        std_ratio     = ratio_or_inf(len(arr), std_size)
        dec_ratio_col = ratio_or_inf(len(arr), dec_col)
        dec_ratio_row = ratio_or_inf(len(arr), dec_row)

        final_rows.append({
            "Dataset": dataset_name,
            "ChosenScenario": "All_Features",
            "ChosenK": int(chosen_k_final),
            "SelectedBy": selected_by,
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
            "StdSize(B)": std_size,
            "DecColSize(B)": dec_col,
            "DecRowSize(B)": dec_row,
            "StdRatio": std_ratio,
            "DecRatio_Col": dec_ratio_col,
            "DecRatio_Row": dec_ratio_row,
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
    folder_path = r"C:\Users\jamalids\Downloads\dataset\HPC-64"  # change as needed
    run_analysis(folder_path)
