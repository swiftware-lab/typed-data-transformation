#include "clustering_features.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <numeric>
#include <vector>


double compute_entropy(const std::vector<uint8_t>& data) {
    if (data.empty()) {
        return 0.0;
    }

    std::array<size_t, 256> freq{};
    for (uint8_t b : data) {
        freq[b]++;
    }

    const double total = static_cast<double>(data.size());
    double entropy = 0.0;
// TODO #pragma openmp parallel for reduction(+)
    for (size_t count : freq) {
        if (count == 0) {
            continue;
        }
        const double p = count / total;
        entropy += -p * std::log2(p);
    }

    return entropy;
}

EntropyFeatures extract_entropy_features(const std::vector<uint8_t>& byte_group, size_t window_size) {
    std::vector<double> entropies;// TODO: put the size here 

    for (size_t start = 0; start < byte_group.size(); start += window_size) {
        const size_t end = std::min(start + window_size, byte_group.size());
        const std::vector<uint8_t> window(byte_group.begin() + start, byte_group.begin() + end);
        entropies.push_back(compute_entropy(window));
    }

    const double sum = std::accumulate(entropies.begin(), entropies.end(), 0.0);
    const double mean = sum / entropies.size();

    double sq_sum = 0.0;
    for (double e : entropies) {
        sq_sum += (e - mean) * (e - mean);
    }

    EntropyFeatures features;
    features.mean = mean;
    features.stddev = std::sqrt(sq_sum / entropies.size());
    features.max = *std::max_element(entropies.begin(), entropies.end());
    features.min = *std::min_element(entropies.begin(), entropies.end());
    return features;
}

std::vector<double> extract_entropy(const std::vector<uint8_t>& byte_group) {
    return {compute_entropy(byte_group)};
}

std::vector<double> extract_entropy_mean(const std::vector<uint8_t>& byte_group) {
    const EntropyFeatures f = extract_entropy_features(byte_group);
    return {f.mean};
}

std::vector<double> extract_entropy_std(const std::vector<uint8_t>& byte_group) {
    const EntropyFeatures f = extract_entropy_features(byte_group);
    return {f.stddev};
}

std::vector<double> extract_entropy_max(const std::vector<uint8_t>& byte_group) {
    const EntropyFeatures f = extract_entropy_features(byte_group);
    return {f.max};
}

std::vector<double> extract_entropy_min(const std::vector<uint8_t>& byte_group) {
    const EntropyFeatures f = extract_entropy_features(byte_group);
    return {f.min};
}

std::vector<double> extract_frequency(const std::vector<uint8_t>& byte_group) {
    std::array<size_t, 256> freq{};
    for (uint8_t b : byte_group) {
        freq[b]++;
    }

    const double total = static_cast<double>(byte_group.size());
    constexpr double freq_mean = 1.0 / 256.0;

    double sq_sum = 0.0;
    for (int i = 0; i < 256; i++) {
        const double p = freq[i] / total;
        sq_sum += (p - freq_mean) * (p - freq_mean);
    }

    return {std::sqrt(sq_sum / 256.0)};
}

std::vector<double> extract_all_features(const std::vector<uint8_t>& byte_group) {
    const EntropyFeatures ef = extract_entropy_features(byte_group);
    const std::vector<double> ff = extract_frequency(byte_group);
    return {ef.mean, ef.stddev, ef.max, ef.min, ff[0]};
}
