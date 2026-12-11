//
// Created by kazem on 4/4/26.
//

#ifndef TDT_COMPRESSION_IO_UTILS_H
#define TDT_COMPRESSION_IO_UTILS_H
#include <vector>
#include <fstream>
#include <stdexcept>
#include <sstream>
#include <string>

template <typename T>
std::vector<T> load_sdrbench_file(const std::string& filepath) {
    // Open in binary mode and move to the end to get file size
    std::ifstream file(filepath, std::ios::binary | std::ios::ate);

    if (!file.is_open()) {
        throw std::runtime_error("Could not open file: " + filepath);
    }

    std::streamsize file_size = file.tellg();
    file.seekg(0, std::ios::beg);

    // Check if the file size is compatible with the requested type T
    if (file_size % sizeof(T) != 0) {
        throw std::runtime_error("File size (" + std::to_string(file_size) +
                                 " bytes) is not a multiple of requested type size (" +
                                 std::to_string(sizeof(T)) + " bytes).");
    }

    size_t num_elements = file_size / sizeof(T);

    // Pre-allocate the vector to the exact size
    std::vector<T> data(num_elements);

    // Direct binary read into the vector's contiguous memory
    if (!file.read(reinterpret_cast<char*>(data.data()), file_size)) {
        throw std::runtime_error("Failed to read data from: " + filepath);
    }

    return data;
}

template <typename T>
std::vector<T> loadTSVDataset(const std::string& filePath) {
    std::vector<T> data;
    std::ifstream file(filePath);
    if (!file.is_open()) {
        throw std::runtime_error("Could not open file: " + filePath);
    }

    std::string line;
    while (std::getline(file, line)) {
        std::stringstream ss(line);
        std::string value;
        std::getline(ss, value, '\t'); // skip first column
        while (std::getline(ss, value, '\t')) {
            data.push_back(static_cast<T>(std::stod(value)));
        }
    }

    if (data.empty()) {
        throw std::runtime_error("No data loaded from TSV: " + filePath);
    }

    return data;
}

struct SDRInfo {
    std::string dataset_cat;  // e.g., "SDRBENCH-CESM-ATM-1800x3600"
    std::string rel_path;     // e.g., "SDRBENCH-CESM-ATM-1800x3600/1800x3600/CLDHGH.f32"
    std::string dataset_name; // e.g., "CLDHGH"
    std::string data_type;    // e.g., "f32"
    int width_bytes;          // 4
};

/**
 * Advanced Parser for SDRBench full paths.
 * Extracts category, relative path, name, and type.
 */
SDRInfo parse_sdrbench_path(const std::string& path, std::string data_type="") {
    SDRInfo info;
    std::string prefix = "sdr-bench/";
    size_t start_pos = path.find(prefix);

    if (start_pos != std::string::npos) {
        // 1. Everything after "sdr-bench/" is the rel_path
        size_t after_prefix = start_pos + prefix.length();
        info.rel_path = path.substr(after_prefix);

        // 2. dataset_cat is the first segment of the rel_path
        size_t first_slash = info.rel_path.find('/');
        if (first_slash != std::string::npos) {
            info.dataset_cat = info.rel_path.substr(0, first_slash);
        } else {
            info.dataset_cat = info.rel_path; // Case where file is directly in sdr-bench/
        }
    } else {
        info.rel_path = path;
        info.dataset_cat = "unknown";
    }

    // 3. Isolate the filename from the end of the path
    size_t last_slash = path.find_last_of('/');
    std::string filename = (last_slash == std::string::npos) ? path : path.substr(last_slash + 1);

    // 4. Extract data_type and dataset_name
    size_t last_dot = filename.find_last_of('.');
    if (last_dot != std::string::npos) {
        info.data_type = filename.substr(last_dot + 1);

        // Use first dot to keep name clean (e.g., CLOUDf48 from CLOUDf48.bin.f32)
        size_t first_dot = filename.find_first_of('.');
        info.dataset_name = filename.substr(0, first_dot);
    } else {
        info.dataset_name = filename;
        info.data_type = "unknown";
    }
    if (data_type != "") info.data_type = data_type;

    // 5. Width Logic
    if (info.data_type.find("64") != std::string::npos || info.data_type == "d64") {
        info.width_bytes = 8;
    } else if (info.data_type.find("32") != std::string::npos || info.data_type == "f32") {
        info.width_bytes = 4;
    } else if (info.data_type.find("16") != std::string::npos) {
        info.width_bytes = 2;
    } else {
        info.width_bytes = 0;
    }

    return info;
}


bool verify_equal_bytes(const uint8_t* actual, const uint8_t* expected, size_t byte_count) {
    return std::memcmp(actual, expected, byte_count) == 0;
}

#endif //TDT_COMPRESSION_IO_UTILS_H
