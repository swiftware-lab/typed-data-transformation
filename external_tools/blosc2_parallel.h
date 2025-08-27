// external_tools/blosc2_parallel.h
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>
#include <stdexcept>
#include <chrono>
#include <cstring>
#include <algorithm>

#include "profiling_info.h"

#ifndef TDT_HAVE_BLOSC2
// ---- Stubs when Blosc2 is disabled ----
inline size_t compressWithBlosc2(const std::vector<uint8_t>&, std::vector<uint8_t>&, int, const char*, int, int, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline size_t decompressWithBlosc2(const std::vector<uint8_t>&, std::vector<uint8_t>&, size_t){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline size_t blosc2_compress_vec(const uint8_t*, size_t, std::vector<uint8_t>&, int, const char*, int, int, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline void   blosc2_decompress_vec(const uint8_t*, size_t, std::vector<uint8_t>&, size_t){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline void splitBytesIntoComponentsNestedBlosc2(const std::vector<uint8_t>&, std::vector<std::vector<uint8_t>>&, const std::vector<std::vector<size_t>>&, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline void reassembleBytesFromComponentsNestedBlosc2(const std::vector<std::vector<uint8_t>>&, uint8_t*, size_t, const std::vector<std::vector<size_t>>&, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline size_t blosc2FusedDecomposedParallel(const uint8_t*, size_t, ProfilingInfo&, std::vector<std::vector<uint8_t>>&,
                                            const std::vector<std::vector<size_t>>&, int, int, const char*, int, int, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline void blosc2DecomposedParallelDecompression(const std::vector<std::vector<uint8_t>>&, ProfilingInfo&, const std::vector<std::vector<size_t>>&,
                                                  int, size_t, uint8_t*, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline size_t blosc2DecomposedThenChunkedParallelCompression(const uint8_t*, size_t, ProfilingInfo&, std::vector<std::vector<std::vector<uint8_t>>>&,
                                                            const std::vector<std::vector<size_t>>&, int, size_t, int, const char*, int, int, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
inline void blosc2DecomposedThenChunkedParallelDecompression(const std::vector<std::vector<std::vector<uint8_t>>>&, ProfilingInfo&, const std::vector<std::vector<size_t>>&,
                                                            int, size_t, size_t, uint8_t*, int){
  throw std::runtime_error("Blosc2 not enabled (TDT_HAVE_BLOSC2 not defined).");
}
#else

extern "C" {
#include <blosc2.h>
}

// ---- constants used by your code ----
#ifndef BLOSC_MAX_OVERHEAD
#  define BLOSC_MAX_OVERHEAD BLOSC2_MAX_OVERHEAD
#endif
#ifndef BLOSC_NOSHUFFLE
#  define BLOSC_NOSHUFFLE 0
#endif
#ifndef BLOSC_SHUFFLE
#  define BLOSC_SHUFFLE   1
#endif
#ifndef BLOSC_BITSHUFFLE
#  define BLOSC_BITSHUFFLE 2
#endif

#ifdef _OPENMP
  #include <omp.h>
#endif

// RAII init/teardown (v2 API)
namespace tdt_blosc_detail {
struct BloscInit { BloscInit(){ blosc2_init(); } ~BloscInit(){ blosc2_destroy(); } };
static BloscInit _guard;
}

// -------- simple wrappers (v2 API) --------
inline size_t compressWithBlosc2(const std::vector<uint8_t>& data,
                                 std::vector<uint8_t>& out,
                                 int clevel,
                                 const char* /*codec_unused*/,
                                 int typesize,
                                 int libThreads,
                                 int shuffle)
{
  if (data.empty()) { out.clear(); return 0; }
  if (libThreads > 0) blosc2_set_nthreads(libThreads);
  if (typesize <= 0 || typesize > 255) throw std::invalid_argument("typesize must be in [1..255]");
  if (clevel < 0 || clevel > 9)        throw std::invalid_argument("clevel must be in [0..9]");

  out.resize(data.size() + BLOSC_MAX_OVERHEAD);
  int csz = blosc2_compress(clevel, shuffle, (int32_t)typesize,
                            /*src*/ data.data(),        /*srcsize*/  (int32_t)data.size(),
                            /*dst*/ out.data(),         /*dstsize*/  (int32_t)out.size());
  if (csz <= 0) throw std::runtime_error("blosc2_compress failed, code=" + std::to_string(csz));
  out.resize((size_t)csz);
  return (size_t)csz;
}

inline size_t decompressWithBlosc2(const std::vector<uint8_t>& in,
                                   std::vector<uint8_t>& out,
                                   size_t originalSize)
{
  if (originalSize == 0) { out.clear(); return 0; }
  out.resize(originalSize);
  int dsz = blosc2_decompress(/*src*/ in.data(), /*srcsize*/ (int32_t)in.size(),
                              /*dst*/ out.data(), /*dstsize*/ (int32_t)originalSize);
  if (dsz <= 0) throw std::runtime_error("blosc2_decompress failed, code=" + std::to_string(dsz));
  if ((size_t)dsz != originalSize) out.resize((size_t)dsz);
  return (size_t)dsz;
}

inline size_t blosc2_compress_vec(const uint8_t* src, size_t n, std::vector<uint8_t>& out,
                                  int clevel, const char* /*codec_unused*/, int typesize, int libThreads, int shuffle)
{
  if (n == 0) { out.clear(); return 0; }
  if (libThreads > 0) blosc2_set_nthreads(libThreads);
  out.resize(n + BLOSC_MAX_OVERHEAD);
  int csz = blosc2_compress(clevel, shuffle, (int32_t)typesize,
                            /*src*/ src,              /*srcsize*/  (int32_t)n,
                            /*dst*/ out.data(),       /*dstsize*/  (int32_t)out.size());
  if (csz <= 0) throw std::runtime_error("blosc2_compress failed, code=" + std::to_string(csz));
  out.resize((size_t)csz);
  return (size_t)csz;
}

inline void blosc2_decompress_vec(const uint8_t* in, size_t in_size,
                                  std::vector<uint8_t>& out, size_t originalSize)
{
  if (originalSize == 0) { out.clear(); return; }
  out.resize(originalSize);
  int dsz = blosc2_decompress(/*src*/ in, /*srcsize*/ (int32_t)in_size,
                              /*dst*/ out.data(), /*dstsize*/ (int32_t)originalSize);
  if (dsz <= 0) throw std::runtime_error("blosc2_decompress failed, code=" + std::to_string(dsz));
  if ((size_t)dsz != originalSize) out.resize((size_t)dsz);
}

// ---- helpers for size/offset flattening ----
inline void _flatten_sizes(const std::vector<std::vector<size_t>>& nested,
                           std::vector<size_t>& flat,
                           std::vector<size_t>& offs,
                           size_t& total)
{
  flat.clear(); offs.clear(); total = 0;
  for (const auto& row : nested) {
    for (size_t s : row) { offs.push_back(total); flat.push_back(s); total += s; }
  }
}

// ---- split / reassemble ----
inline void splitBytesIntoComponentsNestedBlosc2(const std::vector<uint8_t>& src,
                                                 std::vector<std::vector<uint8_t>>& outComps,
                                                 const std::vector<std::vector<size_t>>& allSizes,
                                                 int ompThreads)
{
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (src.size() < total) throw std::runtime_error("split: source shorter than sum(sizes)");
  outComps.resize(sizes.size());

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    size_t s = sizes[(size_t)i];
    const uint8_t* p = src.data() + offs[(size_t)i];
    outComps[(size_t)i].assign(p, p + s);
  }
}

inline void reassembleBytesFromComponentsNestedBlosc2(const std::vector<std::vector<uint8_t>>& comps,
                                                      uint8_t* dst,
                                                      size_t dstSize,
                                                      const std::vector<std::vector<size_t>>& allSizes,
                                                      int ompThreads)
{
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (dstSize < total) throw std::runtime_error("reassemble: dest smaller than sum(sizes)");
  if (comps.size() != sizes.size()) throw std::runtime_error("reassemble: component count mismatch");

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    const auto& comp = comps[(size_t)i];
    if (comp.size() != sizes[(size_t)i]) throw std::runtime_error("reassemble: size mismatch");
    std::memcpy(dst + offs[(size_t)i], comp.data(), comp.size());
  }
}

// ---- fused decomposed parallel (no chunking) ----
inline size_t blosc2FusedDecomposedParallel(const uint8_t* data, size_t dataSize,
                                            ProfilingInfo& pi,
                                            std::vector<std::vector<uint8_t>>& outComps,
                                            const std::vector<std::vector<size_t>>& allSizes,
                                            int ompThreads,
                                            int clevel, const char* /*codec*/, int typesize, int libThreads, int shuffle)
{
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (dataSize < total) throw std::runtime_error("fused: input smaller than sum(sizes)");

  outComps.assign(sizes.size(), {});
  auto t0 = std::chrono::high_resolution_clock::now();

  if (libThreads > 0) blosc2_set_nthreads(libThreads);

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    const uint8_t* src = data + offs[(size_t)i];
    size_t n = sizes[(size_t)i];
    std::vector<uint8_t> out;
    (void)blosc2_compress_vec(src, n, out, clevel, nullptr, typesize, 0, shuffle);
    outComps[(size_t)i] = std::move(out);
  }

  auto t1 = std::chrono::high_resolution_clock::now();
  pi.total_time_compressed = std::chrono::duration<double>(t1 - t0).count();

  size_t sum = 0; for (const auto& v : outComps) sum += v.size();
  return sum;
}

// ---- decomposed parallel decompression ----
inline void blosc2DecomposedParallelDecompression(const std::vector<std::vector<uint8_t>>& comps,
                                                  ProfilingInfo& pi,
                                                  const std::vector<std::vector<size_t>>& allSizes,
                                                  int ompThreads,
                                                  size_t blockSize,
                                                  uint8_t* dst,
                                                  int libThreads)
{
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (blockSize < total) throw std::runtime_error("decomp: dest smaller than sum(sizes)");
  if (comps.size() != sizes.size()) throw std::runtime_error("decomp: component count mismatch");

  if (libThreads > 0) blosc2_set_nthreads(libThreads);
  auto t0 = std::chrono::high_resolution_clock::now();

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    const auto& c = comps[(size_t)i];
    std::vector<uint8_t> tmp(sizes[(size_t)i]);
    int dsz = blosc2_decompress(/*src*/ c.data(), /*srcsize*/ (int32_t)c.size(),
                                /*dst*/ tmp.data(), /*dstsize*/ (int32_t)tmp.size());
    if (dsz <= 0) throw std::runtime_error("blosc2_decompress failed");
    std::memcpy(dst + offs[(size_t)i], tmp.data(), (size_t)dsz);
  }

  auto t1 = std::chrono::high_resolution_clock::now();
  pi.total_time_decompressed = std::chrono::duration<double>(t1 - t0).count();
}

// ---- decomposed → chunked parallel ----
inline size_t blosc2DecomposedThenChunkedParallelCompression(const uint8_t* data, size_t dataSize,
                                                             ProfilingInfo& pi,
                                                             std::vector<std::vector<std::vector<uint8_t>>>& outBlocks,
                                                             const std::vector<std::vector<size_t>>& allSizes,
                                                             int ompThreads,
                                                             size_t chunkBlockSize,
                                                             int clevel, const char* /*codec*/,
                                                             int typesize, int libThreads, int shuffle)
{
  if (chunkBlockSize == 0) throw std::invalid_argument("chunkBlockSize must be > 0");
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (dataSize < total) throw std::runtime_error("chunked: input smaller than sum(sizes)");

  outBlocks.assign(sizes.size(), {});
  auto t0 = std::chrono::high_resolution_clock::now();

  if (libThreads > 0) blosc2_set_nthreads(libThreads);

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    const uint8_t* src = data + offs[(size_t)i];
    size_t n = sizes[(size_t)i];

    size_t nchunks = (n + chunkBlockSize - 1) / chunkBlockSize;
    std::vector<std::vector<uint8_t>> chunks(nchunks);

    for (size_t c = 0; c < nchunks; ++c) {
      size_t begin = c * chunkBlockSize;
      size_t len   = std::min(chunkBlockSize, n - begin);
      std::vector<uint8_t> out;
      blosc2_compress_vec(src + begin, len, out, clevel, nullptr, typesize, 0, shuffle);
      chunks[c] = std::move(out);
    }
    outBlocks[(size_t)i] = std::move(chunks);
  }

  auto t1 = std::chrono::high_resolution_clock::now();
  pi.total_time_compressed = std::chrono::duration<double>(t1 - t0).count();

  size_t sum = 0;
  for (const auto& part : outBlocks) for (const auto& blk : part) sum += blk.size();
  return sum;
}

inline void blosc2DecomposedThenChunkedParallelDecompression(const std::vector<std::vector<std::vector<uint8_t>>>& blocks,
                                                             ProfilingInfo& pi,
                                                             const std::vector<std::vector<size_t>>& allSizes,
                                                             int ompThreads,
                                                             size_t blockSize,
                                                             size_t chunkBlockSize,
                                                             uint8_t* dst,
                                                             int libThreads)
{
  if (chunkBlockSize == 0) throw std::invalid_argument("chunkBlockSize must be > 0");
  std::vector<size_t> sizes, offs; size_t total = 0;
  _flatten_sizes(allSizes, sizes, offs, total);
  if (blockSize < total) throw std::runtime_error("chunked decomp: dest smaller than sum(sizes)");
  if (blocks.size() != sizes.size()) throw std::runtime_error("chunked decomp: part count mismatch");

  if (libThreads > 0) blosc2_set_nthreads(libThreads);
  auto t0 = std::chrono::high_resolution_clock::now();

#ifdef _OPENMP
  if (ompThreads > 0) omp_set_num_threads(ompThreads);
  #pragma omp parallel for schedule(static)
#endif
  for (int i = 0; i < (int)sizes.size(); ++i) {
    size_t n = sizes[(size_t)i];
    const auto& chunks = blocks[(size_t)i];
    std::vector<uint8_t> part(n);

    size_t nchunks = (n + chunkBlockSize - 1) / chunkBlockSize;
    if (chunks.size() != nchunks) throw std::runtime_error("chunked decomp: chunk count mismatch");

    for (size_t c = 0; c < nchunks; ++c) {
      size_t len = std::min(chunkBlockSize, n - c * chunkBlockSize);
      std::vector<uint8_t> tmp(len);
      int dsz = blosc2_decompress(/*src*/ chunks[c].data(), /*srcsize*/ (int32_t)chunks[c].size(),
                                  /*dst*/ tmp.data(),       /*dstsize*/ (int32_t)len);
      if (dsz <= 0) throw std::runtime_error("blosc2_decompress failed (chunk)");
      std::memcpy(part.data() + c * chunkBlockSize, tmp.data(), (size_t)dsz);
    }
    std::memcpy(dst + offs[(size_t)i], part.data(), n);
  }

  auto t1 = std::chrono::high_resolution_clock::now();
  pi.total_time_decompressed = std::chrono::duration<double>(t1 - t0).count();
}

#endif // TDT_HAVE_BLOSC2
