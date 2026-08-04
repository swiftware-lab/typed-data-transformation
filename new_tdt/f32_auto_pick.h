#ifndef TDT_F32_AUTO_PICK_H
#define TDT_F32_AUTO_PICK_H

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include <zstd.h>

#include "f32_nibbles.h"
#include "tdt.h"
#include "tdt_nibble_wire.h"
#include "../clustering_cpp/clustering_pick.hpp"

struct F32AutoPickResult {
    std::vector<Cluster> clustering;
    bool use_nibble;
    double pick_seconds;
    std::string winner;
};


inline std::vector<uint8_t> interval_sample_f32_raw(
    const uint8_t* raw,
    size_t total_bytes,
    double sample_fraction
) {
    constexpr size_t kElementBytes = 4;
    constexpr size_t kSampleBlockRows = 16384;

    const size_t n_rows = total_bytes / kElementBytes;
    const size_t k_rows = std::min(
        n_rows,
        std::max(size_t{1}, static_cast<size_t>(static_cast<double>(n_rows) * sample_fraction))
    );

    std::vector<uint8_t> sampled(k_rows * kElementBytes);

    if (k_rows == n_rows) {
        std::copy(raw, raw + total_bytes, sampled.begin());
        return sampled;
    }

    const size_t num_blocks = (k_rows + kSampleBlockRows - 1) / kSampleBlockRows;

    for (size_t block = 0; block < num_blocks; ++block) {
        const size_t output_begin = block * kSampleBlockRows;
        const size_t current_length = std::min(kSampleBlockRows, k_rows - output_begin);

        size_t source_begin = 0;
        if (num_blocks == 1) {
            source_begin = (n_rows - current_length) / 2;
        } else {
            const size_t latest_start = n_rows - current_length;
            source_begin = (block * latest_start) / (num_blocks - 1);
        }

        std::copy(
            raw + source_begin * kElementBytes,
            raw + (source_begin + current_length) * kElementBytes,
            sampled.data() + output_begin * kElementBytes
        );
    }

    return sampled;
}

// Compress sampled data with TDT+ZSTD using the given clustering/parameters.
// Returns total compressed size across all clusters.
inline size_t tdt_zstd_compressed_size(
    const uint8_t* data_ptr,
    size_t data_elements,
    size_t type_width,
    const std::vector<Cluster>& clustering,
    TdtWirePack wire_pack,
    size_t packed_element_bytes,
    int zstd_level = 3
) {
    size_t total_compressed = 0;

    for (size_t c = 0; c < clustering.size(); ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        std::vector<uint8_t> shuffle_buf(cluster_bytes);
        std::vector<uint8_t> pack_buf;

        tdt_shuffle(data_ptr, clustering[c], data_elements, type_width,
                    packed_element_bytes, wire_pack, shuffle_buf.data());

        const uint8_t* src = nullptr;
        size_t src_n = 0;
        tdt_prepare_wire(wire_pack, shuffle_buf.data(), cluster_bytes, pack_buf, src, src_n);

        const size_t max_out = ZSTD_compressBound(src_n);
        std::vector<uint8_t> comp_buf(max_out);
        size_t compressed = ZSTD_compress(comp_buf.data(), max_out, src, src_n, zstd_level);
        if (!ZSTD_isError(compressed)) {
            total_compressed += compressed;
        } else {
            total_compressed += src_n;
        }
    }

    return total_compressed;
}

// Convert TdtClusterPickResult clusters to the Cluster (vector<int>) format used by TDT.
inline std::vector<Cluster> to_tdt_clusters_auto(const std::vector<std::vector<int>>& pick_clusters) {
    std::vector<Cluster> out;
    out.reserve(pick_clusters.size());
    for (const auto& cl : pick_clusters) {
        out.push_back(cl);
    }
    return out;
}

// Compare byte-level vs nibble-level TDT+ZSTD on a 1% sample.
// If nibble wins by >5% compression ratio, returns nibble clustering; otherwise byte.
inline F32AutoPickResult f32_auto_pick(
    const uint8_t* raw_ptr,
    size_t total_bytes,
    const TdtClusterPickResult& byte_pick,
    const TdtClusterPickResult& nibble_pick,
    double sample_fraction = 0.01
) {
    using Clock = std::chrono::high_resolution_clock;
    const auto start = Clock::now();

    F32AutoPickResult result;
    constexpr size_t kElementBytes = 4;

    // Sample the raw f32 data
    std::vector<uint8_t> sampled = interval_sample_f32_raw(raw_ptr, total_bytes, sample_fraction);
    const size_t sample_elements = sampled.size() / kElementBytes;

    // Byte-level: type_width=4, no wire pack
    std::vector<Cluster> byte_clustering = to_tdt_clusters_auto(byte_pick.clusters);
    size_t byte_compressed = tdt_zstd_compressed_size(
        sampled.data(), sample_elements, kElementBytes,
        byte_clustering, TdtWirePack::None, 0);

    // Nibble-level: pass raw packed f32 data; tdt_shuffle with packed_element_bytes
    // extracts nibble lanes internally from the packed representation.
    std::vector<Cluster> nibble_clustering = to_tdt_clusters_auto(nibble_pick.clusters);
    size_t nibble_compressed = tdt_zstd_compressed_size(
        sampled.data(), sample_elements, kF32NibbleLanes,
        nibble_clustering, TdtWirePack::Nibbles, kElementBytes);

    // Compare: nibble wins if its compressed size is more than 5% smaller
    const double byte_ratio = static_cast<double>(sampled.size()) / static_cast<double>(byte_compressed);
    const double nibble_ratio = static_cast<double>(sampled.size()) / static_cast<double>(nibble_compressed);

    if (nibble_ratio > byte_ratio * 1.05) {
        result.clustering = nibble_clustering;
        result.use_nibble = true;
        result.winner = "nibble";
    } else {
        result.clustering = byte_clustering;
        result.use_nibble = false;
        result.winner = "byte";
    }

    result.pick_seconds = std::chrono::duration<double>(Clock::now() - start).count();
    return result;
}

#endif // TDT_F32_AUTO_PICK_H
