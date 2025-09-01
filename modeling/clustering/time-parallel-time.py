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
from modeling.utils import compute_entropy, find_max_consecutive_similar_values
from modeling.compression_tools import zstd_comp  # add others if needed

from concurrent.futures import ThreadPoolExecutor

# -------- Avoid BLAS oversubscription (important when we use threads) --------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== GLOBAL TUNABLES ==================
# Auto-tuning controls (best speed). Set USE_AUTOTUNE=False to use heuristic only.
USE_AUTOTUNE = True
MAX_TUNE_THREADS = os.cpu_count() or 4
TUNE_REPEATS = 3

# These will be set per dataset by tuner/heuristic:
WINDOW_SIZE = 65536
N_FEATURE_THREADS = 1

# -------------------- Timing helpers --------------------
def _now_ns():
    return time.perf_counter_ns()

class Timer:
    """Context manager to measure elapsed time in ms with perf_counter_ns."""
    __slots__ = ("name", "records", "t0")
    def __init__(self, name, records: list):
        self.name = name
        self.records = records
        self.t0 = 0
    def __enter__(self):
        self.t0 = _now_ns()
        return self
    def __exit__(self, exc_type, exc, tb):
        t1 = _now_ns()
        self.records.append((self.name, (t1 - self.t0) / 1e6))  # ms

def ratio_or_inf(orig_size, comp_size):
    return float(orig_size) / comp_size if comp_size else float('inf')

# ================== FAST ENTROPY CORE ==================
# Precomputed log2 LUT for counts up to 1 MiB (tiny memory; speeds up small windows)
_LOG2_LUT = np.zeros((1 << 20) + 1, dtype=np.float64)
_idx = np.arange(1, _LOG2_LUT.size, dtype=np.int64)
_LOG2_LUT[_idx] = np.log2(_idx)

def _entropy_from_counts(counts: np.ndarray) -> float:
    """Shannon entropy (bits) from uint8 counts (len 256)."""
    L = int(counts.sum())
    if L == 0:
        return 0.0
    nz = counts > 0
    if L < _LOG2_LUT.size:
        s = (counts[nz] * _LOG2_LUT[counts[nz]]).sum()
        return float(_LOG2_LUT[L] - s / L)
    else:
        s = (counts[nz] * np.log2(counts[nz])).sum()
        return float(math.log2(L) - s / L)

def extract_entropy(byte_group: np.ndarray) -> np.ndarray:
    """Overall entropy as a 1D array of length 1 (fast, vectorized)."""
    counts = np.bincount(byte_group, minlength=256)
    return np.array([_entropy_from_counts(counts)], dtype=np.float64)

def _entropy_windows_blocked(byte_group: np.ndarray, window_size: int, n_threads: int) -> np.ndarray:
    """Compute per-window entropy using block-wise threading (low overhead)."""
    n = len(byte_group)
    if n == 0:
        return np.empty(0, dtype=np.float64)
    nwin = (n + window_size - 1) // window_size

    # Fast path: single-thread or single window
    if nwin <= 1 or n_threads <= 1:
        out = np.empty(nwin, np.float64)
        for w in range(nwin):
            s = w * window_size
            e = min(s + window_size, n)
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
            s = w * window_size
            e = min(s + window_size, n)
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

def extract_entropy_features(byte_group: np.ndarray, window_size: int = None) -> np.ndarray:
    """Windowed entropy → [mean, std, max, min]; uses tuned globals."""
    ws = window_size or WINDOW_SIZE
    ent = _entropy_windows_blocked(byte_group, ws, N_FEATURE_THREADS)
    if ent.size == 0:
        return np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float64)
    return np.array([ent.mean(), ent.std(ddof=0), ent.max(), ent.min()], dtype=np.float64)

def extract_entropy_mean(byte_group, window_size=None):
    return np.array([extract_entropy_features(byte_group, window_size)[0]])

def extract_entropy_std(byte_group, window_size=None):
    return np.array([extract_entropy_features(byte_group, window_size)[1]])

def extract_entropy_max(byte_group, window_size=None):
    return np.array([extract_entropy_features(byte_group, window_size)[2]])

def extract_entropy_min(byte_group, window_size=None):
    return np.array([extract_entropy_features(byte_group, window_size)[3]])

def extract_frequency(byte_group: np.ndarray) -> np.ndarray:
    """Std of symbol probabilities (vectorized; faster than Counter)."""
    counts = np.bincount(byte_group, minlength=256).astype(np.float64)
    S = counts.sum()
    if S == 0:
        return np.array([0.0], dtype=np.float64)
    p = counts / S
    return np.array([p.std()], dtype=np.float64)

