#include "clustering_compress.hpp"

#include <algorithm>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

#include <zstd.h>

std::vector<char> zstd_compress(const std::vector<uint8_t>& input) {
    const size_t max_dst_size = ZSTD_compressBound(input.size());
    std::vector<char> output(max_dst_size);

    const size_t compressed_size = ZSTD_compress(output.data(), max_dst_size, input.data(), input.size(), 3);

    if (ZSTD_isError(compressed_size)) {
        throw std::runtime_error("ZSTD compression failed: " + std::string(ZSTD_getErrorName(compressed_size)));
    }

    output.resize(compressed_size);
    return output;
}

std::vector<Array2D> build_comp_list_from_clusters(const std::vector<std::vector<uint8_t>>& byte_groups, const std::vector<int>& labels) {
    std::map<int, std::vector<int>> cluster_dict;
    for (size_t i = 0; i < labels.size(); i++) {
        cluster_dict[labels[i]].push_back(static_cast<int>(i));
    }

    std::vector<Array2D> comp_list;

    for (auto& [lab, indices] : cluster_dict) {
        (void)lab;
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
            const int grp_i = indices[row];

            for (size_t col = 0; col < min_len; col++) {
                arr.at(row, col) = byte_groups[grp_i][col];
            }
        }
        comp_list.push_back(std::move(arr));
    }

    return comp_list;
}

std::pair<std::vector<std::vector<char>>, size_t> compress_data(const std::vector<Array2D>& data_list, FlattenOrder order) {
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
