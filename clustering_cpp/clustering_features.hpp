#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <vector>

struct EntropyFeatures {
    double mean;
    double stddev;
    double max;
    double min;
};

double compute_entropy(const std::vector<uint8_t>& data);
EntropyFeatures extract_entropy_features(const std::vector<uint8_t>& byte_group, size_t window_size = 65536);

std::vector<double> extract_entropy(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_entropy_mean(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_entropy_std(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_entropy_max(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_entropy_min(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_frequency(const std::vector<uint8_t>& byte_group);
std::vector<double> extract_all_features(const std::vector<uint8_t>& byte_group);

using FeatureExtractor = std::function<std::vector<double>(const std::vector<uint8_t>&)>;
