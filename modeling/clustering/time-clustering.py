import os
import math
import time
import gc
import numpy as np
import pandas as pd
from collections import Counter
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score

# Import custom compression utilities
from modeling.utils import compute_entropy, find_max_consecutive_similar_values
from modeling.compression_tools import zstd_comp  # add others if needed

from concurrent.futures import ThreadPoolExecutor
# ---------- Parallelism config ----------
# Set how many threads to use for feature extraction (entropy windows)
N_FEATURE_THREADS = os.cpu_count()
N_FEATURE_THREADS = 1
print(N_FEATURE_THREADS)# e.g., set to 4, 8, etc.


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


import numpy as np
import math

# Optional: precompute log2 for counts up to a reasonable max window size
# (change 1<<20 if your windows can be bigger; cost is tiny)
_LOG2_LUT = np.zeros((1 << 20) + 1, dtype=np.float64)
# avoid -inf at index 0
_idx = np.arange(1, _LOG2_LUT.size, dtype=np.int64)
_LOG2_LUT[_idx] = np.log2(_idx)

def _entropy_from_counts(counts: np.ndarray) -> float:
    """counts: length-256 array of non-negative ints; returns entropy in bits."""
    L = int(counts.sum())
    if L == 0:
        return 0.0
    # use LUT when possible; fallback to np.log2 for large counts
    if L < _LOG2_LUT.size:
        nz = counts > 0
        s = (counts[nz] * _LOG2_LUT[counts[nz]]).sum()
        return float(_LOG2_LUT[L] - s / L)
    else:
        nz = counts > 0
        s = (counts[nz] * np.log2(counts[nz])).sum()
        return float(math.log2(L) - s / L)

def extract_entropy(byte_group: np.ndarray) -> np.ndarray:
    """Overall entropy (bits) as a 1D array of length 1. Much faster than Counter."""
    counts = np.bincount(byte_group, minlength=256)
    return np.array([_entropy_from_counts(counts)], dtype=np.float64)

def extract_entropy_features1(byte_group: np.ndarray, window_size: int = 65536) -> np.ndarray:
    """
    Windowed entropy: return [mean, std, max, min].
    Uses bincount + log2-LUT per window; linear-time, minimal Python overhead.
    """
    window_size=8192
    n = len(byte_group)
    if n == 0:
        return np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float64)

    entropies = []
    # iterate windows; each slice is a view, no copy
    for start in range(0, n, window_size):
        w = byte_group[start:start + window_size]
        # fixed 256 bins for uint8
        counts = np.bincount(w, minlength=256)
        entropies.append(_entropy_from_counts(counts))

    ent = np.asarray(entropies, dtype=np.float64)
    return np.array([ent.mean(), ent.std(ddof=0), ent.max(), ent.min()], dtype=np.float64)
from concurrent.futures import ThreadPoolExecutor

def extract_entropy_features(byte_group: np.ndarray, window_size: int = 65536) -> np.ndarray:
    """
    Windowed entropy: return [mean, std, max, min].
    Parallel across *blocks of windows* to minimize scheduling overhead.

    """
   # window_size = 262144
    n = len(byte_group)
    if n == 0:
        return np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float64)
   # window_size = 8192
    # # number of windows
    nwin = (n + window_size - 1) // window_size


    # sequential fast-path if only one window or threads=1
    if (N_FEATURE_THREADS is None) or (N_FEATURE_THREADS <= 1) or (nwin <= 1):
        ent = np.empty(nwin, dtype=np.float64)
        for w in range(nwin):
            s = w * window_size
            e = min(s + window_size, n)
            ent[w] = _entropy_from_counts(np.bincount(byte_group[s:e], minlength=256))
        return np.array([ent.mean(), ent.std(ddof=0), ent.max(), ent.min()], dtype=np.float64)

    # threaded path: split consecutive window indices into blocks
    nthreads = min(int(N_FEATURE_THREADS), nwin)
    # each thread handles a block of consecutive windows (amortizes overhead)
    per = (nwin + nthreads - 1) // nthreads

    tasks = []
    for t in range(nthreads):
        w0 = t * per
        w1 = min((t + 1) * per, nwin)
        if w0 < w1:
            tasks.append((w0, w1))

    def _block_entropy(w0_w1):
        w0, w1 = w0_w1
        out = np.empty(w1 - w0, dtype=np.float64)
        idx = 0
        # local loop; only one bincount per window
        for w in range(w0, w1):
            s = w * window_size
            e = min(s + window_size, n)
            out[idx] = _entropy_from_counts(np.bincount(byte_group[s:e], minlength=256))
            idx += 1
        return out

    # run blocks in parallel and stitch together in order
    ent_blocks = [None] * len(tasks)
    with ThreadPoolExecutor(max_workers=nthreads) as ex:
        futures = []
        for i, task in enumerate(tasks):
            f = ex.submit(_block_entropy, task)
            f._slot = i  # remember order
            futures.append(f)
        for f in futures:
            ent_blocks[f._slot] = f.result()

    ent = np.concatenate(ent_blocks).astype(np.float64, copy=False)
    return np.array([ent.mean(), ent.std(ddof=0), ent.max(), ent.min()], dtype=np.float64)

