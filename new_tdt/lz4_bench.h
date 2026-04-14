#ifndef TDT_COMPRESSION_LZ4_H
#define TDT_COMPRESSION_LZ4_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_LZ4
#include <lz4.h>

inline MethodResult run_lz4_standalone(const uint8_t* raw_ptr, size_t total_bytes, int level = 0) {
	(void)level;
	auto s = std::chrono::high_resolution_clock::now();
	const int src_size = static_cast<int>(total_bytes);
	const int dst_cap = LZ4_compressBound(src_size);
	std::vector<char> compressed(dst_cap);

	const int compressed_size = LZ4_compress_default(
		reinterpret_cast<const char*>(raw_ptr),
		compressed.data(),
		src_size,
		dst_cap);
	if (compressed_size <= 0) {
		throw std::runtime_error("lz4 compress failed");
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	const int restored_size = LZ4_decompress_safe(
		compressed.data(),
		reinterpret_cast<char*>(restored.data()),
		compressed_size,
		src_size);
	const bool ok = restored_size == src_size && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"LZ4 Standalone",
		static_cast<size_t>(compressed_size),
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

// LZ4 default API has no built-in native MT mode; keep a named fallback baseline.
inline MethodResult run_lz4_native_mt(const uint8_t* raw_ptr, size_t total_bytes, int workers, int level = 0) {
	(void)workers;
	MethodResult r = run_lz4_standalone(raw_ptr, total_bytes, level);
	r.method_name = "LZ4 Native MT(FB)";
	return r;
}
#endif

#endif //TDT_COMPRESSION_LZ4_H
