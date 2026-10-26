#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import gc
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch

# -------------------- MEMORY HELPERS --------------------

def _rss_mb() -> float:
    """Return current process resident memory in MB using /proc/self/status."""
    try:
        with open("/proc/self/status", "r") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return float(line.split()[1]) / 1024.0
    except Exception:
        pass
    return float("nan")


def _memory_start(device: str) -> Dict[str, float]:
    """
    Start memory measurement for one evaluation block.

    This is called separately for FULL_TRAIN and for each LOCAL_PER_TEST
    retrieval setting, so the output CSV can compare full-context inference
    against ARASH-style local inference.
    """
    if str(device).lower() == "cuda" and torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
        except Exception:
            pass

    return {"cpu_rss_before_mb": _rss_mb()}


def _memory_end(device: str, start: Dict[str, float]) -> Dict[str, float]:
    """
    Finish memory measurement for one evaluation block.

    gpu_peak_allocated_mb is the main GPU-memory number to report. It is the
    peak PyTorch tensor memory allocated during this block. gpu_peak_reserved_mb
    is the peak PyTorch CUDA allocator reservation, which can be larger.
    """
    if str(device).lower() == "cuda" and torch.cuda.is_available():
        try:
            torch.cuda.synchronize()
            gpu_peak_allocated_mb = torch.cuda.max_memory_allocated() / 1024.0 / 1024.0
            gpu_peak_reserved_mb = torch.cuda.max_memory_reserved() / 1024.0 / 1024.0
        except Exception:
            gpu_peak_allocated_mb = float("nan")
            gpu_peak_reserved_mb = float("nan")
    else:
        gpu_peak_allocated_mb = float("nan")
        gpu_peak_reserved_mb = float("nan")

    cpu_after = _rss_mb()
    cpu_before = float(start.get("cpu_rss_before_mb", float("nan")))

    if cpu_after == cpu_after and cpu_before == cpu_before:
        cpu_delta = cpu_after - cpu_before
    else:
        cpu_delta = float("nan")

    return {
        "cpu_rss_before_mb": cpu_before,
        "cpu_rss_after_mb": cpu_after,
        "cpu_rss_delta_mb": cpu_delta,
        "gpu_peak_allocated_mb": gpu_peak_allocated_mb,
        "gpu_peak_reserved_mb": gpu_peak_reserved_mb,
    }


def _memory_nan_fields() -> Dict[str, float]:
    """Memory placeholders for failed rows."""
    return {
        "cpu_rss_before_mb": float("nan"),
        "cpu_rss_after_mb": float("nan"),
        "cpu_rss_delta_mb": float("nan"),
        "gpu_peak_allocated_mb": float("nan"),
        "gpu_peak_reserved_mb": float("nan"),
    }



from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.feature_selection import mutual_info_classif

from tabpfn import TabPFNClassifier

try:
    from tabdpt import TabDPTClassifier
    _HAS_TABDPT = True
except Exception:
    TabDPTClassifier = None
    _HAS_TABDPT = False


# -------------------- MODEL HELPERS --------------------

def _has_any_feature_variation(X: np.ndarray) -> bool:
    X = np.asarray(X)
    if X.ndim != 2 or X.shape[0] < 2 or X.shape[1] == 0:
        return False
    col_std = np.nanstd(X, axis=0)
    return bool(np.any(col_std > 0))


def auc_macro_ovr_safe(y_true: np.ndarray, proba_full: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=int).reshape(-1)
    present = np.unique(y_true)
    if present.size < 2:
        return float("nan")

    try:
        if present.size != proba_full.shape[1]:
            return float(
                roc_auc_score(
                    y_true,
                    proba_full[:, present],
                    multi_class="ovr",
                    average="macro",
                    labels=present,
                )
            )
        return float(roc_auc_score(y_true, proba_full, multi_class="ovr", average="macro"))
    except Exception:
        return float("nan")


def compute_metrics(truth: np.ndarray, preds: np.ndarray, proba: np.ndarray, n_classes: int) -> Dict[str, float]:
    acc = float(accuracy_score(truth, preds))
    bal = float(balanced_accuracy_score(truth, preds))
    mf1 = float(f1_score(truth, preds, average="macro"))

    per_class_rec = recall_score(truth, preds, average=None, labels=np.arange(n_classes))
    recmin = float(np.min(per_class_rec))

    aucm = auc_macro_ovr_safe(truth, proba)
    return dict(acc=acc, balAcc=bal, macroF1=mf1, RecMin=recmin, AUC_macro_ovr=aucm)


def make_tabpfn_classifier(device: str) -> TabPFNClassifier:
    try:
        return TabPFNClassifier(device=device, ignore_pretraining_limits=True)
    except TypeError:
        try:
            return TabPFNClassifier(ignore_pretraining_limits=True)
        except TypeError:
            return TabPFNClassifier()


def make_tabdpt_classifier(device: str, inf_batch_size: int = 512):
    if not _HAS_TABDPT:
        raise RuntimeError("TabDPT is not installed. Install with: pip install -U tabdpt")
    return TabDPTClassifier(device=device, inf_batch_size=int(inf_batch_size))


def make_classifier(model_name: str, device: str, tabdpt_inf_batch_size: int = 512):
    model_name = str(model_name).strip().lower()
    if model_name == "tabpfn":
        return make_tabpfn_classifier(device)
    if model_name == "tabdpt":
        return make_tabdpt_classifier(device, inf_batch_size=tabdpt_inf_batch_size)
    raise ValueError(f"Unknown model_name: {model_name}")


def predict_proba_full(
    clf,
    X: np.ndarray,
    n_classes: int,
    model_name: str,
    *,
    tabdpt_context_size: int = 2048,
    tabdpt_n_ensembles: int = 8,
    tabdpt_temperature: float = 0.8,
    seed: int = 0,
) -> np.ndarray:
    model_name = str(model_name).strip().lower()

    if model_name == "tabpfn":
        proba_local = np.asarray(clf.predict_proba(X), dtype=float)

    elif model_name == "tabdpt":
        proba_local = np.asarray(
            clf.ensemble_predict_proba(
                X,
                temperature=float(tabdpt_temperature),
                context_size=int(tabdpt_context_size),
                n_ensembles=int(tabdpt_n_ensembles),
                seed=int(seed),
            ),
            dtype=float,
        )
        if proba_local.ndim == 1:
            proba_local = proba_local.reshape(1, -1)

    else:
        raise ValueError(f"Unknown model_name: {model_name}")

    if proba_local.shape[1] == n_classes:
        return proba_local

    P = np.zeros((X.shape[0], n_classes), dtype=float)
    local_classes = np.asarray(clf.classes_).astype(int)
    for j, cj in enumerate(local_classes):
        if 0 <= int(cj) < n_classes:
            P[:, int(cj)] = proba_local[:, j]
    return P



# -------------------- LOCAL FEATURE SELECTION HELPERS --------------------

