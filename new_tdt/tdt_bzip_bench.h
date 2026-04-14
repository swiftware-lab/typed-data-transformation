#ifndef TDT_BZIP_COMPRESSION_BENCH_H
#define TDT_BZIP_COMPRESSION_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include <omp.h>

#include "bzip_bench.h"
#include "io_utils.h"
#include "tdt.h"
#include "zstd_bench.h"

#ifdef HAVE_BZIP2
#include <bzlib.h>

inline MethodResult run_tdt_bzip_blocked(const uint8_t* raw_ptr,
                                         size_t num_blocks,
                                         size_t block_size,
                                         size_t type_width,
                                         const std::vector<Cluster>& clustering,
                                         int level = 9) {
    const size_t cluster_count = clustering.size();
    const size_t block_bytes = block_size * type_width;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(num_blocks * cluster_count);
    std::vector<std::vector<char>> compressed(num_blocks * cluster_count);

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

            unsigned int out_cap = static_cast<unsigned int>(cluster_bytes + (cluster_bytes / 100) + 601);
            std::vector<char> comp_buf(out_cap);
            unsigned int comp_size = out_cap;
            int rc = BZ2_bzBuffToBuffCompress(
                comp_buf.data(),
                &comp_size,
                reinterpret_cast<char*>(shuffle_buf.data()),
                static_cast<unsigned int>(cluster_bytes),
                level,
                0,
                30);
            if (rc != BZ_OK) {
                throw std::runtime_error("TDT bzip blocked compress failed");
            }

            sizes[idx] = comp_size;
            compressed[idx].assign(comp_buf.data(), comp_buf.data() + comp_size);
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

            std::vector<uint8_t> dec_cluster(cluster_bytes);
            unsigned int dec_size = static_cast<unsigned int>(cluster_bytes);
            int rc = BZ2_bzBuffToBuffDecompress(
                reinterpret_cast<char*>(dec_cluster.data()),
                &dec_size,
                compressed[idx].data(),
                static_cast<unsigned int>(compressed[idx].size()),
                0,
                0);
            if (rc != BZ_OK || dec_size != cluster_bytes) {
                ok = false;
                continue;
            }
            unshuffle_block_cluster(dec_cluster.data(), clustering[c], block_size, type_width, restored.data());
        }

        if (!verify_equal_bytes(restored.data(), raw_ptr + (static_cast<size_t>(b) * block_bytes), block_bytes)) {
            ok = false;
        }
    }
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        "TDT+Bzip2 Blocked",
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

inline MethodResult run_tdt_bzip_noblock(const uint8_t* raw_ptr,
                                         size_t data_elements,
                                         size_t type_width,
                                         const std::vector<Cluster>& clustering,
                                         int level = 9) {
    const size_t cluster_count = clustering.size();
    const size_t total_bytes = data_elements * type_width;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(cluster_count);
    std::vector<std::vector<char>> compressed(cluster_count);

#pragma omp parallel for schedule(dynamic)
    for (int c = 0; c < static_cast<int>(cluster_count); ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        std::vector<uint8_t> shuffle_buf(cluster_bytes);
        shuffle_block_cluster(raw_ptr, clustering[c], data_elements, type_width, shuffle_buf.data());

        unsigned int out_cap = static_cast<unsigned int>(cluster_bytes + (cluster_bytes / 100) + 601);
        std::vector<char> comp_buf(out_cap);
        unsigned int comp_size = out_cap;
        int rc = BZ2_bzBuffToBuffCompress(
            comp_buf.data(),
            &comp_size,
            reinterpret_cast<char*>(shuffle_buf.data()),
            static_cast<unsigned int>(cluster_bytes),
            level,
            0,
            30);
        if (rc != BZ_OK) {
            throw std::runtime_error("TDT bzip no-block compress failed");
        }

        sizes[c] = comp_size;
        compressed[c].assign(comp_buf.data(), comp_buf.data() + comp_size);
    }

    size_t total_compressed = 0;
    for (size_t v : sizes) total_compressed += v;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    bool ok = true;
    std::vector<std::vector<uint8_t>> decoded(cluster_count);
#pragma omp parallel for reduction(&&:ok) schedule(dynamic)
    for (int c = 0; c < static_cast<int>(cluster_count); ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        std::vector<uint8_t> dec_cluster(cluster_bytes);
        unsigned int dec_size = static_cast<unsigned int>(cluster_bytes);
        int rc = BZ2_bzBuffToBuffDecompress(
            reinterpret_cast<char*>(dec_cluster.data()),
            &dec_size,
            compressed[c].data(),
            static_cast<unsigned int>(compressed[c].size()),
            0,
            0);
        if (rc != BZ_OK || dec_size != cluster_bytes) {
            ok = false;
        } else {
            decoded[c] = std::move(dec_cluster);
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
        "TDT+Bzip2 NoBlock",
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

// libbz2 does not provide a native internal MT compressor; keep MT variant as fallback.
inline MethodResult run_tdt_bzip_noblock_mt(const uint8_t* raw_ptr,
                                            size_t data_elements,
                                            size_t type_width,
                                            const std::vector<Cluster>& clustering,
                                            int workers,
                                            int level = 9) {
    (void)workers;
    MethodResult r = run_tdt_bzip_noblock(raw_ptr, data_elements, type_width, clustering, level);
    r.method_name = "TDT+Bzip2 NoBlock MT(FB)";
    return r;
}

inline MethodResult run_tdt_bzip_noblocked(const uint8_t* raw_ptr,
                                           size_t data_elements,
                                           size_t type_width,
                                           const std::vector<Cluster>& clustering,
                                           int level = 9) {
    return run_tdt_bzip_noblock(raw_ptr, data_elements, type_width, clustering, level);
}

inline MethodResult run_tdt_bzip_noblcoked_mt(const uint8_t* raw_ptr,
                                              size_t data_elements,
                                              size_t type_width,
                                              const std::vector<Cluster>& clustering,
                                              int workers,
                                              int level = 9) {
    return run_tdt_bzip_noblock_mt(raw_ptr, data_elements, type_width, clustering, workers, level);
}
#endif

#endif // TDT_BZIP_COMPRESSION_BENCH_H

