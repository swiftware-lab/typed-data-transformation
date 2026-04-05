#ifndef TDT_COMPRESSION_SNAPPY_H
#define TDT_COMPRESSION_SNAPPY_H

#include <chrono>
#include <string>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_SNAPPY
#include <snappy.h>

inline MethodResult run_snappy_standalone(const uint8_t* raw_ptr, size_t total_bytes, int level = 0) {
	(void)level;
	auto s = std::chrono::high_resolution_clock::now();
	std::string compressed;
	snappy::Compress(reinterpret_cast<const char*>(raw_ptr), total_bytes, &compressed);
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::string restored;
	bool decomp_ok = snappy::Uncompress(compressed.data(), compressed.size(), &restored);
	bool ok = decomp_ok && restored.size() == total_bytes &&
			  verify_equal_bytes(reinterpret_cast<const uint8_t*>(restored.data()), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Snappy Standalone",
		compressed.size(),
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

// Snappy API here has no built-in native MT mode; keep a named fallback baseline.
inline MethodResult run_snappy_native_mt(const uint8_t* raw_ptr, size_t total_bytes, int workers, int level = 0) {
	(void)workers;
	MethodResult r = run_snappy_standalone(raw_ptr, total_bytes, level);
	r.method_name = "Snappy Native MT(FB)";
	return r;
}
#endif

#endif //TDT_COMPRESSION_SNAPPY_H
