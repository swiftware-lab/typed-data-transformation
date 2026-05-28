#pragma once

#include <chrono>
#include <string>
#include <vector>

struct TdtClusterPickResult {
    std::vector<std::vector<int>> clusters;
    std::string clustering_json;
    int k = 0;
    double score = -1.0;
    std::string metric;
    double cluster_seconds = 0.0;
};

// all_features + min Davies-Bouldin (4-byte lanes) or max Gap score(8-byte lanes)
TdtClusterPickResult pick_clustering_paper(const uint8_t* raw, size_t num_bytes, int lane_width);
