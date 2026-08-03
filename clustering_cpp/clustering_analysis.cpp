#include "clustering_analysis.hpp"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "clustering_compress.hpp"
#include "clustering_features.hpp"
#include "clustering_hierarchical.hpp"
#include "clustering_io.hpp"
#include "clustering_metrics.hpp"
#include "clustering_pick.hpp"

namespace fs = std::filesystem;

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

void run_analysis(const std::string& folder_path, const std::string& input_mode, const std::string& dtype_str, int column_idx) {
    if (!fs::is_directory(folder_path)) {
        std::cerr << "Invalid folder: " << folder_path << "\n";
        return;
    }

    const auto info = get_dtype_info(dtype_str);

    std::vector<ResultRecord> results;

    const auto run_start = std::chrono::high_resolution_clock::now();

    const std::map<std::string, FeatureExtractor> feature_scenarios = {
        {"Entropy", extract_entropy},
        {"Entropy_Mean", extract_entropy_mean},
        {"Entropy_Std", extract_entropy_std},
        {"Entropy_Max", extract_entropy_max},
        {"Entropy_Min", extract_entropy_min},
        {"Frequency", [](const std::vector<uint8_t>& g) { return extract_frequency(g); }},
        {"All_Features", extract_all_features},
    };

    std::vector<std::string> input_files;
    for (auto& entry : fs::directory_iterator(folder_path)) {
        std::string ext = entry.path().extension().string();
        std::transform(ext.begin(), ext.end(), ext.begin(), ::tolower);

        if (input_mode == "tsv" && ext == ".tsv") {
            input_files.push_back(entry.path().filename().string());
        } else if (input_mode == "raw" && (ext == ".bin" || ext == ".raw" || ext == ".dat")) {
            input_files.push_back(entry.path().filename().string());
        }
    }

    if (input_files.empty()) {
        std::cerr << "No input files found in " << folder_path << "\n";
        return;
    }

    for (const auto& fname : input_files) {
        const auto ds_start = std::chrono::high_resolution_clock::now();

        const std::string dataset_name = fs::path(fname).stem().string();
        const std::string fpath = (fs::path(folder_path) / fname).string();
        std::cout << "Processing: " << dataset_name << "\n";

        std::vector<double> numeric_vals;
        try {
            numeric_vals = load_numeric_values(fpath, input_mode, info.dtype, column_idx);
        } catch (const std::exception& e) {
            std::cerr << "Failed to load " << fname << ": " << e.what() << "\n";
            continue;
        }

        std::vector<uint8_t> arr;
        if (info.dtype == F32) {
            const std::vector<float> floats(numeric_vals.begin(), numeric_vals.end());
            arr.resize(floats.size() * sizeof(float));
            std::memcpy(arr.data(), floats.data(), arr.size());
        } else {
            arr.resize(numeric_vals.size() * sizeof(double));
            std::memcpy(arr.data(), numeric_vals.data(), arr.size());
        }

        const int stride = info.lane_width;
        std::vector<std::vector<uint8_t>> byte_groups(stride);
        for (size_t i = 0; i < arr.size(); i++) {
            byte_groups[i % stride].push_back(arr[i]);
        }

        Array2D entire;
        entire.rows = 1;
        entire.cols = arr.size();
        entire.data = arr;
        const std::vector<Array2D> entire_list = {entire};

        for (const auto& [scenario_name, extractor] : feature_scenarios) {
            FeatureMatrix feature_matrix;
            for (auto& grp : byte_groups) {
                feature_matrix.push_back(extractor(grp));
            }

            if (feature_matrix.size() < 2) {
                continue;
            }

            const int max_k = std::min(stride, static_cast<int>(feature_matrix.size()));

            for (int k_val = 2; k_val <= max_k; k_val++) {
                const ClusterLabels labels_k = hierarchical_cluster_complete(feature_matrix, k_val);

                const std::set<int> unique_labs(labels_k.begin(), labels_k.end());
                const int n_unique = static_cast<int>(unique_labs.size());
                const int n_pts = static_cast<int>(feature_matrix.size());

                double sil = -1;
                double db = -1;
                double ch = -1;
                double gap = -1;
                const bool degenerate = feature_matrix_degenerate(feature_matrix);

                if (!degenerate && n_unique >= 2 && n_unique < n_pts) {
                    sil = silhouette_score(feature_matrix, labels_k);
                    db = davies_bouldin_score(feature_matrix, labels_k);
                    ch = calinski_harabasz_score(feature_matrix, labels_k);
                    gap = compute_gap_statistic(feature_matrix, labels_k, k_val);
                }

                std::map<int, std::vector<int>> cluster_groups;
                for (size_t i = 0; i < labels_k.size(); i++) {
                    cluster_groups[labels_k[i]].push_back(static_cast<int>(i));
                }

                std::string cluster_str;
                for (auto& [lab, members] : cluster_groups) {
                    (void)lab;
                    if (!cluster_str.empty()) {
                        cluster_str += ",";
                    }
                    cluster_str += "[";
                    for (size_t m = 0; m < members.size(); m++) {
                        if (m > 0) {
                            cluster_str += ",";
                        }
                        cluster_str += std::to_string(members[m]);
                    }
                    cluster_str += "]";
                }
                cluster_str = "[" + cluster_str + "]";

                const auto comp_list = build_comp_list_from_clusters(byte_groups, labels_k);

                const auto [_, full_size] = compress_data(entire_list, FlattenOrder::ColMajor);
                const auto [_2, dec_size_col] = compress_data(comp_list, FlattenOrder::ColMajor);
                const auto [_3, dec_size_row] = compress_data(comp_list, FlattenOrder::RowMajor);

                results.push_back({
                    dataset_name,
                    input_mode,
                    dtype_str,
                    info.lane_width,
                    scenario_name,
                    k_val,
                    sil,
                    db,
                    ch,
                    gap,
                    cluster_str,
                    "zstd",
                    full_size,
                    ratio_or_inf(arr.size(), full_size),
                    dec_size_col,
                    ratio_or_inf(arr.size(), dec_size_col),
                    dec_size_row,
                    ratio_or_inf(arr.size(), dec_size_row),
                });
            }
        }

        const auto ds_end = std::chrono::high_resolution_clock::now();
        const double ds_sec = std::chrono::duration<double>(ds_end - ds_start).count();
        std::cout << "Finished " << dataset_name << " in " << ds_sec << " seconds\n";
    }

    const std::string out_csv = (fs::path(folder_path) / "clustering_compression_results_cpp.csv").string();
    std::ofstream fout(out_csv);
    fout << "Dataset,InputMode,DType,LaneWidth,FeatureScenario,k,"
         << "Silhouette,DaviesBouldin,CalinskiHarabasz,GapStatistic,"
         << "ClusterConfig,CompressionTool,"
         << "StandardSize(B),StandardRatio,"
         << "DecomposedSize(B)_ColOrder,DecomposedRatio_ColOrder,"
         << "DecomposedSize(B)_RowOrder,DecomposedRatio_RowOrder\n";

    for (const auto& r : results) {
        fout << r.dataset << "," << r.input_mode << "," << r.dtype << "," << r.lane_width << ","
             << r.feature_scenario << "," << r.k << "," << r.silhouette << "," << r.davies_bouldin << ","
             << r.calinski_harabasz << "," << r.gap_stat << "," << "\"" << r.cluster_config << "\","
             << r.comp_tool << "," << r.standard_size << "," << r.standard_ratio << ","
             << r.decomposed_size_col << "," << r.decomposed_ratio_col << "," << r.decomposed_size_row << ","
             << r.decomposed_ratio_row << "\n";
    }

    const auto run_end = std::chrono::high_resolution_clock::now();
    const double total_sec = std::chrono::duration<double>(run_end - run_start).count();
    std::cout << "Total runtime: " << total_sec << " seconds\n";
    std::cout << "Results saved to: " << out_csv << "\n";
}
