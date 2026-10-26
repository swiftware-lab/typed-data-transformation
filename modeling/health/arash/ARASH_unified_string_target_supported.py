#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ARASH unified shotmap builder.

Supported inputs:
- single CSV file
- directory of CSV files, including nested folders
- single dataset folder with .npy splits
- root folder containing many dataset subfolders

Output per (dataset, retrieval, seed):
  <dataset>__<retrieval>__seed<seed>_shotmap.csv
"""

from __future__ import annotations

import argparse
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import LabelEncoder, normalize
from sklearn.impute import SimpleImputer
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.model_selection import train_test_split

from sklearn.metrics import pairwise_distances_argmin

from cluster_selector_profile_guided_full_fixed import fit_auto_clusterer
from raf_shots_wrapper import build_cluster_k_table_safe, shots_for_cluster_safe
from raf_core import compute_cluster_difficulty


class SkipDataset(Exception):
    pass


# optional xgboost
_HAS_XGB = False
try:
    from xgboost import XGBClassifier  # type: ignore
    _HAS_XGB = True
except Exception:
    XGBClassifier = None  # type: ignore


# optional sentence-transformers for embedding-space clustering
_HAS_SENTENCE_TRANSFORMERS = False
try:
    from sentence_transformers import SentenceTransformer  # type: ignore
    _HAS_SENTENCE_TRANSFORMERS = True
except Exception:
    SentenceTransformer = None  # type: ignore


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)


def encode_labels_for_internal_use(y: np.ndarray) -> np.ndarray:
    """Return stable integer class ids for labels used by sklearn/XGBoost internals.

    The original labels can be strings, numbers, or mixed object values.  ARASH
    still keeps the original labels for shotmap-related metadata and difficulty
    calculations; this helper is only for components that require numeric class ids.
    """
    y_arr = np.asarray(y).reshape(-1)
    y_str = pd.Series(y_arr).astype("string").fillna("__MISSING_TARGET__").astype(str).to_numpy()
    return LabelEncoder().fit_transform(y_str).astype(np.int64, copy=False)


def _require(path: str) -> str:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing file: {path}")
    return path


def _load_npy(path: str, allow_pickle: bool = False) -> np.ndarray:
    if allow_pickle:
        return np.asarray(np.load(path, allow_pickle=True))
    try:
        return np.asarray(np.load(path, allow_pickle=False))
    except ValueError as e:
        msg = str(e)
        if "Object arrays cannot be loaded when allow_pickle=False" in msg:
            return np.asarray(np.load(path, allow_pickle=True))
        raise


def encode_categoricals_train_apply(C_tr: np.ndarray, *others: np.ndarray) -> Tuple[np.ndarray, ...]:
    C_tr = np.asarray(C_tr)
    if C_tr.ndim != 2:
        raise ValueError(f"C_train must be 2D, got shape {C_tr.shape}")
    n_cat = int(C_tr.shape[1])

    out = [np.empty_like(C_tr, dtype=np.int32)]
    for C in others:
        out.append(np.empty_like(np.asarray(C), dtype=np.int32))

    for j in range(n_cat):
        tr_col = np.asarray(C_tr[:, j])
        tr_str = np.array([str(x) for x in tr_col], dtype=object)
        vocab = {v: i for i, v in enumerate(pd.unique(tr_str))}

        def map_col(col: np.ndarray) -> np.ndarray:
            col = np.asarray(col)
            col_str = np.array([str(x) for x in col], dtype=object)
            return np.array([vocab.get(v, -1) for v in col_str], dtype=np.int32)

        out[0][:, j] = map_col(C_tr[:, j])
        for t in range(1, len(out)):
            out[t][:, j] = map_col(np.asarray(others[t - 1])[:, j])

    return tuple(out)


@dataclass
class SplitPack:
    Ztr: np.ndarray
    ytr: np.ndarray
    Zte: np.ndarray
    yte: Optional[np.ndarray]
    mixed_tr: np.ndarray
    mixed_te: np.ndarray
    cat_frac: float

def build_encoded_features(
    N_tr: np.ndarray,
    C_tr_obj: np.ndarray,
    y_tr: np.ndarray,
    N_te: np.ndarray,
    C_te_obj: np.ndarray,
    y_te: Optional[np.ndarray],
    *,
    include_val: bool,
    N_val: Optional[np.ndarray],
    C_val_obj: Optional[np.ndarray],
    y_val: Optional[np.ndarray],
) -> SplitPack:
    N_tr = np.asarray(N_tr, dtype=np.float32)
    C_tr_obj = np.asarray(C_tr_obj)
    y_tr = np.asarray(y_tr).reshape(-1)

    N_te = np.asarray(N_te, dtype=np.float32)
    C_te_obj = np.asarray(C_te_obj)

    if include_val:
        if N_val is None or C_val_obj is None or y_val is None:
            raise ValueError("--train-plus-val requires N_val.npy/C_val.npy/y_val.npy")
        N_val = np.asarray(N_val, dtype=np.float32)
        C_val_obj = np.asarray(C_val_obj)
        y_val = np.asarray(y_val).reshape(-1)

        N_tr = np.concatenate([N_tr, N_val], axis=0)
        C_tr_obj = np.concatenate([C_tr_obj, C_val_obj], axis=0)
        y_tr = np.concatenate([y_tr, y_val], axis=0)

    if N_tr.ndim != 2 or N_te.ndim != 2:
        raise ValueError(f"N_* must be 2D: N_train {N_tr.shape}, N_test {N_te.shape}")
    if C_tr_obj.ndim != 2 or C_te_obj.ndim != 2:
        raise ValueError(f"C_* must be 2D: C_train {C_tr_obj.shape}, C_test {C_te_obj.shape}")
    if N_tr.shape[0] != C_tr_obj.shape[0] or N_te.shape[0] != C_te_obj.shape[0]:
        raise ValueError("Row mismatch between N and C")
    if y_tr.shape[0] != N_tr.shape[0]:
        raise ValueError("Row mismatch: y_train vs N_train")

    n_num = int(N_tr.shape[1])
    n_cat = int(C_tr_obj.shape[1])
    cat_frac = float(n_cat) / float(max(1, n_num + n_cat))

    C_tr_code, C_te_code = encode_categoricals_train_apply(C_tr_obj, C_te_obj)

    if n_num > 0:
        imp_num = SimpleImputer(strategy="median")
        N_tr_imp = imp_num.fit_transform(N_tr).astype(np.float32, copy=False)
        N_te_imp = imp_num.transform(N_te).astype(np.float32, copy=False)

        num_scaler = StandardScaler(with_mean=True, with_std=True)
        N_tr_s = num_scaler.fit_transform(N_tr_imp).astype(np.float32, copy=False)
        N_te_s = num_scaler.transform(N_te_imp).astype(np.float32, copy=False)
    else:
        N_tr_s = np.empty((N_tr.shape[0], 0), dtype=np.float32)
        N_te_s = np.empty((N_te.shape[0], 0), dtype=np.float32)

    mixed_tr = np.concatenate([N_tr_s, C_tr_code.astype(np.float32)], axis=1)
    mixed_te = np.concatenate([N_te_s, C_te_code.astype(np.float32)], axis=1)

    Xtr_parts = []
    Xte_parts = []
    if n_num > 0:
        Xtr_parts.append(N_tr)
        Xte_parts.append(N_te)
    if n_cat > 0:
        Xtr_parts.append(C_tr_obj)
        Xte_parts.append(C_te_obj)

    if not Xtr_parts:
        raise ValueError("No usable input features found after dropping target column.")

    Xtr_raw = np.concatenate(Xtr_parts, axis=1)
    Xte_raw = np.concatenate(Xte_parts, axis=1)

    num_idx = list(range(0, n_num))
    cat_idx = list(range(n_num, n_num + n_cat))

    transformers = []
    if n_num > 0:
        transformers.append(
            (
                "num",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler(with_mean=True, with_std=True)),
                    ]
                ),
                num_idx,
            )
        )
    if n_cat > 0:
        transformers.append(
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                cat_idx,
            )
        )

    pre = ColumnTransformer(transformers=transformers, remainder="drop")

    Ztr = pre.fit_transform(Xtr_raw).astype(np.float32, copy=False)
    Zte = pre.transform(Xte_raw).astype(np.float32, copy=False)

    yte_out = None
    if y_te is not None:
        yte_out = np.asarray(y_te).reshape(-1)
        if yte_out.shape[0] != N_te.shape[0]:
            raise ValueError("Row mismatch: y_test vs N_test")

    return SplitPack(
        Ztr=Ztr,
        ytr=y_tr,
        Zte=Zte,
        yte=yte_out,
        mixed_tr=mixed_tr,
        mixed_te=mixed_te,
        cat_frac=cat_frac,
    )
# def build_encoded_features1(
#     N_tr: np.ndarray,
#     C_tr_obj: np.ndarray,
#     y_tr: np.ndarray,
#     N_te: np.ndarray,
#     C_te_obj: np.ndarray,
#     y_te: Optional[np.ndarray],
#     *,
#     include_val: bool,
#     N_val: Optional[np.ndarray],
#     C_val_obj: Optional[np.ndarray],
#     y_val: Optional[np.ndarray],
# ) -> SplitPack:
#     N_tr = np.asarray(N_tr, dtype=np.float32)
#     C_tr_obj = np.asarray(C_tr_obj)
#     y_tr = np.asarray(y_tr).reshape(-1)
#
#     N_te = np.asarray(N_te, dtype=np.float32)
#     C_te_obj = np.asarray(C_te_obj)
#
#     if include_val:
#         if N_val is None or C_val_obj is None or y_val is None:
#             raise ValueError("--train-plus-val requires N_val.npy/C_val.npy/y_val.npy")
#         N_val = np.asarray(N_val, dtype=np.float32)
#         C_val_obj = np.asarray(C_val_obj)
#         y_val = np.asarray(y_val).reshape(-1)
#
#         N_tr = np.concatenate([N_tr, N_val], axis=0)
#         C_tr_obj = np.concatenate([C_tr_obj, C_val_obj], axis=0)
#         y_tr = np.concatenate([y_tr, y_val], axis=0)
#
#     if N_tr.ndim != 2 or N_te.ndim != 2:
#         raise ValueError(f"N_* must be 2D: N_train {N_tr.shape}, N_test {N_te.shape}")
#     if C_tr_obj.ndim != 2 or C_te_obj.ndim != 2:
#         raise ValueError(f"C_* must be 2D: C_train {C_tr_obj.shape}, C_test {C_te_obj.shape}")
#     if N_tr.shape[0] != C_tr_obj.shape[0] or N_te.shape[0] != C_te_obj.shape[0]:
#         raise ValueError("Row mismatch between N and C")
#     if y_tr.shape[0] != N_tr.shape[0]:
#         raise ValueError("Row mismatch: y_train vs N_train")
#
#     n_num = int(N_tr.shape[1])
#     n_cat = int(C_tr_obj.shape[1])
#     cat_frac = float(n_cat) / float(max(1, n_num + n_cat))
#
#     C_tr_code, C_te_code = encode_categoricals_train_apply(C_tr_obj, C_te_obj)
#
#     imp_num = SimpleImputer(strategy="median")
#     N_tr_imp = imp_num.fit_transform(N_tr).astype(np.float32, copy=False)
#     N_te_imp = imp_num.transform(N_te).astype(np.float32, copy=False)
#
#     num_scaler = StandardScaler(with_mean=True, with_std=True)
#     N_tr_s = num_scaler.fit_transform(N_tr_imp).astype(np.float32, copy=False)
#     N_te_s = num_scaler.transform(N_te_imp).astype(np.float32, copy=False)
#
#     mixed_tr = np.concatenate([N_tr_s, C_tr_code.astype(np.float32)], axis=1)
#     mixed_te = np.concatenate([N_te_s, C_te_code.astype(np.float32)], axis=1)
#
#     Xtr_raw = np.concatenate([N_tr, C_tr_obj], axis=1)
#     Xte_raw = np.concatenate([N_te, C_te_obj], axis=1)
#
#     num_idx = list(range(0, n_num))
#     cat_idx = list(range(n_num, n_num + n_cat))
#
#     pre = ColumnTransformer(
#         transformers=[
#             (
#                 "num",
#                 Pipeline(
#                     steps=[
#                         ("imputer", SimpleImputer(strategy="median")),
#                         ("scaler", StandardScaler(with_mean=True, with_std=True)),
#                     ]
#                 ),
#                 num_idx,
#             ),
#             (
#                 "cat",
#                 OneHotEncoder(handle_unknown="ignore", sparse_output=False),
#                 cat_idx,
#             ),
#         ],
#         remainder="drop",
#     )
#
#     Ztr = pre.fit_transform(Xtr_raw).astype(np.float32, copy=False)
#     Zte = pre.transform(Xte_raw).astype(np.float32, copy=False)
#
#     yte_out = None
#     if y_te is not None:
#         yte_out = np.asarray(y_te).reshape(-1)
#         if yte_out.shape[0] != N_te.shape[0]:
#             raise ValueError("Row mismatch: y_test vs N_test")
#
#     return SplitPack(
#         Ztr=Ztr,
#         ytr=y_tr,
#         Zte=Zte,
#         yte=yte_out,
#         mixed_tr=mixed_tr,
#         mixed_te=mixed_te,
#         cat_frac=cat_frac,
#     )
#

def rows_to_text(N: np.ndarray, C: np.ndarray) -> List[str]:
    N = np.asarray(N)
    C = np.asarray(C)
    out: List[str] = []
    for i in range(N.shape[0]):
        out_i = []
        for j in range(N.shape[1]):
            v = N[i, j]
            out_i.append(f"n{j}={float(v):.6g}" if np.isfinite(v) else f"n{j}=nan")
        for j in range(C.shape[1]):
            out_i.append(f"c{j}={str(C[i, j])}")
        out.append(" ".join(out_i))
    return out


def build_cluster_space_features(
    train_texts: List[str],
    test_texts: List[str],
    *,
    cluster_space: str,
    embedding_model: str,
    embedding_batch_size: int,
    embedding_device: Optional[str],
) -> Tuple[np.ndarray, np.ndarray]:
    mode = str(cluster_space).strip().lower()
    if mode != "embedding":
        raise ValueError(f"Unsupported cluster_space for helper: {cluster_space}")

    if not _HAS_SENTENCE_TRANSFORMERS:
        raise RuntimeError(
            "Embedding-space clustering requires sentence-transformers. "
            "Install it with: pip install sentence-transformers"
        )

    kwargs = {}
    if embedding_device:
        kwargs["device"] = embedding_device

    model = SentenceTransformer(embedding_model, **kwargs)

    emb_tr = model.encode(
        train_texts,
        batch_size=int(embedding_batch_size),
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    emb_te = model.encode(
        test_texts,
        batch_size=int(embedding_batch_size),
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    emb_tr = np.asarray(emb_tr, dtype=np.float32)
    emb_te = np.asarray(emb_te, dtype=np.float32)

    emb_tr = normalize(emb_tr, norm="l2").astype(np.float32, copy=False)
    emb_te = normalize(emb_te, norm="l2").astype(np.float32, copy=False)

    return emb_tr, emb_te


def _pairwise_query_distance(A: np.ndarray, b: np.ndarray, metric: str) -> np.ndarray:
    A = np.asarray(A, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32).reshape(1, -1)
    metric = str(metric).strip().lower()
    if metric == "cosine":
        A_n = normalize(A, norm="l2")
        b_n = normalize(b, norm="l2")
        sims = A_n @ b_n.T
        return (1.0 - sims.reshape(-1)).astype(np.float32, copy=False)
    return np.linalg.norm(A - b.reshape(1, -1), axis=1).astype(np.float32, copy=False)


class TextSpace:
    def __init__(self, train_texts: List[str]):
        self.vec = TfidfVectorizer(min_df=1, max_features=50000)
        self.Ztr = self.vec.fit_transform(train_texts)

    def encode_one(self, text: str):
        return self.vec.transform([text])


class Retriever:
    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        raise NotImplementedError


class RandomRetriever(Retriever):
    def __init__(self, n_train: int, seed: int):
        self.n_train = int(n_train)
        self.rng = np.random.default_rng(int(seed))

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.n_train)
        if k <= 0:
            return np.empty((0,), dtype=int)
        return self.rng.choice(self.n_train, size=k, replace=False).astype(int)


class KNNFeatureRetriever(Retriever):
    def __init__(self, Ztr: np.ndarray, metric: str = "euclidean"):
        self.Ztr = Ztr
        self.metric = str(metric).strip().lower()
        self.nn = NearestNeighbors(metric=self.metric, algorithm="auto").fit(Ztr)

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.Ztr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)
        _, idx = self.nn.kneighbors(zq.reshape(1, -1), n_neighbors=k)
        return idx.reshape(-1).astype(int)


def _cosine_relevance(Z_pool_n: np.ndarray, zq: np.ndarray, relevance_power: float = 1.0) -> np.ndarray:
    zq_n = normalize(zq.reshape(1, -1), norm="l2")
    rel = (Z_pool_n @ zq_n.T).reshape(-1)
    rel = np.maximum(rel, 0.0)
    if relevance_power != 1.0:
        rel = rel ** float(relevance_power)
    return rel.astype(np.float32, copy=False)


def _build_quality_kernel(rel: np.ndarray, Z_pool_n: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """
    Build a DPP-style quality kernel:
        L_ij = sqrt(rel_i) * sim(i,j) * sqrt(rel_j)
    using cosine similarity in normalized feature space.
    """
    rel = np.asarray(rel, dtype=np.float32).reshape(-1)
    S = Z_pool_n @ Z_pool_n.T
    S = np.clip(S, 0.0, 1.0).astype(np.float32, copy=False)

    q = np.sqrt(np.maximum(rel, eps)).astype(np.float32, copy=False)
    L = (q[:, None] * S * q[None, :]).astype(np.float32, copy=False)

    L = 0.5 * (L + L.T)
    L[np.diag_indices_from(L)] += eps
    return L


def _greedy_logdet_subset(
    L: np.ndarray,
    rel: np.ndarray,
    k: int,
    lam: float = 0.5,
    eps: float = 1e-6,
) -> np.ndarray:
    """
    Greedy maximize:
        sum(rel[selected]) + lam * logdet(L_selected + eps I)
    """
    n = int(L.shape[0])
    k = min(int(k), n)
    if k <= 0 or n == 0:
        return np.empty((0,), dtype=int)

    selected: List[int] = []
    remaining = list(range(n))

    while len(selected) < k and remaining:
        best_j = None
        best_obj = -1e18

        for j in remaining:
            cand = selected + [j]
            Lc = L[np.ix_(cand, cand)].astype(np.float64, copy=False)
            sign, logdet = np.linalg.slogdet(Lc + eps * np.eye(len(cand), dtype=np.float64))
            if sign <= 0:
                logdet = -1e12

            obj = float(np.sum(rel[cand]) + lam * logdet)
            if obj > best_obj:
                best_obj = obj
                best_j = int(j)

        if best_j is None:
            break

        selected.append(best_j)
        remaining.remove(best_j)

    return np.asarray(selected, dtype=int)


class DPPFeatureRetriever(Retriever):
    def __init__(self, Ztr: np.ndarray, metric: str = "cosine", relevance_power: float = 1.0):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.metric = str(metric).strip().lower()
        self.relevance_power = float(relevance_power)
        self.Ztr_n = normalize(self.Ztr, norm="l2")

    def _relevance(self, zq: np.ndarray) -> np.ndarray:
        zq = normalize(zq.reshape(1, -1), norm="l2")
        rel = (self.Ztr_n @ zq.T).reshape(-1)
        rel = np.maximum(rel, 0.0)
        return rel ** self.relevance_power

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.Ztr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)

        rel = self._relevance(zq)
        sim = self.Ztr_n @ self.Ztr_n.T

        picked: List[int] = []
        remaining = list(range(self.Ztr.shape[0]))

        first = int(np.argmax(rel))
        picked.append(first)
        remaining.remove(first)

        while len(picked) < k and remaining:
            best_j = None
            best_score = -1e18

            for j in remaining:
                diversity = float(np.max(sim[j, picked])) if picked else 0.0
                score = float(rel[j] - diversity)
                if score > best_score:
                    best_score = score
                    best_j = int(j)

            if best_j is None:
                break

            picked.append(best_j)
            remaining.remove(best_j)

        return np.asarray(picked, dtype=int)


class ClusterPoolRetriever(Retriever):
    def __init__(self, train_labels: np.ndarray, seed: int):
        self.train_labels = np.asarray(train_labels, dtype=int)
        self.rng = np.random.default_rng(int(seed))

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        raise RuntimeError("ClusterPoolRetriever requires routing; use retrieve_with_cluster().")

    def retrieve_with_cluster(self, cid: int, k: int) -> np.ndarray:
        idx_c = np.where(self.train_labels == int(cid))[0]
        if idx_c.size == 0:
            return np.empty((0,), dtype=int)
        take = min(int(k), int(idx_c.size))
        loc = self.rng.choice(idx_c.size, size=take, replace=False)
        return idx_c[loc].astype(int)


class ClusterKNNFeatureRetriever(Retriever):
    def __init__(self, Ztr: np.ndarray, train_labels: np.ndarray, metric: str = "euclidean"):
        self.Ztr = Ztr
        self.train_labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.nn_all = NearestNeighbors(metric=self.metric, algorithm="auto").fit(Ztr)
        self._cluster_nn: Dict[int, NearestNeighbors] = {}
        self._cluster_idx: Dict[int, np.ndarray] = {}

    def _get_cluster_nn(self, cid: int) -> Tuple[NearestNeighbors, np.ndarray]:
        if cid in self._cluster_nn:
            return self._cluster_nn[cid], self._cluster_idx[cid]
        idx = np.where(self.train_labels == int(cid))[0]
        nn = NearestNeighbors(metric=self.metric, algorithm="auto").fit(self.Ztr[idx])
        self._cluster_nn[cid] = nn
        self._cluster_idx[cid] = idx
        return nn, idx

    def retrieve_with_cluster(self, cid: int, zq_feat: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.Ztr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)

        picked: List[int] = []
        picked_set = set()

        idx_c = np.where(self.train_labels == int(cid))[0]
        if idx_c.size > 0:
            nn_c, base_idx = self._get_cluster_nn(int(cid))
            k_c = min(k, base_idx.size)
            _, loc = nn_c.kneighbors(zq_feat.reshape(1, -1), n_neighbors=k_c)
            for j in base_idx[loc.reshape(-1)]:
                jj = int(j)
                picked.append(jj)
                picked_set.add(jj)

        if len(picked) < k:
            want = min(k + 50, self.Ztr.shape[0])
            _, idx_all = self.nn_all.kneighbors(zq_feat.reshape(1, -1), n_neighbors=want)
            for j in idx_all.reshape(-1):
                jj = int(j)
                if jj not in picked_set:
                    picked.append(jj)
                    picked_set.add(jj)
                    if len(picked) >= k:
                        break

        return np.asarray(picked, dtype=int)


class ClusterDPPFeatureRetriever(Retriever):
    def __init__(self, Ztr: np.ndarray, train_labels: np.ndarray, metric: str = "cosine"):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.Ztr_n = normalize(self.Ztr, norm="l2")

    def retrieve_with_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        idx_c = np.where(self.labels == int(cid))[0]
        if idx_c.size == 0:
            return np.empty((0,), dtype=int)

        Zc_n = self.Ztr_n[idx_c]
        zq = normalize(zq.reshape(1, -1), norm="l2")
        rel = (Zc_n @ zq.T).reshape(-1)
        rel = np.maximum(rel, 0.0)

        sim = Zc_n @ Zc_n.T

        picked: List[int] = []
        remaining = list(range(len(idx_c)))

        first = int(np.argmax(rel))
        picked.append(first)
        remaining.remove(first)

        while len(picked) < min(int(k), len(idx_c)) and remaining:
            best_j = None
            best_score = -1e18

            for j in remaining:
                diversity = float(np.max(sim[j, picked])) if picked else 0.0
                score = float(rel[j] - diversity)
                if score > best_score:
                    best_score = score
                    best_j = int(j)

            if best_j is None:
                break

            picked.append(best_j)
            remaining.remove(best_j)

        return idx_c[np.asarray(picked, dtype=int)]


class ObjectiveDPPFeatureRetriever(Retriever):
    """
    Global candidate-pool retrieval with a determinant-regularized objective:
        sum relevance + lambda * logdet(L_Y)
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        metric: str = "cosine",
        relevance_power: float = 1.0,
        diversity_lambda: float = 0.4,
        eps: float = 1e-6,
        candidate_pool_size: int = 64,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.metric = str(metric).strip().lower()
        self.relevance_power = float(relevance_power)
        self.diversity_lambda = float(diversity_lambda)
        self.eps = float(eps)
        self.candidate_pool_size = int(candidate_pool_size)

        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.nn = NearestNeighbors(metric="cosine", algorithm="auto").fit(self.Ztr_n)

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        n = self.Ztr.shape[0]
        k = min(int(k), n)
        if k <= 0:
            return np.empty((0,), dtype=int)

        pool_k = min(max(self.candidate_pool_size, k), n)

        zq_n = normalize(zq.reshape(1, -1), norm="l2")
        _, pool_idx = self.nn.kneighbors(zq_n, n_neighbors=pool_k)
        pool_idx = pool_idx.reshape(-1).astype(int)

        Zp_n = self.Ztr_n[pool_idx]
        rel = _cosine_relevance(Zp_n, zq, self.relevance_power)
        L = _build_quality_kernel(rel, Zp_n, eps=self.eps)

        loc = _greedy_logdet_subset(
            L=L,
            rel=rel,
            k=k,
            lam=self.diversity_lambda,
            eps=self.eps,
        )
        return pool_idx[loc]


