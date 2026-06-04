#include "clustering_hierarchical.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

// scipy linkage via fastcluster + fcluster(maxclust)
#define NO_INCLUDE_FENV
#define fc_isnan(X) ((X) != (X))
#include "fastcluster.cpp"

namespace {

class linkage_output {
    t_float* Z;

public:
    explicit linkage_output(t_float* Z_) : Z(Z_) {}

    void append(t_index node1, t_index node2, t_float dist, t_float size) {
        if (node1 < node2) {
            *(Z++) = static_cast<t_float>(node1);
            *(Z++) = static_cast<t_float>(node2);
        } else {
            *(Z++) = static_cast<t_float>(node2);
            *(Z++) = static_cast<t_float>(node1);
        }
        *(Z++) = dist;
        *(Z++) = size;
    }
};

template <const bool sorted>
void generate_SciPy_dendrogram(t_float* const Z, cluster_result& Z2, const t_index N) {
    t_float* const Z_base = Z;
#define size_(r_) (((r_) < N) ? 1 : Z_base[static_cast<std::ptrdiff_t>((r_) - N) * 4 + 3])

    union_find nodes(sorted ? 0 : N);
    if (!sorted) {
        std::stable_sort(Z2[0], Z2[N - 1]);
    }

    linkage_output output(Z);
    t_index node1, node2;

    for (node const* NN = Z2[0]; NN != Z2[N - 1]; ++NN) {
        if (sorted) {
            node1 = NN->node1;
            node2 = NN->node2;
        } else {
            node1 = nodes.Find(NN->node1);
            node2 = nodes.Find(NN->node2);
            nodes.Union(node1, node2);
        }
        output.append(node1, node2, NN->dist, size_(node1) + size_(node2));
    }

#undef size_
}

std::vector<t_float> pdist_condensed_euclidean(const FeatureMatrix& X) {
    const t_index n = static_cast<t_index>(X.size());
    if (n < 2) {
        return {};
    }

    const size_t dim = X[0].size();
    std::vector<t_float> D(static_cast<size_t>(n) * (n - 1) / 2);
    size_t idx = 0;

    for (t_index i = 0; i < n; i++) {
        for (t_index j = i + 1; j < n; j++) {
            double sum_sq = 0.0;
            for (size_t d = 0; d < dim; d++) {
                const double diff = X[i][d] - X[j][d];
                sum_sq += diff * diff;
            }
            D[idx++] = static_cast<t_float>(std::sqrt(sum_sq));
        }
    }

    return D;
}

std::vector<std::array<double, 4>> linkage_complete(const FeatureMatrix& X) {
    const t_index N = static_cast<t_index>(X.size());
    if (N < 2) {
        throw std::runtime_error("linkage requires at least two points");
    }

    std::vector<t_float> D = pdist_condensed_euclidean(X);
    cluster_result Z2(N - 1);
    NN_chain_core<METHOD_METR_COMPLETE, t_index>(N, D.data(), nullptr, Z2);

    std::vector<t_float> Zflat(static_cast<size_t>(N - 1) * 4);
    generate_SciPy_dendrogram<true>(Zflat.data(), Z2, N);

    std::vector<std::array<double, 4>> Z(N - 1);
    for (t_index i = 0; i < N - 1; i++) {
        Z[i] = {Zflat[4 * i], Zflat[4 * i + 1], Zflat[4 * i + 2], Zflat[4 * i + 3]};
    }
    return Z;
}

ClusterLabels fcluster_maxclust(const std::vector<std::array<double, 4>>& Z, int k, int n) {
    const int merges = std::min(n - k, static_cast<int>(Z.size()));
    std::vector<int> parent(2 * n - 1);

    for (int i = 0; i < 2 * n - 1; i++) {
        parent[i] = i;
    }

    auto find = [&](int x) {
        while (parent[x] != x) {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }
        return x;
    };

    auto unite = [&](int a, int b) {
        const int ra = find(a);
        const int rb = find(b);
        if (ra != rb) {
            parent[rb] = ra;
        }
    };

    for (int i = 0; i < merges; i++) {
        const int a = static_cast<int>(Z[i][0]);
        const int b = static_cast<int>(Z[i][1]);
        const int new_node = n + i;
        parent[new_node] = new_node;
        unite(new_node, a);
        unite(new_node, b);
    }

    ClusterLabels labels(n);
    std::vector<int> root_to_label(2 * n - 1, 0);
    int next_label = 1;

    for (int i = 0; i < n; i++) {
        const int r = find(i);
        if (root_to_label[r] == 0) {
            root_to_label[r] = next_label++;
        }
        labels[i] = root_to_label[r];
    }

    return labels;
}

}  // namespace

ClusterLabels hierarchical_cluster_complete(const FeatureMatrix& feature_matrix, int k) {
    const int n = static_cast<int>(feature_matrix.size());
    if (n == 0) {
        return {};
    }
    if (k >= n) {
        ClusterLabels labels(n);
        for (int i = 0; i < n; i++) {
            labels[i] = i + 1;
        }
        return labels;
    }

    const auto Z = linkage_complete(feature_matrix);
    return fcluster_maxclust(Z, k, n);
}
