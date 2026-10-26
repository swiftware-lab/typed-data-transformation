import os
import math
import time
import gc
import numpy as np
import pandas as pd

from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.metrics import davies_bouldin_score, calinski_harabasz_score
from concurrent.futures import ThreadPoolExecutor

# ---------------- CPU / BLAS controls: avoid oversubscription ----------------
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ================== USER CONFIG: 32-bit or 64-bit floats ==================
FLOAT_BITS = 64  # set to 32 for float32, or 64 for float64
FLOAT_DTYPE = np.float64 if FLOAT_BITS == 64 else np.float32
BYTES_PER_SAMPLE = np.dtype(FLOAT_DTYPE).itemsize  # 8 for f64, 4 for f32

# ================== SELECTION POLICY ==================
#  - 64-bit: choose k with MAX Calinski-Harabasz, median across fractions.
#  - 32-bit: choose k with MIN Davies-Bouldin, median across fractions.
SELECT_POLICY = "max_ch_if_64_min_db_if_32"

# ================== GLOBAL TUNABLES ==================
USE_AUTOTUNE = True
MAX_TUNE_THREADS = os.cpu_count() or 8
TUNE_REPEATS = 3

PROGRESSIVE_FRACS = [0.01]
FINAL_FRAC = 1.0
BUDGET_MS = 10_000

WINDOW_SIZE = 65536 * 2
N_FEATURE_THREADS = 16

RANDOM_SEED = 7

# ================== SAMPLING POLICY ==================
# Recommended fastest balanced mode:
#   interval_block samples contiguous blocks from evenly spaced positions.
#   This is faster than random row sampling and less biased than prefix sampling.
SAMPLING_MODE = "interval_block"

# Number of contiguous rows per sampled block.
# Larger blocks improve memory locality and reduce indexing overhead.
# Good values: 4096, 8192, 16384, 32768.
SAMPLING_BLOCK_SIZE = 16384

# Alternatives:
#   "prefix"         : first-k rows; fastest, but can be biased.
#   "interval_block" : evenly spaced contiguous blocks; best speed/coverage tradeoff.
#   "block"          : random contiguous blocks; good coverage with randomness.
#   "choice_sort"    : random individual rows, then sorted; better locality, sort overhead.
#   "choice_no_sort" : random individual rows, no sorting; broad randomness but poor locality.

# -------------------- Timing helpers --------------------
def _now_ns():
    return time.perf_counter_ns()


class Timer:
    __slots__ = ("name", "records", "t0")

    def __init__(self, name, records):
        self.name = name
        self.records = records
        self.t0 = None

    def __enter__(self):
        self.t0 = _now_ns()
        return self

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
        for j, w in enumerate(range(w0, w1)):
            s = w * window_size
            e = min(s + window_size, n)
            local[j] = _entropy_from_counts(np.bincount(byte_group[s:e], minlength=256))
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


def compute_group_primitives(byte_group: np.ndarray, window_size: int, n_threads: int):
    ent_vec = _entropy_windows_blocked(byte_group, window_size, n_threads)
    if ent_vec.size:
        ent_mean = float(ent_vec.mean())
        ent_std = float(ent_vec.std(ddof=0))
        ent_max = float(ent_vec.max())
        ent_min = float(ent_vec.min())
    else:
        ent_mean = ent_std = ent_max = ent_min = 0.0

    counts_int = np.bincount(byte_group, minlength=256)
    overall_entropy = float(_entropy_from_counts(counts_int))

    counts_f64 = counts_int.astype(np.float64, copy=False)
    S = counts_f64.sum()
    freq_std = float((counts_f64 / S).std(ddof=0)) if S > 0 else 0.0

    return {
        "ent_mean": ent_mean,
        "ent_std": ent_std,
        "ent_max": ent_max,
        "ent_min": ent_min,
        "freq_std": freq_std,
        "overall_entropy": overall_entropy,
    }


def features_from_primitives(prims_list) -> np.ndarray:
    return np.asarray(
        [
            [p["ent_mean"], p["ent_std"], p["ent_max"], p["ent_min"], p["freq_std"]]
            for p in prims_list
        ],
        dtype=np.float64,
    )


