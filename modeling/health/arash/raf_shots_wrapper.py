#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""raf_shots_wrapper.py

Shot-count selection wrapper around raf_core.py.

Your raf_core.build_cluster_k_table() calls assign_shots_per_cluster() without
passing D. This wrapper always passes D explicitly and keeps a small, stable API.

Public API
----------
build_cluster_k_table_safe(y_true, y_teacher, cluster_ids, D, min_k, max_k_cap)
shots_for_cluster_safe(cluster_id, cluster_k_table, fallback_k)
compute_fallback_k(N, K, D, min_k, max_k_cap)
"""

from __future__ import annotations

from typing import Dict, Iterable, Tuple

import numpy as np


def compute_fallback_k(
    N: int,
    K: int,
    D: int,
    min_k: int = 2,
    max_k_cap: int = 12,
) -> int:
    """Dataset-level fallback k (k_min in raf_core) for unseen/noise clusters."""
    from raf_core import compute_k_min_max  # type: ignore

    k_min, _k_max = compute_k_min_max(
        N=int(N),
        K=int(K),
        D=int(D),
        min_k=int(min_k),
        max_k_cap=int(max_k_cap),
    )
    return int(k_min)


def build_cluster_k_table_safe(
    y_true: Iterable[str],
    y_teacher: Iterable[str],
    cluster_ids: Iterable[int],
    D: int,
    min_k: int = 2,
    max_k_cap: int = 12,
) -> Tuple[Dict[int, int], int]:
    """Return (cluster_k_table, fallback_k).

    cluster_k_table: cluster_id -> k_c
    fallback_k: dataset-level k_min (used when cluster_id is missing)
    """
    from raf_core import compute_cluster_difficulty, assign_shots_per_cluster  # type: ignore

    y_true = [str(x) for x in list(y_true)]
    y_teacher = [str(x) for x in list(y_teacher)]
    cluster_ids = [int(c) for c in list(cluster_ids)]

    stats = compute_cluster_difficulty(
        y_true=y_true,
        y_teacher=y_teacher,
        cluster_ids=cluster_ids,
    )
    stats = assign_shots_per_cluster(
        stats,
        D=int(D),
        min_k=int(min_k),
        max_k_cap=int(max_k_cap),
    )

    cluster_k_table = {int(cid): int(s.k) for cid, s in stats.items()}

    N = int(sum(s.size for s in stats.values()))
    K = int(len(stats))
    fallback_k = compute_fallback_k(N=N, K=K, D=int(D), min_k=int(min_k), max_k_cap=int(max_k_cap))
    return cluster_k_table, int(fallback_k)


def shots_for_cluster_safe(
    cluster_id: int,
    cluster_k_table: Dict[int, int],
    fallback_k: int,
) -> int:
    from raf_core import shots_for_cluster  # type: ignore

    return int(shots_for_cluster(int(cluster_id), cluster_k_table, int(fallback_k)))


def _as_int_labels(y: np.ndarray) -> np.ndarray:
    y = np.asarray(y).reshape(-1)
    if np.issubdtype(y.dtype, np.integer):
        return y.astype(int, copy=False)
    # stable string-to-id mapping
    uniq = {v: i for i, v in enumerate(np.unique(y.astype(str)))}
    return np.array([uniq[str(v)] for v in y.astype(str)], dtype=int)
