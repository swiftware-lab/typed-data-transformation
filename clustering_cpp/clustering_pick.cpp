#include "clustering_pick.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <limits>
#include <map>
#include <numeric>
#include <omp.h>
#include <random>
#include <set>
#include <string>
#include <vector>

#include "clustering_features.hpp"
#include "clustering_hierarchical.hpp"
#include "clustering_metrics.hpp"

namespace {

std::string labels_to_clustering_json(const ClusterLabels& labels) {
    std::map<int, std::vector<int>> cluster_groups;
    for (size_t i = 0; i < labels.size(); i++) {
        cluster_groups[labels[i]].push_back(static_cast<int>(i));
    }

    std::string inner;
    for (const auto& [lab, members] : cluster_groups) {
        (void)lab;
        if (!inner.empty()) {
            inner += ",";
        }
        inner += "[";
        for (size_t m = 0; m < members.size(); m++) {
            if (m > 0) {
                inner += ",";
            }
            inner += std::to_string(members[m]);
        }
        inner += "]";
    }
    return "[" + inner + "]";
}

std::vector<std::vector<int>> labels_to_clusters(const ClusterLabels& labels) {
    std::map<int, std::vector<int>> cluster_groups;
    for (size_t i = 0; i < labels.size(); i++) {
        cluster_groups[labels[i]].push_back(static_cast<int>(i));
    }
    std::vector<std::vector<int>> clusters;
    clusters.reserve(cluster_groups.size());
    for (const auto& [lab, members] : cluster_groups) {
        (void)lab;
        clusters.push_back(members);
    }
    return clusters;
}

void reservoir_sample_byte_groups(const uint8_t* raw, size_t n_rows, size_t k_rows, int lane_width, uint64_t seed, std::vector<std::vector<uint8_t>>& byte_groups) {
    const size_t lw = static_cast<size_t>(lane_width);
    byte_groups.assign(lw, std::vector<uint8_t>());
    const int num_threads = omp_get_max_threads();

    if (k_rows >= n_rows) {
        for (auto& bg : byte_groups) bg.resize(n_rows);
        #pragma omp parallel for num_threads(num_threads)
        for (size_t i = 0; i < n_rows; ++i) {
            const size_t base = i * lw;
            for (size_t b = 0; b < lw; ++b) {
                byte_groups[b][i] = raw[base + b];
            }
        }
        return;
    }

    for (auto& bg : byte_groups) bg.resize(k_rows);

    const size_t base_rows = n_rows / static_cast<size_t>(num_threads);
    const size_t leftover_rows = n_rows % static_cast<size_t>(num_threads);
    size_t row_off = 0;
    size_t k_assigned = 0;
    size_t out_off = 0;
    size_t row_start[num_threads], row_count[num_threads], k_out[num_threads], out_offset[num_threads];

    for (int t = 0; t < num_threads; ++t) {
        row_start[t] = row_off;
        row_count[t] = base_rows + (static_cast<size_t>(t) < leftover_rows ? 1 : 0);
        row_off += row_count[t];
        k_out[t] = (k_rows * row_count[t]) / n_rows;
        k_assigned += k_out[t];
    }

    for (int t = 0; t < num_threads && k_assigned < k_rows; ++t) {
        k_out[t]++;
        k_assigned++;
    }

    for (int t = 0; t < num_threads; ++t) {
        out_offset[t] = out_off;
        out_off += k_out[t];
    }

    #pragma omp parallel for num_threads(num_threads) schedule(static)
    for (int t = 0; t < num_threads; ++t) {
        if (k_out[t] == 0) {
            continue;
        }

        std::mt19937_64 rng(seed + t);
        if (k_out[t] >= row_count[t]) {
            for (size_t i = 0; i < row_count[t]; ++i) {
                const size_t base = (row_start[t] + i) * lw;
                for (size_t b = 0; b < lw; ++b) {
                    byte_groups[b][out_offset[t] + i] = raw[base + b];
                }
            }
            continue;
        }

        for (size_t i = 0; i < k_out[t]; ++i) {
            const size_t base = (row_start[t] + i) * lw;
            for (size_t b = 0; b < lw; ++b) {
                byte_groups[b][out_offset[t] + i] = raw[base + b];
            }
        }
        for (size_t i = k_out[t]; i < row_count[t]; ++i) {
            std::uniform_int_distribution<size_t> dist(0, i);
            const size_t j = dist(rng);
            if (j < k_out[t]) {
                const size_t base = (row_start[t] + i) * lw;
                for (size_t b = 0; b < lw; ++b) {
                    byte_groups[b][out_offset[t] + j] = raw[base + b];
                }
            }
        }
    }
}

}  // namespace

bool feature_matrix_degenerate(const FeatureMatrix& feature_matrix) {
    if (feature_matrix.size() < 2) {
        return true;
    }
    for (size_t i = 1; i < feature_matrix.size(); i++) {
        if (feature_matrix[i] != feature_matrix[0]) {
            return false;
        }
    }
    return true;
}

