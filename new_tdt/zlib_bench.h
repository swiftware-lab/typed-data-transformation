#ifndef TDT_COMPRESSION_ZLIB_H
#define TDT_COMPRESSION_ZLIB_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_ZLIB
#include <zlib.h>

inline MethodResult run_zlib_standalone(const uint8_t* raw_ptr, size_t total_bytes, int level = Z_BEST_SPEED) {
    auto s = std::chrono::high_resolution_clock::now();

    uLongf out_capacity = compressBound(static_cast<uLong>(total_bytes));
    std::vector<uint8_t> compressed(out_capacity);
    int rc = compress2(compressed.data(), &out_capacity, raw_ptr, static_cast<uLong>(total_bytes), level);
    if (rc != Z_OK) {
        throw std::runtime_error("zlib compress failed");
    }
    auto e = std::chrono::high_resolution_clock::now();

    auto ds = std::chrono::high_resolution_clock::now();
    std::vector<uint8_t> restored(total_bytes);
    uLongf restored_size = static_cast<uLongf>(total_bytes);
    rc = uncompress(restored.data(), &restored_size, compressed.data(), out_capacity);
    bool ok = (rc == Z_OK) && (restored_size == total_bytes) &&
              verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
    auto de = std::chrono::high_resolution_clock::now();

    return MethodResult{
        "Zlib Standalone",
        static_cast<size_t>(out_capacity),
        std::chrono::duration<double>(e - s).count(),
        std::chrono::duration<double>(de - ds).count(),
        ok,
    };
}

// zlib API has no built-in native MT mode; keep a named fallback baseline.
inline MethodResult run_zlib_native_mt(const uint8_t* raw_ptr, size_t total_bytes, int workers, int level = Z_BEST_SPEED) {
    (void)workers;
    MethodResult r = run_zlib_standalone(raw_ptr, total_bytes, level);
    r.method_name = "Zlib Native MT(FB)";
    return r;
}
#endif

#endif //TDT_COMPRESSION_ZLIB_H