def _clean_feature_matrix(X: np.ndarray) -> np.ndarray:
    """Convert a local matrix to finite float32 values for feature scoring."""
    X = np.asarray(X, dtype=np.float32)
    if X.ndim != 2:
        raise ValueError(f"Expected 2D feature matrix, got shape {X.shape}")

    Xc = X.copy()
    Xc[~np.isfinite(Xc)] = np.nan

    if Xc.shape[1] == 0:
        return Xc

    col_median = np.nanmedian(Xc, axis=0)
    col_median = np.where(np.isfinite(col_median), col_median, 0.0).astype(np.float32)
    bad = ~np.isfinite(Xc)
    if np.any(bad):
        rows, cols = np.where(bad)
        Xc[rows, cols] = col_median[cols]
    return Xc.astype(np.float32, copy=False)


def select_local_feature_indices(
    X_local: np.ndarray,
    y_local: np.ndarray,
    *,
    method: str = "none",
    top_k_features: int = 0,
    seed: int = 0,
) -> np.ndarray:
    """
    Select features after ARASH has selected the local shots.

    method="none" returns all features.
    method="variance" selects locally high-variance features.
    method="mutual_info" selects features with high local mutual information with y_local.

    top_k_features <= 0 means keep all features. If the local neighborhood has only
    one class, mutual information is not meaningful, so the function falls back to
    local variance.
    """
    X_local = np.asarray(X_local)
    y_local = np.asarray(y_local).reshape(-1)

    if X_local.ndim != 2:
        raise ValueError(f"X_local must be 2D, got shape {X_local.shape}")

    n_features = int(X_local.shape[1])
    if n_features == 0:
        return np.empty((0,), dtype=int)

    method = str(method).strip().lower()
    top_k_features = int(top_k_features)

    if method in {"", "none"} or top_k_features <= 0 or top_k_features >= n_features:
        return np.arange(n_features, dtype=int)

    k = max(1, min(top_k_features, n_features))
    X_score = _clean_feature_matrix(X_local)

    if method == "variance" or np.unique(y_local).size < 2:
        scores = np.nanvar(X_score, axis=0)
    elif method in {"mutual_info", "mi", "local_mi"}:
        try:
            scores = mutual_info_classif(
                X_score,
                y_local,
                discrete_features="auto",
                random_state=int(seed),
            )
        except Exception:
            scores = np.nanvar(X_score, axis=0)
    else:
        raise ValueError(
            f"Unknown feature-selection method: {method}. "
            "Use none, variance, or mutual_info."
        )

    scores = np.asarray(scores, dtype=float).reshape(-1)
    scores = np.where(np.isfinite(scores), scores, -np.inf)

    if np.all(scores == -np.inf):
        scores = np.nanvar(X_score, axis=0)
        scores = np.where(np.isfinite(scores), scores, 0.0)

    # Stable order: highest score first, then original feature id for ties.
    ranked = np.lexsort((np.arange(n_features), -scores))
    selected = np.sort(ranked[:k]).astype(int)
    return selected


def normalized_label_entropy(y_local: np.ndarray) -> float:
    """Return label entropy normalized to [0, 1]."""
    y_local = np.asarray(y_local).reshape(-1)
    if y_local.size == 0:
        return 0.0
    _, counts = np.unique(y_local, return_counts=True)
    if counts.size <= 1:
        return 0.0
    probs = counts.astype(float) / counts.sum()
    entropy = -np.sum(probs * np.log(probs + 1e-12))
    max_entropy = np.log(counts.size)
    return float(entropy / max_entropy) if max_entropy > 0 else 0.0


def choose_adaptive_feature_k(
    y_local: np.ndarray,
    n_features: int,
    *,
    min_k: int = 100,
    max_k: int = 2000,
    features_per_sample: float = 15.0,
) -> int:
    """Choose a query-specific feature budget from local size and label entropy."""
    n_local = int(np.asarray(y_local).reshape(-1).size)
    if n_features <= 0:
        return 0
    entropy = normalized_label_entropy(y_local)
    base_k = float(features_per_sample) * max(1, n_local)
    difficulty_multiplier = 0.75 + entropy
    k = int(round(base_k * difficulty_multiplier))
    upper = min(int(max_k), int(n_features))
    lower = min(int(min_k), upper)
    return int(np.clip(k, lower, upper))


def select_variance_then_mi(
    X_local: np.ndarray,
    y_local: np.ndarray,
    *,
    variance_pool_size: int,
    final_k: int,
    seed: int,
) -> np.ndarray:
    """Prefilter by local variance, then rank candidates by mutual information."""
    X_score = _clean_feature_matrix(X_local)
    y_local = np.asarray(y_local).reshape(-1)
    n_features = int(X_score.shape[1])
    if n_features == 0:
        return np.empty((0,), dtype=int)

    pool_k = max(1, min(int(variance_pool_size), n_features))
    final_k = max(1, min(int(final_k), pool_k))

    variances = np.nanvar(X_score, axis=0)
    variances = np.where(np.isfinite(variances), variances, -np.inf)
    var_rank = np.lexsort((np.arange(n_features), -variances))
    candidates = var_rank[:pool_k]

    if np.unique(y_local).size < 2:
        return np.sort(candidates[:final_k]).astype(int)

    try:
        mi_scores = mutual_info_classif(
            X_score[:, candidates],
            y_local,
            discrete_features=False,
            random_state=int(seed),
        )
        mi_scores = np.asarray(mi_scores, dtype=float)
    except Exception:
        mi_scores = variances[candidates]

    mi_scores = np.where(np.isfinite(mi_scores), mi_scores, -np.inf)
    ranked_local = np.lexsort((candidates, -mi_scores))
    selected = candidates[ranked_local[:final_k]]
    return np.sort(selected).astype(int)


def refine_local_shots(
    X_train: np.ndarray,
    x_query: np.ndarray,
    initial_shot_ids: List[int],
    selected_features: np.ndarray,
    *,
    final_n_shots: int,
) -> List[int]:
    """Refine the initial ARASH cohort in the selected local feature subspace."""
    shot_ids = np.asarray(initial_shot_ids, dtype=int)
    if shot_ids.size == 0:
        return []
    selected_features = np.asarray(selected_features, dtype=int)
    if selected_features.size == 0:
        return shot_ids.tolist()

    Xc = _clean_feature_matrix(X_train[shot_ids][:, selected_features])
    q = _clean_feature_matrix(x_query[:, selected_features])

    mean = np.mean(Xc, axis=0)
    std = np.std(Xc, axis=0)
    std = np.where(std > 1e-8, std, 1.0)
    Xz = (Xc - mean) / std
    qz = (q - mean) / std
    distances = np.linalg.norm(Xz - qz, axis=1)

    keep = max(1, min(int(final_n_shots), shot_ids.size))
    order = np.argsort(distances, kind="mergesort")[:keep]
    return shot_ids[order].tolist()