# ================== AUTOTUNE: threads only; window fixed ==================
def _median(xs):
    a = sorted(xs)
    m = len(a) // 2
    return a[m] if len(a) % 2 else 0.5 * (a[m - 1] + a[m])


def autotune_entropy_params(byte_group: np.ndarray,
                            max_threads: int = MAX_TUNE_THREADS,
                            repeats: int = TUNE_REPEATS) -> tuple[int, int]:
    n = len(byte_group)
    if n <= 0:
        return 65536, 1

    ws = 65536
    nwin = (n + ws - 1) // ws
    th_cands = [1]
    if nwin >= 2:
        th_cands.append(2)
    if nwin >= 4:
        th_cands.append(4)
    if nwin >= 8:
        th_cands.append(8)
    th_cands = [t for t in dict.fromkeys(th_cands) if t <= (max_threads or 1)]

    _ = _entropy_windows_blocked(byte_group, ws, 1)  # warmup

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
        speed = n / t
        if speed > best_speed:
            best_speed = speed
            best_thr = th

    return ws, best_thr


# ================== OPTIMIZED SAMPLING ==================
def sample_values(col1: np.ndarray,
                  frac: float,
                  dtype,
                  seed: int,
                  mode: str = SAMPLING_MODE,
                  block_size: int = SAMPLING_BLOCK_SIZE):
    """Return sampled values and timing metadata.

    Sampling modes:
      prefix:
        Selects the first k rows. This is the fastest mode because it uses one
        contiguous slice, but it can be biased if the beginning of the dataset
        is not representative.

      interval_block:
        Selects contiguous blocks from evenly spaced positions across the array.
        This is usually the best speed/coverage tradeoff for TDT because it
        avoids per-row random indexing while still covering the full dataset.

      block:
        Selects random contiguous blocks. This gives random coverage while
        preserving memory locality inside each block.

      choice_sort:
        Selects random individual rows, then sorts the indices. This improves
        memory locality compared with unsorted random sampling, but sorting
        adds overhead.

      choice_no_sort:
        Selects random individual rows without sorting. This preserves strict
        random row sampling, but memory access is non-contiguous and can be slow.

    Timing fields:
      t_sampling_index_ms:
        Time to create the sampling indices.

      t_sampling_materialize_ms:
        Time to gather/copy the sampled values into a contiguous array.

    For frac == 1.0, no sampling index is generated. The full column is copied
    or converted directly.
    """
    n = len(col1)

    t_idx = []
    t_take = []

    if n == 0:
        with Timer("t_sampling_index_ms", t_idx):
            idx = None
        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.empty(0, dtype=dtype)
        return numeric_vals, idx, 0, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    k = max(1, int(frac * n))
    k = min(k, n)

    # Full-data case: no sampling index is needed.
    if k == n:
        with Timer("t_sampling_index_ms", t_idx):
            idx = None
        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(col1, dtype=dtype)
        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    # Fastest possible sampling, but may be biased.
    if mode == "prefix":
        with Timer("t_sampling_index_ms", t_idx):
            idx = slice(0, k)
        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(col1[:k], dtype=dtype)
        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    # Best speed/coverage tradeoff: contiguous blocks from evenly spaced positions.
    if mode == "interval_block":
        with Timer("t_sampling_index_ms", t_idx):
            block_size = int(block_size)
            block_size = max(1, min(block_size, k))
            n_blocks = math.ceil(k / block_size)

            if n_blocks == 1:
                starts = np.array([0], dtype=np.int64)
            else:
                max_start = max(0, n - block_size)
                starts = np.linspace(0, max_start, n_blocks, dtype=np.int64)

            idx_parts = []
            remaining = k
            for s in starts:
                take = min(block_size, remaining)
                idx_parts.append(np.arange(s, s + take, dtype=np.int64))
                remaining -= take
                if remaining <= 0:
                    break

            idx = np.concatenate(idx_parts)

        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(np.take(col1, idx), dtype=dtype)

        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    # Random block-based sampling: random starts, contiguous rows within each block.
    if mode == "block":
        rng = np.random.default_rng(seed)

        with Timer("t_sampling_index_ms", t_idx):
            block_size = int(block_size)
            block_size = max(1, min(block_size, k))
            n_blocks = math.ceil(k / block_size)
            max_start = max(1, n - block_size)

            if n_blocks >= max_start:
                starts = np.arange(max_start, dtype=np.int64)
                rng.shuffle(starts)
                starts = starts[:n_blocks]
            else:
                starts = rng.choice(max_start, size=n_blocks, replace=False)

            starts.sort()

            idx_parts = []
            remaining = k
            for s in starts:
                take = min(block_size, remaining)
                idx_parts.append(np.arange(s, s + take, dtype=np.int64))
                remaining -= take
                if remaining <= 0:
                    break

            idx = np.concatenate(idx_parts)

        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(np.take(col1, idx), dtype=dtype)

        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    # Random row sampling with sorted indices.
    if mode == "choice_sort":
        rng = np.random.default_rng(seed)
        with Timer("t_sampling_index_ms", t_idx):
            idx = rng.choice(n, size=k, replace=False)
            idx.sort()
        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(np.take(col1, idx), dtype=dtype)
        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    # Random row sampling without sorting. This was the previous default mode.
    if mode == "choice_no_sort":
        rng = np.random.default_rng(seed)
        with Timer("t_sampling_index_ms", t_idx):
            idx = rng.choice(n, size=k, replace=False)
        with Timer("t_sampling_materialize_ms", t_take):
            numeric_vals = np.ascontiguousarray(np.take(col1, idx), dtype=dtype)
        return numeric_vals, idx, k, dict(t_idx)["t_sampling_index_ms"], dict(t_take)["t_sampling_materialize_ms"]

    raise ValueError(f"Unknown SAMPLING_MODE: {mode}")