class ClusterObjectiveDPPFeatureRetriever(Retriever):
    """
    Cluster-local candidate-pool retrieval with a determinant-regularized objective:
        sum relevance + lambda * logdet(L_Y)
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        train_labels: np.ndarray,
        metric: str = "cosine",
        relevance_power: float = 1.0,
        diversity_lambda: float = 0.4,
        eps: float = 1e-6,
        candidate_pool_size: int = 64,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.relevance_power = float(relevance_power)
        self.diversity_lambda = float(diversity_lambda)
        self.eps = float(eps)
        self.candidate_pool_size = int(candidate_pool_size)

        self.Ztr_n = normalize(self.Ztr, norm="l2")

    def retrieve_with_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        idx_c = np.where(self.labels == int(cid))[0]
        if idx_c.size == 0:
            return np.empty((0,), dtype=int)

        k = min(int(k), int(idx_c.size))
        if k <= 0:
            return np.empty((0,), dtype=int)

        Zc_n = self.Ztr_n[idx_c]
        rel_full = _cosine_relevance(Zc_n, zq, self.relevance_power)

        # pool_k = min(max(self.candidate_pool_size, k), len(idx_c))
        # top_loc = np.argsort(-rel_full)[:pool_k]
        # pool_idx = idx_c[top_loc]
        # Zp_n = Zc_n[top_loc]
        # rel = rel_full[top_loc]
        rel = _cosine_relevance(Zc_n, zq, self.relevance_power)
        pool_idx = idx_c
        Zp_n = Zc_n

        L = _build_quality_kernel(rel, Zp_n, eps=self.eps)

        loc = _greedy_logdet_subset(
            L=L,
            rel=rel,
            k=k,
            lam=self.diversity_lambda,
            eps=self.eps,
        )
        return pool_idx[loc]


class BoundaryExtraClusterObjectiveDPPRetriever(Retriever):
    """
    Keep the full k shots from the main cluster using cluster-objective DPP.
    If the query is near the boundary, add extra_k shots from the second-closest cluster
    using the same objective-DPP logic. Total budget becomes k + extra_k.
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        train_labels: np.ndarray,
        metric: str = "cosine",
        relevance_power: float = 1.0,
        diversity_lambda: float = 0.4,
        eps: float = 1e-6,
        candidate_pool_size: int = 64,
        extra_k: int = 3,
        boundary_margin: float = 0.08,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.relevance_power = float(relevance_power)
        self.diversity_lambda = float(diversity_lambda)
        self.eps = float(eps)
        self.candidate_pool_size = int(candidate_pool_size)
        self.extra_k = int(extra_k)
        self.boundary_margin = float(boundary_margin)

        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.unique_cids = np.unique(self.labels).astype(int)
        self.centroids = {}
        for cid in self.unique_cids:
            idx = np.where(self.labels == int(cid))[0]
            if idx.size > 0:
                self.centroids[int(cid)] = self.Ztr[idx].mean(axis=0).astype(np.float32)

    def _cluster_distances(self, zq: np.ndarray) -> List[Tuple[int, float]]:
        out = []
        zq = np.asarray(zq, dtype=np.float32).reshape(1, -1)
        for cid in self.unique_cids:
            c = self.centroids[int(cid)].reshape(1, -1)
            if self.metric == "cosine":
                a = normalize(zq, norm="l2")
                b = normalize(c, norm="l2")
                d = float(1.0 - (a @ b.T).reshape(-1)[0])
            else:
                d = float(np.linalg.norm(zq - c))
            out.append((int(cid), d))
        out.sort(key=lambda x: x[1])
        return out

    def _is_boundary(self, d1: float, d2: float) -> bool:
        if d1 <= 1e-12:
            return False
        return (d2 / d1) <= (1.0 + self.boundary_margin)

    def _retrieve_objective_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        idx_c = np.where(self.labels == int(cid))[0]
        if idx_c.size == 0:
            return np.empty((0,), dtype=int)

        k = min(int(k), int(idx_c.size))
        if k <= 0:
            return np.empty((0,), dtype=int)

        Zc_n = self.Ztr_n[idx_c]
        rel_full = _cosine_relevance(Zc_n, zq, self.relevance_power)

        pool_k = min(max(self.candidate_pool_size, k), len(idx_c))
        top_loc = np.argsort(-rel_full)[:pool_k]
        pool_idx = idx_c[top_loc]
        Zp_n = Zc_n[top_loc]
        rel = rel_full[top_loc]

        L = _build_quality_kernel(rel, Zp_n, eps=self.eps)
        loc = _greedy_logdet_subset(
            L=L,
            rel=rel,
            k=k,
            lam=self.diversity_lambda,
            eps=self.eps,
        )
        return pool_idx[loc]

    def retrieve_with_boundary_extra(self, main_cid: int, zq: np.ndarray, k: int) -> Tuple[np.ndarray, int, bool]:
        zq = np.asarray(zq, dtype=np.float32)
        k = int(k)

        main_idx = self._retrieve_objective_from_cluster(int(main_cid), zq, k)
        ranked = self._cluster_distances(zq)

        d_main = None
        for cid, d in ranked:
            if int(cid) == int(main_cid):
                d_main = float(d)
                break

        if d_main is None:
            return main_idx, -1, False

        second_cid = -1
        d_second = None
        for cid, d in ranked:
            if int(cid) != int(main_cid):
                second_cid = int(cid)
                d_second = float(d)
                break

        if second_cid == -1 or d_second is None:
            return main_idx, -1, False

        use_extra = self._is_boundary(d_main, d_second)
        extra_idx = np.empty((0,), dtype=int)
        if use_extra:
            extra_idx = self._retrieve_objective_from_cluster(second_cid, zq, self.extra_k)

        out = []
        seen = set()
        for j in list(main_idx) + list(extra_idx):
            jj = int(j)
            if jj not in seen:
                out.append(jj)
                seen.add(jj)

        return np.asarray(out, dtype=int), int(second_cid), bool(use_extra)