# -------------------- EVALUATION --------------------

def eval_full_train(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    n_classes: int,
    device: str,
    *,
    model_name: str = "tabpfn",
    tabdpt_context_size: int = 2048,
    tabdpt_n_ensembles: int = 8,
    tabdpt_temperature: float = 0.8,
    tabdpt_inf_batch_size: int = 512,
    seed: int = 0,
) -> Dict[str, float]:
    clf = make_classifier(
        model_name=model_name,
        device=device,
        tabdpt_inf_batch_size=tabdpt_inf_batch_size,
    )
    clf.fit(X_train, y_train)

    proba = predict_proba_full(
        clf,
        X_test,
        n_classes,
        model_name,
        tabdpt_context_size=tabdpt_context_size,
        tabdpt_n_ensembles=tabdpt_n_ensembles,
        tabdpt_temperature=tabdpt_temperature,
        seed=seed,
    )

    if str(model_name).strip().lower() == "tabpfn":
        preds = clf.predict(X_test).astype(int)
    else:
        preds = np.argmax(proba, axis=1).astype(int)

    met = compute_metrics(y_test, preds, proba, n_classes)
    met["avg_examples_used"] = float(X_train.shape[0])
    met["avg_features_used"] = float(X_train.shape[1])
    met["avg_feature_fraction_used"] = 1.0
    met["feature_reduction_x"] = 1.0
    met["feature_selection"] = "none"
    met["top_k_features"] = float(X_train.shape[1])
    met["n_used_queries"] = float(X_test.shape[0])
    met["n_skipped_local"] = 0.0
    return met


def eval_local_per_test(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    n_classes: int,
    device: str,
    smap: Dict[int, List[int]],
    *,
    model_name: str = "tabpfn",
    tabdpt_context_size: int = 2048,
    tabdpt_n_ensembles: int = 8,
    tabdpt_temperature: float = 0.8,
    tabdpt_inf_batch_size: int = 512,
    seed: int = 0,
    feature_selection: str = "none",
    top_k_features: int = 0,
    adaptive_feature_k: bool = False,
    min_k_features: int = 100,
    max_k_features: int = 2000,
    features_per_sample: float = 15.0,
    variance_pool_size: int = 5000,
    refine_retrieval: bool = False,
    refined_shots: int = 32,
    refinement_iterations: int = 1,
) -> Dict[str, float]:

    def _remap_local_labels(y):
        y = np.asarray(y, dtype=int).reshape(-1)
        local_classes = np.unique(y)
        g2l = {g: i for i, g in enumerate(local_classes)}
        l2g = {i: g for i, g in enumerate(local_classes)}
        y_local = np.array([g2l[v] for v in y], dtype=int)
        return local_classes, y_local, l2g

    def _expand_proba(p_local, local_classes):
        p_full = np.zeros(n_classes, dtype=float)
        for j, g in enumerate(local_classes):
            p_full[int(g)] = p_local[j]
        return p_full

    preds, truth, proba_rows, used_counts = [], [], [], []
    feature_counts = []
    decision_sources = []
    skipped_model_error: List[Tuple[int, str]] = []

    for tid in range(X_test.shape[0]):
        shot_ids = smap.get(tid, [])
        if len(shot_ids) == 0:
            continue

        # Remove duplicate and out-of-range row ids before indexing X_train.
        shot_ids = sorted({int(i) for i in shot_ids if 0 <= int(i) < X_train.shape[0]})
        if len(shot_ids) == 0:
            print(f"[SKIP invalid shot ids] tid={tid}")
            continue

        Xsub = X_train[shot_ids]
        ysub = y_train[shot_ids]
        xq = X_test[tid:tid + 1]

        unique_labels = np.unique(ysub)

        # Direct prediction does not require feature selection or model fitting.
        if unique_labels.size < 2:
            pred = int(unique_labels[0])
            p_full = np.zeros(n_classes, dtype=float)
            p_full[pred] = 1.0

            preds.append(pred)
            truth.append(int(y_test[tid]))
            proba_rows.append(p_full)
            used_counts.append(len(shot_ids))
            feature_counts.append(0)
            decision_sources.append("direct_single_class")

            print(f"[DIRECT] tid={tid} pred={pred}")
            continue

        current_shot_ids = list(shot_ids)
        selected_features = np.arange(X_train.shape[1], dtype=int)
        n_iterations = max(1, int(refinement_iterations)) if refine_retrieval else 1

        for iteration in range(n_iterations):
            Xsub = X_train[current_shot_ids]
            ysub = y_train[current_shot_ids]

            if adaptive_feature_k:
                current_k = choose_adaptive_feature_k(
                    ysub,
                    Xsub.shape[1],
                    min_k=int(min_k_features),
                    max_k=int(max_k_features),
                    features_per_sample=float(features_per_sample),
                )
            else:
                current_k = int(top_k_features)

            fs_method = str(feature_selection).strip().lower()
            if fs_method in {"adaptive_mi", "variance_then_mi"}:
                selected_features = select_variance_then_mi(
                    Xsub,
                    ysub,
                    variance_pool_size=int(variance_pool_size),
                    final_k=current_k,
                    seed=int(seed) + int(tid) + int(iteration),
                )
            else:
                selected_features = select_local_feature_indices(
                    Xsub,
                    ysub,
                    method=fs_method,
                    top_k_features=current_k,
                    seed=int(seed) + int(tid) + int(iteration),
                )

            if selected_features.size == 0:
                break

            if refine_retrieval:
                current_shot_ids = refine_local_shots(
                    X_train,
                    xq,
                    current_shot_ids,
                    selected_features,
                    final_n_shots=int(refined_shots),
                )
                if len(current_shot_ids) == 0:
                    break

        if selected_features.size == 0 or len(current_shot_ids) == 0:
            skipped_model_error.append((tid, "No selected features or refined shots"))
            print(f"[SKIP feature-selection] tid={tid}")
            continue

        Xsub = X_train[current_shot_ids]
        ysub = y_train[current_shot_ids]
        Xsub_model = Xsub[:, selected_features]
        xq_model = xq[:, selected_features]
        shot_ids = current_shot_ids

        # Refinement may create a single-class cohort.
        unique_labels = np.unique(ysub)
        if unique_labels.size < 2:
            pred = int(unique_labels[0])
            p_full = np.zeros(n_classes, dtype=float)
            p_full[pred] = 1.0
            preds.append(pred)
            truth.append(int(y_test[tid]))
            proba_rows.append(p_full)
            used_counts.append(len(shot_ids))
            feature_counts.append(int(selected_features.size))
            decision_sources.append("direct_after_refinement")
            continue

        local_classes, y_local, l2g = _remap_local_labels(ysub)

        clf = None
        local_device = device

        try:
            clf = make_classifier(
                model_name=model_name,
                device=local_device,
                tabdpt_inf_batch_size=tabdpt_inf_batch_size,
            )
            clf.fit(Xsub_model, y_local)

        except Exception as e:
            if "out of memory" in str(e).lower() and str(device).lower() == "cuda":
                print(f"[OOM → CPU fallback] tid={tid}")

                try:
                    del clf
                except Exception:
                    pass

                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

                clf = make_classifier(
                    model_name=model_name,
                    device="cpu",
                    tabdpt_inf_batch_size=tabdpt_inf_batch_size,
                )
                local_device = "cpu"
                clf.fit(Xsub_model, y_local)
            else:
                skipped_model_error.append((tid, str(e)))
                print(f"[SKIP error] tid={tid} err={e}")
                continue

        try:
            if model_name == "tabpfn":
                pred_local = int(clf.predict(xq_model)[0])
                p_local = np.asarray(clf.predict_proba(xq_model)[0], dtype=float)
            else:
                p_local = np.asarray(
                    clf.ensemble_predict_proba(
                        xq_model,
                        temperature=tabdpt_temperature,
                        context_size=tabdpt_context_size,
                        n_ensembles=tabdpt_n_ensembles,
                        seed=seed,
                    )[0],
                    dtype=float,
                )
                pred_local = int(np.argmax(p_local))

            pred = int(l2g[pred_local])
            p_full = _expand_proba(p_local, local_classes)

            preds.append(pred)
            truth.append(int(y_test[tid]))
            proba_rows.append(p_full)
            used_counts.append(len(shot_ids))
            feature_counts.append(int(selected_features.size))
            decision_sources.append("local_model" if local_device == device else "local_model_cpu_fallback")

        except Exception as e:
            skipped_model_error.append((tid, str(e)))
            print(f"[SKIP predict error] tid={tid} err={e}")
            continue

        finally:
            try:
                del clf
            except Exception:
                pass

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    if len(truth) == 0:
        raise RuntimeError("No usable queries")

    preds = np.array(preds, dtype=int)
    truth = np.array(truth, dtype=int)
    proba = np.vstack(proba_rows)

    met = compute_metrics(truth, preds, proba, n_classes)

    met["avg_examples_used"] = float(np.mean(used_counts))
    met["avg_features_used"] = float(np.mean(feature_counts)) if feature_counts else float("nan")
    met["avg_feature_fraction_used"] = float(np.mean(feature_counts) / X_train.shape[1]) if feature_counts and X_train.shape[1] > 0 else float("nan")
    met["feature_reduction_x"] = float(X_train.shape[1] / np.mean(feature_counts)) if feature_counts and np.mean(feature_counts) > 0 else float("nan")
    met["feature_selection"] = str(feature_selection)
    met["top_k_features"] = float(top_k_features)
    met["n_used_queries"] = float(len(truth))
    met["n_skipped_local"] = float(len(skipped_model_error))
    met["n_direct_single_class"] = float(sum(1 for s in decision_sources if s in {"direct_single_class", "direct_after_refinement"}))
    met["n_local_model"] = float(sum(1 for s in decision_sources if s in {"local_model", "local_model_cpu_fallback"}))
    met["n_local_model_cpu_fallback"] = float(sum(1 for s in decision_sources if s == "local_model_cpu_fallback"))

    direct_idx = [i for i, s in enumerate(decision_sources) if s in {"direct_single_class", "direct_after_refinement"}]
    model_idx = [i for i, s in enumerate(decision_sources) if s in {"local_model", "local_model_cpu_fallback"}]

    if direct_idx:
        met["acc_direct_single_class"] = float(accuracy_score(truth[direct_idx], preds[direct_idx]))
    else:
        met["acc_direct_single_class"] = float("nan")

    if model_idx:
        met["acc_local_model_only"] = float(accuracy_score(truth[model_idx], preds[model_idx]))
    else:
        met["acc_local_model_only"] = float("nan")

    print(
        f"[FINAL] total={len(truth)} "
        f"direct={int(met['n_direct_single_class'])} "
        f"model={int(met['n_local_model'])} "
        f"cpu_fallback={int(met['n_local_model_cpu_fallback'])}"
    )

    return met


