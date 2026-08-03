#ifndef TDT_ZSTD_COMPRESSION_TDT_H
#define TDT_ZSTD_COMPRESSION_TDT_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include <omp.h>

#include "io_utils.h"
#include "tdt.h"
#include "tdt_nibble_wire.h"
#include "zstd_bench.h"


inline MethodResult run_tdt_blocked(const uint8_t* raw_ptr,
                                    size_t num_blocks,
                                    size_t block_size,
                                    size_t type_width,
                                    const std::vector<Cluster>& clustering,
                                    int level = 3,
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
        size_t max_out = ZSTD_compressBound(max_shuffle_bytes);
        std::vector<uint8_t> comp_buf(max_out);

#pragma omp for schedule(dynamic, 1)
        for (int bc = 0; bc < static_cast<int>(num_blocks * cluster_count); ++bc) {
            size_t b = static_cast<size_t>(bc) / cluster_count;
            size_t c = static_cast<size_t>(bc) % cluster_count;
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = b * cluster_count + c;

            tdt_shuffle(raw_ptr + (b * block_src_bytes), clustering[c], block_size, type_width,
                        packed_element_bytes, wire_pack, shuffle_buf.data());
            const uint8_t* src = nullptr;
            size_t src_n = 0;
            tdt_prepare_wire(wire_pack, shuffle_buf.data(), cluster_bytes, pack_buf, src, src_n);
            sizes[idx] = ZSTD_compress(comp_buf.data(), max_out, src, src_n, level);
            if (ZSTD_isError(sizes[idx])) {
                throw std::runtime_error(std::string("TDT blocked compress failed: ") + ZSTD_getErrorName(sizes[idx]));
            }
            compressed[idx].assign(comp_buf.data(), comp_buf.data() + sizes[idx]);
        }
    }

    size_t total_compressed = 0;
    for (size_t s1 : sizes) total_compressed += s1;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    bool ok = true;
#pragma omp parallel for reduction(&&:ok) schedule(dynamic, 1)
    for (int b = 0; b < static_cast<int>(num_blocks); ++b) {
        std::vector<uint8_t> block_restore(block_src_bytes, 0);
        for (size_t c = 0; c < cluster_count; ++c) {
            const size_t cluster_bytes = block_size * clustering[c].size();
            const size_t idx = static_cast<size_t>(b) * cluster_count + c;
            const size_t wire_n = tdt_wire_bytes(wire_pack, cluster_bytes);
            std::vector<uint8_t> wire(wire_n);
            size_t dec_size = ZSTD_decompress(wire.data(), wire_n, compressed[idx].data(), compressed[idx].size());
            if (ZSTD_isError(dec_size) || dec_size != wire_n) {
                ok = false;
                continue;
            }
            std::vector<uint8_t> dec_cluster;
            tdt_from_wire(wire_pack, std::move(wire), cluster_bytes, dec_cluster);
            tdt_unshuffle(dec_cluster.data(), clustering[c], block_size, type_width,
                          packed_element_bytes, wire_pack, block_restore.data());
        }
        if (!verify_equal_bytes(block_restore.data(), raw_ptr + (static_cast<size_t>(b) * block_src_bytes), block_src_bytes)) {
            ok = false;
        }
    }
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        tdt_packed_name("TDT + Zstd Blocked", wire_pack),
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