class EnsembleClusterObjectiveDPPRetriever(Retriever):
    """
    Ensemble of cluster_knn_feature and cluster_objective_dpp_feature with:
    - budget split between the two sources
    - exact deduplication by row id
    - near-duplicate filtering in feature space
    - backfilling if filtering removes too many candidates
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        r_cluster_knn: ClusterKNNFeatureRetriever,
        r_cluster_obj_dpp: ClusterObjectiveDPPFeatureRetriever,
        redundancy_metric: str = "cosine",
        max_similarity: float = 0.95,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.r_cluster_knn = r_cluster_knn
        self.r_cluster_obj_dpp = r_cluster_obj_dpp
        self.redundancy_metric = str(redundancy_metric).strip().lower()
        self.max_similarity = float(max_similarity)

    def _too_similar(self, selected: list[int], cand: int) -> bool:
        if not selected:
            return False
        jj = int(cand)
        if self.redundancy_metric == "cosine":
            sims = self.Ztr_n[selected] @ self.Ztr_n[jj]
            return float(np.max(sims)) >= self.max_similarity
        diffs = self.Ztr[selected] - self.Ztr[jj].reshape(1, -1)
        dists = np.linalg.norm(diffs, axis=1)
        return float(np.min(dists)) <= (1.0 - self.max_similarity)

    def _merge_nonredundant(self, groups: list[list[int]], final_k: int) -> np.ndarray:
        out: list[int] = []
        seen = set()

        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                if self._too_similar(out, jj):
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        return np.asarray(out, dtype=int)

    def retrieve_with_cluster(self, cid: int, zq_feat: np.ndarray, k: int) -> np.ndarray:
        k = int(k)
        if k <= 0:
            return np.empty((0,), dtype=int)

        k1 = max(1, k // 2)
        k2 = max(1, k - k1)

        a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, k1).tolist()
        b = self.r_cluster_obj_dpp.retrieve_with_cluster(cid, zq_feat, k2).tolist()

        extra_a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, min(k + 8, max(k1 + 8, k))).tolist()
        extra_b = self.r_cluster_obj_dpp.retrieve_with_cluster(cid, zq_feat, min(k + 8, max(k2 + 8, k))).tolist()

        return self._merge_nonredundant([a, b, extra_a, extra_b], final_k=k)


class BoundaryExtraClusterKNNRetriever(Retriever):
    """
    Keep the full k shots from the main cluster.
    If the query is near the boundary, add extra_k shots from the second-closest cluster.
    Total budget becomes k + extra_k.
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        train_labels: np.ndarray,
        metric: str = "euclidean",
        extra_k: int = 3,
        boundary_margin: float = 0.08,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.extra_k = max(0, int(extra_k))
        self.boundary_margin = max(0.0, float(boundary_margin))

        self.unique_cids = np.unique(self.labels).astype(int)
        self.centroids: Dict[int, np.ndarray] = {}
        self.cluster_nns: Dict[int, NearestNeighbors] = {}
        self.cluster_indices: Dict[int, np.ndarray] = {}

        for cid in self.unique_cids:
            idx = np.where(self.labels == cid)[0]
            self.cluster_indices[int(cid)] = idx
            self.centroids[int(cid)] = self.Ztr[idx].mean(axis=0).astype(np.float32, copy=False)
            self.cluster_nns[int(cid)] = NearestNeighbors(
                metric=self.metric,
                algorithm="auto",
            ).fit(self.Ztr[idx])

    def _distance(self, a: np.ndarray, b: np.ndarray) -> float:
        a = np.asarray(a, dtype=np.float32).reshape(1, -1)
        b = np.asarray(b, dtype=np.float32).reshape(1, -1)
        if self.metric == "cosine":
            a_n = normalize(a, norm="l2")
            b_n = normalize(b, norm="l2")
            return float(1.0 - (a_n @ b_n.T).reshape(-1)[0])
        return float(np.linalg.norm(a - b))

    def _rank_clusters(self, zq: np.ndarray) -> List[Tuple[int, float]]:
        ranked: List[Tuple[int, float]] = []
        for cid in self.unique_cids:
            d = self._distance(zq, self.centroids[int(cid)])
            ranked.append((int(cid), float(d)))
        ranked.sort(key=lambda x: x[1])
        return ranked

    def _is_boundary(self, d_main: float, d_second: float) -> bool:
        if d_main < 1e-12:
            return False
        return ((d_second - d_main) / d_main) <= self.boundary_margin

    def _retrieve_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        idx_c = self.cluster_indices.get(int(cid), np.empty((0,), dtype=int))
        if idx_c.size == 0 or int(k) <= 0:
            return np.empty((0,), dtype=int)
        k = min(int(k), int(idx_c.size))
        nn = self.cluster_nns[int(cid)]
        _, loc = nn.kneighbors(np.asarray(zq, dtype=np.float32).reshape(1, -1), n_neighbors=k)
        return idx_c[loc.reshape(-1)].astype(int)

    def retrieve_with_boundary_extra(self, main_cid: int, zq: np.ndarray, k: int) -> Tuple[np.ndarray, int, bool]:
        zq = np.asarray(zq, dtype=np.float32)
        k = int(k)

        main_idx = self._retrieve_from_cluster(int(main_cid), zq, k)
        if self.extra_k <= 0 or self.unique_cids.size < 2:
            return main_idx, -1, False

        ranked = self._rank_clusters(zq)
        d_main = None
        second_cid = -1
        d_second = None

        for cid, dist in ranked:
            if int(cid) == int(main_cid):
                d_main = float(dist)
                break

        if d_main is None and ranked:
            d_main = float(ranked[0][1])

        for cid, dist in ranked:
            if int(cid) != int(main_cid):
                second_cid = int(cid)
                d_second = float(dist)
                break

        if d_main is None or d_second is None or second_cid == -1:
            return main_idx, -1, False

        use_extra = self._is_boundary(d_main, d_second)
        if not use_extra:
            return main_idx, second_cid, False

        extra_idx = self._retrieve_from_cluster(second_cid, zq, self.extra_k)

        out: List[int] = []
        seen = set()
        for j in list(main_idx) + list(extra_idx):
            jj = int(j)
            if jj not in seen:
                out.append(jj)
                seen.add(jj)

        return np.asarray(out, dtype=int), second_cid, True


class EntropyAllClustersExtraKNNRetriever(Retriever):
    """
    Keep the normal k shots from the main cluster.
    If entropy_norm(main_cluster) > entropy_threshold, add extra_k shots
    from every other cluster using cluster-local KNN.

    Example:
      If there are 5 clusters and extra_k=1, a high-entropy main cluster gets:
      k main-cluster shots + 1 shot from each of the other 4 clusters.
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        train_labels: np.ndarray,
        cluster_entropy: Dict[int, float],
        metric: str = "euclidean",
        extra_k: int = 1,
        entropy_threshold: float = 0.75,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.cluster_entropy = {int(k): float(v) for k, v in cluster_entropy.items()}
        self.metric = str(metric).strip().lower()
        self.extra_k = max(0, int(extra_k))
        self.entropy_threshold = float(entropy_threshold)

        self.unique_cids = np.unique(self.labels).astype(int)
        self.cluster_indices: Dict[int, np.ndarray] = {}
        self.cluster_nns: Dict[int, NearestNeighbors] = {}

        for cid in self.unique_cids:
            cid = int(cid)
            idx = np.where(self.labels == cid)[0]
            self.cluster_indices[cid] = idx
            if idx.size > 0:
                self.cluster_nns[cid] = NearestNeighbors(
                    metric=self.metric,
                    algorithm="auto",
                ).fit(self.Ztr[idx])

    def _retrieve_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        cid = int(cid)
        idx_c = self.cluster_indices.get(cid, np.empty((0,), dtype=int))
        if idx_c.size == 0 or int(k) <= 0:
            return np.empty((0,), dtype=int)

        k = min(int(k), int(idx_c.size))
        nn = self.cluster_nns[cid]
        _, loc = nn.kneighbors(
            np.asarray(zq, dtype=np.float32).reshape(1, -1),
            n_neighbors=k,
        )
        return idx_c[loc.reshape(-1)].astype(int)

    def retrieve_with_entropy_extra(
        self,
        main_cid: int,
        zq: np.ndarray,
        k: int,
    ) -> Tuple[np.ndarray, bool, int, float, str]:
        main_cid = int(main_cid)
        zq = np.asarray(zq, dtype=np.float32)

        main_idx = self._retrieve_from_cluster(main_cid, zq, int(k))
        ent = float(self.cluster_entropy.get(main_cid, 0.0))

        if self.extra_k <= 0 or ent <= self.entropy_threshold or self.unique_cids.size < 2:
            return main_idx, False, 0, ent, ""

        out: List[int] = []
        seen = set()

        for j in list(main_idx):
            jj = int(j)
            if jj not in seen:
                out.append(jj)
                seen.add(jj)

        extra_count = 0
        used_extra_cids: List[int] = []
        for other_cid in self.unique_cids:
            other_cid = int(other_cid)
            if other_cid == main_cid:
                continue

            extra_idx = self._retrieve_from_cluster(other_cid, zq, self.extra_k)
            added_from_this_cluster = False
            for j in list(extra_idx):
                jj = int(j)
                if jj not in seen:
                    out.append(jj)
                    seen.add(jj)
                    extra_count += 1
                    added_from_this_cluster = True
            if added_from_this_cluster:
                used_extra_cids.append(other_cid)

        used_extra_cids_str = " ".join(str(int(c)) for c in used_extra_cids)
        return np.asarray(out, dtype=int), True, int(extra_count), ent, used_extra_cids_str


class EntropyAllClustersExtraAnyRetriever(Retriever):
    """
    Post-process any selected shot list.

    It keeps the already selected shots. If the routed cluster has high entropy,
    it adds extra_k shots from every other cluster. The extra shots can be
    selected with cluster-local KNN or cluster-local DPP.
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        train_labels: np.ndarray,
        cluster_entropy: Dict[int, float],
        metric: str = "euclidean",
        extra_k: int = 1,
        entropy_threshold: float = 0.75,
        mode: str = "knn",
        relevance_power: float = 1.0,
        diversity_lambda: float = 0.4,
        eps: float = 1e-6,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.labels = np.asarray(train_labels, dtype=int)
        self.cluster_entropy = {int(k): float(v) for k, v in cluster_entropy.items()}
        self.metric = str(metric).strip().lower()
        self.extra_k = max(0, int(extra_k))
        self.entropy_threshold = float(entropy_threshold)
        self.mode = str(mode).strip().lower()
        if self.mode not in {"knn", "dpp"}:
            raise ValueError("entropy extra mode must be 'knn' or 'dpp'")
        self.relevance_power = float(relevance_power)
        self.diversity_lambda = float(diversity_lambda)
        self.eps = float(eps)

        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.unique_cids = np.unique(self.labels).astype(int)
        self.cluster_indices: Dict[int, np.ndarray] = {}
        self.cluster_nns: Dict[int, NearestNeighbors] = {}

        for cid in self.unique_cids:
            cid = int(cid)
            idx = np.where(self.labels == cid)[0]
            self.cluster_indices[cid] = idx
            if idx.size > 0:
                self.cluster_nns[cid] = NearestNeighbors(
                    metric=self.metric,
                    algorithm="auto",
                ).fit(self.Ztr[idx])

    def _retrieve_knn_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        cid = int(cid)
        idx_c = self.cluster_indices.get(cid, np.empty((0,), dtype=int))
        if idx_c.size == 0 or int(k) <= 0:
            return np.empty((0,), dtype=int)
        k = min(int(k), int(idx_c.size))
        nn = self.cluster_nns[cid]
        _, loc = nn.kneighbors(
            np.asarray(zq, dtype=np.float32).reshape(1, -1),
            n_neighbors=k,
        )
        return idx_c[loc.reshape(-1)].astype(int)

    def _retrieve_dpp_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        cid = int(cid)
        idx_c = self.cluster_indices.get(cid, np.empty((0,), dtype=int))
        if idx_c.size == 0 or int(k) <= 0:
            return np.empty((0,), dtype=int)
        k = min(int(k), int(idx_c.size))
        Zc_n = self.Ztr_n[idx_c]
        rel = _cosine_relevance(Zc_n, zq, self.relevance_power)
        L = _build_quality_kernel(rel, Zc_n, eps=self.eps)
        loc = _greedy_logdet_subset(
            L=L,
            rel=rel,
            k=k,
            lam=self.diversity_lambda,
            eps=self.eps,
        )
        return idx_c[loc]

    def _retrieve_from_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        if self.mode == "dpp":
            return self._retrieve_dpp_from_cluster(cid, zq, k)
        return self._retrieve_knn_from_cluster(cid, zq, k)

    def add_entropy_extra(
        self,
        base_idx: np.ndarray,
        main_cid: int,
        zq: np.ndarray,
    ) -> Tuple[np.ndarray, bool, int, float, str]:
        main_cid = int(main_cid)
        zq = np.asarray(zq, dtype=np.float32)
        ent = float(self.cluster_entropy.get(main_cid, 0.0))

        base_idx = np.asarray(base_idx, dtype=int).reshape(-1)
        if self.extra_k <= 0 or ent <= self.entropy_threshold or self.unique_cids.size < 2:
            return base_idx, False, 0, ent, ""

        out: List[int] = []
        seen = set()
        for j in list(base_idx):
            jj = int(j)
            if jj not in seen:
                out.append(jj)
                seen.add(jj)

        extra_count = 0
        used_extra_cids: List[int] = []
        for other_cid in self.unique_cids:
            other_cid = int(other_cid)
            if other_cid == main_cid:
                continue
            extra_idx = self._retrieve_from_cluster(other_cid, zq, self.extra_k)
            added_from_this_cluster = False
            for j in list(extra_idx):
                jj = int(j)
                if jj not in seen:
                    out.append(jj)
                    seen.add(jj)
                    extra_count += 1
                    added_from_this_cluster = True
            if added_from_this_cluster:
                used_extra_cids.append(other_cid)

        used_extra_cids_str = " ".join(str(int(c)) for c in used_extra_cids)
        return np.asarray(out, dtype=int), True, int(extra_count), ent, used_extra_cids_str