def extract_all_features(byte_group, window_size=None):
    ent_features = extract_entropy_features(byte_group, window_size)
    freq_feature = extract_frequency(byte_group)
    return np.concatenate([ent_features, freq_feature])

# ================== AUTOTUNE / HEURISTIC ==================
def _round_pow2(x: int) -> int:
    x = max(1, int(x))
    return 1 << int(round(math.log2(x)))

def choose_window_threads(n_bytes_group: int, max_threads: int) -> tuple[int, int]:
    """Heuristic fallback: small groups → 64 KiB, 1 thread; larger → size so ~8 windows per thread."""
    if n_bytes_group <= 256 * 1024:   # 256 KiB
        return 65536, 1               # 64 KiB, 1 thread
    threads = max(1, min(max_threads, os.cpu_count() or 1))
    target_windows_per_thread = 8
    desired_windows = threads * target_windows_per_thread
    ws = int(n_bytes_group / max(1, desired_windows))
    ws = max(4096, min(131072, _round_pow2(ws)))  # clamp 4 KiB..128 KiB
    return ws, threads

def _candidate_windows(n_bytes: int, max_ws=1<<20) -> list[int]:
    cands = {4096, 8192, 16384, 32768, 65536, 131072}
    cands.add(min(max_ws, _round_pow2(n_bytes)))
    cands.add(min(max_ws, _round_pow2(max(n_bytes//2, 1))))
    cands.add(min(max_ws, _round_pow2(max(n_bytes//4, 1))))
    return sorted(cands)

def _median(xs):
    a = sorted(xs); m = len(a)//2
    return a[m] if len(a) % 2 else 0.5 * (a[m-1] + a[m])

def autotune_entropy_params(byte_group: np.ndarray,
                            max_threads: int = MAX_TUNE_THREADS,
                            repeats: int = TUNE_REPEATS) -> tuple[int, int]:
    """Measure throughput across (ws, threads); return the fastest pair."""
    n = len(byte_group)
    if n == 0:
        return 65536, 1
    win_cands = _candidate_windows(n)
    best = (None, None, -1.0)  # (ws, th, bytes/sec)

    # warm-up
    _ = _entropy_windows_blocked(byte_group, 32768, 1)

    for ws in win_cands:
        nwin = (n + ws - 1) // ws
        th_cands = [1]
        if nwin >= 2: th_cands += [2]
        if nwin >= 4: th_cands += [4]
        if nwin >= 8: th_cands += [8]
        th_cands = [t for t in th_cands if t <= (max_threads or 1)]
        th_cands = list(dict.fromkeys(th_cands))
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
            thr = n / t  # bytes/sec
            if thr > best[2]:
                best = (ws, th, thr)

    return best[0], best[1]

# -------------------- Clustering metrics --------------------
def compute_gap_statistic(feature_matrix, labels_k, k_val, n_refs=10):
    actual_disp = np.sum([
        np.mean(cdist(feature_matrix[labels_k == c],
                      np.mean(feature_matrix[labels_k == c], axis=0, keepdims=True)))
        for c in np.unique(labels_k)
    ])
    random_disps = []
    lo = np.min(feature_matrix, axis=0)
    hi = np.max(feature_matrix, axis=0)
    for _ in range(n_refs):
        random_ref = np.random.uniform(lo, hi, feature_matrix.shape)
        random_kmeans = KMeans(n_clusters=k_val, n_init=5, random_state=42)  # n_init=5 (faster)
        random_labels = random_kmeans.fit_predict(random_ref)
        ref_disp = np.sum([
            np.mean(cdist(random_ref[random_labels == c],
                          np.mean(random_ref[random_labels == c], axis=0, keepdims=True)))
            for c in np.unique(random_labels)
        ])
        random_disps.append(ref_disp)
    return float(np.log(np.mean(random_disps)) - np.log(actual_disp))

# -------------------- Data processing --------------------
def build_comp_list_from_clusters(byte_groups, labels):
    from collections import defaultdict
    cluster_dict = defaultdict(list)
    for i, lab in enumerate(labels):
        cluster_dict[lab].append(i)
    comp_list = []
    for lab in sorted(cluster_dict.keys()):
        idxs = cluster_dict[lab]
        if not idxs:
            continue
        min_length = min(len(byte_groups[i]) for i in idxs)
        arr2d = np.zeros((len(idxs), min_length), dtype=np.uint8)
        for row_idx, grp_i in enumerate(idxs):
            arr2d[row_idx] = byte_groups[grp_i][:min_length]
        comp_list.append(arr2d)
    return comp_list

def compress_data(data_set_list, compress_method, order='F'):
    compressed_data = []
    total_size = 0
    for cmp in data_set_list:
        bytes_arr = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        c_ = compress_method(bytes_arr)
        compressed_data.append(c_)
        total_size += len(c_)
    return compressed_data, total_size

# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path)
        return

    results_records = []
    timing_records = []

    comp_tools = {
        "zstd": zstd_comp,
        # add more if needed
    }

    # Wrap scenarios so we can pass WINDOW_SIZE when needed
    feature_scenarios = {
        "Entropy": lambda g: extract_entropy(g),
        "Entropy_Mean": lambda g: extract_entropy_mean(g, WINDOW_SIZE),
        "Entropy_Std":  lambda g: extract_entropy_std(g, WINDOW_SIZE),
        "Entropy_Max":  lambda g: extract_entropy_max(g, WINDOW_SIZE),
        "Entropy_Min":  lambda g: extract_entropy_min(g, WINDOW_SIZE),
        "Frequency":    lambda g: extract_frequency(g),
        "All_Features": lambda g: extract_all_features(g, WINDOW_SIZE),
    }

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.tsv')]
    if not tsv_files:
        print("No .tsv files found in", folder_path)
        return

    for fname in tsv_files:
        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            df = pd.read_csv(fpath, sep='\t', header=None)
        except Exception as e:
            print("Failed to load", fname, e)
            continue

        # --- sample a small fraction for speed (adjust as you like) ---
        frac = 1
        rng = np.random.default_rng(42)
        col1 = df.values[:, 1].astype(np.float32)
        n = len(col1)
        keep = rng.choice(n, size=max(1, int(frac * n)), replace=False)
        keep.sort()
        numeric_vals = col1[keep]

        flattened = numeric_vals.tobytes()
        arr = np.frombuffer(flattened, dtype=np.uint8)
        byte_groups = [arr[i::4] for i in range(4)]
        entire_arr_2d = [arr.reshape(1, -1)]

        # --- Print dataset name and sizes ---
        file_size_bytes = os.path.getsize(fpath)
        orig_rows = len(col1)
        sampled_rows = len(numeric_vals)
        byte_array_size = arr.nbytes
        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | "
              f"rows={orig_rows:,} | sampled_rows={sampled_rows:,} | bytes={byte_array_size:,}")

        # --- Tune window_size & threads on first lane (best speed), or heuristic ---
        global WINDOW_SIZE, N_FEATURE_THREADS
        if USE_AUTOTUNE:
            WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(byte_groups[0], MAX_TUNE_THREADS, TUNE_REPEATS)
        else:
            WINDOW_SIZE, N_FEATURE_THREADS = choose_window_threads(len(byte_groups[0]), max_threads=MAX_TUNE_THREADS)

        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # --- Standard compression once per codec (cached for timing fairness)
        std_comp_cache = {}
        std_time_cache_ms = {}
        for ctool_name, ctool_func in comp_tools.items():
            local_times = []
            with Timer(f"standard_compress:{ctool_name}", local_times):
                _, full_comp_size = compress_data(entire_arr_2d, ctool_func)
            std_comp_cache[ctool_name] = full_comp_size
            std_time_cache_ms[ctool_name] = dict(local_times)[f"standard_compress:{ctool_name}"]

        # Iterate feature scenarios
        for scenario_name, extractor in feature_scenarios.items():
            # --- Feature extraction timing (sum over 4 lanes)
            feat_times = []
            with Timer("feature_extraction_total", feat_times):
                feature_list = [extractor(grp) for grp in byte_groups]
            feature_matrix = np.array(feature_list)

            if feature_matrix.shape[0] < 2:
                continue

            # --- Linkage timing
            link_times = []
            with Timer("linkage_complete", link_times):
                linked = linkage(feature_matrix, method='complete')

            max_k = min(4, feature_matrix.shape[0])
            for k_val in range(2, max_k + 1):
                # --- fcluster timing
                cut_times = []
                with Timer("fcluster_cut", cut_times):
                    labels_k = fcluster(linked, k_val, criterion='maxclust')

                # --- Metrics timing (each isolated)
                metric_times = []
                try:
                    if 2 <= len(set(labels_k)) < len(feature_matrix):
                        with Timer("metric_silhouette", metric_times):
                            sil_val = silhouette_score(feature_matrix, labels_k)
                        with Timer("metric_db", metric_times):
                            db_score = davies_bouldin_score(feature_matrix, labels_k)
                        with Timer("metric_ch", metric_times):
                            ch_score = calinski_harabasz_score(feature_matrix, labels_k)
                        with Timer("metric_gap", metric_times):
                            gap_stat = compute_gap_statistic(feature_matrix, labels_k, k_val)
                    else:
                        sil_val = db_score = ch_score = gap_stat = -1
                except Exception:
                    sil_val = db_score = ch_score = gap_stat = -1

                # --- Build comp list timing
                build_comp_times = []
                with Timer("build_comp_list", build_comp_times):
                    comp_list = build_comp_list_from_clusters(byte_groups, labels_k)

                # --- Compression timing for decomposed data
                comp_times = []
                row = {
                    "Dataset": dataset_name,
                    "FeatureScenario": scenario_name,
                    "k": k_val,
                    # feature/clustering times
                    "t_feature_ms": dict(feat_times)["feature_extraction_total"],
                    "t_linkage_ms": dict(link_times)["linkage_complete"],
                    "t_fcluster_ms": dict(cut_times)["fcluster_cut"],
                    "t_metric_sil_ms": dict(metric_times).get("metric_silhouette", 0.0),
                    "t_metric_db_ms": dict(metric_times).get("metric_db", 0.0),
                    "t_metric_ch_ms": dict(metric_times).get("metric_ch", 0.0),
                    "t_metric_gap_ms": dict(metric_times).get("metric_gap", 0.0),
                    "t_build_comp_ms": dict(build_comp_times)["build_comp_list"],
                }

                cluster_str = "|".join(
                    [f"({','.join(str(x) for x in np.where(labels_k == c)[0] + 1)})"
                     for c in sorted(set(labels_k))]
                )

                for ctool_name, ctool_func in comp_tools.items():
                    full_comp_size = std_comp_cache[ctool_name]
                    std_ratio = ratio_or_inf(len(arr), full_comp_size)

                    with Timer(f"compress_dec_F:{ctool_name}", comp_times):
                        _, dec_size = compress_data(comp_list, ctool_func, order='F')
                    with Timer(f"compress_dec_C:{ctool_name}", comp_times):
                        _, dec_size_row = compress_data(comp_list, ctool_func, order='C')

                    dec_ratio = ratio_or_inf(len(arr), dec_size)
                    dec_ratio_row = ratio_or_inf(len(arr), dec_size_row)

                    results_records.append({
                        "Dataset": dataset_name,
                        "FeatureScenario": scenario_name,
                        "k": k_val,
                        "Silhouette": sil_val,
                        "DaviesBouldin": db_score,
                        "CalinskiHarabasz": ch_score,
                        "GapStatistic": gap_stat,
                        "ClusterConfig": cluster_str,
                        "CompressionTool": ctool_name,
                        "StandardSize(B)": full_comp_size,
                        "StandardRatio": std_ratio,
                        "DecomposedSize(B)_ColOrder": dec_size,
                        "DecomposedRatio_ColOrder": dec_ratio,
                        "DecomposedSize(B)_RowOrder": dec_size_row,
                        "DecomposedRatio_RowOrder": dec_ratio_row,
                        # Useful size metadata for analysis
                        "FileSize(B)": file_size_bytes,
                        "Rows_Total": orig_rows,
                        "Rows_Sampled": sampled_rows,
                        "ByteArraySize(B)": byte_array_size,
                        "WinSize": WINDOW_SIZE,
                        "Threads": N_FEATURE_THREADS,
                    })

                    comp_times_dict = dict(comp_times)
                    row[f"t_std_ms:{ctool_name}"] = 0.0  # standard compress cheap + already timed above
                    row[f"t_dec_F_ms:{ctool_name}"] = comp_times_dict.get(f"compress_dec_F:{ctool_name}", 0.0)
                    row[f"t_dec_C_ms:{ctool_name}"] = comp_times_dict.get(f"compress_dec_C:{ctool_name}", 0.0)

                timing_records.append(row)
                gc.collect()

    # Write results
    df_results = pd.DataFrame(results_records)
    out_csv = os.path.join(folder_path, "clustering_compression_results_fast.csv")
    df_results.to_csv(out_csv, index=False)
    print(f"Results saved to: {out_csv}")

    df_timing = pd.DataFrame(timing_records)
    out_timing_csv = os.path.join(folder_path, "clustering_timing_results_fast.csv")
    df_timing.to_csv(out_timing_csv, index=False)
    print(f"Timing saved to: {out_timing_csv}")

if __name__ == "__main__":
    folder_path = r"C:\Users\jamalids\Downloads\dataset\TS"
    run_analysis(folder_path)
