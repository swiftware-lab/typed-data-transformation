#pragma once

#include <vector>

using FeatureMatrix = std::vector<std::vector<double>>;
using ClusterLabels = std::vector<int>;

double euclidean_dist(const std::vector<double>& a, const std::vector<double>& b);

double silhouette_score(const FeatureMatrix& X, const ClusterLabels& labels);
double davies_bouldin_score(const FeatureMatrix& X, const ClusterLabels& labels);
double calinski_harabasz_score(const FeatureMatrix& X, const ClusterLabels& labels);
double compute_dispersion(const FeatureMatrix& X, const ClusterLabels& labels);
double compute_gap_statistic(const FeatureMatrix& feature_matrix, const ClusterLabels& labels_k, int k_val, int n_refs = 10);
