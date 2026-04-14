#ifndef TDT_COMPRESSION_BLOSC_BENCH_H
#define TDT_COMPRESSION_BLOSC_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_BLOSC
#include <blosc.h>

inline MethodResult run_blosc_standalone(const uint8_t* raw_ptr,
										 size_t total_bytes,
										 size_t type_width,
										 int level = 5) {
	blosc_init();
	blosc_set_nthreads(1);

	auto s = std::chrono::high_resolution_clock::now();
	const size_t out_capacity = total_bytes + BLOSC_MAX_OVERHEAD;
	std::vector<uint8_t> compressed(out_capacity);
	const int comp_size = blosc_compress(level, 1, type_width, total_bytes,
										 raw_ptr, compressed.data(), out_capacity);
	if (comp_size <= 0) {
		blosc_destroy();
		throw std::runtime_error("blosc compress failed");
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	const int dec_size = blosc_decompress(compressed.data(), restored.data(), total_bytes);
	const bool ok = dec_size == static_cast<int>(total_bytes) && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	blosc_destroy();

	return MethodResult{
		"Blosc Standalone",
		static_cast<size_t>(comp_size),
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

inline MethodResult run_blosc_native_mt(const uint8_t* raw_ptr,
										size_t total_bytes,
										size_t type_width,
										int workers,
										int level = 5) {
	blosc_init();
	blosc_set_nthreads(std::max(1, workers));

	auto s = std::chrono::high_resolution_clock::now();
	const size_t out_capacity = total_bytes + BLOSC_MAX_OVERHEAD;
	std::vector<uint8_t> compressed(out_capacity);
	const int comp_size = blosc_compress(level, 1, type_width, total_bytes,
										 raw_ptr, compressed.data(), out_capacity);
	if (comp_size <= 0) {
		blosc_destroy();
		throw std::runtime_error("blosc mt compress failed");
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	const int dec_size = blosc_decompress(compressed.data(), restored.data(), total_bytes);
	const bool ok = dec_size == static_cast<int>(total_bytes) && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	blosc_destroy();

	return MethodResult{
		"Blosc Native MT",
		static_cast<size_t>(comp_size),
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}
#endif

#endif //TDT_COMPRESSION_BLOSC_BENCH_H