# -------------------- SHOT MAP HELPERS --------------------

def _parse_shot_ids_cell(cell) -> List[int]:
    if cell is None or (isinstance(cell, float) and np.isnan(cell)):
        return []
    s = str(cell).strip()
    if not s:
        return []
    s = s.replace(",", " ")
    out: List[int] = []
    for p in s.split():
        try:
            out.append(int(p))
        except Exception:
            continue
    return out


def read_shot_map(path: Path) -> Dict[int, List[int]]:
    df = pd.read_csv(path)
    if "test_row_id" not in df.columns or "shot_row_ids" not in df.columns:
        raise ValueError(f"shot_map must contain columns: test_row_id, shot_row_ids. Found: {list(df.columns)}")

    smap: Dict[int, List[int]] = {}
    for _, r in df.iterrows():
        tid = int(r["test_row_id"])
        smap[tid] = _parse_shot_ids_cell(r["shot_row_ids"])
    return smap


# -------------------- SHOTMAP FILENAME PARSING --------------------

_NAME_RE = re.compile(
    r"^(?P<ds>.+?)(?:_shotmap)?__(?P<retr>.+?)__seed(?P<seed>\d+)(?:__.*)?(?:_shotmap)?(?:\(\d+\))?\.csv$",
    re.IGNORECASE,
)

_SIMPLE_RE = re.compile(
    r"^(?P<ds>.+?)(?:_shotmap)?(?:\(\d+\))?\.csv$",
    re.IGNORECASE,
)


@dataclass
class ShotMapMeta:
    dataset: str
    retrieval: str
    seed: int
    path: Path


def parse_shotmap_name(p: Path, default_seed: int) -> ShotMapMeta:
    m = _NAME_RE.match(p.name)
    if m:
        return ShotMapMeta(
            dataset=m.group("ds"),
            retrieval=m.group("retr"),
            seed=int(m.group("seed")),
            path=p,
        )

    m2 = _SIMPLE_RE.match(p.name)
    if m2:
        return ShotMapMeta(
            dataset=m2.group("ds"),
            retrieval="unknown",
            seed=int(default_seed),
            path=p,
        )

    return ShotMapMeta(dataset=p.stem, retrieval="unknown", seed=int(default_seed), path=p)


def index_shotmaps(shotmaps_dir: Path, default_seed: int) -> Dict[str, List[ShotMapMeta]]:
    out: Dict[str, List[ShotMapMeta]] = {}
    for p in sorted(shotmaps_dir.glob("*.csv")):
        meta = parse_shotmap_name(p, default_seed=default_seed)
        out.setdefault(meta.dataset, []).append(meta)
    return out


def all_indexed_shotmaps(sm_index: Dict[str, List[ShotMapMeta]]) -> List[ShotMapMeta]:
    """Flatten the indexed shotmaps while preserving deterministic ordering."""
    out: List[ShotMapMeta] = []
    for ds in sorted(sm_index):
        out.extend(sorted(sm_index[ds], key=lambda m: str(m.path)))
    return out


