#ifndef TDT_COMPRESSION_ZFP_BENCH_H
#define TDT_COMPRESSION_ZFP_BENCH_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include "io_utils.h"
#include "zstd_bench.h"

#ifdef HAVE_ZFP
#include <zfp.h>

inline MethodResult run_zfp_standalone(const uint8_t* raw_ptr,
									   size_t data_elements,
									   size_t type_width) {
	if (!(type_width == 4 || type_width == 8)) {
		throw std::runtime_error("zfp supports only float/double element widths");
	}

	auto s = std::chrono::high_resolution_clock::now();
	const size_t total_bytes = data_elements * type_width;

	zfp_type type = (type_width == 4) ? zfp_type_float : zfp_type_double;
	zfp_field* field = zfp_field_1d(const_cast<void*>(reinterpret_cast<const void*>(raw_ptr)), type, data_elements);
	zfp_stream* zfp = zfp_stream_open(nullptr);
	zfp_stream_set_reversible(zfp);
	size_t out_capacity = zfp_stream_maximum_size(zfp, field);
	std::vector<uint8_t> compressed(out_capacity);
	bitstream* stream = stream_open(compressed.data(), out_capacity);
	zfp_stream_set_bit_stream(zfp, stream);
	zfp_stream_rewind(zfp);

	size_t comp_size = zfp_compress(zfp, field);
	stream_close(stream);
	zfp_field_free(field);
	zfp_stream_close(zfp);
	if (comp_size == 0) {
		throw std::runtime_error("zfp compress failed");
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	zfp_field* dfield = zfp_field_1d(restored.data(), type, data_elements);
	zfp_stream* dzfp = zfp_stream_open(nullptr);
	zfp_stream_set_reversible(dzfp);
	bitstream* dstream = stream_open(compressed.data(), comp_size);
	zfp_stream_set_bit_stream(dzfp, dstream);
	zfp_stream_rewind(dzfp);
	bool dec_ok = zfp_decompress(dzfp, dfield) != 0;
	stream_close(dstream);
	zfp_field_free(dfield);
	zfp_stream_close(dzfp);

	bool ok = dec_ok && verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Zfp Standalone",
		comp_size,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

// zfp API in this project path is used as single-stream; keep MT variant as fallback.
inline MethodResult run_zfp_native_mt(const uint8_t* raw_ptr,
									  size_t data_elements,
									  size_t type_width,
									  int workers) {
	(void)workers;
	MethodResult r = run_zfp_standalone(raw_ptr, data_elements, type_width);
	r.method_name = "Zfp Native MT(FB)";
	return r;
}
#endif

#endif //TDT_COMPRESSION_ZFP_BENCH_H