inline MethodResult run_tdt_noblock(const uint8_t* raw_ptr,
                                    size_t data_elements,
                                    size_t type_width,
                                    const std::vector<Cluster>& clustering,
                                    int level = 3,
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

        const size_t max_out = ZSTD_compressBound(src_n);
        std::vector<uint8_t> comp_buf(max_out);
        sizes[c] = ZSTD_compress(comp_buf.data(), max_out, src, src_n, level);
        if (ZSTD_isError(sizes[c])) {
            throw std::runtime_error(std::string("TDT no-block compress failed: ") + ZSTD_getErrorName(sizes[c]));
        }
        compressed[c].assign(comp_buf.data(), comp_buf.data() + sizes[c]);
    }

    size_t total_compressed = 0;
    for (size_t s1 : sizes) total_compressed += s1;
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    std::vector<uint8_t> restored(total_src_bytes, 0);
    bool ok = true;
    for (size_t c = 0; c < cluster_count; ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        const size_t wire_n = tdt_wire_bytes(wire_pack, cluster_bytes);
        std::vector<uint8_t> wire(wire_n);
        size_t dec_size = ZSTD_decompress(wire.data(), wire_n, compressed[c].data(), compressed[c].size());
        if (ZSTD_isError(dec_size) || dec_size != wire_n) {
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
        tdt_packed_name("TDT+Zstd NoBlock", wire_pack),
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

inline MethodResult run_tdt_noblock_mt(const uint8_t* raw_ptr,
                                       size_t data_elements,
                                       size_t type_width,
                                       const std::vector<Cluster>& clustering,
                                       int workers,
                                       int level = 3,
                                       TdtWirePack wire_pack = TdtWirePack::None,
                                       size_t packed_element_bytes = 0) {
    const size_t cluster_count = clustering.size();
    const size_t src_stride = tdt_src_stride(type_width, packed_element_bytes);
    const size_t total_src_bytes = data_elements * src_stride;

    auto s = std::chrono::high_resolution_clock::now();
    std::vector<size_t> sizes(cluster_count);
    std::vector<std::vector<uint8_t>> compressed(cluster_count);
    std::vector<int> mt_enabled(cluster_count, 1);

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

        const size_t max_out = ZSTD_compressBound(src_n);
        std::vector<uint8_t> comp_buf(max_out);
        ZSTD_CCtx* cctx = ZSTD_createCCtx();
        if (cctx == nullptr) {
            throw std::runtime_error("failed to create ZSTD_CCtx for TDT no-block MT");
        }

        size_t ret = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, level);
        if (ZSTD_isError(ret)) {
            std::string msg = "failed to set zstd level for TDT no-block MT: ";
            msg += ZSTD_getErrorName(ret);
            ZSTD_freeCCtx(cctx);
            throw std::runtime_error(msg);
        }

        ret = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, std::max(1, workers));
        if (ZSTD_isError(ret)) {
            mt_enabled[c] = 0;
        }

        sizes[c] = ZSTD_compress2(cctx, comp_buf.data(), max_out, src, src_n);
        if (ZSTD_isError(sizes[c])) {
            std::string msg = "zstd mt compress failed for TDT no-block MT: ";
            msg += ZSTD_getErrorName(sizes[c]);
            ZSTD_freeCCtx(cctx);
            throw std::runtime_error(msg);
        }

        compressed[c].assign(comp_buf.data(), comp_buf.data() + sizes[c]);
        ZSTD_freeCCtx(cctx);
    }

    size_t total_compressed = 0;
    for (size_t s1 : sizes) total_compressed += s1;
    bool all_mt_enabled = true;
    for (int enabled : mt_enabled) {
        if (enabled == 0) {
            all_mt_enabled = false;
            break;
        }
    }
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    std::vector<uint8_t> restored(total_src_bytes, 0);
    bool ok = true;
    for (size_t c = 0; c < cluster_count; ++c) {
        const size_t cluster_bytes = data_elements * clustering[c].size();
        const size_t wire_n = tdt_wire_bytes(wire_pack, cluster_bytes);
        std::vector<uint8_t> wire(wire_n);
        size_t dec_size = ZSTD_decompress(wire.data(), wire_n, compressed[c].data(), compressed[c].size());
        if (ZSTD_isError(dec_size) || dec_size != wire_n) {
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
        tdt_packed_name(all_mt_enabled ? "TDT+Zstd NoBlock MT" : "TDT+Zstd NoBlock MT(FB)", wire_pack),
        total_compressed,
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

#endif //TDT_ZSTD_COMPRESSION_TDT_H