class ClusterDiversityRetriever(Retriever):
    def __init__(self, Ztr: np.ndarray, train_labels: np.ndarray, metric: str = "euclidean"):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.train_labels = np.asarray(train_labels, dtype=int)
        self.metric = str(metric).strip().lower()
        self.nn_all = NearestNeighbors(metric=self.metric, algorithm="auto").fit(self.Ztr)

    def retrieve_with_cluster(self, cid: int, zq: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.Ztr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)

        pool = np.where(self.train_labels == int(cid))[0]
        if pool.size == 0:
            _, idx = self.nn_all.kneighbors(zq.reshape(1, -1), n_neighbors=k)
            return idx.reshape(-1).astype(int)

        Zp = self.Ztr[pool]
        nn = NearestNeighbors(metric=self.metric, algorithm="auto").fit(Zp)
        _, loc0 = nn.kneighbors(zq.reshape(1, -1), n_neighbors=1)
        picked = [int(pool[int(loc0.reshape(-1)[0])])]

        if k == 1:
            return np.asarray(picked, dtype=int)

        dmin = _pairwise_query_distance(Zp, self.Ztr[picked[0]], self.metric)
        picked_set = set(picked)

        while len(picked) < min(k, pool.size):
            pos = int(np.argmax(dmin))
            j = int(pool[pos])
            if j in picked_set:
                dmin[pos] = -1.0
                continue
            picked.append(j)
            picked_set.add(j)
            dnew = _pairwise_query_distance(Zp, self.Ztr[j], self.metric)
            dmin = np.minimum(dmin, dnew)

        if len(picked) < k:
            want = min(k + 50, self.Ztr.shape[0])
            _, idx_all = self.nn_all.kneighbors(zq.reshape(1, -1), n_neighbors=want)
            for j in idx_all.reshape(-1):
                jj = int(j)
                if jj not in picked_set:
                    picked.append(jj)
                    picked_set.add(jj)
                    if len(picked) >= k:
                        break

        return np.asarray(picked, dtype=int)


class ClusterKNNTextRetriever(Retriever):
    def __init__(self, train_labels: np.ndarray, train_texts: List[str]):
        self.train_labels = np.asarray(train_labels, dtype=int)
        self.space = TextSpace(train_texts)
        self.nn_all = NearestNeighbors(metric="cosine", algorithm="auto").fit(self.space.Ztr)
        self._cluster_nn: Dict[int, NearestNeighbors] = {}
        self._cluster_idx: Dict[int, np.ndarray] = {}

    def _get_cluster_nn(self, cid: int) -> Tuple[NearestNeighbors, np.ndarray]:
        if cid in self._cluster_nn:
            return self._cluster_nn[cid], self._cluster_idx[cid]
        idx = np.where(self.train_labels == int(cid))[0]
        nn = NearestNeighbors(metric="cosine", algorithm="auto").fit(self.space.Ztr[idx])
        self._cluster_nn[cid] = nn
        self._cluster_idx[cid] = idx
        return nn, idx

    def retrieve_with_cluster(self, cid: int, q_text: str, k: int) -> np.ndarray:
        k = min(int(k), self.space.Ztr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)

        zq = self.space.encode_one(q_text)
        picked: List[int] = []
        picked_set = set()

        idx_c = np.where(self.train_labels == int(cid))[0]
        if idx_c.size > 0:
            nn_c, base_idx = self._get_cluster_nn(int(cid))
            k_c = min(k, base_idx.size)
            _, loc = nn_c.kneighbors(zq, n_neighbors=k_c)
            for j in base_idx[loc.reshape(-1)]:
                jj = int(j)
                picked.append(jj)
                picked_set.add(jj)

        if len(picked) < k:
            want = min(k + 50, self.space.Ztr.shape[0])
            _, idx_all = self.nn_all.kneighbors(zq, n_neighbors=want)
            for j in idx_all.reshape(-1):
                jj = int(j)
                if jj not in picked_set:
                    picked.append(jj)
                    picked_set.add(jj)
                    if len(picked) >= k:
                        break

        return np.asarray(picked, dtype=int)


class XGBLeafSpace:
    def __init__(self, model, leaf_tr: np.ndarray):
        self.model = model
        self.leaf_tr = leaf_tr.astype(np.float32, copy=False)
        self.nn = NearestNeighbors(metric="euclidean", algorithm="auto").fit(self.leaf_tr)

    def leaf_vec(self, Z: np.ndarray) -> np.ndarray:
        leaf = self.model.apply(Z)
        leaf = np.asarray(leaf)
        if leaf.ndim == 1:
            leaf = leaf.reshape(-1, 1)
        return leaf.astype(np.float32, copy=False)


def build_xgb_leaf_space(Ztr: np.ndarray, ytr: np.ndarray, seed: int) -> XGBLeafSpace:
    if not _HAS_XGB:
        raise RuntimeError("xgboost not available. Install with: pip install xgboost")

    # XGBoost requires numeric class ids.  This supports string targets such as
    # "yes"/"no", "class_A"/"class_B", etc.
    y = encode_labels_for_internal_use(ytr)
    n_classes = int(np.unique(y).size)

    model = XGBClassifier(
        n_estimators=200,
        max_depth=5,
        learning_rate=0.1,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_lambda=1.0,
        random_state=int(seed),
        n_jobs=4,
        objective=("multi:softprob" if n_classes > 2 else "binary:logistic"),
        eval_metric="mlogloss" if n_classes > 2 else "logloss",
    )
    model.fit(Ztr, y)

    leaf_tr = np.asarray(model.apply(Ztr))
    if leaf_tr.ndim == 1:
        leaf_tr = leaf_tr.reshape(-1, 1)
    return XGBLeafSpace(model=model, leaf_tr=leaf_tr)


class XGBLeafKNNRetriever(Retriever):
    def __init__(self, space: XGBLeafSpace):
        self.space = space

    def retrieve(self, i: int, zq: np.ndarray, k: int) -> np.ndarray:
        k = min(int(k), self.space.leaf_tr.shape[0])
        if k <= 0:
            return np.empty((0,), dtype=int)
        leaf = self.space.leaf_vec(zq.reshape(1, -1))
        _, idx = self.space.nn.kneighbors(leaf, n_neighbors=k)
        return idx.reshape(-1).astype(int)


