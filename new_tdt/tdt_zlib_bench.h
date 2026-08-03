#ifndef TDT_ZLIB_COMPRESSION_BENCH_H
#define TDT_ZLIB_COMPRESSION_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include <omp.h>

#include "io_utils.h"
#include "tdt.h"
#include "tdt_nibble_wire.h"
#include "zlib_bench.h"
#include "zstd_bench.h"

#ifdef HAVE_ZLIB
#include <zlib.h>

inline MethodResult run_tdt_zlib_blocked(const uint8_t* raw_ptr,
                                         size_t num_blocks,
                                         size_t block_size,
                                         size_t type_width,
                                         const std::vector<Cluster>& clustering,
                                         int level = 9,
                                         TdtWirePack wire_pack = TdtWirePack::None,
                                         size_t packed_element_bytes = 0) {
    const size_t cluster_count = clustering.size();
    const size_t src_stride = tdt_src_stride(type_width, packed_element_bytes);
    const size_t block_src_bytes = block_size * src_stride;
    const size_t max_shuffle_bytes = block_size * type_width;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(num_blocks * cluster_count);
    std::vector<std::vector<uint8_t>> compressed(num_blocks * cluster_count);

#pragma omp parallel
    {
        std::vector<uint8_t> shuffle_buf(max_shuffle_bytes);
        std::vector<uint8_t> pack_buf;

#pragma omp for schedule(dynamic, 1)
        for (int bc = 0; bc < static_cast<int>(num_blocks * cluster_count); ++bc) {
            const size_t b = static_cast<size_t>(bc) / cluster_count;
            const size_t c = static_cast<size_t>(bc) % cluster_count;
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = b * cluster_count + c;

            tdt_shuffle(raw_ptr + (b * block_src_bytes), clustering[c], block_size, type_width,
                        packed_element_bytes, wire_pack, shuffle_buf.data());
            const uint8_t* src = nullptr;
            size_t src_n = 0;
            tdt_prepare_wire(wire_pack, shuffle_buf.data(), cluster_bytes, pack_buf, src, src_n);

            uLongf out_cap = compressBound(static_cast<uLong>(src_n));
            std::vector<uint8_t> comp_buf(out_cap);
            const int rc = compress2(comp_buf.data(), &out_cap, src, static_cast<uLong>(src_n), level);
            if (rc != Z_OK) {
                throw std::runtime_error("TDT zlib blocked compress failed");
            }

            sizes[idx] = static_cast<size_t>(out_cap);
            compressed[idx].assign(comp_buf.begin(), comp_buf.begin() + static_cast<long>(out_cap));
        }
    }

    size_t total_compressed = 0;
    for (size_t v : sizes) total_compressed += v;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    bool ok = true;
#pragma omp parallel for reduction(&&:ok) schedule(dynamic, 1)
    for (int b = 0; b < static_cast<int>(num_blocks); ++b) {
        std::vector<uint8_t> restored(block_src_bytes, 0);
        for (size_t c = 0; c < cluster_count; ++c) {
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = static_cast<size_t>(b) * cluster_count + c;
            const size_t wire_n = tdt_wire_bytes(wire_pack, cluster_bytes);
            std::vector<uint8_t> wire(wire_n);
            uLongf dec_size = static_cast<uLongf>(wire_n);
            const int rc = uncompress(wire.data(), &dec_size,
                                      compressed[idx].data(), static_cast<uLongf>(compressed[idx].size()));
            if (rc != Z_OK || dec_size != wire_n) {
                ok = false;
                continue;
            }
            std::vector<uint8_t> dec_cluster;
            tdt_from_wire(wire_pack, std::move(wire), cluster_bytes, dec_cluster);
            tdt_unshuffle(dec_cluster.data(), clustering[c], block_size, type_width,
                          packed_element_bytes, wire_pack, restored.data());
        }

        if (!verify_equal_bytes(restored.data(), raw_ptr + (static_cast<size_t>(b) * block_src_bytes), block_src_bytes)) {
            ok = false;
        }
    }
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        tdt_packed_name("TDT+Zlib Blocked", wire_pack),
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

inline MethodResult run_tdt_zlib_noblock(const uint8_t* raw_ptr,
                                         size_t data_elements,
                                         size_t type_width,
                                         const std::vector<Cluster>& clustering,
                                         int level = 9,
                                         TdtWirePack wire_pack = TdtWirePack::None,
                                         size_t packed_element_bytes = 0) {
    const size_t cluster_count = clustering.size();
    const size_t src_stride = tdt_src_stride(type_width, packed_element_bytes);
    const size_t total_src_bytes = data_elements * src_stride;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(cluster_count);
    std::vector<std::vector<uint8_t>> compressed(cluster_count);

#pragma omp parallel for schedule(dynamic)
    for (int c = 0; c < static_cast<int>(cluster_count); ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        std::vector<uint8_t> shuffle_buf(cluster_bytes);
        std::vector<uint8_t> pack_buf;
        tdt_shuffle(raw_ptr, clustering[c], data_elements, type_width,
                    packed_element_bytes, wire_pack, shuffle_buf.data());

        const uint8_t* src = nullptr;
        size_t src_n = 0;
        tdt_prepare_wire(wire_pack, shuffle_buf.data(), cluster_bytes, pack_buf, src, src_n);

        uLongf out_cap = compressBound(static_cast<uLong>(src_n));
        std::vector<uint8_t> comp_buf(out_cap);
        const int rc = compress2(comp_buf.data(), &out_cap, src, static_cast<uLong>(src_n), level);
        if (rc != Z_OK) {
            throw std::runtime_error("TDT zlib no-block compress failed");
        }

        sizes[c] = static_cast<size_t>(out_cap);
        compressed[c].assign(comp_buf.begin(), comp_buf.begin() + static_cast<long>(out_cap));
    }

    size_t total_compressed = 0;
    for (size_t v : sizes) total_compressed += v;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    std::vector<uint8_t> restored(total_src_bytes, 0);
    bool ok = true;
    for (size_t c = 0; c < cluster_count; ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        const size_t wire_n = tdt_wire_bytes(wire_pack, cluster_bytes);
        std::vector<uint8_t> wire(wire_n);
        uLongf dec_size = static_cast<uLongf>(wire_n);
        const int rc = uncompress(wire.data(), &dec_size,
                                  compressed[c].data(), static_cast<uLongf>(compressed[c].size()));
        if (rc != Z_OK || dec_size != wire_n) {
            ok = false;
            continue;
        }
        std::vector<uint8_t> dec_cluster;
        tdt_from_wire(wire_pack, std::move(wire), cluster_bytes, dec_cluster);
        tdt_unshuffle(dec_cluster.data(), clustering[c], data_elements, type_width,
                      packed_element_bytes, wire_pack, restored.data());
    }
    ok = ok && verify_equal_bytes(restored.data(), raw_ptr, total_src_bytes);
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        tdt_packed_name("TDT+Zlib NoBlock", wire_pack),
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

// zlib has no native internal MT compressor in this API; keep MT variant as fallback.
inline MethodResult run_tdt_zlib_noblock_mt(const uint8_t* raw_ptr,
                                            size_t data_elements,
                                            size_t type_width,
                                            const std::vector<Cluster>& clustering,
                                            int workers,
                                            int level = 9,
                                            TdtWirePack wire_pack = TdtWirePack::None,
                                         size_t packed_element_bytes = 0) {
    (void)workers;
    MethodResult r = run_tdt_zlib_noblock(raw_ptr, data_elements, type_width, clustering, level, wire_pack, packed_element_bytes);
    r.method_name = tdt_packed_name("TDT+Zlib NoBlock MT(FB)", wire_pack);
    return r;
}

inline MethodResult run_tdt_zlib_noblocked(const uint8_t* raw_ptr,
                                           size_t data_elements,
                                           size_t type_width,
                                           const std::vector<Cluster>& clustering,
                                           int level = 9,
                                           TdtWirePack wire_pack = TdtWirePack::None,
                                         size_t packed_element_bytes = 0) {
    return run_tdt_zlib_noblock(raw_ptr, data_elements, type_width, clustering, level, wire_pack, packed_element_bytes);
}

inline MethodResult run_tdt_zlib_noblcoked_mt(const uint8_t* raw_ptr,
                                              size_t data_elements,
                                              size_t type_width,
                                              const std::vector<Cluster>& clustering,
                                              int workers,
                                              int level = 9,
                                              TdtWirePack wire_pack = TdtWirePack::None,
                                         size_t packed_element_bytes = 0) {
    return run_tdt_zlib_noblock_mt(raw_ptr, data_elements, type_width, clustering, workers, level, wire_pack, packed_element_bytes);
}
#endif

#endif // TDT_ZLIB_COMPRESSION_BENCH_H
