#ifndef TDT_COMPRESSION_ZSTD_H
#define TDT_COMPRESSION_ZSTD_H

#include <chrono>
#include <stdexcept>
#include <string>
#include <vector>

#include <omp.h>

#include "io_utils.h"

// NOTE: this project also has a local file named zstd.h.
// The caller must include the external <zstd.h> before including this header.

struct MethodResult {
	std::string method_name;
	size_t compressed_bytes;
	double compress_seconds;
	double decompress_seconds;
	bool verified;
};

inline MethodResult run_zstd_standalone(const uint8_t* raw_ptr, size_t total_bytes, int level = 3) {
	auto s = std::chrono::high_resolution_clock::now();
	size_t bound = ZSTD_compressBound(total_bytes);
	std::vector<uint8_t> compressed(bound);
	size_t compressed_size = ZSTD_compress(compressed.data(), bound, raw_ptr, total_bytes, level);
	if (ZSTD_isError(compressed_size)) {
		throw std::runtime_error(std::string("zstd compress failed: ") + ZSTD_getErrorName(compressed_size));
	}
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	size_t restored_size = ZSTD_decompress(restored.data(), total_bytes, compressed.data(), compressed_size);
	bool ok = !ZSTD_isError(restored_size) && restored_size == total_bytes &&
			  verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Zstd Standalone",
		compressed_size,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

inline MethodResult run_zstd_native_mt(const uint8_t* raw_ptr, size_t total_bytes, int workers, int level = 3) {
	auto s = std::chrono::high_resolution_clock::now();
	size_t bound = ZSTD_compressBound(total_bytes);
	std::vector<uint8_t> compressed(bound);

	ZSTD_CCtx* cctx = ZSTD_createCCtx();
	if (cctx == nullptr) {
		throw std::runtime_error("failed to create ZSTD_CCtx");
	}

	size_t ret = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, level);
	if (ZSTD_isError(ret)) {
		std::string msg = "failed to set zstd level: ";
		msg += ZSTD_getErrorName(ret);
		ZSTD_freeCCtx(cctx);
		throw std::runtime_error(msg);
	}

	bool mt_enabled = true;
	ret = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, std::max(1, workers));
	if (ZSTD_isError(ret)) {
		mt_enabled = false;
	}

	size_t compressed_size = ZSTD_compress2(cctx, compressed.data(), bound, raw_ptr, total_bytes);
	if (ZSTD_isError(compressed_size)) {
		std::string msg = "zstd mt compress failed: ";
		msg += ZSTD_getErrorName(compressed_size);
		ZSTD_freeCCtx(cctx);
		throw std::runtime_error(msg);
	}
	ZSTD_freeCCtx(cctx);
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	std::vector<uint8_t> restored(total_bytes);
	size_t restored_size = ZSTD_decompress(restored.data(), total_bytes, compressed.data(), compressed_size);
	bool ok = !ZSTD_isError(restored_size) && restored_size == total_bytes &&
			  verify_equal_bytes(restored.data(), raw_ptr, total_bytes);
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		mt_enabled ? "Zstd Native MT" : "Zstd Native MT(FB)",
		compressed_size,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

inline MethodResult run_zstd_blocked(const uint8_t* raw_ptr, size_t num_blocks, size_t block_bytes, int level = 3) {
	auto s = std::chrono::high_resolution_clock::now();
	std::vector<size_t> sizes(num_blocks);
	std::vector<std::vector<uint8_t>> compressed_blocks(num_blocks);

#pragma omp parallel
	{
		size_t max_out = ZSTD_compressBound(block_bytes);
		std::vector<uint8_t> buffer(max_out);

#pragma omp for schedule(static)
		for (int b = 0; b < static_cast<int>(num_blocks); ++b) {
			sizes[b] = ZSTD_compress(buffer.data(), max_out, raw_ptr + (static_cast<size_t>(b) * block_bytes), block_bytes, level);
			if (ZSTD_isError(sizes[b])) {
				throw std::runtime_error(std::string("zstd blocked compress failed: ") + ZSTD_getErrorName(sizes[b]));
			}
			compressed_blocks[b].assign(buffer.data(), buffer.data() + sizes[b]);
		}
	}

	size_t total_compressed = 0;
	for (size_t s1 : sizes) total_compressed += s1;
	auto e = std::chrono::high_resolution_clock::now();

	auto ds = std::chrono::high_resolution_clock::now();
	bool ok = true;
#pragma omp parallel for reduction(&&:ok) schedule(static)
	for (int b = 0; b < static_cast<int>(num_blocks); ++b) {
		std::vector<uint8_t> restored(block_bytes);
		size_t restored_size = ZSTD_decompress(restored.data(), block_bytes,
											   compressed_blocks[b].data(), compressed_blocks[b].size());
		if (ZSTD_isError(restored_size) || restored_size != block_bytes ||
			!verify_equal_bytes(restored.data(), raw_ptr + (static_cast<size_t>(b) * block_bytes), block_bytes)) {
			ok = false;
		}
	}
	auto de = std::chrono::high_resolution_clock::now();

	return MethodResult{
		"Zstd Blocked",
		total_compressed,
		std::chrono::duration<double>(e - s).count(),
		std::chrono::duration<double>(de - ds).count(),
		ok,
	};
}

#endif //TDT_COMPRESSION_ZSTD_H