def _normalize_dataset_key(name: str) -> str:
    name = str(name).strip().lower()
    for suffix in ["_shotmap", "_expression", "_pam50_expression", "_pam50"]:
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return re.sub(r"[^a-z0-9]+", "_", name).strip("_")


def find_matching_shotmaps(
    sm_index: Dict[str, List[ShotMapMeta]],
    ds_name: str,
    split_seed: int,
    *,
    allow_name_fallback: bool = True,
) -> Tuple[List[ShotMapMeta], str]:
    """Return shotmaps for a dataset and seed.

    Normal ARASH outputs use:
        <dataset>__<retrieval>__seed<seed>_shotmap.csv

    For quick experiments, the CSV may be named data.csv while the shotmap keeps
    its original dataset prefix, for example:
        parkinsons_clean_label_last__boundary_extra_cluster_objective_dpp_feature__seed42_shotmap.csv

    In that case, exact matching finds nothing. If there is exactly one dataset
    loaded and the requested seed is present in the shotmap folder, the fallback
    uses all shotmaps with that seed. This lets data.csv work without renaming
    the shotmap.
    """
    exact = [m for m in sm_index.get(ds_name, []) if int(m.seed) == int(split_seed)]
    if exact:
        return exact, "exact_dataset_name"

    # Robust matching for names such as:
    #   tcga_brca_pam50_expression.csv
    #   tcga_brca_pam50_expression__cluster_knn_feature__seed42_shotmap.csv
    norm_ds = _normalize_dataset_key(ds_name)
    normalized_matches = []
    for m in all_indexed_shotmaps(sm_index):
        if int(m.seed) != int(split_seed):
            continue
        norm_m = _normalize_dataset_key(m.dataset)
        if norm_m == norm_ds or norm_m.startswith(norm_ds) or norm_ds.startswith(norm_m):
            normalized_matches.append(m)
    if normalized_matches:
        return normalized_matches, "normalized_dataset_name"

    if not allow_name_fallback:
        return [], "none"

    seed_matches = [m for m in all_indexed_shotmaps(sm_index) if int(m.seed) == int(split_seed)]
    if seed_matches:
        return seed_matches, "seed_only_fallback"

    return [], "none"


# -------------------- CSV DATASET LOADING --------------------

def _safe_stratify(y: np.ndarray) -> Optional[np.ndarray]:
    y = np.asarray(y).reshape(-1)
    if y.size < 4:
        return None
    try:
        vc = pd.Series(y).value_counts(dropna=False)
        if vc.min() < 2:
            return None
        return y
    except Exception:
        return None


def _is_probably_regression(y: pd.Series) -> bool:
    if pd.api.types.is_numeric_dtype(y):
        nunq = int(y.nunique(dropna=True))
        n = int(y.shape[0])
        if n == 0:
            return False
        return (nunq > 50) and (nunq / max(1, n) > 0.2)
    return False


def load_csv_dataset(
    csv_path: Path,
    *,
    label_col: Optional[str],
    label_last: bool,
    drop_cols: List[str],
) -> Tuple[pd.DataFrame, pd.Series]:
    df = pd.read_csv(csv_path)
    if df.shape[0] == 0:
        raise ValueError(f"Empty CSV: {csv_path}")

    # Always remove identifier columns from the model input. They must never be
    # treated as categorical features during TCGA-BRCA evaluation.
    auto_drop = {"SAMPLE_ID", "PATIENT_ID"}
    requested_drop = set(drop_cols or [])
    cols_to_drop = auto_drop | requested_drop
    existing_drop = [c for c in df.columns if c in cols_to_drop]
    if existing_drop:
        print(f"[data] dropping non-feature columns: {existing_drop}")
        df = df.drop(columns=existing_drop)

    if label_col is not None:
        if label_col not in df.columns:
            raise ValueError(f"--label-col '{label_col}' not found in columns for: {csv_path}")
        y = df[label_col]
        X = df.drop(columns=[label_col])
    else:
        if not label_last:
            raise ValueError("Either provide --label-col or set --label-last.")
        y = df.iloc[:, -1]
        X = df.iloc[:, :-1]

    return X.copy(), y.copy()


def df_to_num_cat_matrices(X: pd.DataFrame) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    num_cols = X.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in X.columns if c not in num_cols]

    N = X[num_cols].to_numpy(dtype=np.float32, copy=False) if num_cols else np.zeros((len(X), 0), dtype=np.float32)
    if cat_cols:
        C = X[cat_cols].astype(object).to_numpy(dtype=object, copy=False)
    else:
        C = None
    return N, C


