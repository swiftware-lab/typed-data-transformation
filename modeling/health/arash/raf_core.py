"""
raf_core.py

Core utilities for:
- Cluster-level difficulty signals
- Automatic per-cluster shot count k_c (no LLM involved)

Difficulty definition:

    d_c = (H_c + (1 - P_c)) / 2

where:
    H_c = normalized label entropy of cluster c
    P_c = cluster purity of cluster c

Thus, difficulty is high when the cluster is label-mixed and low-purity.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple
import math
import numpy as np


@dataclass
class ClusterStats:
    size: int
    label_counts: Dict[str, int]
    entropy_norm: float
    purity: float
    teacher_error: float
    difficulty_raw: float
    difficulty_norm: float = 0.0
    k: int = 0


# -------------------------------------------------------------------
# Difficulty components
# -------------------------------------------------------------------

def _entropy_normalized(counts: Dict[str, int]) -> float:
    """
    Normalized entropy in [0,1].

    0 = pure cluster
    1 = maximally mixed cluster
    """
    total = sum(counts.values())
    if total <= 0:
        return 0.0

    p = np.array([c / total for c in counts.values()], dtype=float)
    p = p[p > 0]

    if p.size <= 1:
        return 0.0

    h = float(-(p * np.log(p)).sum())
    h_max = math.log(len(p))

    return float(h / (h_max + 1e-9))


def _purity_score(counts: Dict[str, int]) -> float:
    """
    Cluster purity in [0,1].

    1 = all samples in the cluster have the same label
    lower values = more label mixing
    """
    total = sum(counts.values())
    if total <= 0:
        return 0.0

    max_count = max(counts.values())
    return float(max_count / total)


def _teacher_error(y_true: np.ndarray, y_teacher: np.ndarray) -> float:
    """
    Teacher error in [0,1].

    0 = teacher is fully correct
    1 = teacher is fully wrong
    """
    if y_true.size == 0:
        return 0.0

    correct = y_true == y_teacher
    acc = float(correct.mean())
    acc = max(0.0, min(1.0, acc))

    return float(1.0 - acc)


# -------------------------------------------------------------------
# Step 1 & 2: per-cluster difficulty
# -------------------------------------------------------------------

def compute_cluster_difficulty(
    y_true: Iterable[str],
    y_teacher: Iterable[str],
    cluster_ids: Iterable[int],
) -> Dict[int, ClusterStats]:
    """
    Compute per-cluster statistics and difficulty.

    For each cluster, this function computes:
      - cluster size
      - label distribution
      - normalized entropy H_c
      - purity P_c
      - teacher error
      - raw difficulty score

    Difficulty is defined as:

        d_c = (H_c + (1 - P_c)) / 2

    where:
      - H_c is normalized entropy
      - P_c is cluster purity
      - 1 - P_c is impurity

    The teacher error is kept in ClusterStats for diagnostics, but it is not
    currently used in the raw difficulty formula.
    """
    y_true = np.asarray(list(y_true))
    y_teacher = np.asarray(list(y_teacher))
    cluster_ids = np.asarray(list(cluster_ids))

    if not (len(y_true) == len(y_teacher) == len(cluster_ids)):
        raise ValueError("y_true, y_teacher, and cluster_ids must have the same length")

    stats: Dict[int, ClusterStats] = {}

    clusters: Dict[int, List[int]] = {}
    for i, cid in enumerate(cluster_ids):
        clusters.setdefault(int(cid), []).append(i)

    for cid, idx_list in clusters.items():
        idx = np.asarray(idx_list, dtype=int)

        yt = y_true[idx]
        ys = y_teacher[idx]

        size = int(idx.size)

        label_counts: Dict[str, int] = {}
        for lab in yt:
            lab_str = str(lab)
            label_counts[lab_str] = label_counts.get(lab_str, 0) + 1

        ent = _entropy_normalized(label_counts)
        purity = _purity_score(label_counts)
        impurity = 1.0 - purity
        terr = _teacher_error(yt, ys)

        difficulty_raw = float((ent + impurity) / 2.0)

        stats[cid] = ClusterStats(
            size=size,
            label_counts=label_counts,
            entropy_norm=float(ent),
            purity=float(purity),
            teacher_error=float(terr),
            difficulty_raw=difficulty_raw,
        )

    return stats


# -------------------------------------------------------------------
# Step 3: dataset-level k_min, k_max
# -------------------------------------------------------------------
def compute_k_min_max(
    N: int,
    K: int,
    D: int,
    min_k: int = 5,
    max_k_cap: int = 25,
    small_N_threshold: int = 4000,
) -> Tuple[int, int]:
    """
    Compute dataset-level k_min and k_max while respecting user thresholds.

    The user-provided min_k is treated as a lower threshold:
        k_min >= min_k

    The user-provided max_k_cap is treated as an upper threshold:
        k_max <= max_k_cap

    ARASH still computes the range from the dataset structure using
    the average cluster size:

        n_avg = N / K
        k_min = max(min_k, floor(log2(n_avg)))
        k_max = min(max_k_cap, 2 * k_min, n_avg)

    Therefore, the user controls the allowed range, but ARASH still adapts
    the actual range to the dataset.
    """
    if N <= 0 or K <= 0:
        raise ValueError(f"N and K must be positive, got N={N}, K={K}")

    if min_k <= 0:
        raise ValueError(f"min_k must be positive, got {min_k}")

    if max_k_cap <= 0:
        raise ValueError(f"max_k_cap must be positive, got {max_k_cap}")

    if max_k_cap < min_k:
        raise ValueError(
            f"max_k_cap must be >= min_k, got min_k={min_k}, max_k_cap={max_k_cap}"
        )

    n_avg = max(1.0, float(N) / float(K))

    # ARASH computes k_min, but it must respect the user's lower threshold.
    auto_k_min = int(math.floor(math.log2(n_avg)))
    k_min = max(int(min_k), auto_k_min)

    # ARASH computes k_max, but it must respect the user's upper threshold.
    k_max = min(
        int(max_k_cap),
        2 * int(k_min),
        int(n_avg),
    )

    # If the average cluster size is smaller than the requested min_k,
    # keep k_min and k_max equal. Later, each cluster will still cap k by
    # its own cluster size.
    if k_max < k_min:
        k_max = k_min

    return int(k_min), int(k_max)
def compute_k_min_max1(
    N: int,
    K: int,
    D: int,
    min_k: int = 5,
    max_k_cap: int = 25,
    small_N_threshold: int = 4000,
) -> Tuple[int, int]:
    """
    Compute dataset-level k_min and k_max.

    These depend on:
      - N: number of training rows
      - K: number of clusters
      - D: number of features
      - min_k: lower bound for k_min
      - max_k_cap: global cap for k_max

    The rule uses the average cluster size:

        n_avg = N / K
        k_min = max(min_k, floor(log2(n_avg)))
        k_max = min(max_k_cap, 2 * k_min, n_avg)

    For small datasets, the range is kept conservative.
    """
    if N <= 0 or K <= 0:
        raise ValueError(f"N and K must be positive, got N={N}, K={K}")

    n_avg = max(1.0, float(N) / float(K))

    base_k_min = max(min_k, int(math.floor(math.log2(n_avg))))

    if N * D <= small_N_threshold:
        k_min_eff = min(base_k_min, 20)

        k_max_eff = min(
            max_k_cap,
            2 * k_min_eff,
            int(n_avg),
        )

        if k_max_eff < k_min_eff:
            k_max_eff = k_min_eff

        k_min, k_max = int(k_min_eff), int(k_max_eff)

    else:
        k_min = base_k_min

        k_max = min(
            max_k_cap,
            2 * k_min,
            int(n_avg),
        )

        if k_max < k_min:
            k_max = k_min

    return int(k_min), int(k_max)


# -------------------------------------------------------------------
# Step 4: normalize difficulty and map to k_c
# -------------------------------------------------------------------

def assign_shots_per_cluster(
    stats: Dict[int, ClusterStats],
    D: int,
    min_k: int = 2,
    max_k_cap: int = 10,
) -> Dict[int, ClusterStats]:
    """
    Normalize cluster difficulty and assign per-cluster shot counts.

    Steps:
      1. Compute dataset-level [k_min, k_max].
      2. Normalize raw difficulty across clusters.
      3. Map normalized difficulty to k_c.
      4. Ensure k_c >= number of labels in the cluster.
      5. Ensure k_c <= cluster size.
    """
    if not stats:
        return {}

    N = sum(s.size for s in stats.values())
    K = len(stats)

    k_min, k_max = compute_k_min_max(
        N=N,
        K=K,
        D=D,
        min_k=min_k,
        max_k_cap=max_k_cap,
    )

    diffs = np.array([s.difficulty_raw for s in stats.values()], dtype=float)

    d_min = float(diffs.min())
    d_max = float(diffs.max())

    if not math.isfinite(d_min) or not math.isfinite(d_max):
        d_min, d_max = 0.0, 1.0

    span = d_max - d_min

    if span <= 1e-9:
        for cid, s in stats.items():
            s.difficulty_norm = 0.5

            base_k = k_min + 0.5 * (k_max - k_min)
            k = int(round(base_k))

            num_labels = max(1, len(s.label_counts))
            k = max(num_labels, k)
            k = min(k, s.size)

            s.k = int(k)

        return stats

    for cid, s in stats.items():
        d_norm = (s.difficulty_raw - d_min) / span
        d_norm = float(max(0.0, min(1.0, d_norm)))

        s.difficulty_norm = d_norm

        base_k = k_min + d_norm * (k_max - k_min)
        k = int(round(base_k))

        num_labels = max(1, len(s.label_counts))
        k = max(num_labels, k)

        k = min(k, s.size)

        s.k = int(k)

    return stats


# -------------------------------------------------------------------
# End-to-end helper: cluster_id -> k_c
# -------------------------------------------------------------------

def build_cluster_k_table(
    y_true: Iterable[str],
    y_teacher: Iterable[str],
    cluster_ids: Iterable[int],
    D: int,
    min_k: int = 2,
    max_k_cap: int = 10,
) -> Dict[int, int]:
    """
    Convenience helper that runs the full pipeline:

      1. compute_cluster_difficulty
      2. assign_shots_per_cluster

    Returns:

        cluster_id -> k_c

    Parameters
    ----------
    y_true:
        Ground-truth labels for training rows.

    y_teacher:
        Teacher predictions for the same training rows.

    cluster_ids:
        Cluster ID for each training row.

    D:
        Number of input features.

    min_k:
        Lower bound for dataset-level k_min.

    max_k_cap:
        Global upper cap for dataset-level k_max.
    """
    stats = compute_cluster_difficulty(
        y_true=y_true,
        y_teacher=y_teacher,
        cluster_ids=cluster_ids,
    )

    stats = assign_shots_per_cluster(
        stats=stats,
        D=D,
        min_k=min_k,
        max_k_cap=max_k_cap,
    )

    return {cid: s.k for cid, s in stats.items()}


# -------------------------------------------------------------------
# Step 5: per-row helper at test time
# -------------------------------------------------------------------

def shots_for_cluster(
    cluster_id: int,
    cluster_k_table: Dict[int, int],
    fallback_k: int,
) -> int:
    """
    Return the number of shots for a routed test row.

    At test time, after routing row x to cluster c:

        k_row = shots_for_cluster(c, cluster_k_table, fallback_k)

    If the cluster ID is missing, for example for unseen or noise clusters,
    this function returns fallback_k.
    """
    if cluster_k_table and cluster_id in cluster_k_table:
        return int(cluster_k_table[cluster_id])

    return int(fallback_k)