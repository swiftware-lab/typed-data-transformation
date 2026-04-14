#ifndef TDT_SNAPPY_COMPRESSION_BENCH_H
#define TDT_SNAPPY_COMPRESSION_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include <omp.h>

#include "io_utils.h"
#include "snappy_bench.h"
#include "tdt.h"
#include "zstd_bench.h"

#ifdef HAVE_SNAPPY
#include <snappy.h>

inline MethodResult run_tdt_snappy_blocked(const uint8_t* raw_ptr,
                                           size_t num_blocks,
                                           size_t block_size,
                                           size_t type_width,
                                           const std::vector<Cluster>& clustering) {
    const size_t cluster_count = clustering.size();
    const size_t block_bytes = block_size * type_width;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(num_blocks * cluster_count);
    std::vector<std::string> compressed(num_blocks * cluster_count);

#pragma omp parallel
    {
        std::vector<uint8_t> shuffle_buf(block_bytes);

#pragma omp for schedule(dynamic, 1)
        for (int bc = 0; bc < static_cast<int>(num_blocks * cluster_count); ++bc) {
            const size_t b = static_cast<size_t>(bc) / cluster_count;
            const size_t c = static_cast<size_t>(bc) % cluster_count;
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = b * cluster_count + c;

            shuffle_block_cluster(raw_ptr + (b * block_bytes), clustering[c], block_size, type_width, shuffle_buf.data());
            snappy::Compress(reinterpret_cast<const char*>(shuffle_buf.data()), cluster_bytes, &compressed[idx]);
            sizes[idx] = compressed[idx].size();
        }
    }

    size_t total_compressed = 0;
    for (size_t v : sizes) total_compressed += v;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    bool ok = true;
#pragma omp parallel for reduction(&&:ok) schedule(dynamic, 1)
    for (int b = 0; b < static_cast<int>(num_blocks); ++b) {
        std::vector<uint8_t> restored(block_bytes, 0);
        for (size_t c = 0; c < cluster_count; ++c) {
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = static_cast<size_t>(b) * cluster_count + c;
            std::string dec_cluster;
            bool dec_ok = snappy::Uncompress(compressed[idx].data(), compressed[idx].size(), &dec_cluster);
            if (!dec_ok || dec_cluster.size() != cluster_bytes) {
                ok = false;
                continue;
            }
            unshuffle_block_cluster(reinterpret_cast<const uint8_t*>(dec_cluster.data()),
                                    clustering[c], block_size, type_width, restored.data());
        }

        if (!verify_equal_bytes(restored.data(), raw_ptr + (static_cast<size_t>(b) * block_bytes), block_bytes)) {
            ok = false;
        }
    }
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        "TDT+Snappy Blocked",
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

inline MethodResult run_tdt_snappy_noblock(const uint8_t* raw_ptr,
                                           size_t data_elements,
                                           size_t type_width,
                                           const std::vector<Cluster>& clustering) {
    const size_t cluster_count = clustering.size();
    const size_t total_bytes = data_elements * type_width;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(cluster_count);
    std::vector<std::string> compressed(cluster_count);

#pragma omp parallel for schedule(dynamic)
    for (int c = 0; c < static_cast<int>(cluster_count); ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        std::vector<uint8_t> shuffle_buf(cluster_bytes);
        shuffle_block_cluster(raw_ptr, clustering[c], data_elements, type_width, shuffle_buf.data());
        snappy::Compress(reinterpret_cast<const char*>(shuffle_buf.data()), cluster_bytes, &compressed[c]);
        sizes[c] = compressed[c].size();
    }

    size_t total_compressed = 0;
    for (size_t v : sizes) total_compressed += v;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    bool ok = true;
    std::vector<std::vector<uint8_t>> decoded(cluster_count);
#pragma omp parallel for reduction(&&:ok) schedule(dynamic)
    for (int c = 0; c < static_cast<int>(cluster_count); ++c) {
        std::string dec_cluster;
        bool dec_ok = snappy::Uncompress(compressed[c].data(), compressed[c].size(), &dec_cluster);
        if (!dec_ok) {
            ok = false;
        } else {
            decoded[c].assign(dec_cluster.begin(), dec_cluster.end());
        }
    }

    std::vector<uint8_t> restored(total_bytes, 0);
    for (size_t c = 0; c < cluster_count; ++c) {
        if (decoded[c].empty()) {
            ok = false;
            continue;
        }
        unshuffle_block_cluster(decoded[c].data(), clustering[c], data_elements, type_width, restored.data());
    }
    ok = ok && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        "TDT+Snappy NoBlock",
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

// Snappy has no native internal MT compressor; keep MT variant as fallback.
inline MethodResult run_tdt_snappy_noblock_mt(const uint8_t* raw_ptr,
                                              size_t data_elements,
                                              size_t type_width,
                                              const std::vector<Cluster>& clustering,
                                              int workers) {
    (void)workers;
    MethodResult r = run_tdt_snappy_noblock(raw_ptr, data_elements, type_width, clustering);
    r.method_name = "TDT+Snappy NoBlock MT(FB)";
    return r;
}

inline MethodResult run_tdt_snappy_noblocked(const uint8_t* raw_ptr,
                                             size_t data_elements,
                                             size_t type_width,
                                             const std::vector<Cluster>& clustering) {
    return run_tdt_snappy_noblock(raw_ptr, data_elements, type_width, clustering);
}

inline MethodResult run_tdt_snappy_noblcoked_mt(const uint8_t* raw_ptr,
                                                size_t data_elements,
                                                size_t type_width,
                                                const std::vector<Cluster>& clustering,
                                                int workers) {
    return run_tdt_snappy_noblock_mt(raw_ptr, data_elements, type_width, clustering, workers);
}
#endif

#endif // TDT_SNAPPY_COMPRESSION_BENCH_H

