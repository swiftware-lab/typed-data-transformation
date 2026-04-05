#ifndef TDT_COMPRESSION_FPZIP_BENCH_H
#define TDT_COMPRESSION_FPZIP_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_FPZIP
#include <fpzip.h>

inline MethodResult run_fpzip_standalone(const uint8_t* raw_ptr,
										 size_t data_elements,
										 size_t type_width) {
	if (!(type_width == 4 || type_width == 8)) {
		throw std::runtime_error("fpzip supports only float/double element widths");
	}

	auto s = std::chrono::high_resolution_clock::now();
	const size_t total_bytes = data_elements * type_width;
	const size_t out_capacity = total_bytes + 4096;
	std::vector<uint8_t> compressed(out_capacity);

	FPZ* fpz = fpzip_write_to_buffer(compressed.data(), out_capacity);
	if (fpz == nullptr) {
		throw std::runtime_error("fpzip writer init failed");
	}
	fpz->type = (type_width == 4) ? FPZIP_TYPE_FLOAT : FPZIP_TYPE_DOUBLE;
	fpz->prec = static_cast<unsigned int>(type_width * 8);  // Full precision (32 or 64 bits) for lossless
	fpz->nx = static_cast<unsigned int>(data_elements);
	fpz->ny = 1;
	fpz->nz = 1;
	fpz->nf = 1;
	// Full precision automatically provides lossless compression in fpzip
	if (fpzip_write_header(fpz) == 0) {
		fpzip_write_close(fpz);
		throw std::runtime_error("fpzip write header failed");
	}
	size_t comp_size = fpzip_write(fpz, raw_ptr);
	if (comp_size == 0) {
		fpzip_write_close(fpz);
		throw std::runtime_error("fpzip compress failed");
	}
	fpzip_write_close(fpz);
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	// Create a new vector with just the compressed data for reading
	std::vector<uint8_t> comp_buf(compressed.begin(), compressed.begin() + comp_size);
	FPZ* rfpz = fpzip_read_from_buffer(comp_buf.data());
	if (rfpz == nullptr) {
		throw std::runtime_error("fpzip reader init failed");
	}
	bool header_ok = fpzip_read_header(rfpz) != 0;
	size_t dec_size = header_ok ? fpzip_read(rfpz, restored.data()) : 0;
	fpzip_read_close(rfpz);
	bool ok = header_ok && dec_size == data_elements && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Fpzip Standalone",
		comp_size,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

// fpzip API here has no native internal MT mode; keep a named fallback baseline.
inline MethodResult run_fpzip_native_mt(const uint8_t* raw_ptr,
										size_t data_elements,
										size_t type_width,
										int workers) {
	(void)workers;
	MethodResult r = run_fpzip_standalone(raw_ptr, data_elements, type_width);
	r.method_name = "Fpzip Native MT(FB)";
	return r;
}
#endif

#endif //TDT_COMPRESSION_FPZIP_BENCH_H
