#include "clustering_io.hpp"

#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <vector>

const std::string DEFAULT_INPUT_MODE = "tsv";
const std::string DEFAULT_DTYPE = "f32";
const int DEFAULT_COLUMN_IDX = 1;

double ratio_or_inf(size_t orig_size, size_t comp_size) {
    if (comp_size == 0) {
        return std::numeric_limits<double>::infinity();
    }
    return static_cast<double>(orig_size) / comp_size;
}

DTypeInfo get_dtype_info(const std::string& dtype_str) {
    if (dtype_str == "f32") {
        return {F32, 4};
    }
    if (dtype_str == "f64") {
        return {F64, 8};
    }
    throw std::invalid_argument("Use 'f32' or 'f64'");
}

std::vector<double> load_numeric_values(const std::string& fpath,
                                        const std::string& input_mode,
                                        DType dtype,
                                        int column_idx) {
    std::vector<double> values;

    if (input_mode == "tsv") {
        std::ifstream fin(fpath);
        std::string line;

        while (std::getline(fin, line)) {
            std::istringstream iss(line);
            std::string token;
            int col = 0;

            while (std::getline(iss, token, '\t')) {
                if (col == column_idx) {
                    values.push_back(std::stod(token));
                    break;
                }
                col++;
            }
        }

        return values;
    }

    if (input_mode == "raw") {
        std::ifstream fin(fpath, std::ios::binary | std::ios::ate);

        const size_t file_size = fin.tellg();
        fin.seekg(0);

        if (dtype == F32) {
            const size_t count = file_size / sizeof(float);
            std::vector<float> buf(count);
            fin.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(file_size));
            values.reserve(count);

            for (float v : buf) {
                values.push_back(static_cast<double>(v));
            }
        } else {
            const size_t count = file_size / sizeof(double);
            values.resize(count);
            fin.read(reinterpret_cast<char*>(values.data()), static_cast<std::streamsize>(file_size));
        }

        return values;
    }

    throw std::invalid_argument("input_mode must be 'tsv' or 'raw'");
}
