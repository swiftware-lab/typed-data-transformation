//
// Created by kazem on 4/4/26.
//

#ifndef TDT_COMPRESSION_TDT_H
#define TDT_COMPRESSION_TDT_H


#include <chrono>
#include <stdexcept>
#include <vector>


using Cluster = std::vector<int>;

// TDT Shuffle: Interleaves specific bytes from a block into a contiguous buffer.
inline void shuffle_block_cluster(const uint8_t* block_raw,
                                  const Cluster& cluster,
                                  size_t block_size,
                                  size_t type_width,
                                  uint8_t* out_buffer) {
    size_t group_size = cluster.size();
    for (size_t i = 0; i < group_size; ++i) {
        int byte_idx = cluster[i];
        for (size_t j = 0; j < block_size; ++j) {
            out_buffer[j * group_size + i] = block_raw[j * type_width + static_cast<size_t>(byte_idx)];
        }
    }
}

// Reverse of shuffle_block_cluster: writes a cluster stream back into byte lanes.
inline void unshuffle_block_cluster(const uint8_t* cluster_stream,
                                    const Cluster& cluster,
                                    size_t block_size,
                                    size_t type_width,
                                    uint8_t* out_block_raw) {
    size_t group_size = cluster.size();
    for (size_t i = 0; i < group_size; ++i) {
        int byte_idx = cluster[i];
        for (size_t j = 0; j < block_size; ++j) {
            out_block_raw[j * type_width + static_cast<size_t>(byte_idx)] = cluster_stream[j * group_size + i];
        }
    }
}

inline void validate_clustering(const std::vector<Cluster>& clustering, size_t type_width) {
    if (clustering.empty()) {
        throw std::runtime_error("clustering must contain at least one cluster");
    }

    std::vector<int> byte_coverage(type_width, 0);
    for (const auto& cluster : clustering) {
        for (int idx : cluster) {
            if (idx < 0 || static_cast<size_t>(idx) >= type_width) {
                throw std::runtime_error("cluster byte index out of range");
            }
            byte_coverage[static_cast<size_t>(idx)] += 1;
        }
    }

    for (int count : byte_coverage) {
        if (count != 1) {
            throw std::runtime_error("clustering must contain each byte lane exactly once for verification");
        }
    }
}


#endif //TDT_COMPRESSION_TDT_H
