#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.cluster import AgglomerativeClustering, Birch, KMeans, MiniBatchKMeans
from sklearn.metrics import silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.decomposition import PCA
from sklearn.neighbors import NearestNeighbors

# optional kmodes / kprototypes
_HAS_KMODES = False
try:
    from kmodes.kmodes import KModes  # type: ignore
    from kmodes.kprototypes import KPrototypes  # type: ignore
    _HAS_KMODES = True
except Exception:
    KModes = None  # type: ignore
    KPrototypes = None  # type: ignore


@dataclass
class DatasetProfile:
    n_samples: int
    n_features: int
    cat_frac: float
    hopkins: float
    anisotropy: float
    outlier_frac: float
    candidate_family: List[str]
    recommended_k_candidates: List[int]


@dataclass
class AutoClusterFit:
    model: object
    train_labels: np.ndarray
    clusterer_name: str
    best_k: int
    best_silhouette: float
    best_purity: float
    best_balance: float
    best_score: float
    best_profile_bonus: float
    dataset_profile: DatasetProfile
    score_table: List[Dict[str, float]]


def _safe_silhouette(X: np.ndarray, labels: np.ndarray, metric: str = "euclidean") -> float:
    labels = np.asarray(labels, dtype=int)
    uniq = np.unique(labels)
    if uniq.size < 2 or uniq.size >= X.shape[0]:
        return -1.0
    try:
        return float(silhouette_score(X, labels, metric=metric))
    except Exception:
        return -1.0


def _cluster_label_purity(labels: np.ndarray, y: np.ndarray) -> float:
    labels = np.asarray(labels, dtype=int)
    y = np.asarray(y).reshape(-1)
    if labels.shape[0] != y.shape[0] or y.shape[0] == 0:
        return 0.0

    total_majority = 0
    for cid in np.unique(labels):
        idx = np.where(labels == cid)[0]
        yc = y[idx]
        if yc.size == 0:
            continue
        _, counts = np.unique(yc, return_counts=True)
        total_majority += int(np.max(counts))
    return float(total_majority / len(y))


def _cluster_balance_score(labels: np.ndarray) -> float:
    labels = np.asarray(labels, dtype=int)
    _, counts = np.unique(labels, return_counts=True)
    if counts.size == 0:
        return 0.0
    mean_sz = float(np.mean(counts))
    if mean_sz <= 0.0:
        return 0.0
    cv = float(np.std(counts) / mean_sz)
    return float(1.0 / (1.0 + cv))


def _tiny_cluster_penalty(labels: np.ndarray, min_size: int = 3) -> float:
    labels = np.asarray(labels, dtype=int)
    _, counts = np.unique(labels, return_counts=True)
    if counts.size == 0:
        return 1.0
    return float(np.mean(counts < int(min_size)))