def encode_categorical_from_train(C_train: np.ndarray, C_other: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    if C_train.ndim == 1:
        C_train = C_train.reshape(-1, 1)
    if C_other.ndim == 1:
        C_other = C_other.reshape(-1, 1)

    n_cols = C_train.shape[1]
    out_train = np.empty_like(C_train, dtype=np.int32)
    out_other = np.empty_like(C_other, dtype=np.int32)

    for j in range(n_cols):
        s_tr = pd.Series(C_train[:, j]).astype("string")
        cats = pd.Index(s_tr.dropna().unique())

        tr_cat = pd.Categorical(s_tr, categories=cats)
        out_train[:, j] = tr_cat.codes.astype(np.int32)

        s_ot = pd.Series(C_other[:, j]).astype("string")
        ot_cat = pd.Categorical(s_ot, categories=cats)
        out_other[:, j] = ot_cat.codes.astype(np.int32)

    return out_train, out_other


def build_X(N: np.ndarray, C: Optional[np.ndarray]) -> np.ndarray:
    N = np.asarray(N, dtype=np.float32)
    if C is None:
        return N
    C = np.asarray(C, dtype=np.float32)
    return np.concatenate([N, C], axis=1)


def load_train_test_csv_split(
    csv_path: Path,
    *,
    split_seed: int,
    test_size: float,
    val_size: float,
    train_plus_val: bool,
    label_col: Optional[str],
    label_last: bool,
    drop_cols: List[str],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    X, y_ser = load_csv_dataset(
        csv_path,
        label_col=label_col,
        label_last=label_last,
        drop_cols=drop_cols,
    )

    is_reg = _is_probably_regression(y_ser)
    y_raw = y_ser.to_numpy()
    strat = None if is_reg else _safe_stratify(y_raw)

    X_tr, X_te, y_tr, y_te = train_test_split(
        X,
        y_raw,
        test_size=float(test_size),
        random_state=int(split_seed),
        shuffle=True,
        stratify=strat,
    )

    X_va = None
    y_va = None
    if float(val_size) > 0.0:
        strat2 = None if is_reg else _safe_stratify(y_tr)
        X_tr2, X_va2, y_tr2, y_va2 = train_test_split(
            X_tr,
            y_tr,
            test_size=float(val_size),
            random_state=int(split_seed),
            shuffle=True,
            stratify=strat2,
        )
        X_tr, y_tr = X_tr2, y_tr2
        X_va, y_va = X_va2, y_va2

    N_tr, C_tr = df_to_num_cat_matrices(X_tr)
    N_te, C_te = df_to_num_cat_matrices(X_te)

    if train_plus_val:
        if X_va is None or y_va is None:
            raise ValueError("--train-plus-val requires --val-size > 0")

        N_va, C_va = df_to_num_cat_matrices(X_va)
        y_va = np.asarray(y_va).reshape(-1)

        N_tr = np.concatenate([N_tr, N_va], axis=0)
        y_tr = np.concatenate([np.asarray(y_tr).reshape(-1), y_va], axis=0)

        if C_tr is None and C_va is None:
            C_tr = None
        else:
            if C_tr is None:
                C_tr = np.zeros((N_tr.shape[0] - N_va.shape[0], 0), dtype=object)
            if C_va is None:
                C_va = np.zeros((N_va.shape[0], 0), dtype=object)
            C_tr = np.concatenate([C_tr, C_va], axis=0)

    if C_tr is not None:
        if C_te is None:
            C_te = np.zeros((N_te.shape[0], C_tr.shape[1]), dtype=object)
        C_tr_enc, C_te_enc = encode_categorical_from_train(C_tr, C_te)
    else:
        C_tr_enc, C_te_enc = None, None

    X_train = build_X(N_tr, C_tr_enc)
    X_test = build_X(N_te, C_te_enc)

    return X_train, np.asarray(y_tr).reshape(-1), X_test, np.asarray(y_te).reshape(-1)


def encode_labels_global(y_train_raw: np.ndarray, y_test_raw: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    ytr = np.asarray(y_train_raw).reshape(-1)
    yte = np.asarray(y_test_raw).reshape(-1)

    all_y = np.concatenate([ytr, yte])
    classes = np.unique(all_y)
    cls_to_id = {c: i for i, c in enumerate(classes)}

    y_train = np.array([cls_to_id[c] for c in ytr], dtype=int)
    y_test = np.array([cls_to_id[c] for c in yte], dtype=int)
    return classes, y_train, y_test


def list_csv_datasets(root: Path) -> List[Tuple[str, Path]]:
    subdirs = [p for p in sorted(root.iterdir()) if p.is_dir()]
    flat_csvs = [p for p in sorted(root.iterdir()) if p.is_file() and p.suffix.lower() == ".csv"]

    out: List[Tuple[str, Path]] = []
    if subdirs:
        for d in subdirs:
            csvs = [p for p in sorted(d.iterdir()) if p.is_file() and p.suffix.lower() == ".csv"]
            if len(csvs) == 1:
                out.append((d.name, csvs[0]))
        return out

    for p in flat_csvs:
        out.append((p.stem, p))
    return out


# -------------------- MAIN --------------------

def main() -> None:
    ap = argparse.ArgumentParser()

    ap.add_argument("--root-dir", required=True, type=str,
                    help="Folder containing CSV datasets (flat or subfolders).")
    ap.add_argument("--shotmaps-dir", required=True, type=str,
                    help="Folder containing shotmap CSVs.")
    ap.add_argument("--out-dir", required=True, type=str,
                    help="Write one output CSV per dataset, per split seed here.")

    ap.add_argument("--models", nargs="+", default=["tabpfn"], choices=["tabpfn", "tabdpt"])
    ap.add_argument("--device", default="cuda", choices=["cpu", "cuda"])
    ap.add_argument("--run-local", action="store_true")
    ap.add_argument(
        "--skip-full-train",
        action="store_true",
        help="Skip FULL_TRAIN and evaluate only the provided ARASH shotmaps.",
    )
    ap.add_argument(
        "--feature-selection",
        default="none",
        choices=["none", "variance", "mutual_info", "adaptive_mi", "variance_then_mi"],
        help="Optional local feature selection applied after reading each shotmap.",
    )
    ap.add_argument(
        "--top-k-features",
        type=int,
        default=0,
        help="Fixed number of local features to keep. Use 0 to keep all features.",
    )
    ap.add_argument("--adaptive-feature-k", action="store_true",
                    help="Choose a separate feature budget for each query.")
    ap.add_argument("--min-k-features", type=int, default=100)
    ap.add_argument("--max-k-features", type=int, default=2000)
    ap.add_argument("--features-per-sample", type=float, default=15.0)
    ap.add_argument("--variance-pool-size", type=int, default=5000,
                    help="Candidate pool retained by variance before local MI ranking.")
    ap.add_argument("--refine-retrieval", action="store_true",
                    help="Refine ARASH shots in the selected feature subspace.")
    ap.add_argument("--refined-shots", type=int, default=32)
    ap.add_argument("--refinement-iterations", type=int, default=1)

    ap.add_argument("--skip-missing-shotmap", action="store_true")
    ap.add_argument(
        "--disable-shotmap-name-fallback",
        action="store_true",
        help=(
            "Disable seed-only shotmap matching. By default, if dataset-name matching "
            "fails, the evaluator can still use shotmaps with the requested seed. "
            "This is useful when the data file is named data.csv but the shotmap "
            "prefix is the original dataset name."
        ),
    )
    ap.add_argument("--master-csv", default="", type=str,
                    help="Optional combined CSV across all datasets, all split seeds, and all models.")

    ap.add_argument("--test-size", type=float, default=0.2)
    ap.add_argument("--val-size", type=float, default=0.0)
    ap.add_argument("--train-plus-val", action="store_true")

    ap.add_argument("--label-col", type=str, default=None)
    ap.add_argument("--label-last", "--label_last", dest="label_last", action="store_true")

    ap.add_argument("--drop-cols", nargs="*", type=str, default=[])

    ap.add_argument("--split-seed", type=int, nargs="+", default=[42])

    ap.add_argument("--default-seed", default=1, type=int)

    ap.add_argument("--tabdpt-context-size", type=int, default=2048)
    ap.add_argument("--tabdpt-n-ensembles", type=int, default=8)
    ap.add_argument("--tabdpt-temperature", type=float, default=0.8)
    ap.add_argument("--tabdpt-inf-batch-size", type=int, default=512)

    args = ap.parse_args()

    split_seeds = [int(s) for s in args.split_seed]
    models = [str(m).strip().lower() for m in args.models]

    root = Path(args.root_dir).expanduser().resolve()
    shotmaps_dir = Path(args.shotmaps_dir).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not root.exists():
        raise FileNotFoundError(f"--root-dir not found: {root}")
    if not shotmaps_dir.exists():
        raise FileNotFoundError(f"--shotmaps-dir not found: {shotmaps_dir}")
    if not args.run_local:
        print("[warn] --run-local was not provided; shotmaps will not be evaluated.")

    if (args.label_col is None) and (not args.label_last):
        raise ValueError("Provide --label-col or set --label-last.")

    if bool(args.train_plus_val) and float(args.val_size) <= 0.0:
        raise ValueError("--train-plus-val requires --val-size > 0.")

    sm_index = index_shotmaps(shotmaps_dir, default_seed=int(args.default_seed))
    datasets = list_csv_datasets(root)
    if not datasets:
        raise RuntimeError(f"No CSV datasets found under: {root}")

    all_rows: List[Dict[str, object]] = []

    for split_seed in split_seeds:
        print(f"[info] evaluating split_seed={split_seed}")

        for ds_name, csv_path in datasets:
            metas, match_mode = find_matching_shotmaps(
                sm_index,
                ds_name,
                int(split_seed),
                allow_name_fallback=not bool(args.disable_shotmap_name_fallback),
            )

            print(
                f"[debug] dataset={ds_name} split_seed={split_seed} "
                f"matched_shotmaps={len(metas)} match_mode={match_mode}"
            )
            if match_mode == "seed_only_fallback":
                print(
                    f"[warn] No exact shotmap prefix matched dataset '{ds_name}'. "
                    f"Using seed-only shotmap fallback. This is expected when the CSV is named "
                    f"data.csv but the shotmap keeps its original dataset prefix."
                )
            for m in metas:
                print(f"        matched: {m.path.name} | parsed_dataset={m.dataset} | retrieval={m.retrieval} | seed={m.seed}")

            if not metas:
                if args.skip_missing_shotmap:
                    continue
                available = ", ".join(
                    sorted({f"{m.dataset}:seed{m.seed}" for m in all_indexed_shotmaps(sm_index)})
                )
                raise RuntimeError(
                    f"No shotmaps matched dataset '{ds_name}' with seed={split_seed} in {shotmaps_dir}. "
                    f"Available parsed shotmaps: {available or 'none'}"
                )

            try:
                X_train, y_train_raw, X_test, y_test_raw = load_train_test_csv_split(
                    csv_path,
                    split_seed=int(split_seed),
                    test_size=float(args.test_size),
                    val_size=float(args.val_size),
                    train_plus_val=bool(args.train_plus_val),
                    label_col=args.label_col,
                    label_last=bool(args.label_last),
                    drop_cols=list(args.drop_cols),
                )
                classes, y_train, y_test = encode_labels_global(y_train_raw, y_test_raw)
                n_classes = int(len(classes))
            except Exception as e:
                print(f"[{ds_name}] split_seed={split_seed} load failed: {type(e).__name__}: {e}")
                continue

            ds_rows: List[Dict[str, object]] = []

            # FULL_TRAIN once per model
            for model_name in ([] if args.skip_full_train else models):
                try:
                    mem_start = _memory_start(args.device)
                    full_metrics = eval_full_train(
                        X_train,
                        y_train,
                        X_test,
                        y_test,
                        n_classes,
                        args.device,
                        model_name=model_name,
                        tabdpt_context_size=int(args.tabdpt_context_size),
                        tabdpt_n_ensembles=int(args.tabdpt_n_ensembles),
                        tabdpt_temperature=float(args.tabdpt_temperature),
                        tabdpt_inf_batch_size=int(args.tabdpt_inf_batch_size),
                        seed=int(split_seed),
                    )
                    full_metrics.update(_memory_end(args.device, mem_start))

                    r = dict(
                        split_seed=int(split_seed),
                        model=model_name,
                        dataset=ds_name,
                        shotmap_file="",
                        retrieval="FULL_TRAIN",
                        seed=int(split_seed),
                        method="FULL_TRAIN",
                        train_size=int(X_train.shape[0]),
                        status="ok",
                        error_msg="",
                    )
                    r.update(full_metrics)
                    ds_rows.append(r)

                except Exception as e:
                    print(
                        f"[{ds_name}] split_seed={split_seed} model={model_name} FULL_TRAIN failed: "
                        f"{type(e).__name__}: {e}"
                    )
                    ds_rows.append(dict(
                        split_seed=int(split_seed),
                        model=model_name,
                        dataset=ds_name,
                        shotmap_file="",
                        retrieval="FULL_TRAIN",
                        seed=int(split_seed),
                        method="FULL_TRAIN",
                        train_size=int(X_train.shape[0]),
                        **_memory_nan_fields(),
                        avg_examples_used=np.nan,
                        avg_features_used=np.nan,
                        avg_feature_fraction_used=np.nan,
                        feature_reduction_x=np.nan,
                        feature_selection=str(args.feature_selection),
                        top_k_features=float(args.top_k_features),
                        n_used_queries=np.nan,
                        n_skipped_local=np.nan,
                        n_direct_single_class=np.nan,
                        n_local_model=np.nan,
                        n_local_model_cpu_fallback=np.nan,
                        acc_direct_single_class=np.nan,
                        acc_local_model_only=np.nan,
                        acc=np.nan,
                        balAcc=np.nan,
                        macroF1=np.nan,
                        RecMin=np.nan,
                        AUC_macro_ovr=np.nan,
                        status="failed",
                        error_msg=f"{type(e).__name__}: {e}",
                    ))

            # LOCAL_PER_TEST for all shotmaps and all models
            if args.run_local:
                for meta in metas:
                    try:
                        smap = read_shot_map(meta.path)
                    except Exception as e:
                        print(
                            f"[{ds_name}] split_seed={split_seed} shotmap {meta.path.name} read failed: "
                            f"{type(e).__name__}: {e}"
                        )
                        for model_name in models:
                            ds_rows.append(dict(
                                split_seed=int(split_seed),
                                model=model_name,
                                dataset=ds_name,
                                shotmap_file=meta.path.name,
                                retrieval=meta.retrieval,
                                seed=int(meta.seed),
                                method="LOCAL_PER_TEST",
                                train_size=-1,
                                **_memory_nan_fields(),
                                avg_examples_used=np.nan,
                                avg_features_used=np.nan,
                                avg_feature_fraction_used=np.nan,
                                feature_reduction_x=np.nan,
                                feature_selection=str(args.feature_selection),
                                top_k_features=float(args.top_k_features),
                                n_used_queries=np.nan,
                                n_skipped_local=np.nan,
                                n_direct_single_class=np.nan,
                                n_local_model=np.nan,
                                n_local_model_cpu_fallback=np.nan,
                                acc_direct_single_class=np.nan,
                                acc_local_model_only=np.nan,
                                acc=np.nan,
                                balAcc=np.nan,
                                macroF1=np.nan,
                                RecMin=np.nan,
                                AUC_macro_ovr=np.nan,
                                status="failed",
                                error_msg=f"read_shot_map failed: {type(e).__name__}: {e}",
                            ))
                        continue

                    for model_name in models:
                        try:
                            mem_start = _memory_start(args.device)
                            met = eval_local_per_test(
                                X_train,
                                y_train,
                                X_test,
                                y_test,
                                n_classes,
                                args.device,
                                smap,
                                model_name=model_name,
                                tabdpt_context_size=int(args.tabdpt_context_size),
                                tabdpt_n_ensembles=int(args.tabdpt_n_ensembles),
                                tabdpt_temperature=float(args.tabdpt_temperature),
                                tabdpt_inf_batch_size=int(args.tabdpt_inf_batch_size),
                                seed=int(split_seed),
                                feature_selection=str(args.feature_selection),
                                top_k_features=int(args.top_k_features),
                                adaptive_feature_k=bool(args.adaptive_feature_k),
                                min_k_features=int(args.min_k_features),
                                max_k_features=int(args.max_k_features),
                                features_per_sample=float(args.features_per_sample),
                                variance_pool_size=int(args.variance_pool_size),
                                refine_retrieval=bool(args.refine_retrieval),
                                refined_shots=int(args.refined_shots),
                                refinement_iterations=int(args.refinement_iterations),
                            )
                            met.update(_memory_end(args.device, mem_start))

                            r = dict(
                                split_seed=int(split_seed),
                                model=model_name,
                                dataset=ds_name,
                                shotmap_file=meta.path.name,
                                retrieval=meta.retrieval,
                                seed=int(meta.seed),
                                method="LOCAL_PER_TEST",
                                train_size=-1,
                                status="ok",
                                error_msg="",
                            )
                            r.update(met)
                            ds_rows.append(r)

                        except Exception as e:
                            print(
                                f"[{ds_name}] split_seed={split_seed} model={model_name} shotmap {meta.path.name} failed: "
                                f"{type(e).__name__}: {e}"
                            )
                            ds_rows.append(dict(
                                split_seed=int(split_seed),
                                model=model_name,
                                dataset=ds_name,
                                shotmap_file=meta.path.name,
                                retrieval=meta.retrieval,
                                seed=int(meta.seed),
                                method="LOCAL_PER_TEST",
                                train_size=-1,
                                **_memory_nan_fields(),
                                avg_examples_used=np.nan,
                                avg_features_used=np.nan,
                                avg_feature_fraction_used=np.nan,
                                feature_reduction_x=np.nan,
                                feature_selection=str(args.feature_selection),
                                top_k_features=float(args.top_k_features),
                                n_used_queries=np.nan,
                                n_skipped_local=np.nan,
                                n_direct_single_class=np.nan,
                                n_local_model=np.nan,
                                n_local_model_cpu_fallback=np.nan,
                                acc_direct_single_class=np.nan,
                                acc_local_model_only=np.nan,
                                acc=np.nan,
                                balAcc=np.nan,
                                macroF1=np.nan,
                                RecMin=np.nan,
                                AUC_macro_ovr=np.nan,
                                status="failed",
                                error_msg=f"{type(e).__name__}: {e}",
                            ))

            if not ds_rows:
                continue

            df = pd.DataFrame(ds_rows)
            col_order = [
                "split_seed",
                "model",
                "dataset",
                "shotmap_file",
                "retrieval",
                "seed",
                "method",
                "train_size",
                "cpu_rss_before_mb",
                "cpu_rss_after_mb",
                "cpu_rss_delta_mb",
                "gpu_peak_allocated_mb",
                "gpu_peak_reserved_mb",
                "avg_examples_used",
                "avg_features_used",
                "avg_feature_fraction_used",
                "feature_reduction_x",
                "feature_selection",
                "top_k_features",
                "n_used_queries",
                "n_skipped_local",
                "n_direct_single_class",
                "n_local_model",
                "n_local_model_cpu_fallback",
                "acc_direct_single_class",
                "acc_local_model_only",
                "acc",
                "balAcc",
                "macroF1",
                "RecMin",
                "AUC_macro_ovr",
                "status",
                "error_msg",
            ]
            for c in col_order:
                if c not in df.columns:
                    df[c] = np.nan
            df = df[col_order]

            out_csv = out_dir / f"{ds_name}__splitseed{split_seed}.csv"
            df.to_csv(out_csv, index=False)
            print(f"[{ds_name}] split_seed={split_seed} wrote {out_csv} rows={df.shape[0]}")

            all_rows.extend(ds_rows)

    if args.master_csv and all_rows:
        master = pd.DataFrame(all_rows)
        col_order = [
            "split_seed",
            "model",
            "dataset",
            "shotmap_file",
            "retrieval",
            "seed",
            "method",
            "train_size",
            "cpu_rss_before_mb",
            "cpu_rss_after_mb",
            "cpu_rss_delta_mb",
            "gpu_peak_allocated_mb",
            "gpu_peak_reserved_mb",
            "avg_examples_used",
            "avg_features_used",
            "avg_feature_fraction_used",
            "feature_reduction_x",
            "feature_selection",
            "top_k_features",
            "n_used_queries",
            "n_skipped_local",
            "n_direct_single_class",
            "n_local_model",
            "n_local_model_cpu_fallback",
            "acc_direct_single_class",
            "acc_local_model_only",
            "acc",
            "balAcc",
            "macroF1",
            "RecMin",
            "AUC_macro_ovr",
            "status",
            "error_msg",
        ]
        for c in col_order:
            if c not in master.columns:
                master[c] = np.nan
        master = master[col_order]

        p = Path(args.master_csv).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        master.to_csv(p, index=False)
        print("Wrote master:", str(p), "rows=", master.shape[0])


if __name__ == "__main__":
    main()


  # --root-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_data"
  # --shotmaps-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_shotmaps"
  # --out-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/results_var_mi_500"
  # --models tabpfn
  # --device cuda
  # --label-col LABEL
  # --drop-cols SAMPLE_ID PATIENT_ID
  # --test-size 0.2
  # --split-seed 42
  # --run-local
  # --skip-full-train
  # --feature-selection variance_then_mi
  # --top-k-features 500
  # --variance-pool-size 5000
  # --master-csv "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/results_var_mi_500/master.csv"
  ################################
# python tcga_brca_shotmap_eval_adaptive.py \
#   --root-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_data" \
#   --shotmaps-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/tcga_brca_shotmaps" \
#   --out-dir "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/results_joint_adaptive" \
#   --models tabpfn \
#   --device cuda \
#   --label-col LABEL \
#   --drop-cols SAMPLE_ID PATIENT_ID \
#   --test-size 0.2 \
#   --split-seed 42 \
#   --run-local \
#   --skip-full-train \
#   --feature-selection adaptive_mi \
#   --adaptive-feature-k \
#   --min-k-features 100 \
#   --max-k-features 2000 \
#   --features-per-sample 15 \
#   --variance-pool-size 5000 \
#   --refine-retrieval \
#   --refined-shots 32 \
#   --refinement-iterations 1 \
#   --master-csv "/mnt/c/Users/jamalids/prompt-engineering/raf/health/dataset/results_joint_adaptive/master.csv"