import os
import math
import time
import gc
import numpy as np
import pandas as pd

from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.metrics import silhouette_score, calinski_harabasz_score

from modeling.compression_tools import zstd_comp
from concurrent.futures import ThreadPoolExecutor

# ---------------- CPU / BLAS controls (avoid oversubscription) ----------------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== USER CONFIG: choose 32-bit or 64-bit floats ==================
FLOAT_BITS = 64  # <<< set to 32 for float32, or 64 for float64
FLOAT_DTYPE = np.float64 if FLOAT_BITS == 64 else np.float32
BYTES_PER_SAMPLE = np.dtype(FLOAT_DTYPE).itemsize  # 8 for f64, 4 for f32

# ================== GLOBAL TUNABLES ==================
USE_AUTOTUNE     = True
MAX_TUNE_THREADS = os.cpu_count() or 4
TUNE_REPEATS     = 3

# progressive selection (cheap -> richer); final confirm
PROGRESSIVE_FRACS = [0.01, 0.05, 0.20]
FINAL_FRAC        = 0.30
SIL_TOL           = 1e-3
STABLE_STAGES     = 1
BUDGET_MS         = 10_000  # per-dataset selection budget (ms)

# Per-dataset tuned:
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
    vec = [[p["ent_mean"], p["ent_std"], p["ent_max"], p["ent_min"], p["freq_std"]]
           for p in prims_list]
    return np.asarray(vec, dtype=np.float64)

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

def k_candidates_for_lanes(lanes: int, n_samples: int) -> tuple[int, ...]:
    # Valid for sklearn metrics: 2 .. min(lanes-1, n_samples-1)
    max_k = max(2, min(lanes - 1, n_samples - 1))
    return tuple(range(2, max_k + 1))

def select_best_k(feat_std: np.ndarray, linked, k_candidates, sil_tol=SIL_TOL):
    """
    Returns a safe (sil, ch, k) best tuple. Ensures k is not None.
    Tie-breaker: CH, then larger k.
    """
    n_samples = feat_std.shape[0]
    best_tuple = (-np.inf, -np.inf, None)  # (sil, ch, k)
    for k in k_candidates:
        labels_k = fcluster(linked, int(k), criterion='maxclust')
        uniques, counts = np.unique(labels_k, return_counts=True)
        valid = (2 <= len(uniques) < n_samples)
        if not valid:
            sil = -np.inf; ch = -np.inf
        else:
            # silhouette can be computed even with singleton clusters; guard anyway
            sil = float(silhouette_score(feat_std, labels_k))
            ch  = float(calinski_harabasz_score(feat_std, labels_k))
        cand = (sil, ch, int(k))
        if (cand[0] > best_tuple[0] + sil_tol) or \
           (abs(cand[0] - best_tuple[0]) <= sil_tol and (
                cand[1] > best_tuple[1] + 1e-9 or
                (abs(cand[1] - best_tuple[1]) <= 1e-9 and cand[2] > (best_tuple[2] or -1)))):
            best_tuple = cand
    # If all invalid, fall back to smallest valid k (2) to avoid None
    if best_tuple[2] is None:
        best_tuple = (-np.inf, -np.inf, int(k_candidates[0]))
    return best_tuple

# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path); return

    final_rows = []
    timing_rows = []

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.tsv')]
    if not tsv_files:
        print("No .tsv files found in", folder_path); return

    print(f"[CONFIG] FLOAT_BITS={FLOAT_BITS}, dtype={FLOAT_DTYPE}, bytes/sample={BYTES_PER_SAMPLE}")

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

        # Build index cache once
        n = len(col1)
        idx_cache = _build_index_cache(n, PROGRESSIVE_FRACS, FINAL_FRAC, seed=7)

        # --- tune window_size/threads on a tiny sample of lane 0 bytes ---
        tiny_k   = max(1, int(0.01 * n))
        tiny_idx = idx_cache[tiny_k]
        tiny_vals = np.ascontiguousarray(col1[tiny_idx], dtype=FLOAT_DTYPE)
        tiny_arr  = tiny_vals.view(np.uint8)
        lane0     = tiny_arr[0::BYTES_PER_SAMPLE]

        global WINDOW_SIZE, N_FEATURE_THREADS
        if USE_AUTOTUNE:
            WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(lane0, MAX_TUNE_THREADS, TUNE_REPEATS)
        else:
            WINDOW_SIZE, N_FEATURE_THREADS = choose_window_threads(len(lane0), MAX_TUNE_THREADS)
        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # ---- progressive selection (All_Features + Silhouette; CH tie-break) ----
        ds_budget_start   = _now_ns()
        selection_cost_ms = 0.0
        best_overall      = None  # (sil, ch, k, frac)

        for frac in PROGRESSIVE_FRACS:
            if ((_now_ns() - ds_budget_start) / 1e6) > BUDGET_MS:
                print(f"[BUDGET] Stop selection early for {dataset_name}")
                break

            k_need = max(1, int(frac * n))
            idx = idx_cache[k_need]
            numeric_vals = np.ascontiguousarray(col1[idx], dtype=FLOAT_DTYPE)
            arr = numeric_vals.view(np.uint8)
            byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]

            # primitives per group (once)
            prims = []
            t_feat = []
            with Timer("t_feature_ms", t_feat):
                for g in byte_groups:
                    prims.append(compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS))
            t_feature_ms = dict(t_feat)["t_feature_ms"]

            # features + standardize
            feat_mat = features_from_primitives(prims)
            mu = feat_mat.mean(axis=0, keepdims=True)
            sigma = feat_mat.std(axis=0, keepdims=True) + 1e-12
            feat_std = (feat_mat - mu) / sigma

            link_times = []
            with Timer("t_linkage_ms", link_times):
                linked = linkage(feat_std, method='complete')
            t_linkage_ms = dict(link_times)["t_linkage_ms"]

            lanes = len(byte_groups)
            n_samples = feat_std.shape[0]
            K_CANDIDATES = k_candidates_for_lanes(lanes, n_samples)

            # evaluate k candidates safely
            t_fc_sum = 0.0; t_sil_sum = 0.0
            # we time fcluster+silhouette inside select_best_k implicitly by recomputing labels here:
            best_sil, best_ch, best_k = -np.inf, -np.inf, None
            for k in K_CANDIDATES:
                t_fc = []
                with Timer("t_fcluster_ms", t_fc):
                    labels_k = fcluster(linked, int(k), criterion='maxclust')
                uniques = np.unique(labels_k)
                valid = (2 <= len(uniques) < n_samples)
                if valid:
                    t_ms = []
                    with Timer("t_metric_sil_ms", t_ms):
                        sil = float(silhouette_score(feat_std, labels_k))
                    ch = float(calinski_harabasz_score(feat_std, labels_k))
                    t_sil = dict(t_ms).get("t_metric_sil_ms", 0.0)
                else:
                    sil = -np.inf; ch = -np.inf; t_sil = 0.0

                t_fc_sum  += dict(t_fc)["t_fcluster_ms"]
                t_sil_sum += t_sil

                cand = (sil, ch, int(k))
                if (cand[0] > best_sil + SIL_TOL) or \
                   (abs(cand[0] - best_sil) <= SIL_TOL and (
                        cand[1] > best_ch + 1e-9 or
                        (abs(cand[1] - best_ch) <= 1e-9 and cand[2] > (best_k or -1)))):
                    best_sil, best_ch, best_k = cand

            if best_k is None:
                best_k = int(K_CANDIDATES[0])  # fallback

            sel_ms = t_feature_ms + t_linkage_ms + t_fc_sum + t_sil_sum
            selection_cost_ms += sel_ms
            timing_rows.append({
                "Dataset": dataset_name, "StageFrac": frac, "Scenario": "All_Features",
                "t_feature_ms": t_feature_ms, "t_linkage_ms": t_linkage_ms,
                "t_fcluster_sum_ms": t_fc_sum, "t_metric_sil_sum_ms": t_sil_sum,
                "selection_stage_ms": sel_ms,
                "WinSize": WINDOW_SIZE, "Threads": N_FEATURE_THREADS,
                "FloatBits": FLOAT_BITS
            })

            cur = (best_sil, best_ch, int(best_k), frac)
            if (best_overall is None) or \
               (cur[0] > best_overall[0] + SIL_TOL) or \
               (abs(cur[0] - best_overall[0]) <= SIL_TOL and (
                    cur[1] > best_overall[1] + 1e-9 or
                    (abs(cur[1] - best_overall[1]) <= 1e-9 and cur[2] > best_overall[2]))):
                best_overall = cur

        # ---- final confirmation on larger fraction (compute silhouette & compression) ----
        # Build final features
        k_need = max(1, int(FINAL_FRAC * n))
        idx = idx_cache[k_need]
        numeric_vals = np.ascontiguousarray(col1[idx], dtype=FLOAT_DTYPE)
        arr = numeric_vals.view(np.uint8)
        byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]
        prims = [compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS) for g in byte_groups]
        feat_mat = features_from_primitives(prims)
        mu = feat_mat.mean(axis=0, keepdims=True)
        sigma = feat_mat.std(axis=0, keepdims=True) + 1e-12
        feat_std = (feat_mat - mu) / sigma

        # pick k on final fraction too (robust) using same rule
        lanes = len(byte_groups)
        n_samples = feat_std.shape[0]
        K_CANDIDATES = k_candidates_for_lanes(lanes, n_samples)
        linked_final = linkage(feat_std, method='complete')
        best_sil_f, best_ch_f, best_k_f = select_best_k(feat_std, linked_final, K_CANDIDATES, SIL_TOL)

        # prefer best from progressive, but ensure it's valid; else use final fraction pick
        chosen_k = best_overall[2] if best_overall is not None else None
        if (chosen_k is None) or (chosen_k not in K_CANDIDATES):
            chosen_k = best_k_f
        chosen_k = int(chosen_k)

        labels = fcluster(linked_final, chosen_k, criterion='maxclust')
        if 2 <= len(np.unique(labels)) < feat_std.shape[0]:
            sil_final = float(silhouette_score(feat_std, labels))
        else:
            sil_final = float("nan")

        # compression (final)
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
            "ChosenK": chosen_k,
            "Silhouette_Final": sil_final,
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

    out_final = os.path.join(out_dir, "tdt_final_choice.csv")
    out_time  = os.path.join(out_dir, "tdt_selection_timing.csv")
    df_final.to_csv(out_final, index=False)
    df_time.to_csv(out_time, index=False)

    print(f"[DONE] Final choices → {out_final}")
    print(f"[DONE] Selection timing detail → {out_time}")

if __name__ == "__main__":
    folder_path = r"C:\Users\jamalids\Downloads\dataset\HPC-64"  # change as needed
    run_analysis(folder_path)