def make_byte_groups(numeric_vals: np.ndarray):
    arr = numeric_vals.view(np.uint8)
    byte_groups = [arr[i::BYTES_PER_SAMPLE] for i in range(BYTES_PER_SAMPLE)]
    return arr, byte_groups


def k_candidates_for_lanes(lanes: int) -> tuple[int, ...]:
    """For f32 lanes=4 -> k=2..4; for f64 lanes=8 -> k=2..8."""
    return tuple(range(2, lanes + 1))


# -------------------- Main --------------------
def run_analysis(folder_path):
    if not os.path.isdir(folder_path):
        print("Invalid folder:", folder_path)
        return

    final_rows = []
    timing_rows = []
    by_frac_rows = []

    tsv_files = [f for f in os.listdir(folder_path) if f.lower().endswith(".tsv")]
    if not tsv_files:
        print("No .tsv files found in", folder_path)
        return

    print(
        f"[CONFIG] FLOAT_BITS={FLOAT_BITS}, dtype={FLOAT_DTYPE}, "
        f"bytes/sample={BYTES_PER_SAMPLE}, policy={SELECT_POLICY}, sampling={SAMPLING_MODE}"
    )

    for fname in sorted(tsv_files):
        dataset_t0 = time.perf_counter_ns()
        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            t_load = []
            with Timer("t_load_ms", t_load):
                df = pd.read_csv(
                    fpath,
                    sep="\t",
                    header=None,
                    usecols=[1],
                    dtype=FLOAT_DTYPE,
                    memory_map=True,
                    engine="c",
                )
        except Exception as e:
            print("Failed to load", fname, e)
            continue

        # Keep only the numeric column in RAM and release the DataFrame.
        # Sampling below is RAM-only; file I/O is not counted in sampling time.
        col1 = df.iloc[:, 0].to_numpy(dtype=FLOAT_DTYPE, copy=True)
        del df
        gc.collect()

        n = len(col1)
        file_size_bytes = os.path.getsize(fpath)
        bytearray_total_B = int(n * BYTES_PER_SAMPLE)
        t_load_ms = dict(t_load)["t_load_ms"]

        print(f"[DATA] {dataset_name} | file={file_size_bytes:,} B | rows={n:,}")

        # ---- tune threads on a 1% sample of lane0 bytes ----
        t_tune_sample = []
        with Timer("t_tune_sampling_ms", t_tune_sample):
            tiny_vals, _, _, _, _ = sample_values(
                col1,
                frac=0.01,
                dtype=FLOAT_DTYPE,
                seed=RANDOM_SEED + 10_000,
                mode=SAMPLING_MODE,
            )
            tiny_arr = tiny_vals.view(np.uint8)
            lane0 = tiny_arr[0::BYTES_PER_SAMPLE]

        global WINDOW_SIZE, N_FEATURE_THREADS
        t_tune = []
        with Timer("t_autotune_ms", t_tune):
            if USE_AUTOTUNE:
                WINDOW_SIZE, N_FEATURE_THREADS = autotune_entropy_params(
                    lane0,
                    MAX_TUNE_THREADS,
                    TUNE_REPEATS,
                )
            else:
                WINDOW_SIZE, N_FEATURE_THREADS = 65536, 1

        t_tune_sampling_ms = dict(t_tune_sample)["t_tune_sampling_ms"]
        t_autotune_ms = dict(t_tune)["t_autotune_ms"]
        print(f"[TUNE] {dataset_name}: window_size={WINDOW_SIZE:,} bytes, threads={N_FEATURE_THREADS}")

        # ---- progressive passes ----
        ds_budget_start = _now_ns()
        selection_cost_ms = 0.0

        aggregated_db = {}  # k -> list[db]
        aggregated_ch = {}  # k -> list[ch]
        chosen_k_final = None
        last_K_candidates = None

        for frac_i, frac in enumerate(PROGRESSIVE_FRACS):
            if ((_now_ns() - ds_budget_start) / 1e6) > BUDGET_MS:
                print(f"[BUDGET] Stop selection early for {dataset_name}")
                break

            # Sampling is now explicitly timed and included in selection_stage_ms.
            numeric_vals, _, sampled_rows, t_sampling_index_ms, t_sampling_materialize_ms = sample_values(
                col1,
                frac=frac,
                dtype=FLOAT_DTYPE,
                seed=RANDOM_SEED + frac_i,
                mode=SAMPLING_MODE,
            )
            t_sampling_total_ms = t_sampling_index_ms + t_sampling_materialize_ms

            arr, byte_groups = make_byte_groups(numeric_vals)
            K_CANDIDATES = k_candidates_for_lanes(len(byte_groups))
            last_K_candidates = K_CANDIDATES

            prims = []
            t_feat = []
            with Timer("t_feature_ms", t_feat):
                for g in byte_groups:
                    prims.append(compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS))
            t_feature_ms = dict(t_feat)["t_feature_ms"]

            feat_mat = features_from_primitives(prims)

            link_times = []
            with Timer("t_linkage_ms", link_times):
                linked = linkage(feat_mat, method="complete")
            t_linkage_ms = dict(link_times)["t_linkage_ms"]

            t_fcluster_sum = 0.0
            t_metric_db_sum = 0.0
            t_metric_ch_sum = 0.0

            for k in K_CANDIDATES:
                t_fc = []
                with_ch = []
                with_db = []
                with Timer("t_fcluster_ms", t_fc):
                    labels_k = fcluster(linked, int(k), criterion="maxclust")
                n_labels = len(set(labels_k))

                ch = float("nan")
                db = float("nan")
                t_ch = 0.0
                t_db = 0.0

                if 2 <= n_labels <= feat_mat.shape[0] - 1:
                    if FLOAT_BITS == 64:
                        with Timer("t_metric_ch_ms", with_ch):
                            ch = float(calinski_harabasz_score(feat_mat, labels_k))
                        t_ch = dict(with_ch).get("t_metric_ch_ms", 0.0)
                        aggregated_ch.setdefault(int(k), []).append(ch)
                        t_metric_ch_sum += t_ch
                    else:
                        with Timer("t_metric_db_ms", with_db):
                            db = float(davies_bouldin_score(feat_mat, labels_k))
                        t_db = dict(with_db).get("t_metric_db_ms", 0.0)
                        aggregated_db.setdefault(int(k), []).append(db)
                        t_metric_db_sum += t_db

                t_fcluster_ms = dict(t_fc)["t_fcluster_ms"]
                t_fcluster_sum += t_fcluster_ms

                by_frac_rows.append({
                    "Dataset": dataset_name,
                    "StageFrac": frac,
                    "SampledRows": sampled_rows,
                    "k": int(k),
                    "n_labels": int(n_labels),
                    "CalinskiHarabasz": ch,
                    "DaviesBouldin": db,
                    "t_sampling_index_ms": t_sampling_index_ms,
                    "t_sampling_materialize_ms": t_sampling_materialize_ms,
                    "t_sampling_total_ms": t_sampling_total_ms,
                    "t_feature_ms": t_feature_ms,
                    "t_linkage_ms": t_linkage_ms,
                    "t_fcluster_ms": t_fcluster_ms,
                    "t_metric_ch_ms": t_ch,
                    "t_metric_db_ms": t_db,
                    "WinSize": WINDOW_SIZE,
                    "Threads": N_FEATURE_THREADS,
                    "FloatBits": FLOAT_BITS,
                })

            # Conservative selection stage: includes sampling + feature extraction + clustering + assignment + metric.
            sel_ms = (
                t_sampling_total_ms
                + t_feature_ms
                + t_linkage_ms
                + t_fcluster_sum
                + (t_metric_ch_sum if FLOAT_BITS == 64 else t_metric_db_sum)
            )
            selection_cost_ms += sel_ms

            timing_rows.append({
                "Dataset": dataset_name,
                "StageFrac": frac,
                "Scenario": "All_Features",
                "SampledRows": sampled_rows,
                "t_sampling_index_ms": t_sampling_index_ms,
                "t_sampling_materialize_ms": t_sampling_materialize_ms,
                "t_sampling_total_ms": t_sampling_total_ms,
                "t_feature_ms": t_feature_ms,
                "t_linkage_ms": t_linkage_ms,
                "t_fcluster_sum_ms": t_fcluster_sum,
                "t_metric_ch_sum_ms": t_metric_ch_sum,
                "t_metric_db_sum_ms": t_metric_db_sum,
                "selection_stage_ms": sel_ms,
                "WinSize": WINDOW_SIZE,
                "Threads": N_FEATURE_THREADS,
                "FloatBits": FLOAT_BITS,
                "ByteArray_Total(B)": bytearray_total_B,
                "Rows_Total": n,
                "FileSize(B)": file_size_bytes,
            })

        # ---- choose k according to policy ----
        if FLOAT_BITS == 64:
            best_k, best_med = None, None
            for k, vals in aggregated_ch.items():
                vals = [v for v in vals if not np.isnan(v)]
                if not vals:
                    continue
                med = float(np.median(vals))
                if best_med is None or med > best_med:
                    best_med, best_k = med, int(k)
            chosen_k_final = int(best_k) if best_k is not None else int(max(last_K_candidates)) if last_K_candidates else 2
            selected_by = "max_calinski_harabasz_median"
        else:
            best_k, best_med = None, None
            for k, vals in aggregated_db.items():
                vals = [v for v in vals if not np.isnan(v)]
                if not vals:
                    continue
                med = float(np.median(vals))
                if best_med is None or med < best_med:
                    best_med, best_k = med, int(k)
            chosen_k_final = int(best_k) if best_k is not None else int(max(last_K_candidates)) if last_K_candidates else 2
            selected_by = "min_davies_bouldin_median"

        # ---- final confirmation on larger fraction ----
        # This is validation/reporting of the selected configuration. It is recorded separately and
        # not added to selection_stage_ms unless you explicitly want final confirmation overhead included.
        t_final_sample = []
        with Timer("t_final_sampling_total_ms", t_final_sample):
            numeric_vals, _, rows_final_frac, _, _ = sample_values(
                col1,
                frac=FINAL_FRAC,
                dtype=FLOAT_DTYPE,
                seed=RANDOM_SEED + 20_000,
                mode=SAMPLING_MODE,
            )
            arr, byte_groups = make_byte_groups(numeric_vals)
        t_final_sampling_total_ms = dict(t_final_sample)["t_final_sampling_total_ms"]

        t_final_feature = []
        with Timer("t_final_feature_ms", t_final_feature):
            prims = [compute_group_primitives(g, WINDOW_SIZE, N_FEATURE_THREADS) for g in byte_groups]
            feat_mat = features_from_primitives(prims)
        t_final_feature_ms = dict(t_final_feature)["t_final_feature_ms"]

        t_link = []
        with Timer("t_final_linkage_ms", t_link):
            linked = linkage(feat_mat, method="complete")
        t_final_linkage_ms = dict(t_link)["t_final_linkage_ms"]

        t_final_fc = []
        with Timer("t_final_fcluster_ms", t_final_fc):
            labels = fcluster(linked, int(chosen_k_final), criterion="maxclust")
        t_final_fcluster_ms = dict(t_final_fc)["t_final_fcluster_ms"]

        t_final_metric = []
        if 2 <= len(set(labels)) <= feat_mat.shape[0] - 1:
            if FLOAT_BITS == 64:
                with Timer("t_final_metric_ms", t_final_metric):
                    ch_final = float(calinski_harabasz_score(feat_mat, labels))
                db_final = float("nan")
                selected_metric = "CalinskiHarabasz"
                selected_value = ch_final
            else:
                with Timer("t_final_metric_ms", t_final_metric):
                    db_final = float(davies_bouldin_score(feat_mat, labels))
                ch_final = float("nan")
                selected_metric = "DaviesBouldin"
                selected_value = db_final
            t_final_metric_ms = dict(t_final_metric)["t_final_metric_ms"]
        else:
            ch_final = float("nan")
            db_final = float("nan")
            selected_metric = "N/A"
            selected_value = float("nan")
            t_final_metric_ms = 0.0

        final_confirmation_ms = (
            t_final_sampling_total_ms
            + t_final_feature_ms
            + t_final_linkage_ms
            + t_final_fcluster_ms
            + t_final_metric_ms
        )

        uniq = sorted(set(labels))
        cluster_str = "|".join(
            "(" + ",".join(str(i) for i in np.where(labels == c)[0]) + ")"
            for c in uniq
        )
        k_cands_str = ",".join(str(k) for k in (last_K_candidates or ()))

        final_rows.append({
            "Dataset": dataset_name,
            "ChosenScenario": "All_Features",
            "ChosenK": int(chosen_k_final),
            "SelectedBy": selected_by,
            "SelectedMetric": selected_metric,
            "SelectedMetricValue": selected_value,
            "ClusterConfig_Final": cluster_str,
            "K_Candidates": k_cands_str,
            "SelectionPolicy": SELECT_POLICY,
            "ProgressiveFracs": ",".join(str(f) for f in PROGRESSIVE_FRACS),
            "FinalFrac": FINAL_FRAC,
            "CalinskiHarabasz_Final": ch_final,
            "DaviesBouldin_Final": db_final,
            "SelectionTime_ms": round(selection_cost_ms, 3),
            "FinalConfirmationTime_ms": round(final_confirmation_ms, 3),
            "t_load_ms": t_load_ms,
            "t_tune_sampling_ms": t_tune_sampling_ms,
            "t_autotune_ms": t_autotune_ms,
            "WinSize": WINDOW_SIZE,
            "Threads": N_FEATURE_THREADS,
            "FloatBits": FLOAT_BITS,
            "SamplingMode": SAMPLING_MODE,
            "FileSize(B)": file_size_bytes,
            "Rows_Total": n,
            "Rows_FinalFrac": rows_final_frac,
            "ByteArray_Final(B)": arr.nbytes,
        })

        dataset_ms = (time.perf_counter_ns() - dataset_t0) / 1e6
        print(
            f"[TIME] {dataset_name}: total {dataset_ms:,.2f} ms "
            f"(selection {selection_cost_ms:,.2f} ms, final-confirm {final_confirmation_ms:,.2f} ms)"
        )
        gc.collect()

    # ---- Write outputs ----
    out_dir = folder_path
    df_final = pd.DataFrame(final_rows)
    df_time = pd.DataFrame(timing_rows)
    df_frac = pd.DataFrame(by_frac_rows)

    out_final = os.path.join(out_dir, "tdt_final_choice.csv")
    out_time = os.path.join(out_dir, "tdt_selection_timing.csv")
    out_frac = os.path.join(out_dir, "tdt_selection_by_frac.csv")

    df_final.to_csv(out_final, index=False)
    df_time.to_csv(out_time, index=False)
    df_frac.to_csv(out_frac, index=False)

    print(f"[DONE] Final choices -> {out_final}")
    print(f"[DONE] Selection timing detail -> {out_time}")
    print(f"[DONE] Per-fraction per-k scores -> {out_frac}")


if __name__ == "__main__":
    #folder_path = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32"
    folder_path ="/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/64/r1"
    run_analysis(folder_path)
