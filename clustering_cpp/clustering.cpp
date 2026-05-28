#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include <zstd.h>
#include <mlpack/methods/kmeans/kmeans.hpp>

#include "clustering_pick.hpp"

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

std::vector<t_float> pdist_condensed_euclidean(const std::vector<std::vector<double>>& X) {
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

std::vector<std::array<double, 4>> linkage_complete(const std::vector<std::vector<double>>& X) {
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

std::vector<int> fcluster_maxclust(const std::vector<std::array<double, 4>>& Z, int k, int n) {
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

    std::vector<int> labels(n);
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

std::vector<int> scipy_fcluster_complete(const std::vector<std::vector<double>>& feature_matrix, int k) {
    const int n = static_cast<int>(feature_matrix.size());
    if (n == 0) {
        return {};
    }
    if (k >= n) {
        std::vector<int> labels(n);
        for (int i = 0; i < n; i++) {
            labels[i] = i + 1;
        }
        return labels;
    }

    const auto Z = linkage_complete(feature_matrix);
    return fcluster_maxclust(Z, k, n);
}

}  // namespace

namespace fs = std::filesystem;

double ratio_or_inf(size_t orig_size, size_t comp_size) {
    if (comp_size == 0) return std::numeric_limits<double>::infinity();
    return static_cast<double>(orig_size) / comp_size;
}

// default values
const std::string DEFAULT_INPUT_MODE = "tsv";   // "tsv" or "raw"
const std::string DEFAULT_DTYPE = "f32";        // "f32" or "f64"
const int DEFAULT_COLUMN_IDX = 1;               // used only for tsv

enum DType {
    F32,
    F64
};

struct DTypeInfo {
    DType dtype;
    int lane_width;
};

DTypeInfo get_dtype_info(const std::string& dtype_str) {
    if (dtype_str == "f32") {
        return {F32, 4};
    }

    if (dtype_str == "f64") {
        return {F64, 8};
    }

    throw std::invalid_argument("Use 'f32' or 'f64'");
}

std::vector<double> load_numeric_values(const std::string& fpath, const std::string& input_mode, DType dtype, int column_idx) {
    std::vector<double> values;

    if (input_mode == "tsv") {
        std::ifstream fin(fpath);
        std::string line;

        while (std::getline(fin, line)) {       // read one line at a time
            std::istringstream iss(line);
            std::string token;
            int col = 0;

            while (std::getline(iss, token, '\t')) {  // split by tab
                if (col == column_idx) {
                    values.push_back(std::stod(token));  // convert string to double, append
                    break;
                }
                col++;
            }
        }

        return values;
    }

    if (input_mode == "raw") {
        std::ifstream fin(fpath, std::ios::binary | std::ios::ate);  // open binary, go to end

        size_t file_size = fin.tellg();  // current position is file size
        fin.seekg(0);                    // back to beginning

        if (dtype == F32) {
            size_t count = file_size / sizeof(float);
            std::vector<float> buf(count);
            fin.read(reinterpret_cast<char*>(buf.data()), file_size);
            values.reserve(count);

            for (int i = 0; i < static_cast<int>(buf.size()); i++) {
                values.push_back(static_cast<double>(buf[i]));
            }
        } else {
            size_t count = file_size / sizeof(double);
            values.resize(count);
            fin.read(reinterpret_cast<char*>(values.data()), file_size);
        }

        return values;
    }

    throw std::invalid_argument("input_mode must be 'tsv' or 'raw'");
}

struct EntropyFeatures {
    double mean;
    double stddev;
    double max;
    double min;
};

double compute_entropy(const std::vector<uint8_t>& data) {
    if (data.empty()) {
        return 0.0;
    }

    std::array<size_t, 256> freq{};
    for (uint8_t b : data) {
        freq[b]++;
    }

    double total = static_cast<double>(data.size());
    double entropy = 0.0;

    for (size_t count : freq) {
        if (count == 0) {  // make sure don't get a log(0)
            continue;
        }
        double p = count / total;  // probability of this byte value
        entropy += -p * std::log2(p);  // entropy formula
    }

    return entropy;
}

EntropyFeatures extract_entropy_features(const std::vector<uint8_t>& byte_group, size_t window_size = 65536) {
    std::vector<double> entropies;
    
    for (size_t start = 0; start < byte_group.size(); start += window_size) {
        size_t end = std::min(start + window_size, byte_group.size());
        std::vector<uint8_t> window(byte_group.begin() + start, byte_group.begin() + end);
        entropies.push_back(compute_entropy(window));
    }

    double sum = std::accumulate(entropies.begin(), entropies.end(), 0.0);
    double mean = sum / entropies.size();

    double sq_sum = 0.0;
    for (double e : entropies) {
        sq_sum += (e - mean) * (e - mean);
    }

    double stddev = std::sqrt(sq_sum / entropies.size());
    double max_val = *std::max_element(entropies.begin(), entropies.end());
    double min_val = *std::min_element(entropies.begin(), entropies.end());

    EntropyFeatures features;
    features.mean = mean;
    features.stddev = stddev;
    features.max = max_val;
    features.min = min_val;

    return features;
}

std::vector<double> extract_entropy(const std::vector<uint8_t>& byte_group) {
    return {compute_entropy(byte_group)};  // returns a vector with the entropy for consistency
}

std::vector<double> extract_entropy_mean(const std::vector<uint8_t>& bg) {
    EntropyFeatures f = extract_entropy_features(bg);
    return {f.mean};  // returns a vector with the mean for consistency
}

std::vector<double> extract_entropy_std(const std::vector<uint8_t>& bg) {
    EntropyFeatures f = extract_entropy_features(bg);
    return {f.stddev};  // returns a vector with the standard deviation for consistency
}

std::vector<double> extract_entropy_max(const std::vector<uint8_t>& bg) {
    EntropyFeatures f = extract_entropy_features(bg);
    return {f.max};  // returns a vector with the max for consistency
}

std::vector<double> extract_entropy_min(const std::vector<uint8_t>& bg) {
    EntropyFeatures f = extract_entropy_features(bg);
    return {f.min};  // returns a vector with the min for consistency
}

std::vector<double> extract_frequency(const std::vector<uint8_t>& byte_group) {
    std::array<size_t, 256> freq{};
    for (uint8_t b : byte_group)
        freq[b]++;

    double total = static_cast<double>(byte_group.size());
    double freq_mean = 1.0 / 256.0;

    double sq_sum = 0.0;
    for (int i = 0; i < 256; i++) {
        double p = freq[i] / total;
        sq_sum += (p - freq_mean) * (p - freq_mean);
    }
    double std_val = std::sqrt(sq_sum / 256.0);

    return {std_val};
}

std::vector<double> extract_all_features(const std::vector<uint8_t>& byte_group) {
    EntropyFeatures ef = extract_entropy_features(byte_group);
    std::vector<double> ff = extract_frequency(byte_group);

    return {ef.mean, ef.stddev, ef.max, ef.min, ff[0]};
}

using FeatureExtractor = std::function<std::vector<double>(const std::vector<uint8_t>&)>;

std::vector<char> zstd_compress(const std::vector<uint8_t>& input) {
    size_t max_dst_size = ZSTD_compressBound(input.size());   // worst-case output size
    std::vector<char> output(max_dst_size);

    size_t compressed_size = ZSTD_compress(output.data(), max_dst_size, input.data(), input.size(), 3);

    if (ZSTD_isError(compressed_size))
        throw std::runtime_error("ZSTD compression failed: " + std::string(ZSTD_getErrorName(compressed_size)));

    output.resize(compressed_size);  // shrink to actual compressed size
    return output;
}


/* clustering helpers and metrics to score entropy features */

// euclidean distance between two feature vectors
double euclidean_dist(const std::vector<double>& a, const std::vector<double>& b) {
    double sum = 0.0;
    for (size_t i = 0; i < a.size(); i++) {
        double d = a[i] - b[i];
        sum += d * d;
    }
    return std::sqrt(sum);
}


// scipy linkage(method='complete') + fcluster(criterion='maxclust') — matches clustering-p.py
static std::vector<int> hierarchical_cluster(const std::vector<std::vector<double>>& feature_matrix, int k) {
    return scipy_fcluster_complete(feature_matrix, k);
}

double silhouette_score(const std::vector<std::vector<double>>& X, const std::vector<int>& labels) {
    int n = static_cast<int>(X.size());
    std::set<int> unique_labels(labels.begin(), labels.end());
    if (unique_labels.size() < 2 || unique_labels.size() >= static_cast<size_t>(n)) {
        return -1.0;
    }

    double total = 0.0;
    for (int i = 0; i < n; i++) {
        // a(i) = mean distance to points in same cluster
        // b(i) = min over other clusters of mean distance to that cluster
        double a_i = 0.0;
        int same_count = 0;
        std::map<int, std::pair<double, int>> other;  // label -> (sum_dist, count)

        for (int j = 0; j < n; j++) {
            if (i == j) {
                continue;
            }
            
            double d = euclidean_dist(X[i], X[j]);
            if (labels[j] == labels[i]) {
                a_i += d;
                same_count++;
            } else {
                other[labels[j]].first += d;
                other[labels[j]].second++;
            }
        }
        if (same_count == 0) {
            // singleton cluster: silhouette is 0 by convention (matches sklearn)
            total += 0.0;
            continue;
        }
        a_i /= same_count;

        double b_i = std::numeric_limits<double>::max();
        for (auto& [lab, p] : other)
            b_i = std::min(b_i, p.first / p.second);

        double s_i = (std::max(a_i, b_i) > 0)
                     ? (b_i - a_i) / std::max(a_i, b_i)
                     : 0.0;
        total += s_i;
    }
    return total / n;
}

double davies_bouldin_score(const std::vector<std::vector<double>>& X, const std::vector<int>& labels) {
    std::set<int> unique_labels(labels.begin(), labels.end());
    int K = static_cast<int>(unique_labels.size());
    if (K < 2) return -1.0;

    int dim = static_cast<int>(X[0].size());

    // Compute centroid and average distance to centroid for each cluster
    std::map<int, std::vector<double>> centroids;
    std::map<int, double> scatter;  // S_i = avg dist to centroid
    std::map<int, int> counts;

    for (int lab : unique_labels) {
        centroids[lab].assign(dim, 0.0);
        counts[lab] = 0;
    }

    for (size_t i = 0; i < X.size(); i++) {
        int lab = labels[i];
        counts[lab]++;
        for (int d = 0; d < dim; d++)
            centroids[lab][d] += X[i][d];
    }
    for (int lab : unique_labels)
        for (int d = 0; d < dim; d++)
            centroids[lab][d] /= counts[lab];

    for (size_t i = 0; i < X.size(); i++) {
        int lab = labels[i];
        scatter[lab] += euclidean_dist(X[i], centroids[lab]);
    }
    for (int lab : unique_labels)
        scatter[lab] /= counts[lab];

    double db = 0.0;
    for (int li : unique_labels) {
        double worst = 0.0;
        for (int lj : unique_labels) {
            if (li == lj) continue;
            double d_ij = euclidean_dist(centroids[li], centroids[lj]);
            if (d_ij > 0)
                worst = std::max(worst, (scatter[li] + scatter[lj]) / d_ij);
        }
        db += worst;
    }
    return db / K;
}

double calinski_harabasz_score(const std::vector<std::vector<double>>& X, const std::vector<int>& labels) {
    int n = static_cast<int>(X.size());
    int dim = static_cast<int>(X[0].size());
    std::set<int> unique_labels(labels.begin(), labels.end());
    int K = static_cast<int>(unique_labels.size());
    if (K < 2 || K >= n) return -1.0;

    // Overall centroid
    std::vector<double> global_centroid(dim, 0.0);
    for (auto& row : X)
        for (int d = 0; d < dim; d++)
            global_centroid[d] += row[d];
    for (int d = 0; d < dim; d++)
        global_centroid[d] /= n;

    // Per-cluster centroids
    std::map<int, std::vector<double>> centroids;
    std::map<int, int> counts;
    for (int lab : unique_labels) {
        centroids[lab].assign(dim, 0.0);
        counts[lab] = 0;
    }
    for (int i = 0; i < n; i++) {
        int lab = labels[i];
        counts[lab]++;
        for (int d = 0; d < dim; d++)
            centroids[lab][d] += X[i][d];
    }
    for (int lab : unique_labels)
        for (int d = 0; d < dim; d++)
            centroids[lab][d] /= counts[lab];

    // Between-group dispersion (B) and within-group dispersion (W)
    double B = 0.0, W = 0.0;
    for (int lab : unique_labels) {
        double dist = euclidean_dist(centroids[lab], global_centroid);
        B += counts[lab] * dist * dist;
    }
    for (int i = 0; i < n; i++) {
        double dist = euclidean_dist(X[i], centroids[labels[i]]);
        W += dist * dist;
    }

    if (W == 0.0) return -1.0;
    return (B / (K - 1)) / (W / (n - K));
}

double compute_dispersion(const std::vector<std::vector<double>>& X,
                          const std::vector<int>& labels) {
    std::set<int> unique_labs(labels.begin(), labels.end());
    double total_disp = 0.0;

    for (int c : unique_labs) {
        // Gather points in this cluster
        std::vector<std::vector<double>> cluster_pts;
        for (size_t i = 0; i < X.size(); i++)
            if (labels[i] == c)
                cluster_pts.push_back(X[i]);

        if (cluster_pts.empty()) continue;

        int dim = static_cast<int>(cluster_pts[0].size());
        // Compute centroid
        std::vector<double> centroid(dim, 0.0);
        for (auto& pt : cluster_pts)
            for (int d = 0; d < dim; d++)
                centroid[d] += pt[d];
        for (int d = 0; d < dim; d++)
            centroid[d] /= cluster_pts.size();

        // Mean distance from each point to centroid
        double sum_dist = 0.0;
        for (auto& pt : cluster_pts)
            sum_dist += euclidean_dist(pt, centroid);
        total_disp += sum_dist / cluster_pts.size();
    }
    return total_disp;
}

double compute_gap_statistic(const std::vector<std::vector<double>>& feature_matrix, const std::vector<int>& labels_k, int k_val, int n_refs = 10) {
    double actual_disp = compute_dispersion(feature_matrix, labels_k);

    int n = static_cast<int>(feature_matrix.size());
    int dim = static_cast<int>(feature_matrix[0].size());

    // Find min/max per dimension
    std::vector<double> col_min(dim, std::numeric_limits<double>::max());
    std::vector<double> col_max(dim, std::numeric_limits<double>::lowest());
    for (auto& row : feature_matrix) {
        for (int d = 0; d < dim; d++) {
            col_min[d] = std::min(col_min[d], row[d]);
            col_max[d] = std::max(col_max[d], row[d]);
        }
    }

    std::mt19937 rng(42);  // Mersenne Twister RNG, seeded with 42 for reproducibility

    std::vector<double> random_disps;
    for (int ref = 0; ref < n_refs; ref++) {
        // Generate random reference data uniform in [col_min, col_max]
        std::vector<std::vector<double>> random_ref(n, std::vector<double>(dim));
        for (int i = 0; i < n; i++) {
            for (int d = 0; d < dim; d++) {
                std::uniform_real_distribution<double> dist(col_min[d], col_max[d]);
                random_ref[i][d] = dist(rng);
            }
        }

        // cluster the random data using kmeans
        arma::mat ref_mat(dim, n);
        for (int i = 0; i < n; i++)
            for (int d = 0; d < dim; d++)
                ref_mat(d, i) = random_ref[i][d];

        arma::Row<size_t> arma_labels;
        mlpack::KMeans<> km;
        km.Cluster(ref_mat, static_cast<size_t>(k_val), arma_labels);

        std::vector<int> ref_labels(n);
        for (int i = 0; i < n; i++)
            ref_labels[i] = static_cast<int>(arma_labels[i]);

        double ref_disp = compute_dispersion(random_ref, ref_labels);
        random_disps.push_back(ref_disp);
    }

    double mean_ref = std::accumulate(random_disps.begin(), random_disps.end(), 0.0) / random_disps.size();
    if (actual_disp <= 0.0 || mean_ref <= 0.0) return -1.0;
    return std::log(mean_ref) - std::log(actual_disp);
}

struct Array2D {
    std::vector<uint8_t> data;
    size_t rows;
    size_t cols;

    uint8_t& at(size_t r, size_t c) { 
        return data[r * cols + c];
    }
    uint8_t  at(size_t r, size_t c) const {
        return data[r * cols + c];
    }
};

std::vector<Array2D> build_comp_list_from_clusters(const std::vector<std::vector<uint8_t>>& byte_groups, const std::vector<int>& labels) {
    std::map<int, std::vector<int>> cluster_dict;
    for (size_t i = 0; i < labels.size(); i++) {
        cluster_dict[labels[i]].push_back(static_cast<int>(i));
    }

    std::vector<Array2D> comp_list;

    for (auto& [lab, indices] : cluster_dict) {
        if (indices.empty()) {
            continue;
        }

        size_t min_len = std::numeric_limits<size_t>::max();
        for (int idx : indices) {
            min_len = std::min(min_len, byte_groups[idx].size());
        }

        Array2D arr;
        arr.rows = indices.size();
        arr.cols = min_len;
        arr.data.assign(arr.rows * arr.cols, 0);

        for (size_t row = 0; row < indices.size(); row++) {
            int grp_i = indices[row];

            for (size_t col = 0; col < min_len; col++) {
                arr.at(row, col) = byte_groups[grp_i][col];
            }
        }
        comp_list.push_back(std::move(arr));
    }

    return comp_list;
}

enum class FlattenOrder {
    RowMajor,
    ColMajor
};

std::pair<std::vector<std::vector<char>>, size_t> compress_data(const std::vector<Array2D>& data_list, FlattenOrder order = FlattenOrder::ColMajor) {

    std::vector<std::vector<char>> compressed_chunks;
    size_t total_size = 0;

    for (const Array2D& arr : data_list) {
        std::vector<uint8_t> flat(arr.rows * arr.cols);

        if (order == FlattenOrder::ColMajor) {
            size_t idx = 0;

            for (size_t c = 0; c < arr.cols; c++) {
                for (size_t r = 0; r < arr.rows; r++) {
                    flat[idx++] = arr.at(r, c);
                }
            }
        } else {
            flat = arr.data;
        }

        std::vector<char> compressed = zstd_compress(flat);
        total_size += compressed.size();
        compressed_chunks.push_back(std::move(compressed));
    }

    return {compressed_chunks, total_size};
}

struct ResultRecord {
    std::string dataset;
    std::string input_mode;
    std::string dtype;
    int lane_width;
    std::string feature_scenario;
    int k;
    double silhouette;
    double davies_bouldin;
    double calinski_harabasz;
    double gap_stat;
    std::string cluster_config;
    std::string comp_tool;
    size_t standard_size;
    double standard_ratio;
    size_t decomposed_size_col;
    double decomposed_ratio_col;
    size_t decomposed_size_row;
    double decomposed_ratio_row;
};

// TDT dynamic clustering pick

namespace {

std::string labels_to_clustering_json(const std::vector<int>& labels) {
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

std::vector<std::vector<int>> labels_to_clusters(const std::vector<int>& labels) {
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

bool feature_matrix_degenerate(const std::vector<std::vector<double>>& feature_matrix) {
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

}  // namespace

TdtClusterPickResult pick_clustering_paper(const uint8_t* raw, size_t num_bytes, int lane_width) {
    const auto t0 = std::chrono::high_resolution_clock::now();

    TdtClusterPickResult out;
    if (raw == nullptr || num_bytes == 0 || lane_width < 2) {
        out.metric = "invalid";
        return out;
    }

    const bool use_gap = (lane_width == 8);
    out.metric = use_gap ? "gap" : "davies_bouldin";

    // for faster dynamic picking, computes features/clustering on 30% of the input
    constexpr double kClusterSampleFraction = 0.3;
    size_t sample_num_bytes = static_cast<size_t>(static_cast<double>(num_bytes) * kClusterSampleFraction);
    sample_num_bytes = std::max(sample_num_bytes, static_cast<size_t>(lane_width));
    sample_num_bytes = std::min(sample_num_bytes, num_bytes);

    std::vector<std::vector<uint8_t>> byte_groups(static_cast<size_t>(lane_width));
    for (size_t i = 0; i < sample_num_bytes; i++) {
        byte_groups[i % static_cast<size_t>(lane_width)].push_back(raw[i]);
    }

    std::vector<std::vector<double>> feature_matrix;
    feature_matrix.reserve(byte_groups.size());
    for (const auto& grp : byte_groups) {
        feature_matrix.push_back(extract_all_features(grp));
    }

    if (feature_matrix.size() < 2) {
        out.clusters = {{0}};
        out.clustering_json = "[[0]]";
        out.k = 1;
        out.score = -1.0;
        const auto t1 = std::chrono::high_resolution_clock::now();
        out.cluster_seconds = std::chrono::duration<double>(t1 - t0).count();
        return out;
    }

    const int max_k = std::min(lane_width, static_cast<int>(feature_matrix.size()));
    const bool degenerate = feature_matrix_degenerate(feature_matrix);

    std::vector<int> best_labels;
    int best_k = 2;
    double best_score = use_gap ? -std::numeric_limits<double>::infinity() : std::numeric_limits<double>::infinity();

    for (int k_val = 2; k_val <= max_k; k_val++) {
        const std::vector<int> labels_k = hierarchical_cluster(feature_matrix, k_val);
        const std::set<int> unique_labs(labels_k.begin(), labels_k.end());
        const int n_unique = static_cast<int>(unique_labs.size());
        const int n_pts = static_cast<int>(feature_matrix.size());

        if (degenerate || n_unique < 2 || n_unique >= n_pts) {
            continue;
        }

        if (use_gap) {
            const double gap = compute_gap_statistic(feature_matrix, labels_k, k_val);
            if (gap > best_score) {
                best_score = gap;
                best_k = k_val;
                best_labels = labels_k;
            }
        } else {
            const double db = davies_bouldin_score(feature_matrix, labels_k);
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

    const auto t1 = std::chrono::high_resolution_clock::now();
    out.cluster_seconds = std::chrono::duration<double>(t1 - t0).count();
    return out;
}

#ifndef CLUSTERING_AS_LIBRARY

void run_analysis(const std::string& folder_path, const std::string& input_mode, const std::string& dtype_str, int column_idx) {

    if (!fs::is_directory(folder_path)) {
        std::cerr << "Invalid folder: " << folder_path << "\n";
        return;
    }

    auto info = get_dtype_info(dtype_str);

    std::vector<ResultRecord> results;

    auto run_start = std::chrono::high_resolution_clock::now();

    // Feature scenarios
    std::map<std::string, FeatureExtractor> feature_scenarios = {
        { "Entropy",      extract_entropy },
        { "Entropy_Mean", extract_entropy_mean },
        { "Entropy_Std",  extract_entropy_std },
        { "Entropy_Max",  extract_entropy_max },
        { "Entropy_Min",  extract_entropy_min },
        { "Frequency",    extract_frequency },
        { "All_Features", extract_all_features },
    };

    // Collect input files
    std::vector<std::string> input_files;
    for (auto& entry : fs::directory_iterator(folder_path)) {
        std::string ext = entry.path().extension().string();
        std::transform(ext.begin(), ext.end(), ext.begin(), ::tolower);

        if (input_mode == "tsv" && ext == ".tsv")
            input_files.push_back(entry.path().filename().string());
        else if (input_mode == "raw" && (ext == ".bin" || ext == ".raw" || ext == ".dat"))
            input_files.push_back(entry.path().filename().string());
    }

    if (input_files.empty()) {
        std::cerr << "No input files found in " << folder_path << "\n";
        return;
    }

    for (const auto& fname : input_files) {
        auto ds_start = std::chrono::high_resolution_clock::now();

        // Get dataset name (filename without extension)
        std::string dataset_name = fs::path(fname).stem().string();
        std::string fpath = (fs::path(folder_path) / fname).string();
        std::cout << "Processing: " << dataset_name << "\n";

        std::vector<double> numeric_vals;
        try {
            numeric_vals = load_numeric_values(fpath, input_mode, info.dtype, column_idx);
        } catch (const std::exception& e) {
            std::cerr << "Failed to load " << fname << ": " << e.what() << "\n";
            continue;
        }

        // Convert numeric values to raw bytes
        std::vector<uint8_t> arr;
        if (info.dtype == F32) {
            std::vector<float> floats(numeric_vals.begin(), numeric_vals.end());
            arr.resize(floats.size() * sizeof(float));
            std::memcpy(arr.data(), floats.data(), arr.size());
        } else {
            arr.resize(numeric_vals.size() * sizeof(double));
            std::memcpy(arr.data(), numeric_vals.data(), arr.size());
        }

        // Split into interleaved byte groups (stride of lane_width)
        int stride = info.lane_width;
        std::vector<std::vector<uint8_t>> byte_groups(stride);
        for (size_t i = 0; i < arr.size(); i++)
            byte_groups[i % stride].push_back(arr[i]);

        // Standard compression: entire array as one chunk
        Array2D entire;
        entire.rows = 1;
        entire.cols = arr.size();
        entire.data = arr;
        std::vector<Array2D> entire_list = { entire };

        for (auto& [scenario_name, extractor] : feature_scenarios) {
            // Build feature matrix
            std::vector<std::vector<double>> feature_matrix;
            for (auto& grp : byte_groups)
                feature_matrix.push_back(extractor(grp));

            if (feature_matrix.size() < 2) continue;

            int max_k = std::min(stride, static_cast<int>(feature_matrix.size()));

            for (int k_val = 2; k_val <= max_k; k_val++) {
                std::vector<int> labels_k = hierarchical_cluster(feature_matrix, k_val);

                // Count unique labels
                std::set<int> unique_labs(labels_k.begin(), labels_k.end());
                int n_unique = static_cast<int>(unique_labs.size());
                int n_pts = static_cast<int>(feature_matrix.size());

                double sil = -1, db = -1, ch = -1, gap = -1;
                bool degenerate = true;
                for (size_t fi = 1; fi < feature_matrix.size() && degenerate; fi++)
                    if (feature_matrix[fi] != feature_matrix[0])
                        degenerate = false;

                if (!degenerate && n_unique >= 2 && n_unique < n_pts) {
                    sil = silhouette_score(feature_matrix, labels_k);
                    db  = davies_bouldin_score(feature_matrix, labels_k);
                    ch  = calinski_harabasz_score(feature_matrix, labels_k);
                    gap = compute_gap_statistic(feature_matrix, labels_k, k_val);
                }

                // Build cluster config string like "[1,2],[3,4]"
                std::map<int, std::vector<int>> cluster_groups;
                for (size_t i = 0; i < labels_k.size(); i++)
                    cluster_groups[labels_k[i]].push_back(static_cast<int>(i));

                std::string cluster_str;
                for (auto& [lab, members] : cluster_groups) {
                    if (!cluster_str.empty()) cluster_str += ",";
                    cluster_str += "[";
                    for (size_t m = 0; m < members.size(); m++) {
                        if (m > 0) cluster_str += ",";
                        cluster_str += std::to_string(members[m]);
                    }
                    cluster_str += "]";
                }
                cluster_str = "[" + cluster_str + "]";

                auto comp_list = build_comp_list_from_clusters(byte_groups, labels_k);

                // Compression
                auto [_, full_size]      = compress_data(entire_list, FlattenOrder::ColMajor);
                auto [_2, dec_size_col]  = compress_data(comp_list,   FlattenOrder::ColMajor);
                auto [_3, dec_size_row]  = compress_data(comp_list,   FlattenOrder::RowMajor);

                results.push_back({
                    dataset_name, input_mode, dtype_str, info.lane_width,
                    scenario_name, k_val,
                    sil, db, ch, gap,
                    cluster_str, "zstd",
                    full_size,    ratio_or_inf(arr.size(), full_size),
                    dec_size_col, ratio_or_inf(arr.size(), dec_size_col),
                    dec_size_row, ratio_or_inf(arr.size(), dec_size_row),
                });
            }
        }

        auto ds_end = std::chrono::high_resolution_clock::now();
        double ds_sec = std::chrono::duration<double>(ds_end - ds_start).count();
        std::cout << "Finished " << dataset_name << " in " << ds_sec << " seconds\n";
    }

    // Write CSV
    std::string out_csv = (fs::path(folder_path) / "clustering_compression_results_cpp.csv").string();
    std::ofstream fout(out_csv);
    fout << "Dataset,InputMode,DType,LaneWidth,FeatureScenario,k,"
         << "Silhouette,DaviesBouldin,CalinskiHarabasz,GapStatistic,"
         << "ClusterConfig,CompressionTool,"
         << "StandardSize(B),StandardRatio,"
         << "DecomposedSize(B)_ColOrder,DecomposedRatio_ColOrder,"
         << "DecomposedSize(B)_RowOrder,DecomposedRatio_RowOrder\n";

    for (auto& r : results) {
        fout << r.dataset << "," << r.input_mode << "," << r.dtype << ","
             << r.lane_width << "," << r.feature_scenario << "," << r.k << ","
             << r.silhouette << "," << r.davies_bouldin << ","
             << r.calinski_harabasz << "," << r.gap_stat << ","
             << "\"" << r.cluster_config << "\"," << r.comp_tool << ","
             << r.standard_size << "," << r.standard_ratio << ","
             << r.decomposed_size_col << "," << r.decomposed_ratio_col << ","
             << r.decomposed_size_row << "," << r.decomposed_ratio_row << "\n";
    }

    auto run_end = std::chrono::high_resolution_clock::now();
    double total_sec = std::chrono::duration<double>(run_end - run_start).count();
    std::cout << "Total runtime: " << total_sec << " seconds\n";
    std::cout << "Results saved to: " << out_csv << "\n";
}

int main(int argc, char* argv[]) {
    std::string folder;
    std::string input_mode = DEFAULT_INPUT_MODE;
    std::string dtype      = DEFAULT_DTYPE;
    int column_idx         = DEFAULT_COLUMN_IDX;

    // Simple argument parsing: expects pairs like -f /path -i tsv -d f32 -c 1
    for (int i = 1; i < argc; i++) {
        std::string arg = argv[i];
        if ((arg == "-f" || arg == "--folder") && i + 1 < argc)
            folder = argv[++i];        // ++i advances to the next argument (the value)
        else if ((arg == "-i" || arg == "--input_mode") && i + 1 < argc)
            input_mode = argv[++i];
        else if ((arg == "-d" || arg == "--dtype") && i + 1 < argc)
            dtype = argv[++i];
        else if ((arg == "-c" || arg == "--column_idx") && i + 1 < argc)
            column_idx = std::stoi(argv[++i]);  // string to int
        else {
            std::cerr << "Usage: clustering -f <folder> [-i tsv|raw] [-d f32|f64] [-c col]\n";
            return 1;
        }
    }

    if (folder.empty()) {
        std::cerr << "Error: -f/--folder is required.\n";
        return 1;
    }

    run_analysis(folder, input_mode, dtype, column_idx);
    return 0;
}

#endif  // CLUSTERING_AS_LIBRARY