class EnsembleClusterXGBRetriever(Retriever):
    def __init__(self, r_cluster: ClusterKNNFeatureRetriever, r_xgb: XGBLeafKNNRetriever):
        self.r_cluster = r_cluster
        self.r_xgb = r_xgb

    def retrieve_with_cluster(self, cid: int, zq_feat: np.ndarray, k: int) -> np.ndarray:
        k = int(k)
        if k <= 0:
            return np.empty((0,), dtype=int)
        k1 = max(1, k // 2)
        k2 = max(1, k - k1)
        a = self.r_cluster.retrieve_with_cluster(cid, zq_feat, k1).tolist()
        b = self.r_xgb.retrieve(0, zq_feat, k2).tolist()
        out: List[int] = []
        seen = set()
        for j in a + b:
            jj = int(j)
            if jj not in seen:
                out.append(jj)
                seen.add(jj)
            if len(out) >= k:
                break
        return np.asarray(out, dtype=int)


class EnsembleClusterDPPRetriever(Retriever):
    """
    Ensemble of cluster_knn_feature and cluster_dpp_feature with:
    - budget split between the two sources
    - exact deduplication by row id
    - near-duplicate filtering in feature space
    - backfilling if filtering removes too many candidates
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        r_cluster_knn: ClusterKNNFeatureRetriever,
        r_cluster_dpp: ClusterDPPFeatureRetriever,
        redundancy_metric: str = "cosine",
        max_similarity: float = 0.95,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.r_cluster_knn = r_cluster_knn
        self.r_cluster_dpp = r_cluster_dpp
        self.redundancy_metric = str(redundancy_metric).strip().lower()
        self.max_similarity = float(max_similarity)

    def _too_similar(self, selected: list[int], cand: int) -> bool:
        if not selected:
            return False
        jj = int(cand)
        if self.redundancy_metric == "cosine":
            sims = self.Ztr_n[selected] @ self.Ztr_n[jj]
            return float(np.max(sims)) >= self.max_similarity
        diffs = self.Ztr[selected] - self.Ztr[jj].reshape(1, -1)
        dists = np.linalg.norm(diffs, axis=1)
        return float(np.min(dists)) <= (1.0 - self.max_similarity)

    def _merge_nonredundant(self, groups: list[list[int]], final_k: int) -> np.ndarray:
        out: list[int] = []
        seen = set()

        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                if self._too_similar(out, jj):
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        # backfill with exact dedup only if redundancy filtering was too strict
        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        return np.asarray(out, dtype=int)

    def retrieve_with_cluster(self, cid: int, zq_feat: np.ndarray, k: int) -> np.ndarray:
        k = int(k)
        if k <= 0:
            return np.empty((0,), dtype=int)

        k1 = max(1, k // 2)
        k2 = max(1, k - k1)

        a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, k1).tolist()
        b = self.r_cluster_dpp.retrieve_with_cluster(cid, zq_feat, k2).tolist()

        # also ask for a little extra for backfill when redundancy filtering is active
        extra_a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, min(k + 8, max(k1 + 8, k))).tolist()
        extra_b = self.r_cluster_dpp.retrieve_with_cluster(cid, zq_feat, min(k + 8, max(k2 + 8, k))).tolist()

        return self._merge_nonredundant([a, b, extra_a, extra_b], final_k=k)


class EnsembleClusterGlobalDPPRetriever(Retriever):
    """
    Ensemble of cluster_knn_feature and global dpp_feature with:
    - budget split between the two sources
    - exact deduplication by row id
    - near-duplicate filtering in feature space
    - backfilling if filtering removes too many candidates
    """
    def __init__(
        self,
        Ztr: np.ndarray,
        r_cluster_knn: ClusterKNNFeatureRetriever,
        r_dpp: DPPFeatureRetriever,
        redundancy_metric: str = "cosine",
        max_similarity: float = 0.95,
    ):
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.Ztr_n = normalize(self.Ztr, norm="l2")
        self.r_cluster_knn = r_cluster_knn
        self.r_dpp = r_dpp
        self.redundancy_metric = str(redundancy_metric).strip().lower()
        self.max_similarity = float(max_similarity)

    def _too_similar(self, selected: list[int], cand: int) -> bool:
        if not selected:
            return False
        jj = int(cand)
        if self.redundancy_metric == "cosine":
            sims = self.Ztr_n[selected] @ self.Ztr_n[jj]
            return float(np.max(sims)) >= self.max_similarity
        diffs = self.Ztr[selected] - self.Ztr[jj].reshape(1, -1)
        dists = np.linalg.norm(diffs, axis=1)
        return float(np.min(dists)) <= (1.0 - self.max_similarity)

    def _merge_nonredundant(self, groups: list[list[int]], final_k: int) -> np.ndarray:
        out: list[int] = []
        seen = set()

        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                if self._too_similar(out, jj):
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        for group in groups:
            for j in group:
                jj = int(j)
                if jj in seen:
                    continue
                out.append(jj)
                seen.add(jj)
                if len(out) >= final_k:
                    return np.asarray(out, dtype=int)

        return np.asarray(out, dtype=int)

    def retrieve_with_cluster(self, cid: int, zq_feat: np.ndarray, k: int) -> np.ndarray:
        k = int(k)
        if k <= 0:
            return np.empty((0,), dtype=int)

        k1 = max(1, k // 2)
        k2 = max(1, k - k1)

        a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, k1).tolist()
        b = self.r_dpp.retrieve(0, zq_feat, k2).tolist()

        extra_a = self.r_cluster_knn.retrieve_with_cluster(cid, zq_feat, min(k + 8, max(k1 + 8, k))).tolist()
        extra_b = self.r_dpp.retrieve(0, zq_feat, min(k + 8, max(k2 + 8, k))).tolist()

        return self._merge_nonredundant([a, b, extra_a, extra_b], final_k=k)


class ClusterRouter:
    def __init__(self, *, model, Ztr: np.ndarray, train_labels: np.ndarray, mixed_tr: np.ndarray, cat_start: int, metric: str = "euclidean"):
        self.model = model
        self.Ztr = np.asarray(Ztr, dtype=np.float32)
        self.train_labels = np.asarray(train_labels, dtype=int)
        self.mixed_tr = np.asarray(mixed_tr, dtype=np.float32)
        self.cat_start = int(cat_start)
        self.metric = str(metric).strip().lower()

        uniq = np.unique(self.train_labels)
        self._centroid_ids = uniq
        self._centroids = np.vstack([self.Ztr[self.train_labels == c].mean(axis=0) for c in uniq])
        self._nn_label = NearestNeighbors(n_neighbors=1, metric=self.metric).fit(self.Ztr)

    def predict(self, Zq: np.ndarray, mixed_q: np.ndarray) -> np.ndarray:
        Zq = np.asarray(Zq, dtype=np.float32)
        mixed_q = np.asarray(mixed_q, dtype=np.float32)

        if hasattr(self.model, "predict"):
            if self.model.__class__.__name__.lower().startswith("kprototypes"):
                cat_idx = list(range(self.cat_start, mixed_q.shape[1]))
                return np.asarray(self.model.predict(mixed_q, categorical=cat_idx), dtype=int)
            return np.asarray(self.model.predict(Zq), dtype=int)

        if self.model.__class__.__name__.lower().startswith("hdbscan"):
            try:
                from hdbscan import approximate_predict  # type: ignore
                labels, _strength = approximate_predict(self.model, Zq)
                return np.asarray(labels, dtype=int)
            except Exception:
                _, idx = self._nn_label.kneighbors(Zq, n_neighbors=1)
                return self.train_labels[idx.reshape(-1)]

        loc = pairwise_distances_argmin(Zq, self._centroids, metric=self.metric)
        return self._centroid_ids[loc].astype(int)


def write_shotmap_csv(out_csv: str, rows: List[Dict[str, object]]) -> None:
    Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out_csv, index=False)


def write_overhead_csv(out_csv: str, row: Dict[str, object]) -> None:
    """Write per-shotmap overhead and also maintain one merged timing file.

    For every successful (dataset, retrieval, seed) run, this writes:
      1) <shotmap_stem>__overhead.csv
      2) time.csv in the same output folder

    time.csv is updated incrementally. If the same dataset/retrieval/seed is
    rerun, the old row is replaced by the newest row instead of duplicated.
    """
    out_path = Path(out_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    row_for_file = dict(row)
    row_for_file["overhead_csv"] = str(out_path)

    pd.DataFrame([row_for_file]).to_csv(out_path, index=False)

    time_csv = out_path.parent / "time.csv"
    new_df = pd.DataFrame([row_for_file])

    if time_csv.exists():
        try:
            old_df = pd.read_csv(time_csv)
            merged = pd.concat([old_df, new_df], ignore_index=True)
        except Exception:
            merged = new_df
    else:
        merged = new_df

    # Replace old timing rows for the same run.
    key_cols = [c for c in ["dataset", "input_type", "retrieval", "seed"] if c in merged.columns]
    if key_cols:
        merged = merged.drop_duplicates(subset=key_cols, keep="last")

    sort_cols = [c for c in ["dataset", "input_type", "retrieval", "seed"] if c in merged.columns]
    if sort_cols:
        merged = merged.sort_values(sort_cols).reset_index(drop=True)

    merged.to_csv(time_csv, index=False)


def _dataset_has_required_files(ds_dir: Path, train_plus_val: bool) -> bool:
    req = [
        ds_dir / "N_train.npy",
        ds_dir / "C_train.npy",
        ds_dir / "y_train.npy",
        ds_dir / "N_test.npy",
        ds_dir / "C_test.npy",
    ]
    if train_plus_val:
        req += [
            ds_dir / "N_val.npy",
            ds_dir / "C_val.npy",
            ds_dir / "y_val.npy",
        ]
    return all(p.exists() for p in req)


def _to_2d_float32(df: pd.DataFrame) -> np.ndarray:
    if df.shape[1] == 0:
        return np.empty((len(df), 0), dtype=np.float32)
    return df.to_numpy(dtype=np.float32, copy=True)


def _to_2d_object(df: pd.DataFrame) -> np.ndarray:
    if df.shape[1] == 0:
        return np.empty((len(df), 0), dtype=object)
    return df.astype(str).to_numpy(dtype=object, copy=True)


def load_csv_as_splits(
    csv_path: Path,
    *,
    target_col: str,
    seed: int,
    test_size: float,
    val_size: float,
    stratify: bool,
    csv_sep: str,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, Optional[np.ndarray], Optional[np.ndarray], Optional[np.ndarray]]:
    # df = pd.read_csv(csv_path, sep=csv_sep)
    # if target_col not in df.columns:
    #     raise ValueError(f"Target column '{target_col}' not found. Available columns: {list(df.columns)}")
    #
    # y = df[target_col].to_numpy()
    # X = df.drop(columns=[target_col])
    df = pd.read_csv(csv_path, sep=csv_sep)

    target_col = str(target_col).strip()

    if target_col.lower() in {"last", "__last__", "last_column", "-1"}:
        target_col = df.columns[-1]
        print(f"[csv] using last column as target: {target_col}")

    if target_col not in df.columns:
        raise ValueError(
            f"Target column '{target_col}' not found. Available columns: {list(df.columns)}"
        )

    # Missing target labels cannot be used for supervised difficulty/allocation.
    # Keep string labels, but remove rows where the target itself is NaN/empty.
    before_rows = len(df)
    target_s = df[target_col]
    valid_target = target_s.notna() & (target_s.astype("string").str.strip() != "")
    dropped_rows = int((~valid_target).sum())
    if dropped_rows > 0:
        print(f"[csv] dropped {dropped_rows} rows with missing target in column: {target_col}")
        df = df.loc[valid_target].reset_index(drop=True)

    if len(df) == 0:
        raise SkipDataset(f"No rows left after dropping missing target values from: {target_col}")

    # y = df[target_col].astype("string").astype(str).to_numpy()
    # X = df.drop(columns=[target_col])
    y = df[target_col].astype("string").astype(str).to_numpy()

    drop_feature_cols = [
        target_col,
        "SAMPLE_ID",
        "PATIENT_ID",
    ]

    existing_drop_cols = [
        col for col in drop_feature_cols
        if col in df.columns
    ]

    X = df.drop(columns=existing_drop_cols)

    print(f"[csv] dropped non-feature columns: {existing_drop_cols}")
    print(f"[csv] usable feature count: {X.shape[1]}")

    num_cols = X.select_dtypes(include=[np.number, "bool"]).columns.tolist()
    cat_cols = [c for c in X.columns if c not in num_cols]

    X_num = X[num_cols].copy()
    X_cat = X[cat_cols].copy()

    idx = np.arange(len(df))

    # Stratification fails when any class has fewer than 2 samples.
    # Use it only when every class can appear in both train/test.
    y_counts = pd.Series(y).value_counts(dropna=False)
    can_stratify = bool(stratify) and len(y_counts) > 1 and int(y_counts.min()) >= 2
    stratify_y = y if can_stratify else None
    if stratify and not can_stratify:
        print("[csv] stratify disabled because at least one target class has fewer than 2 rows")

    idx_train, idx_test = train_test_split(
        idx,
        test_size=float(test_size),
        random_state=int(seed),
        stratify=stratify_y,
    )

    idx_val = None
    if float(val_size) > 0.0:
        stratify_train_y = None
        if stratify_y is not None:
            train_counts = pd.Series(y[idx_train]).value_counts(dropna=False)
            if len(train_counts) > 1 and int(train_counts.min()) >= 2:
                stratify_train_y = y[idx_train]
            else:
                print("[csv] validation stratify disabled because at least one train class has fewer than 2 rows")

        val_relative = float(val_size) / max(1e-12, 1.0 - float(test_size))
        idx_train, idx_val = train_test_split(
            idx_train,
            test_size=val_relative,
            random_state=int(seed),
            stratify=stratify_train_y,
        )

    N_tr = _to_2d_float32(X_num.iloc[idx_train])
    C_tr = _to_2d_object(X_cat.iloc[idx_train])
    y_tr = np.asarray(y[idx_train])

    N_te = _to_2d_float32(X_num.iloc[idx_test])
    C_te = _to_2d_object(X_cat.iloc[idx_test])
    y_te = np.asarray(y[idx_test])

    N_va = C_va = y_va = None
    if idx_val is not None:
        N_va = _to_2d_float32(X_num.iloc[idx_val])
        C_va = _to_2d_object(X_cat.iloc[idx_val])
        y_va = np.asarray(y[idx_val])

    return N_tr, C_tr, y_tr, N_te, C_te, y_te, N_va, C_va, y_va


def run_one_csv(
    *,
    csv_path: Path,
    target_col: str,
    csv_sep: str,
    test_size: float,
    val_size: float,
    stratify: bool,
    retrieval: str,
    k_candidates: Optional[List[int]],
    max_k_cap: int,
    min_k: int,
    seed: int,
    train_plus_val: bool,
    out_csv: Path,
    cluster_space: str,
    embedding_model: str,
    embedding_batch_size: int,
    embedding_device: Optional[str],
    knn_metric: str,
    agglomerative_metric: str,
    objective_dpp_lambda: float,
    objective_dpp_pool_size: int,
    objective_dpp_eps: float,
    objective_dpp_relevance_power: float,
    boundary_extra_k: int,
    boundary_margin: float,
    entropy_extra_k: int,
    entropy_threshold: float,
    apply_entropy_extra_all: bool,
    entropy_extra_mode: str,
) -> None:
    set_seed(int(seed))
    t_total0 = time.perf_counter()

    t_load0 = time.perf_counter()
    N_tr, C_tr, y_tr, N_te, C_te, y_te, N_va, C_va, y_va = load_csv_as_splits(
        csv_path,
        target_col=target_col,
        seed=int(seed),
        test_size=float(test_size),
        val_size=float(val_size),
        stratify=bool(stratify),
        csv_sep=csv_sep,
    )
    load_seconds = time.perf_counter() - t_load0

    y_for_count = np.concatenate([y_tr, y_te], axis=0)
    try:
        n_classes = int(np.unique(y_for_count).size)
    except Exception:
        n_classes = int(pd.unique(pd.Series(y_for_count).astype("string")).size)
    if n_classes > 40:
        raise SkipDataset(f"n_classes={n_classes} > 40")

    if train_plus_val and y_va is None:
        raise ValueError("--train-plus-val requires --val-size > 0 for CSV input.")

    t_pre0 = time.perf_counter()
    pack = build_encoded_features(
        N_tr, C_tr, y_tr,
        N_te, C_te, y_te,
        include_val=bool(train_plus_val),
        N_val=N_va,
        C_val_obj=C_va,
        y_val=y_va,
    )

    Ztr, ytr = pack.Ztr, pack.ytr
    ytr_internal = encode_labels_for_internal_use(ytr)
    Zte = pack.Zte
    preprocessing_seconds = time.perf_counter() - t_pre0

    t_text0 = time.perf_counter()
    if train_plus_val:
        assert N_va is not None and C_va is not None
        train_texts = rows_to_text(np.concatenate([N_tr, N_va], axis=0), np.concatenate([C_tr, C_va], axis=0))
    else:
        train_texts = rows_to_text(N_tr, C_tr)
    test_texts = rows_to_text(N_te, C_te)
    text_seconds = time.perf_counter() - t_text0

    t_cluster_space0 = time.perf_counter()
    cluster_space = str(cluster_space).strip().lower()
    if cluster_space == "feature":
        cluster_Ztr = Ztr
        cluster_Zte = Zte
        cluster_cat_frac = pack.cat_frac
        cluster_mixed_tr = pack.mixed_tr
        cluster_mixed_te = pack.mixed_te
    elif cluster_space == "embedding":
        cluster_Ztr, cluster_Zte = build_cluster_space_features(
            train_texts,
            test_texts,
            cluster_space=cluster_space,
            embedding_model=embedding_model,
            embedding_batch_size=int(embedding_batch_size),
            embedding_device=embedding_device,
        )
        cluster_cat_frac = 0.0
        cluster_mixed_tr = cluster_Ztr
        cluster_mixed_te = cluster_Zte
    else:
        raise ValueError(f"Unknown --cluster-space: {cluster_space}. Use 'feature' or 'embedding'.")

    cluster_space_seconds = time.perf_counter() - t_cluster_space0

    cat_start = int(N_tr.shape[1])
    cat_idx = list(range(cat_start, pack.mixed_tr.shape[1]))

    t_cluster0 = time.perf_counter()
    fit = fit_auto_clusterer(
        Z_train=cluster_Ztr,
        y_train=ytr_internal,
        cat_frac=cluster_cat_frac,
        seed=int(seed),
        k_candidates=k_candidates,
        mixed_for_kprototypes=(pack.mixed_tr if cluster_space == "feature" else None),
        categorical_indices_for_kprototypes=(cat_idx if cluster_space == "feature" else None),
        agglomerative_metric=agglomerative_metric,
        w_sil=0.60,
        w_purity=0.25,
        w_balance=0.15,
        tiny_penalty_weight=0.20,
        tiny_cluster_min_size=3,
    )
    clustering_seconds = time.perf_counter() - t_cluster0

    dataset_name = csv_path.stem
    print(
        f"[{dataset_name}] [cluster] space={cluster_space} type={fit.clusterer_name} "
        f"k={fit.best_k} score={fit.best_score:.4f} "
        f"sil={fit.best_silhouette:.4f} purity={fit.best_purity:.4f} "
        f"balance={fit.best_balance:.4f}"
    )

    t_alloc0 = time.perf_counter()
    t_alloc0 = time.perf_counter()
    router = ClusterRouter(
        model=fit.model,
        Ztr=cluster_Ztr,
        train_labels=fit.train_labels,
        mixed_tr=cluster_mixed_tr,
        cat_start=(cat_start if cluster_space == "feature" else 0),
        metric=knn_metric,
    )

    D = int(Ztr.shape[1])
    teacher_labels = ytr
    cluster_k_table, fallback_k = build_cluster_k_table_safe(
        y_true=[str(x) for x in ytr],
        y_teacher=[str(x) for x in teacher_labels],
        cluster_ids=fit.train_labels.tolist(),
        D=D,
        min_k=int(min_k),
        max_k_cap=int(max_k_cap),
    )

    cluster_stats_for_entropy = compute_cluster_difficulty(
        y_true=[str(x) for x in ytr],
        y_teacher=[str(x) for x in teacher_labels],
        cluster_ids=fit.train_labels.tolist(),
    )
    cluster_entropy_table = {
        int(cid): float(stats.entropy_norm)
        for cid, stats in cluster_stats_for_entropy.items()
    }
    allocation_seconds = time.perf_counter() - t_alloc0

    t_retriever_setup0 = time.perf_counter()
    retrieval = retrieval.lower().strip()
    r_random = RandomRetriever(n_train=Ztr.shape[0], seed=int(seed))
    r_knn = KNNFeatureRetriever(Ztr, metric=knn_metric)
    r_dpp = DPPFeatureRetriever(Ztr, metric=knn_metric)
    r_cluster_knn = ClusterKNNFeatureRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_boundary_extra_cluster_knn = BoundaryExtraClusterKNNRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        extra_k=boundary_extra_k,
        boundary_margin=boundary_margin,
    )
    r_entropy_all_clusters_extra_knn = EntropyAllClustersExtraKNNRetriever(
        Ztr,
        fit.train_labels,
        cluster_entropy=cluster_entropy_table,
        metric=knn_metric,
        extra_k=entropy_extra_k,
        entropy_threshold=entropy_threshold,
    )
    r_entropy_extra_any = EntropyAllClustersExtraAnyRetriever(
        Ztr,
        fit.train_labels,
        cluster_entropy=cluster_entropy_table,
        metric=knn_metric,
        extra_k=entropy_extra_k,
        entropy_threshold=entropy_threshold,
        mode=entropy_extra_mode,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
    )
    r_cluster_dpp = ClusterDPPFeatureRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_objective_dpp = ObjectiveDPPFeatureRetriever(
        Ztr,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
    )
    r_cluster_objective_dpp = ClusterObjectiveDPPFeatureRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
    )
    r_boundary_extra_cluster_objective_dpp = BoundaryExtraClusterObjectiveDPPRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
        extra_k=boundary_extra_k,
        boundary_margin=boundary_margin,
    )
    r_ens_cluster_objective_dpp = EnsembleClusterObjectiveDPPRetriever(
        Ztr, r_cluster_knn, r_cluster_objective_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_ens_cluster_dpp = EnsembleClusterDPPRetriever(
        Ztr, r_cluster_knn, r_cluster_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_ens_global_cluster_dpp = EnsembleClusterGlobalDPPRetriever(
        Ztr, r_cluster_knn, r_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_cluster_pool = ClusterPoolRetriever(fit.train_labels, seed=int(seed))
    r_cluster_div = ClusterDiversityRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_text = ClusterKNNTextRetriever(fit.train_labels, train_texts)

    r_xgb = None
    r_ens = None
    if retrieval in {"xgb_leaf_knn", "ensemble_cluster_xgb"}:
        xgb_space = build_xgb_leaf_space(Ztr, ytr, seed=int(seed))
        r_xgb = XGBLeafKNNRetriever(xgb_space)
        if retrieval == "ensemble_cluster_xgb":
            r_ens = EnsembleClusterXGBRetriever(r_cluster_knn, r_xgb)
    retriever_setup_seconds = time.perf_counter() - t_retriever_setup0

    t_routing0 = time.perf_counter()
    test_cids = router.predict(cluster_Zte, cluster_mixed_te).astype(int)
    routing_seconds = time.perf_counter() - t_routing0

    t_retrieval0 = time.perf_counter()
    rows: List[Dict[str, object]] = []
    for i in range(Zte.shape[0]):
        cid = int(test_cids[i])
        k_row = shots_for_cluster_safe(cid, cluster_k_table, fallback_k=fallback_k)
        k_row = max(int(min_k), int(k_row))
        k_row = min(int(max_k_cap), int(k_row))
        second_cluster_id = -1
        boundary_used = False
        entropy_extra_used = False
        cluster_entropy_value = float(cluster_entropy_table.get(cid, 0.0))
        entropy_extra_cluster_ids = ""
        k_extra_used = 0

        if retrieval == "random":
            idx = r_random.retrieve(i, Zte[i], k_row)
        elif retrieval == "knn_numcat":
            idx = r_knn.retrieve(i, Zte[i], k_row)
        elif retrieval == "dpp_feature":
            idx = r_dpp.retrieve(i, Zte[i], k_row)
        elif retrieval == "objective_dpp_feature":
            idx = r_objective_dpp.retrieve(i, Zte[i], k_row)
        elif retrieval == "cluster":
            idx = r_cluster_pool.retrieve_with_cluster(cid, k_row)
        elif retrieval == "cluster_diversity":
            idx = r_cluster_div.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_knn_feature":
            idx = r_cluster_knn.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "boundary_extra_cluster_knn":
            idx, second_cluster_id, boundary_used = r_boundary_extra_cluster_knn.retrieve_with_boundary_extra(cid, Zte[i], k_row)
            k_extra_used = boundary_extra_k if boundary_used else 0
        elif retrieval == "entropy_all_clusters_extra_knn":
            idx, entropy_extra_used, k_extra_used, cluster_entropy_value, entropy_extra_cluster_ids = (
                r_entropy_all_clusters_extra_knn.retrieve_with_entropy_extra(cid, Zte[i], k_row)
            )
        elif retrieval == "cluster_dpp_feature":
            idx = r_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_objective_dpp_feature":
            idx = r_cluster_objective_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "boundary_extra_cluster_objective_dpp_feature":
            idx, second_cluster_id, boundary_used = r_boundary_extra_cluster_objective_dpp.retrieve_with_boundary_extra(cid, Zte[i], k_row)
            k_extra_used = boundary_extra_k if boundary_used else 0
        elif retrieval == "ensemble_cluster_dpp":
            idx = r_ens_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "ensemble_cluster_objective_dpp":
            idx = r_ens_cluster_objective_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "ensemble_global_cluster_dpp":
            idx = r_ens_global_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_knn_text":
            idx = r_text.retrieve_with_cluster(cid, test_texts[i], k_row)
        elif retrieval == "xgb_leaf_knn":
            assert r_xgb is not None
            idx = r_xgb.retrieve(i, Zte[i], k_row)
        elif retrieval == "ensemble_cluster_xgb":
            assert r_ens is not None
            idx = r_ens.retrieve_with_cluster(cid, Zte[i], k_row)
        else:
            raise ValueError(f"Unknown retrieval: {retrieval}")

        if bool(apply_entropy_extra_all) and retrieval != "entropy_all_clusters_extra_knn":
            idx, entropy_extra_used, k_extra_used, cluster_entropy_value, entropy_extra_cluster_ids = (
                r_entropy_extra_any.add_entropy_extra(idx, cid, Zte[i])
            )

        rows.append({
            "dataset": dataset_name,
            "test_row_id": int(i),
            "cluster_id": int(cid),
            "second_cluster_id": int(second_cluster_id),
            "boundary_used": int(boundary_used),
            "entropy_extra_used": int(entropy_extra_used),
            "cluster_entropy": float(cluster_entropy_value),
            "entropy_extra_cluster_ids": entropy_extra_cluster_ids,
            "k_row": int(k_row),
            "k_extra": int(k_extra_used),
            "k_total": int(len(idx)),
            "shot_row_ids": " ".join(str(int(j)) for j in idx.tolist()),
        })

    retrieval_seconds = time.perf_counter() - t_retrieval0

    t_write0 = time.perf_counter()
    write_shotmap_csv(str(out_csv), rows)
    write_seconds = time.perf_counter() - t_write0
    total_seconds = time.perf_counter() - t_total0
    overhead_csv = out_csv.with_name(out_csv.stem + "__overhead.csv")
    write_overhead_csv(str(overhead_csv), {
        "dataset": dataset_name,
        "input_type": "csv",
        "retrieval": retrieval,
        "seed": int(seed),
        "n_train": int(Ztr.shape[0]),
        "n_test": int(Zte.shape[0]),
        "n_features_encoded": int(Ztr.shape[1]),
        "cluster_space": cluster_space,
        "clusterer": fit.clusterer_name,
        "best_k": int(fit.best_k),
        "best_score": float(fit.best_score),
        "best_silhouette": float(fit.best_silhouette),
        "best_purity": float(fit.best_purity),
        "best_balance": float(fit.best_balance),
        "load_seconds": float(load_seconds),
        "preprocessing_seconds": float(preprocessing_seconds),
        "text_seconds": float(text_seconds),
        "cluster_space_seconds": float(cluster_space_seconds),
        "clustering_seconds": float(clustering_seconds),
        "allocation_seconds": float(allocation_seconds),
        "retriever_setup_seconds": float(retriever_setup_seconds),
        "routing_seconds": float(routing_seconds),
        "retrieval_seconds": float(retrieval_seconds),
        "write_seconds": float(write_seconds),
        "total_seconds": float(total_seconds),
        "avg_retrieval_seconds_per_test_row": float(retrieval_seconds / max(1, int(Zte.shape[0]))),
        "avg_total_seconds_per_test_row": float(total_seconds / max(1, int(Zte.shape[0]))),
    })
    print(f"[{dataset_name}] [ok] wrote: {out_csv}")
    print(f"[{dataset_name}] [overhead] clustering={clustering_seconds:.4f}s total={total_seconds:.4f}s wrote: {overhead_csv}")


def run_one_dataset(
    *,
    dataset_dir: Path,
    retrieval: str,
    k_candidates: Optional[List[int]],
    max_k_cap: int,
    min_k: int,
    seed: int,
    train_plus_val: bool,
    out_csv: Path,
    cluster_space: str,
    embedding_model: str,
    embedding_batch_size: int,
    embedding_device: Optional[str],
    knn_metric: str,
    agglomerative_metric: str,
    objective_dpp_lambda: float,
    objective_dpp_pool_size: int,
    objective_dpp_eps: float,
    objective_dpp_relevance_power: float,
    boundary_extra_k: int,
    boundary_margin: float,
    entropy_extra_k: int,
    entropy_threshold: float,
    apply_entropy_extra_all: bool,
    entropy_extra_mode: str,
) -> None:
    set_seed(int(seed))
    t_total0 = time.perf_counter()

    t_load0 = time.perf_counter()
    d = str(dataset_dir)

    N_tr = _load_npy(_require(os.path.join(d, "N_train.npy")), allow_pickle=False)
    C_tr = _load_npy(_require(os.path.join(d, "C_train.npy")), allow_pickle=True)
    y_tr = _load_npy(_require(os.path.join(d, "y_train.npy")), allow_pickle=True).reshape(-1)

    N_te = _load_npy(_require(os.path.join(d, "N_test.npy")), allow_pickle=False)
    C_te = _load_npy(_require(os.path.join(d, "C_test.npy")), allow_pickle=True)

    y_te = None
    y_path = os.path.join(d, "y_test.npy")
    if os.path.exists(y_path):
        y_te = _load_npy(y_path, allow_pickle=True).reshape(-1)
    load_seconds = time.perf_counter() - t_load0

    y_for_count = y_tr if (y_te is None) else np.concatenate([y_tr, y_te], axis=0)

    try:
        n_classes = int(np.unique(y_for_count).size)
    except Exception:
        n_classes = int(pd.unique(pd.Series(y_for_count).astype("string")).size)

    if n_classes > 40:
        raise SkipDataset(f"n_classes={n_classes} > 40")

    N_va = C_va = y_va = None
    if train_plus_val:
        N_va = _load_npy(_require(os.path.join(d, "N_val.npy")), allow_pickle=False)
        C_va = _load_npy(_require(os.path.join(d, "C_val.npy")), allow_pickle=True)
        y_va = _load_npy(_require(os.path.join(d, "y_val.npy")), allow_pickle=True).reshape(-1)

    t_pre0 = time.perf_counter()
    pack = build_encoded_features(
        N_tr, C_tr, y_tr,
        N_te, C_te, y_te,
        include_val=bool(train_plus_val),
        N_val=N_va,
        C_val_obj=C_va,
        y_val=y_va,
    )

    Ztr, ytr = pack.Ztr, pack.ytr
    ytr_internal = encode_labels_for_internal_use(ytr)
    Zte = pack.Zte
    preprocessing_seconds = time.perf_counter() - t_pre0

    t_text0 = time.perf_counter()
    if train_plus_val:
        assert N_va is not None and C_va is not None
        train_texts = rows_to_text(np.concatenate([N_tr, N_va], axis=0), np.concatenate([C_tr, C_va], axis=0))
    else:
        train_texts = rows_to_text(N_tr, C_tr)

    test_texts = rows_to_text(N_te, C_te)
    text_seconds = time.perf_counter() - t_text0

    t_cluster_space0 = time.perf_counter()
    cluster_space = str(cluster_space).strip().lower()
    if cluster_space == "feature":
        cluster_Ztr = Ztr
        cluster_Zte = Zte
        cluster_cat_frac = pack.cat_frac
        cluster_mixed_tr = pack.mixed_tr
        cluster_mixed_te = pack.mixed_te
    elif cluster_space == "embedding":
        cluster_Ztr, cluster_Zte = build_cluster_space_features(
            train_texts,
            test_texts,
            cluster_space=cluster_space,
            embedding_model=embedding_model,
            embedding_batch_size=int(embedding_batch_size),
            embedding_device=embedding_device,
        )
        cluster_cat_frac = 0.0
        cluster_mixed_tr = cluster_Ztr
        cluster_mixed_te = cluster_Zte
    else:
        raise ValueError(f"Unknown --cluster-space: {cluster_space}. Use 'feature' or 'embedding'.")

    cluster_space_seconds = time.perf_counter() - t_cluster_space0

    cat_start = int(N_tr.shape[1])
    cat_idx = list(range(cat_start, pack.mixed_tr.shape[1]))

    t_cluster0 = time.perf_counter()
    fit = fit_auto_clusterer(
        Z_train=cluster_Ztr,
        y_train=ytr_internal,
        cat_frac=cluster_cat_frac,
        seed=int(seed),
        k_candidates=k_candidates,
        mixed_for_kprototypes=(pack.mixed_tr if cluster_space == "feature" else None),
        categorical_indices_for_kprototypes=(cat_idx if cluster_space == "feature" else None),
        agglomerative_metric=agglomerative_metric,
        w_sil=0.60,
        w_purity=0.25,
        w_balance=0.15,
        tiny_penalty_weight=0.20,
        tiny_cluster_min_size=3,
    )
    clustering_seconds = time.perf_counter() - t_cluster0

    print(
        f"[{dataset_dir.name}] [cluster] space={cluster_space} type={fit.clusterer_name} "
        f"k={fit.best_k} score={fit.best_score:.4f} "
        f"sil={fit.best_silhouette:.4f} purity={fit.best_purity:.4f} "
        f"balance={fit.best_balance:.4f}"
    )

    router = ClusterRouter(
        model=fit.model,
        Ztr=cluster_Ztr,
        train_labels=fit.train_labels,
        mixed_tr=cluster_mixed_tr,
        cat_start=(cat_start if cluster_space == "feature" else 0),
        metric=knn_metric,
    )

    D = int(Ztr.shape[1])
    teacher_labels = ytr
    cluster_k_table, fallback_k = build_cluster_k_table_safe(
        y_true=[str(x) for x in ytr],
        y_teacher=[str(x) for x in teacher_labels],
        cluster_ids=fit.train_labels.tolist(),
        D=D,
        min_k=int(min_k),
        max_k_cap=int(max_k_cap),
    )

    cluster_stats_for_entropy = compute_cluster_difficulty(
        y_true=[str(x) for x in ytr],
        y_teacher=[str(x) for x in teacher_labels],
        cluster_ids=fit.train_labels.tolist(),
    )
    cluster_entropy_table = {
        int(cid): float(stats.entropy_norm)
        for cid, stats in cluster_stats_for_entropy.items()
    }
    allocation_seconds = time.perf_counter() - t_alloc0

    t_retriever_setup0 = time.perf_counter()
    retrieval = retrieval.lower().strip()

    r_random = RandomRetriever(n_train=Ztr.shape[0], seed=int(seed))
    r_knn = KNNFeatureRetriever(Ztr, metric=knn_metric)
    r_dpp = DPPFeatureRetriever(Ztr, metric=knn_metric)
    r_cluster_knn = ClusterKNNFeatureRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_boundary_extra_cluster_knn = BoundaryExtraClusterKNNRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        extra_k=boundary_extra_k,
        boundary_margin=boundary_margin,
    )
    r_entropy_all_clusters_extra_knn = EntropyAllClustersExtraKNNRetriever(
        Ztr,
        fit.train_labels,
        cluster_entropy=cluster_entropy_table,
        metric=knn_metric,
        extra_k=entropy_extra_k,
        entropy_threshold=entropy_threshold,
    )
    r_entropy_extra_any = EntropyAllClustersExtraAnyRetriever(
        Ztr,
        fit.train_labels,
        cluster_entropy=cluster_entropy_table,
        metric=knn_metric,
        extra_k=entropy_extra_k,
        entropy_threshold=entropy_threshold,
        mode=entropy_extra_mode,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
    )
    r_cluster_dpp = ClusterDPPFeatureRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_objective_dpp = ObjectiveDPPFeatureRetriever(
        Ztr,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
    )
    r_cluster_objective_dpp = ClusterObjectiveDPPFeatureRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
    )
    r_boundary_extra_cluster_objective_dpp = BoundaryExtraClusterObjectiveDPPRetriever(
        Ztr,
        fit.train_labels,
        metric=knn_metric,
        relevance_power=objective_dpp_relevance_power,
        diversity_lambda=objective_dpp_lambda,
        eps=objective_dpp_eps,
        candidate_pool_size=objective_dpp_pool_size,
        extra_k=boundary_extra_k,
        boundary_margin=boundary_margin,
    )
    r_ens_cluster_objective_dpp = EnsembleClusterObjectiveDPPRetriever(
        Ztr, r_cluster_knn, r_cluster_objective_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_ens_cluster_dpp = EnsembleClusterDPPRetriever(
        Ztr, r_cluster_knn, r_cluster_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_ens_global_cluster_dpp = EnsembleClusterGlobalDPPRetriever(
        Ztr, r_cluster_knn, r_dpp, redundancy_metric=knn_metric, max_similarity=0.95
    )
    r_cluster_pool = ClusterPoolRetriever(fit.train_labels, seed=int(seed))
    r_cluster_div = ClusterDiversityRetriever(Ztr, fit.train_labels, metric=knn_metric)
    r_text = ClusterKNNTextRetriever(fit.train_labels, train_texts)

    r_xgb = None
    r_ens = None
    if retrieval in {"xgb_leaf_knn", "ensemble_cluster_xgb"}:
        xgb_space = build_xgb_leaf_space(Ztr, ytr, seed=int(seed))
        r_xgb = XGBLeafKNNRetriever(xgb_space)
        if retrieval == "ensemble_cluster_xgb":
            r_ens = EnsembleClusterXGBRetriever(r_cluster_knn, r_xgb)
    retriever_setup_seconds = time.perf_counter() - t_retriever_setup0

    t_routing0 = time.perf_counter()
    test_cids = router.predict(cluster_Zte, cluster_mixed_te).astype(int)
    routing_seconds = time.perf_counter() - t_routing0

    t_retrieval0 = time.perf_counter()
    rows: List[Dict[str, object]] = []
    for i in range(Zte.shape[0]):
        cid = int(test_cids[i])
        k_row = shots_for_cluster_safe(cid, cluster_k_table, fallback_k=fallback_k)
        second_cluster_id = -1
        boundary_used = False
        entropy_extra_used = False
        cluster_entropy_value = float(cluster_entropy_table.get(cid, 0.0))
        entropy_extra_cluster_ids = ""
        k_extra_used = 0

        if retrieval == "random":
            idx = r_random.retrieve(i, Zte[i], k_row)
        elif retrieval == "knn_numcat":
            idx = r_knn.retrieve(i, Zte[i], k_row)
        elif retrieval == "dpp_feature":
            idx = r_dpp.retrieve(i, Zte[i], k_row)
        elif retrieval == "objective_dpp_feature":
            idx = r_objective_dpp.retrieve(i, Zte[i], k_row)
        elif retrieval == "cluster":
            idx = r_cluster_pool.retrieve_with_cluster(cid, k_row)
        elif retrieval == "cluster_diversity":
            idx = r_cluster_div.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_knn_feature":
            idx = r_cluster_knn.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "boundary_extra_cluster_knn":
            idx, second_cluster_id, boundary_used = r_boundary_extra_cluster_knn.retrieve_with_boundary_extra(cid, Zte[i], k_row)
            k_extra_used = boundary_extra_k if boundary_used else 0
        elif retrieval == "entropy_all_clusters_extra_knn":
            idx, entropy_extra_used, k_extra_used, cluster_entropy_value, entropy_extra_cluster_ids = (
                r_entropy_all_clusters_extra_knn.retrieve_with_entropy_extra(cid, Zte[i], k_row)
            )
        elif retrieval == "cluster_dpp_feature":
            idx = r_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_objective_dpp_feature":
            idx = r_cluster_objective_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "boundary_extra_cluster_objective_dpp_feature":
            idx, second_cluster_id, boundary_used = r_boundary_extra_cluster_objective_dpp.retrieve_with_boundary_extra(cid, Zte[i], k_row)
            k_extra_used = boundary_extra_k if boundary_used else 0
        elif retrieval == "ensemble_cluster_dpp":
            idx = r_ens_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "ensemble_cluster_objective_dpp":
            idx = r_ens_cluster_objective_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "ensemble_global_cluster_dpp":
            idx = r_ens_global_cluster_dpp.retrieve_with_cluster(cid, Zte[i], k_row)
        elif retrieval == "cluster_knn_text":
            idx = r_text.retrieve_with_cluster(cid, test_texts[i], k_row)
        elif retrieval == "xgb_leaf_knn":
            assert r_xgb is not None
            idx = r_xgb.retrieve(i, Zte[i], k_row)
        elif retrieval == "ensemble_cluster_xgb":
            assert r_ens is not None
            idx = r_ens.retrieve_with_cluster(cid, Zte[i], k_row)
        else:
            raise ValueError(f"Unknown retrieval: {retrieval}")

        if bool(apply_entropy_extra_all) and retrieval != "entropy_all_clusters_extra_knn":
            idx, entropy_extra_used, k_extra_used, cluster_entropy_value, entropy_extra_cluster_ids = (
                r_entropy_extra_any.add_entropy_extra(idx, cid, Zte[i])
            )

        rows.append({
            "dataset": dataset_dir.name,
            "test_row_id": int(i),
            "cluster_id": int(cid),
            "second_cluster_id": int(second_cluster_id),
            "boundary_used": int(boundary_used),
            "entropy_extra_used": int(entropy_extra_used),
            "cluster_entropy": float(cluster_entropy_value),
            "entropy_extra_cluster_ids": entropy_extra_cluster_ids,
            "k_row": int(k_row),
            "k_extra": int(k_extra_used),
            "k_total": int(len(idx)),
            "shot_row_ids": " ".join(str(int(j)) for j in idx.tolist()),
        })

    retrieval_seconds = time.perf_counter() - t_retrieval0

    t_write0 = time.perf_counter()
    write_shotmap_csv(str(out_csv), rows)
    write_seconds = time.perf_counter() - t_write0
    total_seconds = time.perf_counter() - t_total0
    overhead_csv = out_csv.with_name(out_csv.stem + "__overhead.csv")
    write_overhead_csv(str(overhead_csv), {
        "dataset": dataset_dir.name,
        "input_type": "npy",
        "retrieval": retrieval,
        "seed": int(seed),
        "n_train": int(Ztr.shape[0]),
        "n_test": int(Zte.shape[0]),
        "n_features_encoded": int(Ztr.shape[1]),
        "cluster_space": cluster_space,
        "clusterer": fit.clusterer_name,
        "best_k": int(fit.best_k),
        "best_score": float(fit.best_score),
        "best_silhouette": float(fit.best_silhouette),
        "best_purity": float(fit.best_purity),
        "best_balance": float(fit.best_balance),
        "load_seconds": float(load_seconds),
        "preprocessing_seconds": float(preprocessing_seconds),
        "text_seconds": float(text_seconds),
        "cluster_space_seconds": float(cluster_space_seconds),
        "clustering_seconds": float(clustering_seconds),
        "allocation_seconds": float(allocation_seconds),
        "retriever_setup_seconds": float(retriever_setup_seconds),
        "routing_seconds": float(routing_seconds),
        "retrieval_seconds": float(retrieval_seconds),
        "write_seconds": float(write_seconds),
        "total_seconds": float(total_seconds),
        "avg_retrieval_seconds_per_test_row": float(retrieval_seconds / max(1, int(Zte.shape[0]))),
        "avg_total_seconds_per_test_row": float(total_seconds / max(1, int(Zte.shape[0]))),
    })
    print(f"[{dataset_dir.name}] [ok] wrote: {out_csv}")
    print(f"[{dataset_dir.name}] [overhead] clustering={clustering_seconds:.4f}s total={total_seconds:.4f}s wrote: {overhead_csv}")


def _normalize_retrieval_list(xs: List[str]) -> List[str]:
    out: List[str] = []
    for x in xs:
        for part in str(x).split(","):
            s = part.strip().lower()
            if s:
                out.append(s)
    seen = set()
    uniq: List[str] = []
    for r in out:
        if r not in seen:
            uniq.append(r)
            seen.add(r)
    return uniq


def _normalize_seed_list(xs: List[int]) -> List[int]:
    out: List[int] = []
    for x in xs:
        try:
            out.append(int(x))
        except Exception:
            continue
    seen = set()
    uniq: List[int] = []
    for s in out:
        if s not in seen:
            uniq.append(s)
            seen.add(s)
    return uniq

def _iter_csv_files(csv_dir: Path) -> List[Path]:
    files = sorted([p for p in csv_dir.rglob("*.csv") if p.is_file()])
    return files


def _iter_root_inputs(root: Path, train_plus_val: bool) -> List[Tuple[str, Path]]:
    jobs: List[Tuple[str, Path]] = []
    for pp in sorted(root.iterdir()):
        if pp.is_dir() and _dataset_has_required_files(pp, train_plus_val):
            jobs.append(("npy", pp))
            continue
        if pp.is_file() and pp.suffix.lower() == ".csv":
            jobs.append(("csv", pp))
            continue
        if pp.is_dir():
            csvs = _iter_csv_files(pp)
            for csv_path in csvs:
                jobs.append(("csv", csv_path))
    return jobs
def main() -> None:
    p = argparse.ArgumentParser()

    p.add_argument("--icl-backend", required=True, type=str)

    # g = p.add_mutually_exclusive_group(required=True)
    # g.add_argument("--csv-path", type=str, help="Single CSV file.")
    # g.add_argument("--npy-dir", type=str, help="Single dataset folder (contains N_train.npy, ...)")
    # g.add_argument("--root-dir", type=str, help="Root folder containing many dataset subfolders")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--csv-path", type=str, help="Single CSV file.")
    g.add_argument("--csv-dir", type=str, help="Folder containing many CSV files.")
    g.add_argument("--npy-dir", type=str, help="Single dataset folder (contains N_train.npy, ...)")
    g.add_argument("--root-dir", type=str, help="Root folder containing many dataset subfolders")

    p.add_argument("--retrieval", type=str, default="", help="Single retrieval (legacy).")
    p.add_argument("--retrievals", nargs="+", type=str, default=[],
                   help="One or more retrievals (space-separated; commas allowed).")

    p.add_argument("--train-plus-val", action="store_true")
    p.add_argument("--target-col", type=str, default="Target", help="Target column for CSV input.")
    p.add_argument("--csv-sep", type=str, default=",", help="CSV separator, default is comma.")
    p.add_argument("--test-size", type=float, default=0.2, help="Test split fraction for CSV input.")
    p.add_argument("--val-size", type=float, default=0.0, help="Validation split fraction for CSV input. Use >0 with --train-plus-val.")
    p.add_argument("--no-stratify", action="store_true", help="Disable stratified splitting for CSV input.")

    p.add_argument("--k-candidates", nargs="*", type=int, default=None)
    p.add_argument(
        "--cluster-space",
        type=str,
        default="feature",
        choices=["feature", "embedding"],
        help="Space used for clustering/routing: original encoded features or row embeddings.",
    )
    p.add_argument(
        "--embedding-model",
        type=str,
        default="sentence-transformers/all-MiniLM-L6-v2",
        help="Sentence-transformer model used when --cluster-space embedding.",
    )
    p.add_argument(
        "--embedding-batch-size",
        type=int,
        default=128,
        help="Batch size for sentence-transformer encoding when using embedding clustering.",
    )
    p.add_argument(
        "--embedding-device",
        type=str,
        default="",
        help="Optional device for the embedding model, for example cpu or cuda.",
    )
    p.add_argument(
        "--knn-metric",
        type=str,
        default="euclidean",
        choices=["euclidean", "cosine"],
        help="Distance metric used by numeric/embedding KNN retrieval and router fallback.",
    )
    p.add_argument(
        "--agglomerative-metric",
        type=str,
        default="auto",
        choices=["auto", "euclidean", "cosine"],
        help="Metric for agglomerative clustering. auto uses --knn-metric.",
    )
    p.add_argument(
        "--objective-dpp-lambda",
        type=float,
        default=0.4,
        help="Diversity weight lambda for objective DPP retrievals.",
    )
    p.add_argument(
        "--objective-dpp-pool-size",
        type=int,
        default=64,
        help="Candidate pool size for objective DPP retrievals.",
    )
    p.add_argument(
        "--objective-dpp-eps",
        type=float,
        default=1e-6,
        help="Numerical stability epsilon for objective DPP retrievals.",
    )
    p.add_argument(
        "--objective-dpp-relevance-power",
        type=float,
        default=1.0,
        help="Power applied to query relevance in objective DPP retrievals.",
    )
    p.add_argument(
        "--boundary-extra-k",
        type=int,
        default=3,
        help="Extra shots added from the second cluster for boundary-near queries.",
    )
    p.add_argument(
        "--boundary-margin",
        type=float,
        default=0.08,
        help="Boundary trigger margin using relative top-2 centroid distance gap.",
    )
    p.add_argument(
        "--entropy-extra-k",
        type=int,
        default=1,
        help="Extra shots selected from each non-main cluster when main-cluster entropy is high.",
    )
    p.add_argument(
        "--entropy-threshold",
        type=float,
        default=0.75,
        help="Trigger entropy threshold in [0, 1] for entropy_all_clusters_extra_knn.",
    )
    p.add_argument(
        "--apply-entropy-extra-all",
        action="store_true",
        help="Apply entropy-triggered extra shots to every retrieval method, not only entropy_all_clusters_extra_knn.",
    )
    p.add_argument(
        "--entropy-extra-mode",
        type=str,
        default="knn",
        choices=["knn", "dpp"],
        help="How to select the entropy extra shots from each other cluster: knn or dpp.",
    )

    p.add_argument("--max-k-cap", type=int, default=12)
    p.add_argument("--min-k", type=int, default=2)

    p.add_argument("--seed", type=int, default=1, help="Single seed (legacy).")
    p.add_argument("--seeds", nargs="+", type=int, default=[],
                   help="One or more seeds (space-separated; commas allowed via quoting).")

    p.add_argument("--out-csv", type=str, default="shotmap.csv",
                   help="Single-dataset output path (only used with --npy-dir).")
    p.add_argument("--out-dir", type=str, default="",
                   help="Batch output directory (only used with --root-dir). If empty, writes into each dataset folder.")
    p.add_argument("--skip-existing", action="store_true",
                   help="If set, skip runs whose output CSV already exists.")

    args = p.parse_args()

    retrievals = _normalize_retrieval_list(args.retrievals)
    if not retrievals:
        if not args.retrieval:
            raise ValueError("Provide --retrievals ... or --retrieval ...")
        retrievals = _normalize_retrieval_list([args.retrieval])

    seeds = _normalize_seed_list(args.seeds)
    if not seeds:
        seeds = [int(args.seed)]

    k_candidates = [int(x) for x in args.k_candidates] if args.k_candidates else None
    max_k_cap = int(args.max_k_cap)
    min_k = int(args.min_k)
    train_plus_val = bool(args.train_plus_val)
    cluster_space = str(args.cluster_space).strip().lower()
    embedding_model = str(args.embedding_model)
    embedding_batch_size = int(args.embedding_batch_size)
    embedding_device = str(args.embedding_device).strip() or None
    knn_metric = str(args.knn_metric).strip().lower()
    agglomerative_metric = str(args.agglomerative_metric).strip().lower()
    if agglomerative_metric == "auto":
        agglomerative_metric = knn_metric
    objective_dpp_lambda = float(args.objective_dpp_lambda)
    objective_dpp_pool_size = int(args.objective_dpp_pool_size)
    objective_dpp_eps = float(args.objective_dpp_eps)
    objective_dpp_relevance_power = float(args.objective_dpp_relevance_power)
    boundary_extra_k = int(args.boundary_extra_k)
    boundary_margin = float(args.boundary_margin)
    entropy_extra_k = int(args.entropy_extra_k)
    entropy_threshold = float(args.entropy_threshold)
    apply_entropy_extra_all = bool(args.apply_entropy_extra_all)
    entropy_extra_mode = str(args.entropy_extra_mode).strip().lower()
    target_col = str(args.target_col)
    csv_sep = str(args.csv_sep)
    test_size = float(args.test_size)
    val_size = float(args.val_size)
    stratify = not bool(args.no_stratify)
    if k_candidates is None:
        print("[cluster] using profile-guided automatic k candidate selection")
    else:
        print(f"[cluster] using manual k candidates: {k_candidates}")

    allowed = {
        "random",
        "knn_numcat",
        "dpp_feature",
        "objective_dpp_feature",
        "cluster",
        "cluster_diversity",
        "cluster_knn_feature",
        "boundary_extra_cluster_knn",
        "entropy_all_clusters_extra_knn",
        "cluster_dpp_feature",
        "cluster_objective_dpp_feature",
        "boundary_extra_cluster_objective_dpp_feature",
        "ensemble_cluster_dpp",
        "ensemble_cluster_objective_dpp",
        "ensemble_global_cluster_dpp",
        "cluster_knn_text",
        "xgb_leaf_knn",
        "ensemble_cluster_xgb",
    }
    for r in retrievals:
        if r not in allowed:
            raise ValueError(f"Unknown retrieval: {r}. Allowed: {sorted(allowed)}")

    if args.csv_path is not None:
        csv_path = Path(args.csv_path).expanduser().resolve()

        base_out = Path(args.out_csv).expanduser().resolve()
        out_parent = base_out.parent
        stem = base_out.stem
        suffix = base_out.suffix if base_out.suffix else ".csv"
        out_parent.mkdir(parents=True, exist_ok=True)

        ok = 0
        skipped = 0
        failed = 0

        for seed in seeds:
            for r in retrievals:
                out_csv = out_parent / f"{stem}__{r}__seed{seed}{suffix}"
                if args.skip_existing and out_csv.exists():
                    print(f"[{csv_path.stem}] [skip] exists: {out_csv}")
                    skipped += 1
                    continue

                try:
                    run_one_csv(
                        csv_path=csv_path,
                        target_col=target_col,
                        csv_sep=csv_sep,
                        test_size=test_size,
                        val_size=val_size,
                        stratify=stratify,
                        retrieval=r,
                        k_candidates=k_candidates,
                        max_k_cap=max_k_cap,
                        min_k=min_k,
                        seed=int(seed),
                        train_plus_val=train_plus_val,
                        out_csv=out_csv,
                        cluster_space=cluster_space,
                        embedding_model=embedding_model,
                        embedding_batch_size=embedding_batch_size,
                        embedding_device=embedding_device,
                        knn_metric=knn_metric,
                        agglomerative_metric=agglomerative_metric,
                        objective_dpp_lambda=objective_dpp_lambda,
                        objective_dpp_pool_size=objective_dpp_pool_size,
                        objective_dpp_eps=objective_dpp_eps,
                        objective_dpp_relevance_power=objective_dpp_relevance_power,
                        boundary_extra_k=boundary_extra_k,
                        boundary_margin=boundary_margin,
                        entropy_extra_k=entropy_extra_k,
                        entropy_threshold=entropy_threshold,
                        apply_entropy_extra_all=apply_entropy_extra_all,
                        entropy_extra_mode=entropy_extra_mode,
                    )
                    ok += 1
                except SkipDataset as e:
                    skipped += 1
                    print(f"[{csv_path.stem}] [skip] retrieval={r} seed={seed} {e}")
                except Exception as e:
                    failed += 1
                    print(f"[{csv_path.stem}] [FAIL] retrieval={r} seed={seed} {type(e).__name__}: {e}")

        print(f"[done] single ok={ok} skipped={skipped} failed={failed} csv={csv_path}")
        return

    if args.csv_dir is not None:
        csv_dir = Path(args.csv_dir).expanduser().resolve()
        if not csv_dir.exists() or not csv_dir.is_dir():
            raise ValueError(f"--csv-dir is not a valid directory: {csv_dir}")

        csv_files = _iter_csv_files(csv_dir)
        if not csv_files:
            raise ValueError(f"No CSV files found in: {csv_dir}")

        # For --csv-dir, prefer --out-dir. If --out-dir is not given and
        # --out-csv has no suffix, treat --out-csv as an output directory.
        if args.out_dir:
            out_parent = Path(args.out_dir).expanduser().resolve()
            suffix = ".csv"
        else:
            base_out = Path(args.out_csv).expanduser().resolve()
            if base_out.suffix:
                out_parent = base_out.parent
                suffix = base_out.suffix
            else:
                out_parent = base_out
                suffix = ".csv"
        out_parent.mkdir(parents=True, exist_ok=True)

        ok = 0
        skipped = 0
        failed = 0

        for csv_path in csv_files:
            rel = csv_path.relative_to(csv_dir)
            ds_name = "__".join(rel.with_suffix("").parts)

            for seed in seeds:
                for r in retrievals:
                    out_csv = out_parent / f"{ds_name}__{r}__seed{seed}{suffix}"

                    if args.skip_existing and out_csv.exists():
                        print(f"[{ds_name}] [skip] exists: {out_csv}")
                        skipped += 1
                        continue

                    try:
                        run_one_csv(
                            csv_path=csv_path,
                            target_col=target_col,
                            csv_sep=csv_sep,
                            test_size=test_size,
                            val_size=val_size,
                            stratify=stratify,
                            retrieval=r,
                            k_candidates=k_candidates,
                            max_k_cap=max_k_cap,
                            min_k=min_k,
                            seed=int(seed),
                            train_plus_val=train_plus_val,
                            out_csv=out_csv,
                            cluster_space=cluster_space,
                            embedding_model=embedding_model,
                            embedding_batch_size=embedding_batch_size,
                            embedding_device=embedding_device,
                            knn_metric=knn_metric,
                            agglomerative_metric=agglomerative_metric,
                            objective_dpp_lambda=objective_dpp_lambda,
                            objective_dpp_pool_size=objective_dpp_pool_size,
                            objective_dpp_eps=objective_dpp_eps,
                            objective_dpp_relevance_power=objective_dpp_relevance_power,
                            boundary_extra_k=boundary_extra_k,
                            boundary_margin=boundary_margin,
                            entropy_extra_k=entropy_extra_k,
                            entropy_threshold=entropy_threshold,
                            apply_entropy_extra_all=apply_entropy_extra_all,
                            entropy_extra_mode=entropy_extra_mode,
                        )
                        ok += 1
                    except SkipDataset as e:
                        skipped += 1
                        print(f"[{ds_name}] [skip] retrieval={r} seed={seed} {e}")
                    except Exception as e:
                        failed += 1
                        print(f"[{ds_name}] [FAIL] retrieval={r} seed={seed} {type(e).__name__}: {e}")

        print(f"[done] csv-dir ok={ok} skipped={skipped} failed={failed} dir={csv_dir}")
        return

    if args.npy_dir is not None:
        ds_dir = Path(args.npy_dir).expanduser().resolve()

        base_out = Path(args.out_csv).expanduser().resolve()
        out_parent = base_out.parent
        stem = base_out.stem
        suffix = base_out.suffix if base_out.suffix else ".csv"

        ok = 0
        skipped = 0
        failed = 0

        for seed in seeds:
            for r in retrievals:
                out_csv = out_parent / f"{stem}__{r}__seed{seed}{suffix}"
                if args.skip_existing and out_csv.exists():
                    print(f"[{ds_dir.name}] [skip] exists: {out_csv}")
                    skipped += 1
                    continue

                try:
                    run_one_dataset(
                        dataset_dir=ds_dir,
                        retrieval=r,
                        k_candidates=k_candidates,
                        max_k_cap=max_k_cap,
                        min_k=min_k,
                        seed=int(seed),
                        train_plus_val=train_plus_val,
                        out_csv=out_csv,
                        cluster_space=cluster_space,
                        embedding_model=embedding_model,
                        embedding_batch_size=embedding_batch_size,
                        embedding_device=embedding_device,
                        knn_metric=knn_metric,
                        agglomerative_metric=agglomerative_metric,
                        objective_dpp_lambda=objective_dpp_lambda,
                        objective_dpp_pool_size=objective_dpp_pool_size,
                        objective_dpp_eps=objective_dpp_eps,
                        objective_dpp_relevance_power=objective_dpp_relevance_power,
                        boundary_extra_k=boundary_extra_k,
                        boundary_margin=boundary_margin,
                        entropy_extra_k=entropy_extra_k,
                        entropy_threshold=entropy_threshold,
                        apply_entropy_extra_all=apply_entropy_extra_all,
                        entropy_extra_mode=entropy_extra_mode,
                    )
                    ok += 1
                except SkipDataset as e:
                    skipped += 1
                    print(f"[{ds_dir.name}] [skip] retrieval={r} seed={seed} {e}")
                except Exception as e:
                    failed += 1
                    print(f"[{ds_dir.name}] [FAIL] retrieval={r} seed={seed} {type(e).__name__}: {e}")

        print(f"[done] single ok={ok} skipped={skipped} failed={failed} ds={ds_dir}")
        return

    if args.root_dir is None:
        raise ValueError("One of --csv-path, --csv-dir, --npy-dir, or --root-dir is required.")

    root = Path(args.root_dir).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"--root-dir does not exist: {root}")

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)

    jobs = _iter_root_inputs(root, train_plus_val)
    if not jobs:
        raise RuntimeError(f"No supported inputs found under: {root}")

    ok = 0
    skipped = 0
    failed = 0

    for kind, path in jobs:
        if kind == "npy":
            ds_name = path.name
            for seed in seeds:
                for r in retrievals:
                    if out_dir is None:
                        out_csv = path / f"{ds_name}__{r}__seed{seed}_shotmap.csv"
                    else:
                        out_csv = out_dir / f"{ds_name}__{r}__seed{seed}_shotmap.csv"

                    if args.skip_existing and out_csv.exists():
                        print(f"[{ds_name}] [skip] retrieval={r} seed={seed} exists: {out_csv}")
                        skipped += 1
                        continue

                    try:
                        run_one_dataset(
                            dataset_dir=path,
                            retrieval=r,
                            k_candidates=k_candidates,
                            max_k_cap=max_k_cap,
                            min_k=min_k,
                            seed=int(seed),
                            train_plus_val=train_plus_val,
                            out_csv=out_csv,
                            cluster_space=cluster_space,
                            embedding_model=embedding_model,
                            embedding_batch_size=embedding_batch_size,
                            embedding_device=embedding_device,
                            knn_metric=knn_metric,
                            agglomerative_metric=agglomerative_metric,
                            objective_dpp_lambda=objective_dpp_lambda,
                            objective_dpp_pool_size=objective_dpp_pool_size,
                            objective_dpp_eps=objective_dpp_eps,
                            objective_dpp_relevance_power=objective_dpp_relevance_power,
                            boundary_extra_k=boundary_extra_k,
                            boundary_margin=boundary_margin,
                            entropy_extra_k=entropy_extra_k,
                            entropy_threshold=entropy_threshold,
                            apply_entropy_extra_all=apply_entropy_extra_all,
                            entropy_extra_mode=entropy_extra_mode,
                        )
                        ok += 1
                    except SkipDataset as e:
                        skipped += 1
                        print(f"[{ds_name}] [skip] retrieval={r} seed={seed} {e}")
                    except Exception as e:
                        failed += 1
                        print(f"[{ds_name}] [FAIL] retrieval={r} seed={seed} {type(e).__name__}: {e}")
        else:
            rel = path.relative_to(root)
            ds_name = "__".join(rel.with_suffix("").parts)
            for seed in seeds:
                for r in retrievals:
                    if out_dir is None:
                        out_csv = root / f"{ds_name}__{r}__seed{seed}_shotmap.csv"
                    else:
                        out_csv = out_dir / f"{ds_name}__{r}__seed{seed}_shotmap.csv"

                    if args.skip_existing and out_csv.exists():
                        print(f"[{ds_name}] [skip] retrieval={r} seed={seed} exists: {out_csv}")
                        skipped += 1
                        continue

                    try:
                        run_one_csv(
                            csv_path=path,
                            target_col=target_col,
                            csv_sep=csv_sep,
                            test_size=test_size,
                            val_size=val_size,
                            stratify=stratify,
                            retrieval=r,
                            k_candidates=k_candidates,
                            max_k_cap=max_k_cap,
                            min_k=min_k,
                            seed=int(seed),
                            train_plus_val=train_plus_val,
                            out_csv=out_csv,
                            cluster_space=cluster_space,
                            embedding_model=embedding_model,
                            embedding_batch_size=embedding_batch_size,
                            embedding_device=embedding_device,
                            knn_metric=knn_metric,
                            agglomerative_metric=agglomerative_metric,
                            objective_dpp_lambda=objective_dpp_lambda,
                            objective_dpp_pool_size=objective_dpp_pool_size,
                            objective_dpp_eps=objective_dpp_eps,
                            objective_dpp_relevance_power=objective_dpp_relevance_power,
                            boundary_extra_k=boundary_extra_k,
                            boundary_margin=boundary_margin,
                            entropy_extra_k=entropy_extra_k,
                            entropy_threshold=entropy_threshold,
                            apply_entropy_extra_all=apply_entropy_extra_all,
                            entropy_extra_mode=entropy_extra_mode,
                        )
                        ok += 1
                    except SkipDataset as e:
                        skipped += 1
                        print(f"[{ds_name}] [skip] retrieval={r} seed={seed} {e}")
                    except Exception as e:
                        failed += 1
                        print(f"[{ds_name}] [FAIL] retrieval={r} seed={seed} {type(e).__name__}: {e}")

    print(f"[done] ok={ok} skipped={skipped} failed={failed} root={root}")

if __name__ == "__main__":
    main()





#   --icl-backend tabpfn
#   --csv-path "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_data/tcga_brca_pam50_expression.csv"
#   --target-col LABEL
#   --test-size 0.2
#   --seed 42
#   --retrieval cluster_knn_feature
#   --cluster-space feature
# boundary_extra_cluster_knn
# cluster_objective_dpp_feature
# boundary_extra_cluster_objective_dpp_feature
#   --knn-metric euclidean
#   --max-k-cap 100
#   --min-k 20
#   --out-csv "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_shotmaps/tcga_brca_pam50_expression_shotmap.csv"


  # --icl-backend tabpfn
  # --csv-path /mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_data/tcga_brca_pam50_expression.csv
  # --target-col LABEL
  # --test-size 0.2
  # --seed 42
  # --retrievals
  #   cluster_knn_feature
  #   boundary_extra_cluster_knn
  #   cluster_objective_dpp_feature
  #   boundary_extra_cluster_objective_dpp_feature
  # --cluster-space feature
  # --knn-metric euclidean
  # --max-k-cap 100
  # --min-k 20
  # --out-csv /mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_shotmaps/tcga_brca_pam50_expression_shotmap.csv