def compute_hopkins_statistic(X: np.ndarray, seed: int = 42, sample_cap: int = 256) -> float:
    X = np.asarray(X, dtype=np.float32)
    n, d = X.shape
    if n < 20 or d == 0:
        return 0.5

    m = min(sample_cap, max(10, n // 10), n - 1)
    rng = np.random.default_rng(int(seed))
    sample_idx = rng.choice(n, size=m, replace=False)
    Xs = X[sample_idx]

    mins = np.min(X, axis=0)
    maxs = np.max(X, axis=0)
    if np.any(maxs <= mins):
        return 0.5
    U = rng.uniform(mins, maxs, size=(m, d)).astype(np.float32)

    nn = NearestNeighbors(n_neighbors=2, metric="euclidean").fit(X)
    dist_x, _ = nn.kneighbors(Xs, n_neighbors=2)
    w = dist_x[:, 1]

    dist_u, _ = nn.kneighbors(U, n_neighbors=1)
    u = dist_u[:, 0]

    denom = float(np.sum(u) + np.sum(w))
    if denom <= 1e-12:
        return 0.5
    return float(np.sum(u) / denom)


def compute_anisotropy(X: np.ndarray, max_components: int = 16) -> float:
    X = np.asarray(X, dtype=np.float32)
    n, d = X.shape
    if n < 3 or d < 2:
        return 1.0

    k = int(min(max_components, d, n - 1))
    if k < 2:
        return 1.0

    try:
        pca = PCA(n_components=k, svd_solver="auto", random_state=0)
        pca.fit(X)
        vals = np.asarray(pca.explained_variance_, dtype=np.float64)
        vals = vals[vals > 1e-12]
        if vals.size < 2:
            return 1.0
        return float(vals[0] / vals[-1])
    except Exception:
        return 1.0


def compute_outlier_fraction(X: np.ndarray, seed: int = 42, sample_cap: int = 3000) -> float:
    X = np.asarray(X, dtype=np.float32)
    n = X.shape[0]
    if n < 20:
        return 0.0

    rng = np.random.default_rng(int(seed))
    if n > sample_cap:
        idx = rng.choice(n, size=sample_cap, replace=False)
        Xw = X[idx]
    else:
        Xw = X

    k = min(6, len(Xw) - 1)
    if k < 2:
        return 0.0

    nn = NearestNeighbors(n_neighbors=k, metric="euclidean").fit(Xw)
    dist, _ = nn.kneighbors(Xw, n_neighbors=k)
    # distance to 5th-ish neighbor or last available
    score = dist[:, -1]
    med = float(np.median(score))
    mad = float(np.median(np.abs(score - med)))
    if mad <= 1e-12:
        return 0.0
    z = 0.6745 * (score - med) / mad
    return float(np.mean(z > 3.5))


def _use_kmodes_kprototypes(
    mixed_for_kprototypes: Optional[np.ndarray],
    categorical_indices_for_kprototypes: Optional[List[int]],
) -> Tuple[bool, bool]:
    use_kmodes = False
    use_kproto = False
    if _HAS_KMODES and mixed_for_kprototypes is not None and categorical_indices_for_kprototypes is not None:
        X_mix = np.asarray(mixed_for_kprototypes)
        n_total_mixed = int(X_mix.shape[1]) if X_mix.ndim == 2 else 0
        n_cat_mixed = int(len(categorical_indices_for_kprototypes))
        use_kmodes = (n_total_mixed > 0 and n_cat_mixed == n_total_mixed)
        use_kproto = (n_total_mixed > 0 and 0 < n_cat_mixed < n_total_mixed)
    return use_kmodes, use_kproto


def _profile_to_candidate_family(
    *,
    n: int,
    d: int,
    cat_frac: float,
    hopkins: float,
    anisotropy: float,
    outlier_frac: float,
    mixed_for_kprototypes: Optional[np.ndarray],
    categorical_indices_for_kprototypes: Optional[List[int]],
) -> List[str]:
    use_kmodes, use_kproto = _use_kmodes_kprototypes(
        mixed_for_kprototypes=mixed_for_kprototypes,
        categorical_indices_for_kprototypes=categorical_indices_for_kprototypes,
    )

    family: List[str] = []

    if cat_frac >= (1.0 / 3.0):
        if use_kmodes:
            family.append("kmodes")
        if use_kproto:
            family.append("kprototypes")

    if n > 200_000 or d > 256:
        family.append("minibatchkmeans")

    if n > 20_000 and hopkins > 0.60 and outlier_frac <= 0.10:
        family.append("birch")

    if anisotropy > 5.0 and d <= 128:
        if n <= 10_000:
            family.append("agglomerative")
        elif n <= 100_000:
            family.append("gmm")

    if hopkins < 0.55:
        family.append("kmeans")

    if not family:
        if n > 5000:
            family.extend(["minibatchkmeans", "kmeans"])
        else:
            family.extend(["kmeans", "birch", "gmm", "agglomerative"])

    # Conservative fallback always available
    if "kmeans" not in family:
        family.append("kmeans")

    # Add a couple of safe backups if not already there
    if n > 5000 and "minibatchkmeans" not in family:
        family.append("minibatchkmeans")
    if hopkins > 0.60 and "birch" not in family and n > 5000:
        family.append("birch")

    # Deduplicate while preserving order
    out: List[str] = []
    seen = set()
    for algo in family:
        if algo not in seen:
            out.append(algo)
            seen.add(algo)
    return out


def recommend_k_candidates_from_profile(
    *,
    n: int,
    d: int,
    hopkins: float,
    anisotropy: float,
    outlier_frac: float,
    max_k: int = 32,
) -> List[int]:
    if n < 50:
        ks = [2, 3, 4]
    elif n < 200:
        ks = [ 4, 6, 8]
    elif n < 1000:
        ks = [4, 6, 8, 12, 16]
    elif n < 5000:
        ks = [ 4, 6, 8, 12, 16, 24]
    else:
        ks = [ 4, 8, 12, 16, 24, 32]

    if hopkins < 0.55:
        ks = [k for k in ks if k <= 6]

    if outlier_frac > 0.10:
        ks = [k for k in ks if k <= 12]

    if anisotropy > 5.0 and 12 not in ks:
        ks.append(12)

    k_max = min(max_k, max(2, n - 1))
    ks = sorted({int(k) for k in ks if 2 <= int(k) <= k_max})
    if not ks:
        ks = [min(2, max(2, n - 1))]
    return ks


def profile_dataset(
    *,
    Z_train: np.ndarray,
    cat_frac: float,
    seed: int,
    mixed_for_kprototypes: Optional[np.ndarray] = None,
    categorical_indices_for_kprototypes: Optional[List[int]] = None,
) -> DatasetProfile:
    X = np.asarray(Z_train, dtype=np.float32)
    n, d = X.shape
    hopkins = compute_hopkins_statistic(X, seed=seed)
    anisotropy = compute_anisotropy(X)
    outlier_frac = compute_outlier_fraction(X, seed=seed)
    family = _profile_to_candidate_family(
        n=n,
        d=d,
        cat_frac=float(cat_frac),
        hopkins=float(hopkins),
        anisotropy=float(anisotropy),
        outlier_frac=float(outlier_frac),
        mixed_for_kprototypes=mixed_for_kprototypes,
        categorical_indices_for_kprototypes=categorical_indices_for_kprototypes,
    )
    return DatasetProfile(
        n_samples=int(n),
        n_features=int(d),
        cat_frac=float(cat_frac),
        hopkins=float(hopkins),
        anisotropy=float(anisotropy),
        outlier_frac=float(outlier_frac),
        candidate_family=family,
        recommended_k_candidates=recommend_k_candidates_from_profile(
            n=n,
            d=d,
            hopkins=float(hopkins),
            anisotropy=float(anisotropy),
            outlier_frac=float(outlier_frac),
            max_k=32,
        ),
    )


def _profile_bonus(algo: str, profile: DatasetProfile) -> float:
    bonus = 0.0
    algo = str(algo)

    if algo in profile.candidate_family:
        bonus += 1.0

    if profile.cat_frac >= (1.0 / 3.0):
        if algo == "kprototypes":
            bonus += 0.8
        if algo == "kmodes":
            bonus += 0.8
        if algo == "gmm":
            bonus -= 0.2

    if profile.n_samples > 200_000 or profile.n_features > 256:
        if algo == "minibatchkmeans":
            bonus += 0.7
        if algo == "agglomerative":
            bonus -= 0.3
        if algo == "gmm":
            bonus -= 0.3

    if profile.hopkins > 0.60 and profile.outlier_frac <= 0.10 and profile.n_samples > 20_000:
        if algo == "birch":
            bonus += 0.5

    if profile.anisotropy > 5.0 and profile.n_features <= 128:
        if algo == "agglomerative" and profile.n_samples <= 10_000:
            bonus += 0.5
        if algo == "gmm" and profile.n_samples <= 100_000:
            bonus += 0.5
        if algo in {"kmeans", "minibatchkmeans"}:
            bonus -= 0.1

    if profile.hopkins < 0.55:
        if algo == "kmeans":
            bonus += 0.4
        if algo in {"gmm", "agglomerative"}:
            bonus -= 0.1

    return float(bonus)


def _hybrid_cluster_score(
    X: np.ndarray,
    labels: np.ndarray,
    y: np.ndarray,
    profile: DatasetProfile,
    algo: str,
    metric: str = "euclidean",
    w_sil: float = 0.55,
    w_purity: float = 0.20,
    w_balance: float = 0.15,
    w_profile: float = 0.10,
    tiny_penalty_weight: float = 0.20,
    tiny_cluster_min_size: int = 3,
) -> Tuple[float, float, float, float, float]:
    sil = _safe_silhouette(X, labels, metric=metric)
    purity = _cluster_label_purity(labels, y)
    balance = _cluster_balance_score(labels)
    tiny_penalty = _tiny_cluster_penalty(labels, min_size=tiny_cluster_min_size)
    pbonus = _profile_bonus(algo, profile)

    score = (
        w_sil * sil
        + w_purity * purity
        + w_balance * balance
        + w_profile * pbonus
        - tiny_penalty_weight * tiny_penalty
    )
    return float(score), float(sil), float(purity), float(balance), float(pbonus)


def fit_auto_clusterer_profile_guided(
    *,
    Z_train: np.ndarray,
    y_train: np.ndarray,
    cat_frac: float,
    seed: int,
    k_candidates: Optional[List[int]] = None,
    mixed_for_kprototypes: Optional[np.ndarray] = None,
    categorical_indices_for_kprototypes: Optional[List[int]] = None,
    agglomerative_metric: str = "euclidean",
    w_sil: float = 0.55,
    w_purity: float = 0.20,
    w_balance: float = 0.15,
    w_profile: float = 0.10,
    tiny_penalty_weight: float = 0.20,
    tiny_cluster_min_size: int = 3,
) -> AutoClusterFit:
    X = np.asarray(Z_train, dtype=np.float32)
    y_train = np.asarray(y_train).reshape(-1)
    n = int(X.shape[0])

    if y_train.shape[0] != n:
        raise ValueError(f"y_train length mismatch: got {y_train.shape[0]}, expected {n}")

    profile = profile_dataset(
        Z_train=X,
        cat_frac=float(cat_frac),
        seed=int(seed),
        mixed_for_kprototypes=mixed_for_kprototypes,
        categorical_indices_for_kprototypes=categorical_indices_for_kprototypes,
    )

    if n < 3:
        labels = np.zeros(n, dtype=int)
        return AutoClusterFit(
            model=None,
            train_labels=labels,
            clusterer_name="single_cluster",
            best_k=1,
            best_silhouette=-1.0,
            best_purity=0.0,
            best_balance=0.0,
            best_score=-1.0,
            best_profile_bonus=0.0,
            dataset_profile=profile,
            score_table=[],
        )

    if k_candidates:
        k_candidates = sorted({max(2, min(int(k), n - 1)) for k in k_candidates if int(k) >= 2})
    else:
        k_candidates = list(profile.recommended_k_candidates)

    if not k_candidates:
        k_candidates = [min(2, n - 1)] if n > 2 else [1]

    agg_metric = str(agglomerative_metric).strip().lower()
    if agg_metric not in {"euclidean", "cosine"}:
        agg_metric = "euclidean"

    algos = list(profile.candidate_family)

    best_name = None
    best_model = None
    best_labels = None
    best_k = None
    best_score = -1e18
    best_sil = -1.0
    best_purity = 0.0
    best_balance = 0.0
    best_pbonus = 0.0
    score_table: List[Dict[str, float]] = []

    print(
        f"[PROFILE] N={profile.n_samples} D={profile.n_features} cat_frac={profile.cat_frac:.4f} "
        f"hopkins={profile.hopkins:.4f} anisotropy={profile.anisotropy:.4f} "
        f"outlier_frac={profile.outlier_frac:.4f} family={profile.candidate_family} "
        f"k_candidates={profile.recommended_k_candidates if k_candidates is None else k_candidates}"
    )

    for k in k_candidates:
        for algo in algos:
            model = None
            labels = None
            sil_metric = "euclidean"

            try:
                if algo == "kmeans":
                    model = KMeans(n_clusters=k, n_init=10, random_state=int(seed))
                    labels = model.fit_predict(X)

                elif algo == "minibatchkmeans":
                    model = MiniBatchKMeans(
                        n_clusters=k,
                        n_init=10,
                        random_state=int(seed),
                        batch_size=min(1024, n),
                    )
                    labels = model.fit_predict(X)

                elif algo == "birch":
                    model = Birch(n_clusters=k)
                    labels = model.fit_predict(X)

                elif algo == "gmm":
                    model = GaussianMixture(
                        n_components=k,
                        random_state=int(seed),
                        covariance_type="full",
                    )
                    labels = model.fit_predict(X)

                elif algo == "agglomerative":
                    if agg_metric == "cosine":
                        model = AgglomerativeClustering(
                            n_clusters=k,
                            metric="cosine",
                            linkage="average",
                        )
                        sil_metric = "cosine"
                    else:
                        model = AgglomerativeClustering(
                            n_clusters=k,
                            metric="euclidean",
                            linkage="ward",
                        )
                        sil_metric = "euclidean"
                    labels = model.fit_predict(X)

                elif algo == "kmodes":
                    if not _HAS_KMODES or mixed_for_kprototypes is None:
                        continue
                    X_mix = np.asarray(mixed_for_kprototypes, dtype=object)
                    model = KModes(
                        n_clusters=k,
                        init="Cao",
                        n_init=5,
                        random_state=int(seed),
                    )
                    labels = np.asarray(model.fit_predict(X_mix), dtype=int)

                elif algo == "kprototypes":
                    if not _HAS_KMODES or mixed_for_kprototypes is None:
                        continue
                    X_mix = np.asarray(mixed_for_kprototypes, dtype=object)
                    cat_idx = list(categorical_indices_for_kprototypes or [])
                    model = KPrototypes(
                        n_clusters=k,
                        init="Cao",
                        n_init=5,
                        random_state=int(seed),
                    )
                    labels = np.asarray(model.fit_predict(X_mix, categorical=cat_idx), dtype=int)

                else:
                    continue

            except Exception as e:
                print(f"[SKIP] algo={algo} k={k} err={type(e).__name__}: {e}")
                continue

            score, sil, purity, balance, pbonus = _hybrid_cluster_score(
                X=X,
                labels=labels,
                y=y_train,
                profile=profile,
                algo=algo,
                metric=sil_metric,
                w_sil=w_sil,
                w_purity=w_purity,
                w_balance=w_balance,
                w_profile=w_profile,
                tiny_penalty_weight=tiny_penalty_weight,
                tiny_cluster_min_size=tiny_cluster_min_size,
            )

            row = {
                "k": float(k),
                "score": float(score),
                "silhouette": float(sil),
                "purity": float(purity),
                "balance": float(balance),
                "profile_bonus": float(pbonus),
            }
            score_table.append({"algo": algo, **row})

            print(
                f"[TRY] algo={algo} k={k} score={score:.4f} sil={sil:.4f} "
                f"purity={purity:.4f} balance={balance:.4f} pbonus={pbonus:.4f}"
            )

            if score > best_score:
                best_score = score
                best_name = algo
                best_model = model
                best_labels = np.asarray(labels, dtype=int)
                best_k = int(k)
                best_sil = float(sil)
                best_purity = float(purity)
                best_balance = float(balance)
                best_pbonus = float(pbonus)

    if best_model is None or best_labels is None or best_name is None or best_k is None:
        model = KMeans(
            n_clusters=min(max(2, k_candidates[0]), n - 1),
            n_init=10,
            random_state=int(seed),
        )
        labels = model.fit_predict(X)
        score, sil, purity, balance, pbonus = _hybrid_cluster_score(
            X=X,
            labels=labels,
            y=y_train,
            profile=profile,
            algo="kmeans",
            metric="euclidean",
            w_sil=w_sil,
            w_purity=w_purity,
            w_balance=w_balance,
            w_profile=w_profile,
            tiny_penalty_weight=tiny_penalty_weight,
            tiny_cluster_min_size=tiny_cluster_min_size,
        )
        return AutoClusterFit(
            model=model,
            train_labels=np.asarray(labels, dtype=int),
            clusterer_name="kmeans",
            best_k=int(model.n_clusters),
            best_silhouette=float(sil),
            best_purity=float(purity),
            best_balance=float(balance),
            best_score=float(score),
            best_profile_bonus=float(pbonus),
            dataset_profile=profile,
            score_table=score_table,
        )

    return AutoClusterFit(
        model=best_model,
        train_labels=np.asarray(best_labels, dtype=int),
        clusterer_name=str(best_name),
        best_k=int(best_k),
        best_silhouette=float(best_sil),
        best_purity=float(best_purity),
        best_balance=float(best_balance),
        best_score=float(best_score),
        best_profile_bonus=float(best_pbonus),
        dataset_profile=profile,
        score_table=score_table,
    )


# backward-friendly alias
fit_auto_clusterer = fit_auto_clusterer_profile_guided