def extract_entropy_mean(byte_group, window_size=65536):
    return np.array([extract_entropy_features(byte_group, window_size)[0]])

def extract_entropy_std(byte_group, window_size=65536):
    return np.array([extract_entropy_features(byte_group, window_size)[1]])

def extract_entropy_max(byte_group, window_size=65536):
    return np.array([extract_entropy_features(byte_group, window_size)[2]])

def extract_entropy_min(byte_group, window_size=65536):
    return np.array([extract_entropy_features(byte_group, window_size)[3]])

def extract_frequency(byte_group):
    freq_counter = Counter(byte_group)
    byte_freqs = np.array([freq_counter.get(i, 0) / len(byte_group) for i in range(256)])
    return np.array([np.std(byte_freqs)])

def extract_all_features(byte_group, window_size=65536):
    ent_features = extract_entropy_features(byte_group,window_size )
    freq_feature = extract_frequency(byte_group)
    return np.concatenate([ent_features, freq_feature])

# -------------------- Clustering metrics --------------------
def compute_gap_statistic(feature_matrix, labels_k, k_val, n_refs=10):
    actual_disp = np.sum([
        np.mean(cdist(feature_matrix[labels_k == c],
                      np.mean(feature_matrix[labels_k == c], axis=0, keepdims=True)))
        for c in np.unique(labels_k)
    ])
    random_disps = []
    for _ in range(n_refs):
        random_ref = np.random.uniform(np.min(feature_matrix, axis=0),
                                       np.max(feature_matrix, axis=0),
                                       feature_matrix.shape)
        random_kmeans = KMeans(n_clusters=k_val, n_init=10, random_state=42)
        random_labels = random_kmeans.fit_predict(random_ref)
        ref_disp = np.sum([
            np.mean(cdist(random_ref[random_labels == c],
                          np.mean(random_ref[random_labels == c], axis=0, keepdims=True)))
            for c in np.unique(random_labels)
        ])
        random_disps.append(ref_disp)
    gap_value = np.log(np.mean(random_disps)) - np.log(actual_disp)
    return gap_value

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
        bytes_ = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        c_ = compress_method(bytes_)
        compressed_data.append(c_)
        total_size += len(c_)
    return compressed_data, total_size
#################
def _round_pow2(x: int) -> int:
    # round to nearest power of two
    return 1 << int(round(math.log2(max(1, x))))

def choose_window_threads(n_bytes_group: int, max_threads: int) -> tuple[int, int]:
    # Small groups: single-thread, big window (less overhead)
    if n_bytes_group <= 256 * 1024:   # 256 KiB
        return 65536, 1               # 64 KiB, 1 thread

    threads = max(1, min(max_threads, os.cpu_count() or 1))
    target_windows_per_thread = 8
    desired_windows = threads * target_windows_per_thread
    ws = int(n_bytes_group / max(1, desired_windows))
    ws = max(4096, min(131072, _round_pow2(ws)))  # clamp 4 KiB..128 KiB
    return ws, threads

def autotune_entropy(byte_group: np.ndarray,
                     ws_candidates=(4096, 8192, 16384, 32768, 65536, 131072),
                     thread_candidates=(1, 2, 4, 8),
                     repeats=3) -> tuple[int, int]:
    # warm-up
    _ = extract_entropy_features(byte_group, window_size=32768)

    best = (None, None, float("inf"))
    for ws in ws_candidates:
        for th in thread_candidates:
            globals()["N_FEATURE_THREADS"] = th
            t_sum = 0.0
            for _ in range(repeats):
                t0 = time.perf_counter()
                _ = extract_entropy_features(byte_group, window_size=ws)
                t_sum += (time.perf_counter() - t0)
            t_avg = t_sum / repeats
            if t_avg < best[2]:
                best = (ws, th, t_avg)

    ws_best, th_best, _ = best
    # lock in the winner
    globals()["N_FEATURE_THREADS"] = th_best
    return ws_best, th_best

# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path)
        return

    results_records = []
    timing_records = []  # (dict) one row per (dataset, scenario, k) with per-step times

    comp_tools = {
        "zstd": zstd_comp,
        # "zlib": zlib_comp,
        # "bz2":  bz2_comp,
    }

    feature_scenarios = {
        "Entropy": extract_entropy,
        "Entropy_Mean": extract_entropy_mean,
        "Entropy_Std": extract_entropy_std,
        "Entropy_Max": extract_entropy_max,
        "Entropy_Min": extract_entropy_min,
        "Frequency": extract_frequency,
        "All_Features": extract_all_features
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

        # Prepare bytes once
        # numeric_vals = df.values[:, 1].astype(np.float32)
        # flattened = numeric_vals.flatten().tobytes()
        # arr = np.frombuffer(flattened, dtype=np.uint8)
        # byte_groups = [arr[i::4] for i in range(4)]
        # entire_arr_2d = [arr.reshape(1, -1)]
        #######################################################
        # col1 = df.values[:, 1].astype(np.float32)
        # numeric_vals = col1[::5]  # adjust stride if you need ~20%
        #
        # flattened = numeric_vals.tobytes()
        # arr = np.frombuffer(flattened, dtype=np.uint8)
        # byte_groups = [arr[i::4] for i in range(4)]
        # entire_arr_2d = [arr.reshape(1, -1)]
        ############################################################Random
        # --- sample 20% of rows at random (reproducible) ---
        frac = 0.001
        rng = np.random.default_rng(42)  # change seed if you want
        col1 = df.values[:, 1].astype(np.float32)
        n = len(col1)
        keep = rng.choice(n, size=max(1, int(frac * n)), replace=False)
        keep.sort()  # optional: keep chronological order
        numeric_vals = col1[keep]


        ######################################################
        flattened = numeric_vals.tobytes()
        arr = np.frombuffer(flattened, dtype=np.uint8)
        byte_groups = [arr[i::4] for i in range(4)]
        entire_arr_2d = [arr.reshape(1, -1)]

        ########################################################
        ###########################################################
        # --- Print dataset name and sizes ---
        file_size_bytes = os.path.getsize(fpath)  # on-disk file size
        orig_rows = len(col1)  # total rows in the TSV
        sampled_rows = len(numeric_vals)  # rows you kept
        byte_array_size = arr.nbytes  # bytes passed to pipeline

        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | "
              f"rows={orig_rows:,} | sampled_rows={sampled_rows:,} | bytes={byte_array_size:,}")

        #############################################
        # Heuristic (fast path)
        ws_heur, th_heur = choose_window_threads(len(byte_groups[0]), max_threads=8)
        N_FEATURE_THREADS = th_heur
        WINDOW_SIZE = ws_heur

        # Or, if you want to auto-tune on the first group:
        # WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy(byte_groups[0])

        print(f"[TUNE] window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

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
            # --- Feature extraction timing (sums over 4 groups)
            feat_times = []
            feature_list = []
            with Timer("feature_extraction_total", feat_times):
                for grp in byte_groups:
                    feature_list.append(extractor(grp))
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
                    # Standard (already cached)
                    full_comp_size = std_comp_cache[ctool_name]
                    std_ratio = ratio_or_inf(len(arr), full_comp_size)

                    # Decomposed column-order
                    with Timer(f"compress_dec_F:{ctool_name}", comp_times):
                        _, dec_size = compress_data(comp_list, ctool_func, order='F')
                    # Decomposed row-order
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
                    })

                    # store per-codec times
                    comp_times_dict = dict(comp_times)
                    row[f"t_std_ms:{ctool_name}"] = std_time_cache_ms[ctool_name]
                    row[f"t_dec_F_ms:{ctool_name}"] = comp_times_dict.get(f"compress_dec_F:{ctool_name}", 0.0)
                    row[f"t_dec_C_ms:{ctool_name}"] = comp_times_dict.get(f"compress_dec_C:{ctool_name}", 0.0)

                timing_records.append(row)

                # keep GC predictable between loops (optional)
                gc.collect()

    # Write results
    df_results = pd.DataFrame(results_records)
    out_csv = os.path.join(folder_path, "clustering_compression_results_1PER_t_256.csv")
    df_results.to_csv(out_csv, index=False)
    print(f"Results saved to: {out_csv}")

    df_timing = pd.DataFrame(timing_records)
    out_timing_csv = os.path.join(folder_path, "clustering_timing_results1_t_256.csv")
    df_timing.to_csv(out_timing_csv, index=False)
    print(f"Timing saved to: {out_timing_csv}")

if __name__ == "__main__":
    folder_path = r"C:\Users\jamalids\Downloads\dataset\TS"
    run_analysis(folder_path)
