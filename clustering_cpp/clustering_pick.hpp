#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "clustering_metrics.hpp"

struct TdtClusterPickResult {
    std::vector<std::vector<int>> clusters;
    std::string clustering_json;
    int k = 0;
    double score = -1.0;
    std::string metric;
    double cluster_seconds = 0.0;
    double sample_seconds = 0.0;
    double feature_seconds = 0.0;
    double hierarchical_seconds = 0.0;
    double metric_seconds = 0.0;
};

bool feature_matrix_degenerate(const FeatureMatrix& feature_matrix);

// all_features + min Davies-Bouldin (4-byte lanes) or max Gap score(8-byte lanes)
TdtClusterPickResult pick_clustering(
    const uint8_t* raw,
    size_t num_bytes,
    int lane_width,
    double sample_fraction = 0.01
);
