#pragma once

#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

struct Array2D {
    std::vector<uint8_t> data;
    size_t rows;
    size_t cols;

    uint8_t& at(size_t r, size_t c) { return data[r * cols + c]; }
    uint8_t at(size_t r, size_t c) const { return data[r * cols + c]; }
};

enum class FlattenOrder {
    RowMajor,
    ColMajor
};

std::vector<char> zstd_compress(const std::vector<uint8_t>& input);
std::vector<Array2D> build_comp_list_from_clusters(const std::vector<std::vector<uint8_t>>& byte_groups, const std::vector<int>& labels);
std::pair<std::vector<std::vector<char>>, size_t> compress_data(const std::vector<Array2D>& data_list, FlattenOrder order = FlattenOrder::ColMajor);
