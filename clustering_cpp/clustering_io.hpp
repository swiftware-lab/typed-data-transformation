#pragma once

#include <cstddef>
#include <string>
#include <vector>

extern const std::string DEFAULT_INPUT_MODE;
extern const std::string DEFAULT_DTYPE;
extern const int DEFAULT_COLUMN_IDX;

enum DType {
    F32,
    F64
};

struct DTypeInfo {
    DType dtype;
    int lane_width;
};

double ratio_or_inf(size_t orig_size, size_t comp_size);
DTypeInfo get_dtype_info(const std::string& dtype_str);
std::vector<double> load_numeric_values(const std::string& fpath, const std::string& input_mode, DType dtype, int column_idx);