TdtClusterPickResult pick_clustering(const uint8_t* raw, size_t num_bytes, int lane_width) {
    const auto t0 = std::chrono::high_resolution_clock::now();

    double sample_sec = 0.0;
    double feature_sec = 0.0;
    double hierarchical_sec = 0.0;
    double metric_sec = 0.0;

    TdtClusterPickResult out;
    if (raw == nullptr || num_bytes == 0 || lane_width < 2) {
        out.metric = "invalid";
        return out;
    }

    const bool use_gap = (lane_width == 8);
    out.metric = use_gap ? "gap" : "davies_bouldin";

    constexpr double kClusterSampleFraction = 0.01;
    constexpr uint64_t kClusterSampleSeed = 42;

    const size_t n_rows = num_bytes / static_cast<size_t>(lane_width);
    if (n_rows == 0) {
        out.metric = "invalid";
        return out;
    }

    const size_t k_rows = std::max( size_t{1}, static_cast<size_t>(static_cast<double>(n_rows) * kClusterSampleFraction));

    std::vector<std::vector<uint8_t>> byte_groups;
    auto t1 = std::chrono::high_resolution_clock::now();
    reservoir_sample_byte_groups(raw, n_rows, k_rows, lane_width, kClusterSampleSeed, byte_groups);
    auto t2 = std::chrono::high_resolution_clock::now();
    sample_sec = std::chrono::duration<double>(t2 - t1).count();

    t1 = std::chrono::high_resolution_clock::now();
    FeatureMatrix feature_matrix;
    feature_matrix.reserve(byte_groups.size());

    for (const auto& grp : byte_groups) {
        if (lane_width == 4) {
            feature_matrix.push_back(extract_frequency(grp));
        } else {
            feature_matrix.push_back(extract_all_features(grp));
        }
    }
    t2 = std::chrono::high_resolution_clock::now();
    feature_sec = std::chrono::duration<double>(t2 - t1).count();

    if (feature_matrix.size() < 2) {
        out.clusters = {{0}};
        out.clustering_json = "[[0]]";
        out.k = 1;
        out.score = -1.0;
        t1 = std::chrono::high_resolution_clock::now();
        out.cluster_seconds = std::chrono::duration<double>(t1 - t0).count();
        out.sample_seconds = sample_sec;
        out.feature_seconds = feature_sec;
        out.hierarchical_seconds = 0.0;
        out.metric_seconds = 0.0;
        return out;
    }

    const int max_k = std::min(lane_width, static_cast<int>(feature_matrix.size()));
    const bool degenerate = feature_matrix_degenerate(feature_matrix);

    ClusterLabels best_labels;
    int best_k = 2;
    double best_score = use_gap ? -std::numeric_limits<double>::infinity() : std::numeric_limits<double>::infinity();

    for (int k_val = 2; k_val <= max_k; k_val++) {
        t1 = std::chrono::high_resolution_clock::now();
        const ClusterLabels labels_k = hierarchical_cluster_complete(feature_matrix, k_val);
        t2 = std::chrono::high_resolution_clock::now();
        hierarchical_sec += std::chrono::duration<double>(t2 - t1).count();
        
        const std::set<int> unique_labs(labels_k.begin(), labels_k.end());
        const int n_unique = static_cast<int>(unique_labs.size());
        const int n_pts = static_cast<int>(feature_matrix.size());

        if (degenerate || n_unique < 2 || n_unique >= n_pts) {
            continue;
        }

        t1 = std::chrono::high_resolution_clock::now();
        if (use_gap) {
            const double gap = compute_gap_statistic(feature_matrix, labels_k, k_val);
            t2 = std::chrono::high_resolution_clock::now();
            metric_sec += std::chrono::duration<double>(t2 - t1).count();
            if (gap > best_score) {
                best_score = gap;
                best_k = k_val;
                best_labels = labels_k;
            }
        } else {
            const double db = davies_bouldin_score(feature_matrix, labels_k);
            t2 = std::chrono::high_resolution_clock::now();
            metric_sec += std::chrono::duration<double>(t2 - t1).count();
            if (db >= 0.0 && db < best_score) {
                best_score = db;
                best_k = k_val;
                best_labels = labels_k;
            }
        }
    }

    if (best_labels.empty()) {
        best_labels.assign(static_cast<size_t>(lane_width), 1);
        best_k = 1;
        best_score = -1.0;
    }

    out.clusters = labels_to_clusters(best_labels);
    out.clustering_json = labels_to_clustering_json(best_labels);
    out.k = best_k;
    out.score = best_score;

    t1 = std::chrono::high_resolution_clock::now();
    out.cluster_seconds = std::chrono::duration<double>(t1 - t0).count();
    out.sample_seconds = sample_sec;
    out.feature_seconds = feature_sec;
    out.hierarchical_seconds = hierarchical_sec;
    out.metric_seconds = metric_sec;
    return out;
}
