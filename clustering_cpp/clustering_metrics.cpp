#include "clustering_metrics.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <numeric>
#include <random>
#include <set>

#include <mlpack/methods/kmeans/kmeans.hpp>

double euclidean_dist(const std::vector<double>& a, const std::vector<double>& b) {
    double sum = 0.0;
    for (size_t i = 0; i < a.size(); i++) {
        const double d = a[i] - b[i];
        sum += d * d;
    }
    return std::sqrt(sum);
}

double silhouette_score(const FeatureMatrix& X, const ClusterLabels& labels) {
    const int n = static_cast<int>(X.size());
    std::set<int> unique_labels(labels.begin(), labels.end());
    if (unique_labels.size() < 2 || unique_labels.size() >= static_cast<size_t>(n)) {
        return -1.0;
    }

    double total = 0.0;
    for (int i = 0; i < n; i++) {
        double a_i = 0.0;
        int same_count = 0;
        std::map<int, std::pair<double, int>> other;

        for (int j = 0; j < n; j++) {
            if (i == j) {
                continue;
            }

            const double d = euclidean_dist(X[i], X[j]);
            if (labels[j] == labels[i]) {
                a_i += d;
                same_count++;
            } else {
                other[labels[j]].first += d;
                other[labels[j]].second++;
            }
        }
        if (same_count == 0) {
            total += 0.0;
            continue;
        }
        a_i /= same_count;

        double b_i = std::numeric_limits<double>::max();
        for (auto& [lab, p] : other) {
            (void)lab;
            b_i = std::min(b_i, p.first / p.second);
        }

        const double s_i = (std::max(a_i, b_i) > 0) ? (b_i - a_i) / std::max(a_i, b_i) : 0.0;
        total += s_i;
    }
    return total / n;
}

double davies_bouldin_score(const FeatureMatrix& X, const ClusterLabels& labels) {
    std::set<int> unique_labels(labels.begin(), labels.end());
    const int K = static_cast<int>(unique_labels.size());
    if (K < 2) {
        return -1.0;
    }

    const int dim = static_cast<int>(X[0].size());

    std::map<int, std::vector<double>> centroids;
    std::map<int, double> scatter;
    std::map<int, int> counts;

    for (int lab : unique_labels) {
        centroids[lab].assign(dim, 0.0);
        counts[lab] = 0;
    }

    for (size_t i = 0; i < X.size(); i++) {
        const int lab = labels[i];
        counts[lab]++;
        for (int d = 0; d < dim; d++) {
            centroids[lab][d] += X[i][d];
        }
    }
    for (int lab : unique_labels) {
        for (int d = 0; d < dim; d++) {
            centroids[lab][d] /= counts[lab];
        }
    }

    for (size_t i = 0; i < X.size(); i++) {
        const int lab = labels[i];
        scatter[lab] += euclidean_dist(X[i], centroids[lab]);
    }
    for (int lab : unique_labels) {
        scatter[lab] /= counts[lab];
    }

    double db = 0.0;
    for (int li : unique_labels) {
        double worst = 0.0;
        for (int lj : unique_labels) {
            if (li == lj) {
                continue;
            }
            const double d_ij = euclidean_dist(centroids[li], centroids[lj]);
            if (d_ij > 0) {
                worst = std::max(worst, (scatter[li] + scatter[lj]) / d_ij);
            }
        }
        db += worst;
    }
    return db / K;
}

