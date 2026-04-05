#ifndef TDT_COMPRESSION_BZIP_H
#define TDT_COMPRESSION_BZIP_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_BZIP2
#include <bzlib.h>

inline MethodResult run_bzip2_standalone(const uint8_t* raw_ptr, size_t total_bytes, int level = 9) {
	auto s = std::chrono::high_resolution_clock::now();
	unsigned int out_capacity = static_cast<unsigned int>(total_bytes + (total_bytes / 100) + 601);
	std::vector<char> compressed(out_capacity);
	unsigned int compressed_size = out_capacity;

	int rc = BZ2_bzBuffToBuffCompress(
		compressed.data(),
		&compressed_size,
		const_cast<char*>(reinterpret_cast<const char*>(raw_ptr)),
		static_cast<unsigned int>(total_bytes),
		level,
		0,
		30);
	if (rc != BZ_OK) {
		throw std::runtime_error("bzip2 compress failed");
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	unsigned int restored_size = static_cast<unsigned int>(total_bytes);
	rc = BZ2_bzBuffToBuffDecompress(
		reinterpret_cast<char*>(restored.data()),
		&restored_size,
		compressed.data(),
		compressed_size,
		0,
		0);
	bool ok = (rc == BZ_OK) && (restored_size == total_bytes) &&
			  verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Bzip2 Standalone",
		compressed_size,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

// libbz2 has no built-in native MT API; keep a named fallback baseline.
inline MethodResult run_bzip2_native_mt(const uint8_t* raw_ptr, size_t total_bytes, int workers, int level = 9) {
	(void)workers;
	MethodResult r = run_bzip2_standalone(raw_ptr, total_bytes, level);
	r.method_name = "Bzip2 Native MT(FB)";
	return r;
}
#endif

#endif //TDT_COMPRESSION_BZIP_H