double calinski_harabasz_score(const FeatureMatrix& X, const ClusterLabels& labels) {
    const int n = static_cast<int>(X.size());
    const int dim = static_cast<int>(X[0].size());
    std::set<int> unique_labels(labels.begin(), labels.end());
    const int K = static_cast<int>(unique_labels.size());
    if (K < 2 || K >= n) {
        return -1.0;
    }

    std::vector<double> global_centroid(dim, 0.0);
    for (const auto& row : X) {
        for (int d = 0; d < dim; d++) {
            global_centroid[d] += row[d];
        }
    }
    for (int d = 0; d < dim; d++) {
        global_centroid[d] /= n;
    }

    std::map<int, std::vector<double>> centroids;
    std::map<int, int> counts;
    for (int lab : unique_labels) {
        centroids[lab].assign(dim, 0.0);
        counts[lab] = 0;
    }
    for (int i = 0; i < n; i++) {
        const int lab = labels[i];
        counts[lab]++;
        for (int d = 0; d < dim; d++) {
            centroids[lab][d] += X[i][d];
        }
    }
    for (int lab : unique_labels) {
        for (int d = 0; d < dim; d++) {
            centroids[lab][d] /= counts[lab];
        }
    }

    double B = 0.0;
    double W = 0.0;
    for (int lab : unique_labels) {
        const double dist = euclidean_dist(centroids[lab], global_centroid);
        B += counts[lab] * dist * dist;
    }
    for (int i = 0; i < n; i++) {
        const double dist = euclidean_dist(X[i], centroids[labels[i]]);
        W += dist * dist;
    }

    if (W == 0.0) {
        return -1.0;
    }
    return (B / (K - 1)) / (W / (n - K));
}

double compute_dispersion(const FeatureMatrix& X, const ClusterLabels& labels) {
    std::set<int> unique_labs(labels.begin(), labels.end());
    double total_disp = 0.0;

    for (int c : unique_labs) {
        std::vector<std::vector<double>> cluster_pts;
        for (size_t i = 0; i < X.size(); i++) {
            if (labels[i] == c) {
                cluster_pts.push_back(X[i]);
            }
        }

        if (cluster_pts.empty()) {
            continue;
        }

        const int dim = static_cast<int>(cluster_pts[0].size());
        std::vector<double> centroid(dim, 0.0);
        for (const auto& pt : cluster_pts) {
            for (int d = 0; d < dim; d++) {
                centroid[d] += pt[d];
            }
        }
        for (int d = 0; d < dim; d++) {
            centroid[d] /= cluster_pts.size();
        }

        double sum_dist = 0.0;
        for (const auto& pt : cluster_pts) {
            sum_dist += euclidean_dist(pt, centroid);
        }
        total_disp += sum_dist / cluster_pts.size();
    }
    return total_disp;
}

double compute_gap_statistic(const FeatureMatrix& feature_matrix, const ClusterLabels& labels_k, int k_val, int n_refs) {
    const double actual_disp = compute_dispersion(feature_matrix, labels_k);

    const int n = static_cast<int>(feature_matrix.size());
    const int dim = static_cast<int>(feature_matrix[0].size());

    std::vector<double> col_min(dim, std::numeric_limits<double>::max());
    std::vector<double> col_max(dim, std::numeric_limits<double>::lowest());
    for (const auto& row : feature_matrix) {
        for (int d = 0; d < dim; d++) {
            col_min[d] = std::min(col_min[d], row[d]);
            col_max[d] = std::max(col_max[d], row[d]);
        }
    }

    std::mt19937 rng(42);

    std::vector<double> random_disps;
    for (int ref = 0; ref < n_refs; ref++) {
        std::vector<std::vector<double>> random_ref(n, std::vector<double>(dim));
        for (int i = 0; i < n; i++) {
            for (int d = 0; d < dim; d++) {
                std::uniform_real_distribution<double> dist(col_min[d], col_max[d]);
                random_ref[i][d] = dist(rng);
            }
        }

        arma::mat ref_mat(dim, n);
        for (int i = 0; i < n; i++) {
            for (int d = 0; d < dim; d++) {
                ref_mat(d, i) = random_ref[i][d];
            }
        }

        arma::Row<size_t> arma_labels;
        mlpack::KMeans<> km;
        km.Cluster(ref_mat, static_cast<size_t>(k_val), arma_labels);

        ClusterLabels ref_labels(n);
        for (int i = 0; i < n; i++) {
            ref_labels[i] = static_cast<int>(arma_labels[i]);
        }

        random_disps.push_back(compute_dispersion(random_ref, ref_labels));
    }

    const double mean_ref = std::accumulate(random_disps.begin(), random_disps.end(), 0.0) / random_disps.size();
    if (actual_disp <= 0.0 || mean_ref <= 0.0) {
        return -1.0;
    }
    return std::log(mean_ref) - std::log(actual_disp);
}
