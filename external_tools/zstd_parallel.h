// #ifndef TDT_ZSTD_PARALLEL_H
// #define TDT_ZSTD_PARALLEL_H
//
// #include <zstd.h>
// #include <omp.h>
// #include <immintrin.h>
//
// #include <algorithm>
// #include <chrono>
// #include <cstddef>
// #include <cstdint>
// #include <cstdlib>
// #include <cstring>
// #include <iostream>
// #include <utility>
// #include <vector>
//
// // ProfilingInfo and globalByteArray are provided by the including translation unit
// // (decompose-new1.cpp includes decompose.h before this header).
//
// //=============================================================================
// // Basic Zstd Compression/Decompression with optional threads
// //  - threads <= 1  → single-threaded (default behavior)
// //  - threads >= 2  → multi-threaded compression via ZSTD_c_nbWorkers
// //=============================================================================
// // inline size_t compressWithZstd(
// //     const std::vector<uint8_t>& data,
// //     std::vector<uint8_t>& compressedData,
// //     int compressionLevel = 3
// //           // <-- NEW: choose number of threads for compression
// // ) {
// //   int threads = 1 ;
// //     size_t cBuffSize = ZSTD_compressBound(data.size());
// //     compressedData.resize(cBuffSize);
// //
// //     // Fast path: single-threaded (use simple API)
// //     if (threads <= 1) {
// //         size_t cSize = ZSTD_compress(
// //             compressedData.data(),
// //             cBuffSize,
// //             data.data(),
// //             data.size(),
// //             compressionLevel
// //         );
// //         if (ZSTD_isError(cSize)) {
// //             std::cerr << "Zstd compression error: "
// //                       << ZSTD_getErrorName(cSize) << std::endl;
// //             return 0;
// //         }
// //         compressedData.resize(cSize);
// //         return cSize;
// //     }
// //
// //     // Multi-threaded path: use a CCtx and set nbWorkers
// //     ZSTD_CCtx* cctx = ZSTD_createCCtx();
// //     if (!cctx) {
// //         std::cerr << "Zstd: failed to create CCtx\n";
// //         return 0;
// //     }
// //
// //     size_t res = 0;
// //     do {
// //         // Set compression level
// //         size_t e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, compressionLevel);
// //         if (ZSTD_isError(e)) { res = e; break; }
// //
// //         // Number of worker threads (>=1 enables threaded compression)
// //         e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, threads);
// //         if (ZSTD_isError(e)) { res = e; break; }
// //
// //         // (Optional) tune overlap between worker jobs (0..9; default 3)
// //         // e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_overlapLog, 3);
// //
// //         // Compress using the CCtx
// //         size_t cSize = ZSTD_compress2(
// //             cctx,
// //             compressedData.data(), cBuffSize,
// //             data.data(), data.size()
// //         );
// //         if (ZSTD_isError(cSize)) {
// //             res = cSize;
// //             break;
// //         }
// //         compressedData.resize(cSize);
// //         ZSTD_freeCCtx(cctx);
// //         return cSize;
// //     } while (false);
// //
// //     std::cerr << "Zstd compression error: " << ZSTD_getErrorName(res) << std::endl;
// //     ZSTD_freeCCtx(cctx);
// //     return 0;
// // }
//
// inline size_t compressWithZstd(
//     const std::vector<uint8_t>& data,
//     std::vector<uint8_t>& compressedData,
//     int compressionLevel = 10,
//     int threads = 1  // NEW: number of worker threads (>=1)
// ) {
//   //std::cout << threads << std::endl;
//     // Allocate worst-case buffer
//     size_t cBuffSize = ZSTD_compressBound(data.size());
//     compressedData.resize(cBuffSize);
//
//     // Normalize thread count
//     if (threads < 1) {
//         threads = 1;
//     }
//
//     // Fast path: single-threaded (use simple API)
//     if (threads == 1) {
//         size_t cSize = ZSTD_compress(
//             compressedData.data(),
//             cBuffSize,
//             data.data(),
//             data.size(),
//             compressionLevel
//         );
//         if (ZSTD_isError(cSize)) {
//             std::cerr << "Zstd compression error (single-thread): "
//                       << ZSTD_getErrorName(cSize) << std::endl;
//             return 0;
//         }
//         compressedData.resize(cSize);
//         return cSize;
//     }
//
//     // Multi-threaded path: use a CCtx and set nbWorkers
//     ZSTD_CCtx* cctx = ZSTD_createCCtx();
//     if (!cctx) {
//         std::cerr << "Zstd: failed to create CCtx\n";
//         return 0;
//     }
//
//     size_t res = 0;  // will hold either error code or compressed size
//     do {
//         // Set compression level
//         size_t e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, compressionLevel);
//         if (ZSTD_isError(e)) { res = e; break; }
//
//         // Enable multi-threading with 'threads' workers
//         e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, threads);
//         if (ZSTD_isError(e)) { res = e; break; }
//
//         // Optional: tune overlap between worker jobs (0..9; default 3)
//         // e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_overlapLog, 3);
//
//         // Compress using the CCtx
//         size_t cSize = ZSTD_compress2(
//             cctx,
//             compressedData.data(), cBuffSize,
//             data.data(), data.size()
//         );
//         if (ZSTD_isError(cSize)) {
//             res = cSize;
//             break;
//         }
//
//         // Success
//         compressedData.resize(cSize);
//         ZSTD_freeCCtx(cctx);
//         return cSize;
//
//     } while (false);
//
//     // Error path
//     std::cerr << "Zstd compression error (multi-thread): "
//               << ZSTD_getErrorName(res) << std::endl;
//     ZSTD_freeCCtx(cctx);
//     return 0;
// }
//
// inline size_t decompressWithZstd(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     size_t originalSize
// ) {
//     decompressedData.resize(originalSize);
//     size_t dSize = ZSTD_decompress(
//         decompressedData.data(),
//         originalSize,
//         compressedData.data(),
//         compressedData.size()
//     );
//     if (ZSTD_isError(dSize)) {
//         std::cerr << "Zstd decompression error: " << ZSTD_getErrorName(dSize) << std::endl;
//         return 0;
//     }
//     return dSize; // returns decompressed size (== originalSize on success)
// }
//
// inline void splitBytesIntoComponentsNested1(
//     const std::vector<uint8_t>& byteArray,
//     std::vector<std::vector<uint8_t>>& outputComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     size_t numElements = byteArray.size() / totalBytesPerElement;
//     outputComponents.resize(allComponentSizes.size());
//
//     // Make a temporary copy (if needed)
//     std::vector<uint8_t> temp(byteArray);
//
//     // Allocate space for each component.
//     for (size_t i = 0; i < allComponentSizes.size(); i++) {
//         outputComponents[i].resize(numElements * allComponentSizes[i].size());
//     }
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (size_t elem = 0; elem < numElements; elem++) {
//         for (size_t compIdx = 0; compIdx < allComponentSizes.size(); compIdx++) {
//             const auto& groupIndices = allComponentSizes[compIdx];
//             size_t groupSize = groupIndices.size();
//             size_t writePos = elem * groupSize;
//             for (size_t sub = 0; sub < groupSize; sub++) {
//                 // Adjust from 1-based index if necessary (here we subtract 1)
//                 size_t idxInElem = groupIndices[sub] - 1;
//                 size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
//                 outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
//             }
//         }
//     }
// }
//
// inline void reassembleBytesFromComponentsNested1(
//     const std::vector<std::vector<uint8_t>>& inputComponents,
//     uint8_t* byteArray,           // destination buffer pointer
//     size_t byteArraySize,         // total size of the destination buffer
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     size_t numElements = byteArraySize / totalBytesPerElement;
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (size_t compIdx = 0; compIdx < inputComponents.size(); compIdx++) {
//         const auto& groupIndices = allComponentSizes[compIdx];
//         const auto& componentData = inputComponents[compIdx];
//         size_t groupSize = groupIndices.size();
//
//         for (size_t elem = 0; elem < numElements; elem++) {
//             size_t readPos = elem * groupSize;
//             for (size_t sub = 0; sub < groupSize; sub++) {
//                 size_t idxInElem = groupIndices[sub] - 1;
//                 size_t globalIndex = elem * totalBytesPerElement + idxInElem;
//                 byteArray[globalIndex] = componentData[readPos + sub];
//             }
//         }
//     }
// }
// //=============================================================================
// // Full (Non-decomposed) Compression/Decompression
// //=============================================================================
// inline size_t zstdCompression(
//     const std::vector<uint8_t>& data,
//     ProfilingInfo &pi,
//     std::vector<uint8_t>& compressedData
// ) {
//     size_t cSize = compressWithZstd(data, compressedData, 3,24);
//     pi.type = "FullCompression";
//    //std::cout << "FullCompression" << std::endl;
//     return cSize;
// }
//
// inline void zstdDecompression(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     ProfilingInfo &pi
// ) {
//     decompressWithZstd(compressedData, decompressedData, globalByteArray.size());
// }
//
// //=============================================================================
// // Decomposed Compression/Decompression
// //
// //=============================================================================
// // Fused Zstd Decomposed Parallel Compression
// inline size_t zstdFusedDecomposedParallel1(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<uint8_t>>& compressedComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     // Compute total bytes per element.
//     const size_t totalBytesPerElement = [&]() -> size_t {
//         size_t sum = 0;
//         for (const auto &group : allComponentSizes)
//             sum += group.size();
//         return sum;
//     }();
//
//     const size_t numElements = dataSize / totalBytesPerElement;
//
//     compressedComponents.resize(allComponentSizes.size());
//
//     std::vector<double> splitTimes(allComponentSizes.size(), 0.0);
//     std::vector<double> compressTimes(allComponentSizes.size(), 0.0);
//
//     size_t totalCompressedSize = 0;
//     omp_set_num_threads(numThreads);
//
//     // Start overall timer.
//     double overallStart = omp_get_wtime();
//
//     // Parallel region over the number of components.
//     #pragma omp parallel
//     {
//         size_t threadCompressedSize = 0;
//
//         #pragma omp for schedule(static)
//         for (int compIdx = 0; compIdx < static_cast<int>(allComponentSizes.size()); compIdx++) {
//             double localSplitTime = 0.0, localCompTime = 0.0;
//             const auto &groupIndices = allComponentSizes[compIdx];
//             const size_t groupSize = groupIndices.size();
//
//             // --- Splitting Phase ---
//             double t1 = omp_get_wtime();
//             // Allocate a buffer to hold the extracted bytes for this component.
//             std::vector<uint8_t> componentBuffer(numElements * groupSize);
//             for (size_t elem = 0; elem < numElements; elem++) {
//                 const size_t baseIndex = elem * totalBytesPerElement;
//                 const size_t writePos = elem * groupSize;
//                 for (size_t sub = 0; sub < groupSize; sub++) {
//                     // Convert 1-based index to 0-based.
//                     const size_t idxInElem = groupIndices[sub] - 1;
//                     componentBuffer[writePos + sub] = data[baseIndex + idxInElem];
//                 }
//             }
//             double t2 = omp_get_wtime();
//             localSplitTime = t2 - t1;
//
//             // --- Compression Phase ---
//             double t3 = omp_get_wtime();
//             std::vector<uint8_t> compData;
//             // Use the Zstd compression routine on the component buffer.
//             size_t cSize = compressWithZstd(componentBuffer, compData, 3,1);
//             double t4 = omp_get_wtime();
//             localCompTime = t4 - t3;
//
//             // Save the compressed component.
//             compressedComponents[compIdx] = std::move(compData);
//             threadCompressedSize += cSize;
//
//             // Record per–component timings.
//             splitTimes[compIdx] = localSplitTime;
//             compressTimes[compIdx] = localCompTime;
//         }
//         // Safely update the global total compressed size.
//         #pragma omp critical
//         {
//             totalCompressedSize += threadCompressedSize;
//         }
//     }
//
//     double overallEnd = omp_get_wtime();
//     double overallTime = overallEnd - overallStart;
//     return totalCompressedSize;
// }
// ////////////////////////////////////////
//
// // Optional: enable AVX2 one-byte-per-element gather assist for groupSize==1.
// // Comment out if you don't want it.
// #define TDT_USE_AVX2_GATHER 1
//
// // Tiny helper: unrolled copy of selected bytes from one element into the out slot.
// static inline void copy_selected_bytes_unrolled(
//     const uint8_t* __restrict base,
//     uint8_t* __restrict out,      // points to out[elem*groupSize]
//     const size_t* __restrict idx, // 0-based byte indices within an element
//     size_t groupSize)
// {
//     // Manually unroll small common sizes for best codegen.
//     switch (groupSize) {
//         case 1: out[0] = base[idx[0]]; break;
//         case 2: out[0] = base[idx[0]]; out[1] = base[idx[1]]; break;
//         case 3: out[0] = base[idx[0]]; out[1] = base[idx[1]]; out[2] = base[idx[2]]; break;
//         case 4: out[0] = base[idx[0]]; out[1] = base[idx[1]]; out[2] = base[idx[2]]; out[3] = base[idx[3]]; break;
//         case 5: for (int i=0;i<5;i++) out[i] = base[idx[i]]; break;
//         case 6: for (int i=0;i<6;i++) out[i] = base[idx[i]]; break;
//         case 7: for (int i=0;i<7;i++) out[i] = base[idx[i]]; break;
//         case 8: for (int i=0;i<8;i++) out[i] = base[idx[i]]; break;
//         default:
//             for (size_t s = 0; s < groupSize; ++s) out[s] = base[idx[s]];
//     }
// }
//
// #if defined(__AVX2__) && TDT_USE_AVX2_GATHER
// // AVX2 assist for the *very* common case groupSize==1:
// // gather the same byte offset (idx0) from many consecutive elements.
// // We gather 32-bit words then take the low byte (AVX2 has no byte gather).
// static inline void gather_one_byte_per_elem_avx2(
//     const uint8_t* __restrict src_base, // points at element 0, offset already added
//     uint8_t* __restrict dst,            // layout: dst[elem*groupSize] (groupSize==1)
//     size_t numElements,
//     size_t elemStride)                  // bytes between consecutive elements
// {
//     const size_t V = 8; // we will gather 8 dwords at a time (256-bit = 8 lanes)
//     __m256i maskFF = _mm256_set1_epi32(0x000000FF);
//
//     // Precompute offsets for a block of 8 elements.
//     alignas(32) int idx32[V];
//     for (int i = 0; i < (int)V; ++i) idx32[i] = (int)(i * elemStride);
//
//     for (size_t e = 0; e + V <= numElements; e += V) {
//         // address = src_base + e*elemStride
//         const uint8_t* p = src_base + e * elemStride;
//         __m256i offs = _mm256_load_si256((const __m256i*)idx32);
//         __m256i g = _mm256_i32gather_epi32((const int*)p, offs, 1); // 8x dword
//         g = _mm256_and_si256(g, maskFF);                            // keep low byte of each dword
//
//         // Pack 8 bytes out of the 8 dwords:
//         // Convert to 16-bit, then 8-bit; or store and pick bytes scalar (cheap).
//         alignas(32) uint32_t tmp[8];
//         _mm256_store_si256((__m256i*)tmp, g);
//         // Write into dst with stride==1 byte since groupSize==1:
//         for (int i = 0; i < (int)V; ++i) dst[(e + i)] = (uint8_t)(tmp[i] & 0xFF);
//     }
//     // scalar tail
//     for (size_t e = (numElements / V) * V; e < numElements; ++e) {
//         dst[e] = *(src_base + e * elemStride);
//     }
// }
// #endif
//
// // Optimized version of your function
// inline size_t zstdFusedDecomposedParallel(
//     const uint8_t* data,                 // AoS: numElements * totalBytesPerElement
//     size_t dataSize,
//     ProfilingInfo &pi,                   // (unused here, but preserved)
//     std::vector<std::vector<uint8_t>>& compressedComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes, // 1-based byte indices per component
//     int numThreads
// ) {
//     // ---- Compute bytes per element from the index lists (sum of counts per component group) ----
//     const size_t totalBytesPerElement = [&]() -> size_t {
//         size_t sum = 0;
//         for (const auto &group : allComponentSizes) sum += group.size();
//         return sum;
//     }();
//
//     if (totalBytesPerElement == 0 || dataSize % totalBytesPerElement != 0) {
//         return 0; // invalid input, avoid UB
//     }
//
//     const size_t numElements = dataSize / totalBytesPerElement;
//     const size_t numComponents = allComponentSizes.size();
//
//     compressedComponents.clear();
//     compressedComponents.resize(numComponents);
//
//     std::vector<double> splitTimes(numComponents, 0.0);
//     std::vector<double> compressTimes(numComponents, 0.0);
//
//     size_t totalCompressedSize = 0;
//
//     omp_set_num_threads(std::max(1, numThreads));
//     const double overallStart = omp_get_wtime();
//
//     // Tile size: number of elements to process per tile for locality.
//     // 512–2048 are usually good; tune empirically.
//     constexpr size_t TILE_ELEMS = 1024;
//
//     #pragma omp parallel
//     {
//         size_t threadCompressedSize = 0;
//
//         #pragma omp for schedule(static)
//         for (int compIdx = 0; compIdx < (int)numComponents; ++compIdx) {
//             const auto &groupIndices1 = allComponentSizes[compIdx];
//             const size_t groupSize = groupIndices1.size();
//
//             // ---- Precompute 0-based indices into a small stack buffer ----
//             std::vector<size_t> idx0(groupSize);
//             for (size_t s = 0; s < groupSize; ++s) idx0[s] = groupIndices1[s] - 1;
//
//             // ---- Allocate the component buffer once (exact final size) ----
//             std::vector<uint8_t> componentBuffer;
//             componentBuffer.resize(numElements * groupSize);
//
//             // ---- Split phase (optimized) ----
//             const double t1 = omp_get_wtime();
//
//             // Process in tiles of elements to keep working set in cache.
//             for (size_t tile = 0; tile < numElements; tile += TILE_ELEMS) {
//                 const size_t tN = std::min(TILE_ELEMS, numElements - tile);
//
//                 // For each element in the tile, copy the requested bytes to output.
//                 // Output layout: interleaved per-element: [b(idx0[0]), b(idx0[1]), ..., b(idx0[groupSize-1])] then next element, etc.
//                 uint8_t* __restrict outTile = componentBuffer.data() + (tile * groupSize);
//
//                 // Prefetch ahead a bit for large element strides.
//                 // This is a hint; compilers may ignore.
//                 if (tile + 64 < numElements) {
//                     __builtin_prefetch(data + (tile + 64) * totalBytesPerElement, 0, 1);
//                 }
//
//                 // Fast path for groupSize==1 with optional AVX2 assist.
//                 if (groupSize == 1) {
//                     const size_t idx = idx0[0];
//                     const uint8_t* __restrict srcBase = data + idx;
//                     uint8_t* __restrict dstBase = outTile; // since groupSize==1, contiguous
//
//                 #if defined(__AVX2__) && TDT_USE_AVX2_GATHER
//                     gather_one_byte_per_elem_avx2(
//                         srcBase + tile * totalBytesPerElement,
//                         dstBase,
//                         tN,
//                         totalBytesPerElement
//                     );
//                 #else
//                     for (size_t e = 0; e < tN; ++e) {
//                         const uint8_t* __restrict base = srcBase + (tile + e) * totalBytesPerElement;
//                         dstBase[e] = *base;
//                     }
//                 #endif
//                 } else {
//                     // General case: tiny unrolled copy per element.
//                     for (size_t e = 0; e < tN; ++e) {
//                         const uint8_t* __restrict base = data + (tile + e) * totalBytesPerElement;
//                         uint8_t* __restrict out  = outTile + e * groupSize;
//                         copy_selected_bytes_unrolled(base, out, idx0.data(), groupSize);
//                     }
//                 }
//             }
//
//             const double t2 = omp_get_wtime();
//             splitTimes[compIdx] = t2 - t1;
//
//             // ---- Compression phase ----
//             const double t3 = omp_get_wtime();
//             std::vector<uint8_t> compData;
//             size_t cSize = compressWithZstd(componentBuffer, compData, 3,1);
//             const double t4 = omp_get_wtime();
//             compressTimes[compIdx] = t4 - t3;
//
//             compressedComponents[compIdx] = std::move(compData);
//             threadCompressedSize += cSize;
//         }
//
//         #pragma omp atomic
//         totalCompressedSize += threadCompressedSize;
//     }
//
//     const double overallEnd = omp_get_wtime();
//     const double overallTime = overallEnd - overallStart;
//     (void)overallTime; // keep if you later store into pi
//
//     return totalCompressedSize;
// }
//
//
//
//
// /////////////////////////////
// inline void zstdDecomposedParallelDecompression(
//     const std::vector<std::vector<uint8_t>>& compressedComponents,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,    // Original block size before compression
//     uint8_t* finalReconstructed  // Preallocated destination buffer
// ) {
//   auto startAll = std::chrono::high_resolution_clock::now();
//
//   // Determine total bytes per element.
//   size_t totalBytesPerElement = 0;
//   for (const auto &group : allComponentSizes) {
//     totalBytesPerElement += group.size();
//   }
//   size_t numElements = originalBlockSize / totalBytesPerElement;
//
//   // Setup parallel decompression
//   omp_set_num_threads(numThreads);
// #pragma omp parallel for
//   for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
//     std::vector<uint8_t> temp(numElements * allComponentSizes[i].size());
//     decompressWithZstd(compressedComponents[i], temp, temp.size());
//
//     // Interleave the decompressed data directly into the final buffer
//     for (size_t elem = 0; elem < numElements; elem++) {
//       size_t readPos = elem * allComponentSizes[i].size();
//       for (size_t sub = 0; sub < allComponentSizes[i].size(); sub++) {
//         size_t idxInElem = allComponentSizes[i][sub] - 1;
//         size_t globalIndex = elem * totalBytesPerElement + idxInElem;
//         finalReconstructed[globalIndex] = temp[readPos + sub];
//       }
//     }
//   }
//
//   auto endAll = std::chrono::high_resolution_clock::now();
//   pi.total_time_decompressed = std::chrono::duration<double>(endAll - startAll).count();
// }
//
//
// //=============================================================================
// //  Decomposed Then Chunked Parallel Compression/Decompression
// //
// //=============================================================================
// inline size_t zstdDecomposedThenChunkedParallelCompression(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t chunkBlockSize  // desired chunk size for each component
// ) {
//     // 1. Decompose the full data into its components.
//     std::vector<uint8_t> inputData(data, data + dataSize);
//     std::vector<std::vector<uint8_t>> decomposedComponents;
//     splitBytesIntoComponentsNested1(inputData, decomposedComponents, allComponentSizes, numThreads);
//
//     // 2. For each component, divide its data into chunks and compress each chunk.
//     compressedBlocks.resize(decomposedComponents.size());
//     size_t totalCompressedSize = 0;
//     double overallStart = omp_get_wtime();
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (int compIdx = 0; compIdx < static_cast<int>(decomposedComponents.size()); compIdx++) {
//         const auto& compData = decomposedComponents[compIdx];
//         size_t compDataSize = compData.size();
//         size_t numChunks = (compDataSize + chunkBlockSize - 1) / chunkBlockSize;
//         std::vector<std::vector<uint8_t>> compCompressed(numChunks);
//
//         for (size_t chunk = 0; chunk < numChunks; chunk++) {
//             size_t offset = chunk * chunkBlockSize;
//             size_t currentBlockSize = std::min(chunkBlockSize, compDataSize - offset);
//             std::vector<uint8_t> chunkData(compData.begin() + offset, compData.begin() + offset + currentBlockSize);
//             std::vector<uint8_t> compBlock;
//             size_t cSize = compressWithZstd(chunkData, compBlock, 3, 1);
//             compCompressed[chunk] = std::move(compBlock);
//             #pragma omp atomic
//             totalCompressedSize += cSize;
//         }
//         compressedBlocks[compIdx] = compCompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_compressed = overallEnd - overallStart;
//     return totalCompressedSize;
// }
//
// inline void zstdDecomposedThenChunkedParallelDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize, // original full data size (before decomposition)
//     size_t chunkBlockSize,    // must match the size used during compression
//     uint8_t* finalReconstructed // pointer to preallocated destination buffer
// ) {
//
//     size_t totalBytesPerElement = 0;
//     for (const auto &group : allComponentSizes)
//         totalBytesPerElement += group.size();
//     size_t numElements = originalBlockSize / totalBytesPerElement;
//
//
//     std::vector<std::vector<uint8_t>> decompressedComponents(compressedBlocks.size());
//     double overallStart = omp_get_wtime();
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (int compIdx = 0; compIdx < static_cast<int>(compressedBlocks.size()); compIdx++) {
//         size_t compElementSize = allComponentSizes[compIdx].size();
//         size_t expectedCompSize = numElements * compElementSize;
//         std::vector<uint8_t> compDecompressed(expectedCompSize);
//         size_t offset = 0;
//
//         for (const auto &chunkCompressed : compressedBlocks[compIdx]) {
//             size_t remaining = expectedCompSize - offset;
//             size_t originalChunkSize = std::min(chunkBlockSize, remaining);
//             std::vector<uint8_t> chunkDecompressed;
//             decompressWithZstd(chunkCompressed, chunkDecompressed, originalChunkSize);
//             std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
//                       compDecompressed.begin() + offset);
//             offset += originalChunkSize;
//         }
//         decompressedComponents[compIdx] = compDecompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_decompressed = overallEnd - overallStart;
//
//     std::vector<uint8_t> reassembled(originalBlockSize, 0);
//     reassembleBytesFromComponentsNested1(decompressedComponents,
//                                          reassembled.data(),
//                                          originalBlockSize,
//                                          allComponentSizes,
//                                          numThreads);
//
//
//     std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
// }
//
// //=============================================================================
// // Fast fused block x component decompression
// //=============================================================================
// inline void zstdFusedBlockComponentDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     const std::vector<size_t>& originalBlockSizes,
//     size_t nominalBlockSize,
//     int numThreads,
//     uint8_t* finalReconstructed
// ) {
//     const size_t numBlocks = allCompressedBlocks.size();
//     const size_t numComponents = allComponentSizes.size();
//
//     if (numBlocks == 0 ||
//         numComponents == 0 ||
//         finalReconstructed == nullptr ||
//         numThreads <= 0) {
//         return;
//     }
//
//     if (originalBlockSizes.size() != numBlocks) {
//         std::cerr
//             << "zstdFusedBlockComponentDecompression: "
//             << "block-size metadata mismatch\n";
//         return;
//     }
//
//     // -------------------------------------------------------------------------
//     // Determine original element width and validate the component partition.
//     // -------------------------------------------------------------------------
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         if (group.empty()) {
//             std::cerr
//                 << "zstdFusedBlockComponentDecompression: "
//                 << "empty component group\n";
//             return;
//         }
//         totalBytesPerElement += group.size();
//     }
//
//     if (totalBytesPerElement == 0) {
//         return;
//     }
//
//     // Fast direct byte-position mapping for 32-bit and 64-bit data.
//     size_t srcComp[8]   = {};
//     size_t srcOffset[8] = {};
//     size_t srcStride[8] = {};
//     bool seen[8] = {
//         false, false, false, false,
//         false, false, false, false
//     };
//
//     const bool fast32or64 =
//         (totalBytesPerElement == 4 ||
//          totalBytesPerElement == 8);
//
//     if (fast32or64) {
//         for (size_t c = 0; c < numComponents; ++c) {
//             const auto& group = allComponentSizes[c];
//             const size_t groupSize = group.size();
//
//             for (size_t sub = 0; sub < groupSize; ++sub) {
//                 const size_t byteIndex = group[sub];
//
//                 if (byteIndex < 1 ||
//                     byteIndex > totalBytesPerElement) {
//                     std::cerr
//                         << "zstdFusedBlockComponentDecompression: "
//                         << "invalid byte index\n";
//                     return;
//                 }
//
//                 const size_t bytePos = byteIndex - 1;
//
//                 if (seen[bytePos]) {
//                     std::cerr
//                         << "zstdFusedBlockComponentDecompression: "
//                         << "duplicate byte index\n";
//                     return;
//                 }
//
//                 seen[bytePos] = true;
//                 srcComp[bytePos] = c;
//                 srcOffset[bytePos] = sub;
//                 srcStride[bytePos] = groupSize;
//             }
//         }
//
//         for (size_t i = 0; i < totalBytesPerElement; ++i) {
//             if (!seen[i]) {
//                 std::cerr
//                     << "zstdFusedBlockComponentDecompression: "
//                     << "missing byte index\n";
//                 return;
//             }
//         }
//     }
//
//     // Validate block metadata before entering the parallel region.
//     for (size_t b = 0; b < numBlocks; ++b) {
//         if (allCompressedBlocks[b].size() != numComponents) {
//             std::cerr
//                 << "zstdFusedBlockComponentDecompression: "
//                 << "component-count mismatch for block "
//                 << b << "\n";
//             return;
//         }
//
//         if (originalBlockSizes[b] % totalBytesPerElement != 0) {
//             std::cerr
//                 << "zstdFusedBlockComponentDecompression: "
//                 << "block is not aligned to element width\n";
//             return;
//         }
//     }
//
//     // -------------------------------------------------------------------------
//     // One shared OpenMP team.
//     //
//     // Outer tasks: blocks.
//     // Child tasks: Zstd component decompressions inside each block.
//     //
//     // This preserves parallelism even when there are only a few large blocks,
//     // but avoids the old global two-phase design that kept every block's
//     // decompressed components alive until a second reconstruction pass.
//     // -------------------------------------------------------------------------
//     #pragma omp parallel num_threads(numThreads)
//     {
//         #pragma omp single nowait
//         {
//             for (size_t b = 0; b < numBlocks; ++b) {
//                 #pragma omp task firstprivate(b)
//                 {
//                     const size_t blockSize = originalBlockSizes[b];
//                     const size_t numElements =
//                         blockSize / totalBytesPerElement;
//
//                     // Block-local temporary component buffers only.
//                     std::vector<std::vector<uint8_t>>
//                         decompressed(numComponents);
//
//                     // Decompress all TDT components of this block in parallel
//                     // using child tasks from the same OpenMP team.
//                     #pragma omp taskgroup
//                     {
//                         for (size_t c = 0; c < numComponents; ++c) {
//                             #pragma omp task firstprivate(c) shared(decompressed)
//                             {
//                                 const size_t groupSize =
//                                     allComponentSizes[c].size();
//
//                                 const size_t componentOutputSize =
//                                     numElements * groupSize;
//
//                                 auto& componentBuffer =
//                                     decompressed[c];
//
//                                 componentBuffer.resize(
//                                     componentOutputSize);
//
//                                 const auto& compressedComponent =
//                                     allCompressedBlocks[b][c];
//
//                                 const size_t dSize =
//                                     ZSTD_decompress(
//                                         componentBuffer.data(),
//                                         componentOutputSize,
//                                         compressedComponent.data(),
//                                         compressedComponent.size());
//
//                                 if (ZSTD_isError(dSize) ||
//                                     dSize != componentOutputSize) {
//                                     #pragma omp critical
//                                     {
//                                         std::cerr
//                                             << "Zstd decompression failed. block="
//                                             << b
//                                             << " component="
//                                             << c;
//
//                                         if (ZSTD_isError(dSize)) {
//                                             std::cerr
//                                                 << " error="
//                                                 << ZSTD_getErrorName(dSize);
//                                         } else {
//                                             std::cerr
//                                                 << " expected="
//                                                 << componentOutputSize
//                                                 << " got="
//                                                 << dSize;
//                                         }
//
//                                         std::cerr << "\n";
//                                     }
//
//                                     std::abort();
//                                 }
//                             }
//                         }
//                     }
//
//                     // All components for this block are ready now.
//                     // Reconstruct immediately while they are still cache-hot.
//                     uint8_t* blockDest =
//                         finalReconstructed + b * nominalBlockSize;
//
//                     if (totalBytesPerElement == 4) {
//                         const uint8_t* p0 =
//                             decompressed[srcComp[0]].data();
//                         const uint8_t* p1 =
//                             decompressed[srcComp[1]].data();
//                         const uint8_t* p2 =
//                             decompressed[srcComp[2]].data();
//                         const uint8_t* p3 =
//                             decompressed[srcComp[3]].data();
//
//                         const size_t s0 = srcStride[0];
//                         const size_t s1 = srcStride[1];
//                         const size_t s2 = srcStride[2];
//                         const size_t s3 = srcStride[3];
//
//                         const size_t o0 = srcOffset[0];
//                         const size_t o1 = srcOffset[1];
//                         const size_t o2 = srcOffset[2];
//                         const size_t o3 = srcOffset[3];
//
//                         for (size_t elem = 0;
//                              elem < numElements;
//                              ++elem) {
//                             const size_t out = elem * 4;
//
//                             blockDest[out + 0] =
//                                 p0[elem * s0 + o0];
//                             blockDest[out + 1] =
//                                 p1[elem * s1 + o1];
//                             blockDest[out + 2] =
//                                 p2[elem * s2 + o2];
//                             blockDest[out + 3] =
//                                 p3[elem * s3 + o3];
//                         }
//                     }
//                     else if (totalBytesPerElement == 8) {
//                         const uint8_t* p0 =
//                             decompressed[srcComp[0]].data();
//                         const uint8_t* p1 =
//                             decompressed[srcComp[1]].data();
//                         const uint8_t* p2 =
//                             decompressed[srcComp[2]].data();
//                         const uint8_t* p3 =
//                             decompressed[srcComp[3]].data();
//                         const uint8_t* p4 =
//                             decompressed[srcComp[4]].data();
//                         const uint8_t* p5 =
//                             decompressed[srcComp[5]].data();
//                         const uint8_t* p6 =
//                             decompressed[srcComp[6]].data();
//                         const uint8_t* p7 =
//                             decompressed[srcComp[7]].data();
//
//                         const size_t s0 = srcStride[0];
//                         const size_t s1 = srcStride[1];
//                         const size_t s2 = srcStride[2];
//                         const size_t s3 = srcStride[3];
//                         const size_t s4 = srcStride[4];
//                         const size_t s5 = srcStride[5];
//                         const size_t s6 = srcStride[6];
//                         const size_t s7 = srcStride[7];
//
//                         const size_t o0 = srcOffset[0];
//                         const size_t o1 = srcOffset[1];
//                         const size_t o2 = srcOffset[2];
//                         const size_t o3 = srcOffset[3];
//                         const size_t o4 = srcOffset[4];
//                         const size_t o5 = srcOffset[5];
//                         const size_t o6 = srcOffset[6];
//                         const size_t o7 = srcOffset[7];
//
//                         for (size_t elem = 0;
//                              elem < numElements;
//                              ++elem) {
//                             const size_t out = elem * 8;
//
//                             blockDest[out + 0] =
//                                 p0[elem * s0 + o0];
//                             blockDest[out + 1] =
//                                 p1[elem * s1 + o1];
//                             blockDest[out + 2] =
//                                 p2[elem * s2 + o2];
//                             blockDest[out + 3] =
//                                 p3[elem * s3 + o3];
//                             blockDest[out + 4] =
//                                 p4[elem * s4 + o4];
//                             blockDest[out + 5] =
//                                 p5[elem * s5 + o5];
//                             blockDest[out + 6] =
//                                 p6[elem * s6 + o6];
//                             blockDest[out + 7] =
//                                 p7[elem * s7 + o7];
//                         }
//                     }
//                     else {
//                         // Generic fallback for non-32/64-bit element widths.
//                         for (size_t elem = 0;
//                              elem < numElements;
//                              ++elem) {
//                             const size_t elemBase =
//                                 elem * totalBytesPerElement;
//
//                             for (size_t c = 0;
//                                  c < numComponents;
//                                  ++c) {
//                                 const auto& indices =
//                                     allComponentSizes[c];
//
//                                 const auto& componentData =
//                                     decompressed[c];
//
//                                 const size_t groupSize =
//                                     indices.size();
//
//                                 const size_t readPos =
//                                     elem * groupSize;
//
//                                 for (size_t sub = 0;
//                                      sub < groupSize;
//                                      ++sub) {
//                                     const size_t idxInElem =
//                                         indices[sub] - 1;
//
//                                     blockDest[
//                                         elemBase + idxInElem
//                                     ] =
//                                         componentData[
//                                             readPos + sub
//                                         ];
//                                 }
//                             }
//                         }
//                     }
//
//                     // 'decompressed' is destroyed here, immediately after this
//                     // block is reconstructed. No global decompressed-block pool.
//                 }
//             }
//
//             #pragma omp taskwait
//         }
//     }
// }
//
// #endif // TDT_ZSTD_PARALLEL_H
#ifndef TDT_ZSTD_PARALLEL_H
#define TDT_ZSTD_PARALLEL_H

// Change only this value to sweep Zstd compression levels, then rebuild.
inline constexpr int TDT_ZSTD_LEVEL =3;

#include <zstd.h>
#include <omp.h>
#include <immintrin.h>

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <utility>
#include <vector>

// ProfilingInfo and globalByteArray are provided by the including translation unit
// (decompose-new1.cpp includes decompose.h before this header).

//=============================================================================
// Basic Zstd Compression/Decompression with optional threads
//  - threads <= 1  → single-threaded (default behavior)
//  - threads >= 2  → multi-threaded compression via ZSTD_c_nbWorkers
//=============================================================================
// inline size_t compressWithZstd(
//     const std::vector<uint8_t>& data,
//     std::vector<uint8_t>& compressedData,
//     int compressionLevel = 3
//           // <-- NEW: choose number of threads for compression
// ) {
//   int threads = 1 ;
//     size_t cBuffSize = ZSTD_compressBound(data.size());
//     compressedData.resize(cBuffSize);
//
//     // Fast path: single-threaded (use simple API)
//     if (threads <= 1) {
//         size_t cSize = ZSTD_compress(
//             compressedData.data(),
//             cBuffSize,
//             data.data(),
//             data.size(),
//             compressionLevel
//         );
//         if (ZSTD_isError(cSize)) {
//             std::cerr << "Zstd compression error: "
//                       << ZSTD_getErrorName(cSize) << std::endl;
//             return 0;
//         }
//         compressedData.resize(cSize);
//         return cSize;
//     }
//
//     // Multi-threaded path: use a CCtx and set nbWorkers
//     ZSTD_CCtx* cctx = ZSTD_createCCtx();
//     if (!cctx) {
//         std::cerr << "Zstd: failed to create CCtx\n";
//         return 0;
//     }
//
//     size_t res = 0;
//     do {
//         // Set compression level
//         size_t e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, compressionLevel);
//         if (ZSTD_isError(e)) { res = e; break; }
//
//         // Number of worker threads (>=1 enables threaded compression)
//         e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, threads);
//         if (ZSTD_isError(e)) { res = e; break; }
//
//         // (Optional) tune overlap between worker jobs (0..9; default 3)
//         // e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_overlapLog, 3);
//
//         // Compress using the CCtx
//         size_t cSize = ZSTD_compress2(
//             cctx,
//             compressedData.data(), cBuffSize,
//             data.data(), data.size()
//         );
//         if (ZSTD_isError(cSize)) {
//             res = cSize;
//             break;
//         }
//         compressedData.resize(cSize);
//         ZSTD_freeCCtx(cctx);
//         return cSize;
//     } while (false);
//
//     std::cerr << "Zstd compression error: " << ZSTD_getErrorName(res) << std::endl;
//     ZSTD_freeCCtx(cctx);
//     return 0;
// }

inline size_t compressWithZstd(
    const std::vector<uint8_t>& data,
    std::vector<uint8_t>& compressedData,
    int compressionLevel = TDT_ZSTD_LEVEL,
    int threads = 1  // NEW: number of worker threads (>=1)
) {
  //std::cout << threads << std::endl;
    // Allocate worst-case buffer
    size_t cBuffSize = ZSTD_compressBound(data.size());
    compressedData.resize(cBuffSize);

    // Normalize thread count
    if (threads < 1) {
        threads = 1;
    }

    // Fast path: single-threaded (use simple API)
    if (threads == 1) {
        size_t cSize = ZSTD_compress(
            compressedData.data(),
            cBuffSize,
            data.data(),
            data.size(),
            compressionLevel
        );
        if (ZSTD_isError(cSize)) {
            std::cerr << "Zstd compression error (single-thread): "
                      << ZSTD_getErrorName(cSize) << std::endl;
            return 0;
        }
        compressedData.resize(cSize);
        return cSize;
    }

    // Multi-threaded path: use a CCtx and set nbWorkers
    ZSTD_CCtx* cctx = ZSTD_createCCtx();
    if (!cctx) {
        std::cerr << "Zstd: failed to create CCtx\n";
        return 0;
    }

    size_t res = 0;  // will hold either error code or compressed size
    do {
        // Set compression level
        size_t e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, compressionLevel);
        if (ZSTD_isError(e)) { res = e; break; }

        // Enable multi-threading with 'threads' workers
        e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_nbWorkers, threads);
        if (ZSTD_isError(e)) { res = e; break; }

        // Optional: tune overlap between worker jobs (0..9; default 3)
        // e = ZSTD_CCtx_setParameter(cctx, ZSTD_c_overlapLog, 3);

        // Compress using the CCtx
        size_t cSize = ZSTD_compress2(
            cctx,
            compressedData.data(), cBuffSize,
            data.data(), data.size()
        );
        if (ZSTD_isError(cSize)) {
            res = cSize;
            break;
        }

        // Success
        compressedData.resize(cSize);
        ZSTD_freeCCtx(cctx);
        return cSize;

    } while (false);

    // Error path
    std::cerr << "Zstd compression error (multi-thread): "
              << ZSTD_getErrorName(res) << std::endl;
    ZSTD_freeCCtx(cctx);
    return 0;
}

inline size_t decompressWithZstd(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    size_t originalSize
) {
    decompressedData.resize(originalSize);
    size_t dSize = ZSTD_decompress(
        decompressedData.data(),
        originalSize,
        compressedData.data(),
        compressedData.size()
    );
    if (ZSTD_isError(dSize)) {
        std::cerr << "Zstd decompression error: " << ZSTD_getErrorName(dSize) << std::endl;
        return 0;
    }
    return dSize; // returns decompressed size (== originalSize on success)
}

inline void splitBytesIntoComponentsNested1(
    const std::vector<uint8_t>& byteArray,
    std::vector<std::vector<uint8_t>>& outputComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }
    size_t numElements = byteArray.size() / totalBytesPerElement;
    outputComponents.resize(allComponentSizes.size());

    // Make a temporary copy (if needed)
    std::vector<uint8_t> temp(byteArray);

    // Allocate space for each component.
    for (size_t i = 0; i < allComponentSizes.size(); i++) {
        outputComponents[i].resize(numElements * allComponentSizes[i].size());
    }

    #pragma omp parallel for num_threads(numThreads)
    for (size_t elem = 0; elem < numElements; elem++) {
        for (size_t compIdx = 0; compIdx < allComponentSizes.size(); compIdx++) {
            const auto& groupIndices = allComponentSizes[compIdx];
            size_t groupSize = groupIndices.size();
            size_t writePos = elem * groupSize;
            for (size_t sub = 0; sub < groupSize; sub++) {
                // Adjust from 1-based index if necessary (here we subtract 1)
                size_t idxInElem = groupIndices[sub] - 1;
                size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
                outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
            }
        }
    }
}

inline void reassembleBytesFromComponentsNested1(
    const std::vector<std::vector<uint8_t>>& inputComponents,
    uint8_t* byteArray,           // destination buffer pointer
    size_t byteArraySize,         // total size of the destination buffer
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }
    size_t numElements = byteArraySize / totalBytesPerElement;

    #pragma omp parallel for num_threads(numThreads)
    for (size_t compIdx = 0; compIdx < inputComponents.size(); compIdx++) {
        const auto& groupIndices = allComponentSizes[compIdx];
        const auto& componentData = inputComponents[compIdx];
        size_t groupSize = groupIndices.size();

        for (size_t elem = 0; elem < numElements; elem++) {
            size_t readPos = elem * groupSize;
            for (size_t sub = 0; sub < groupSize; sub++) {
                size_t idxInElem = groupIndices[sub] - 1;
                size_t globalIndex = elem * totalBytesPerElement + idxInElem;
                byteArray[globalIndex] = componentData[readPos + sub];
            }
        }
    }
}
//=============================================================================
// Full (Non-decomposed) Compression/Decompression
//=============================================================================
inline size_t zstdCompression(
    const std::vector<uint8_t>& data,
    ProfilingInfo &pi,
    std::vector<uint8_t>& compressedData
) {
    size_t cSize = compressWithZstd(data, compressedData, TDT_ZSTD_LEVEL,24);
    pi.type = "FullCompression";
   //std::cout << "FullCompression" << std::endl;
    return cSize;
}

inline void zstdDecompression(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    ProfilingInfo &pi
) {
    decompressWithZstd(compressedData, decompressedData, globalByteArray.size());
}

//=============================================================================
// Decomposed Compression/Decompression
//
//=============================================================================
// Fused Zstd Decomposed Parallel Compression
inline size_t zstdFusedDecomposedParallel1(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    // Compute total bytes per element.
    const size_t totalBytesPerElement = [&]() -> size_t {
        size_t sum = 0;
        for (const auto &group : allComponentSizes)
            sum += group.size();
        return sum;
    }();

    const size_t numElements = dataSize / totalBytesPerElement;

    compressedComponents.resize(allComponentSizes.size());

    std::vector<double> splitTimes(allComponentSizes.size(), 0.0);
    std::vector<double> compressTimes(allComponentSizes.size(), 0.0);

    size_t totalCompressedSize = 0;
    omp_set_num_threads(numThreads);

    // Start overall timer.
    double overallStart = omp_get_wtime();

    // Parallel region over the number of components.
    #pragma omp parallel
    {
        size_t threadCompressedSize = 0;

        #pragma omp for schedule(static)
        for (int compIdx = 0; compIdx < static_cast<int>(allComponentSizes.size()); compIdx++) {
            double localSplitTime = 0.0, localCompTime = 0.0;
            const auto &groupIndices = allComponentSizes[compIdx];
            const size_t groupSize = groupIndices.size();

            // --- Splitting Phase ---
            double t1 = omp_get_wtime();
            // Allocate a buffer to hold the extracted bytes for this component.
            std::vector<uint8_t> componentBuffer(numElements * groupSize);
            for (size_t elem = 0; elem < numElements; elem++) {
                const size_t baseIndex = elem * totalBytesPerElement;
                const size_t writePos = elem * groupSize;
                for (size_t sub = 0; sub < groupSize; sub++) {
                    // Convert 1-based index to 0-based.
                    const size_t idxInElem = groupIndices[sub] - 1;
                    componentBuffer[writePos + sub] = data[baseIndex + idxInElem];
                }
            }
            double t2 = omp_get_wtime();
            localSplitTime = t2 - t1;

            // --- Compression Phase ---
            double t3 = omp_get_wtime();
            std::vector<uint8_t> compData;
            // Use the Zstd compression routine on the component buffer.
            size_t cSize = compressWithZstd(componentBuffer, compData, TDT_ZSTD_LEVEL,1);
            double t4 = omp_get_wtime();
            localCompTime = t4 - t3;

            // Save the compressed component.
            compressedComponents[compIdx] = std::move(compData);
            threadCompressedSize += cSize;

            // Record per–component timings.
            splitTimes[compIdx] = localSplitTime;
            compressTimes[compIdx] = localCompTime;
        }
        // Safely update the global total compressed size.
        #pragma omp critical
        {
            totalCompressedSize += threadCompressedSize;
        }
    }

    double overallEnd = omp_get_wtime();
    double overallTime = overallEnd - overallStart;
    return totalCompressedSize;
}
////////////////////////////////////////

// Optional: enable AVX2 one-byte-per-element gather assist for groupSize==1.
// Comment out if you don't want it.
#define TDT_USE_AVX2_GATHER 1

// Tiny helper: unrolled copy of selected bytes from one element into the out slot.
static inline void copy_selected_bytes_unrolled(
    const uint8_t* __restrict base,
    uint8_t* __restrict out,      // points to out[elem*groupSize]
    const size_t* __restrict idx, // 0-based byte indices within an element
    size_t groupSize)
{
    // Manually unroll small common sizes for best codegen.
    switch (groupSize) {
        case 1: out[0] = base[idx[0]]; break;
        case 2: out[0] = base[idx[0]]; out[1] = base[idx[1]]; break;
        case 3: out[0] = base[idx[0]]; out[1] = base[idx[1]]; out[2] = base[idx[2]]; break;
        case 4: out[0] = base[idx[0]]; out[1] = base[idx[1]]; out[2] = base[idx[2]]; out[3] = base[idx[3]]; break;
        case 5: for (int i=0;i<5;i++) out[i] = base[idx[i]]; break;
        case 6: for (int i=0;i<6;i++) out[i] = base[idx[i]]; break;
        case 7: for (int i=0;i<7;i++) out[i] = base[idx[i]]; break;
        case 8: for (int i=0;i<8;i++) out[i] = base[idx[i]]; break;
        default:
            for (size_t s = 0; s < groupSize; ++s) out[s] = base[idx[s]];
    }
}

#if defined(__AVX2__) && TDT_USE_AVX2_GATHER
// AVX2 assist for the *very* common case groupSize==1:
// gather the same byte offset (idx0) from many consecutive elements.
// We gather 32-bit words then take the low byte (AVX2 has no byte gather).
static inline void gather_one_byte_per_elem_avx2(
    const uint8_t* __restrict src_base, // points at element 0, offset already added
    uint8_t* __restrict dst,            // layout: dst[elem*groupSize] (groupSize==1)
    size_t numElements,
    size_t elemStride)                  // bytes between consecutive elements
{
    const size_t V = 8; // we will gather 8 dwords at a time (256-bit = 8 lanes)
    __m256i maskFF = _mm256_set1_epi32(0x000000FF);

    // Precompute offsets for a block of 8 elements.
    alignas(32) int idx32[V];
    for (int i = 0; i < (int)V; ++i) idx32[i] = (int)(i * elemStride);

    for (size_t e = 0; e + V <= numElements; e += V) {
        // address = src_base + e*elemStride
        const uint8_t* p = src_base + e * elemStride;
        __m256i offs = _mm256_load_si256((const __m256i*)idx32);
        __m256i g = _mm256_i32gather_epi32((const int*)p, offs, 1); // 8x dword
        g = _mm256_and_si256(g, maskFF);                            // keep low byte of each dword

        // Pack 8 bytes out of the 8 dwords:
        // Convert to 16-bit, then 8-bit; or store and pick bytes scalar (cheap).
        alignas(32) uint32_t tmp[8];
        _mm256_store_si256((__m256i*)tmp, g);
        // Write into dst with stride==1 byte since groupSize==1:
        for (int i = 0; i < (int)V; ++i) dst[(e + i)] = (uint8_t)(tmp[i] & 0xFF);
    }
    // scalar tail
    for (size_t e = (numElements / V) * V; e < numElements; ++e) {
        dst[e] = *(src_base + e * elemStride);
    }
}
#endif

// Optimized version of your function
inline size_t zstdFusedDecomposedParallel(
    const uint8_t* data,                 // AoS: numElements * totalBytesPerElement
    size_t dataSize,
    ProfilingInfo &pi,                   // (unused here, but preserved)
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes, // 1-based byte indices per component
    int numThreads
) {
    // ---- Compute bytes per element from the index lists (sum of counts per component group) ----
    const size_t totalBytesPerElement = [&]() -> size_t {
        size_t sum = 0;
        for (const auto &group : allComponentSizes) sum += group.size();
        return sum;
    }();

    if (totalBytesPerElement == 0 || dataSize % totalBytesPerElement != 0) {
        return 0; // invalid input, avoid UB
    }

    const size_t numElements = dataSize / totalBytesPerElement;
    const size_t numComponents = allComponentSizes.size();

    compressedComponents.clear();
    compressedComponents.resize(numComponents);

    std::vector<double> splitTimes(numComponents, 0.0);
    std::vector<double> compressTimes(numComponents, 0.0);

    size_t totalCompressedSize = 0;

    omp_set_num_threads(std::max(1, numThreads));
    const double overallStart = omp_get_wtime();

    // Tile size: number of elements to process per tile for locality.
    // 512–2048 are usually good; tune empirically.
    constexpr size_t TILE_ELEMS = 1024;

    #pragma omp parallel
    {
        size_t threadCompressedSize = 0;

        #pragma omp for schedule(static)
        for (int compIdx = 0; compIdx < (int)numComponents; ++compIdx) {
            const auto &groupIndices1 = allComponentSizes[compIdx];
            const size_t groupSize = groupIndices1.size();

            // ---- Precompute 0-based indices into a small stack buffer ----
            std::vector<size_t> idx0(groupSize);
            for (size_t s = 0; s < groupSize; ++s) idx0[s] = groupIndices1[s] - 1;

            // ---- Allocate the component buffer once (exact final size) ----
            std::vector<uint8_t> componentBuffer;
            componentBuffer.resize(numElements * groupSize);

            // ---- Split phase (optimized) ----
            const double t1 = omp_get_wtime();

            // Process in tiles of elements to keep working set in cache.
            for (size_t tile = 0; tile < numElements; tile += TILE_ELEMS) {
                const size_t tN = std::min(TILE_ELEMS, numElements - tile);

                // For each element in the tile, copy the requested bytes to output.
                // Output layout: interleaved per-element: [b(idx0[0]), b(idx0[1]), ..., b(idx0[groupSize-1])] then next element, etc.
                uint8_t* __restrict outTile = componentBuffer.data() + (tile * groupSize);

                // Prefetch ahead a bit for large element strides.
                // This is a hint; compilers may ignore.
                if (tile + 64 < numElements) {
                    __builtin_prefetch(data + (tile + 64) * totalBytesPerElement, 0, 1);
                }

                // Fast path for groupSize==1 with optional AVX2 assist.
                if (groupSize == 1) {
                    const size_t idx = idx0[0];
                    const uint8_t* __restrict srcBase = data + idx;
                    uint8_t* __restrict dstBase = outTile; // since groupSize==1, contiguous

                #if defined(__AVX2__) && TDT_USE_AVX2_GATHER
                    gather_one_byte_per_elem_avx2(
                        srcBase + tile * totalBytesPerElement,
                        dstBase,
                        tN,
                        totalBytesPerElement
                    );
                #else
                    for (size_t e = 0; e < tN; ++e) {
                        const uint8_t* __restrict base = srcBase + (tile + e) * totalBytesPerElement;
                        dstBase[e] = *base;
                    }
                #endif
                } else {
                    // General case: tiny unrolled copy per element.
                    for (size_t e = 0; e < tN; ++e) {
                        const uint8_t* __restrict base = data + (tile + e) * totalBytesPerElement;
                        uint8_t* __restrict out  = outTile + e * groupSize;
                        copy_selected_bytes_unrolled(base, out, idx0.data(), groupSize);
                    }
                }
            }

            const double t2 = omp_get_wtime();
            splitTimes[compIdx] = t2 - t1;

            // ---- Compression phase ----
            const double t3 = omp_get_wtime();
            std::vector<uint8_t> compData;
            size_t cSize = compressWithZstd(componentBuffer, compData, TDT_ZSTD_LEVEL,1);
            const double t4 = omp_get_wtime();
            compressTimes[compIdx] = t4 - t3;

            compressedComponents[compIdx] = std::move(compData);
            threadCompressedSize += cSize;
        }

        #pragma omp atomic
        totalCompressedSize += threadCompressedSize;
    }

    const double overallEnd = omp_get_wtime();
    const double overallTime = overallEnd - overallStart;
    (void)overallTime; // keep if you later store into pi

    return totalCompressedSize;
}




/////////////////////////////
inline void zstdDecomposedParallelDecompression(
    const std::vector<std::vector<uint8_t>>& compressedComponents,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,    // Original block size before compression
    uint8_t* finalReconstructed  // Preallocated destination buffer
) {
  auto startAll = std::chrono::high_resolution_clock::now();

  // Determine total bytes per element.
  size_t totalBytesPerElement = 0;
  for (const auto &group : allComponentSizes) {
    totalBytesPerElement += group.size();
  }
  size_t numElements = originalBlockSize / totalBytesPerElement;

  // Setup parallel decompression
  omp_set_num_threads(numThreads);
#pragma omp parallel for
  for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
    std::vector<uint8_t> temp(numElements * allComponentSizes[i].size());
    decompressWithZstd(compressedComponents[i], temp, temp.size());

    // Interleave the decompressed data directly into the final buffer
    for (size_t elem = 0; elem < numElements; elem++) {
      size_t readPos = elem * allComponentSizes[i].size();
      for (size_t sub = 0; sub < allComponentSizes[i].size(); sub++) {
        size_t idxInElem = allComponentSizes[i][sub] - 1;
        size_t globalIndex = elem * totalBytesPerElement + idxInElem;
        finalReconstructed[globalIndex] = temp[readPos + sub];
      }
    }
  }

  auto endAll = std::chrono::high_resolution_clock::now();
  pi.total_time_decompressed = std::chrono::duration<double>(endAll - startAll).count();
}


//=============================================================================
//  Decomposed Then Chunked Parallel Compression/Decompression
//
//=============================================================================
inline size_t zstdDecomposedThenChunkedParallelCompression(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t chunkBlockSize  // desired chunk size for each component
) {
    // 1. Decompose the full data into its components.
    std::vector<uint8_t> inputData(data, data + dataSize);
    std::vector<std::vector<uint8_t>> decomposedComponents;
    splitBytesIntoComponentsNested1(inputData, decomposedComponents, allComponentSizes, numThreads);

    // 2. For each component, divide its data into chunks and compress each chunk.
    compressedBlocks.resize(decomposedComponents.size());
    size_t totalCompressedSize = 0;
    double overallStart = omp_get_wtime();

    #pragma omp parallel for num_threads(numThreads)
    for (int compIdx = 0; compIdx < static_cast<int>(decomposedComponents.size()); compIdx++) {
        const auto& compData = decomposedComponents[compIdx];
        size_t compDataSize = compData.size();
        size_t numChunks = (compDataSize + chunkBlockSize - 1) / chunkBlockSize;
        std::vector<std::vector<uint8_t>> compCompressed(numChunks);

        for (size_t chunk = 0; chunk < numChunks; chunk++) {
            size_t offset = chunk * chunkBlockSize;
            size_t currentBlockSize = std::min(chunkBlockSize, compDataSize - offset);
            std::vector<uint8_t> chunkData(compData.begin() + offset, compData.begin() + offset + currentBlockSize);
            std::vector<uint8_t> compBlock;
            size_t cSize = compressWithZstd(chunkData, compBlock, TDT_ZSTD_LEVEL, 1);
            compCompressed[chunk] = std::move(compBlock);
            #pragma omp atomic
            totalCompressedSize += cSize;
        }
        compressedBlocks[compIdx] = compCompressed;
    }
    double overallEnd = omp_get_wtime();
    pi.total_time_compressed = overallEnd - overallStart;
    return totalCompressedSize;
}

inline void zstdDecomposedThenChunkedParallelDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize, // original full data size (before decomposition)
    size_t chunkBlockSize,    // must match the size used during compression
    uint8_t* finalReconstructed // pointer to preallocated destination buffer
) {

    size_t totalBytesPerElement = 0;
    for (const auto &group : allComponentSizes)
        totalBytesPerElement += group.size();
    size_t numElements = originalBlockSize / totalBytesPerElement;


    std::vector<std::vector<uint8_t>> decompressedComponents(compressedBlocks.size());
    double overallStart = omp_get_wtime();

    #pragma omp parallel for num_threads(numThreads)
    for (int compIdx = 0; compIdx < static_cast<int>(compressedBlocks.size()); compIdx++) {
        size_t compElementSize = allComponentSizes[compIdx].size();
        size_t expectedCompSize = numElements * compElementSize;
        std::vector<uint8_t> compDecompressed(expectedCompSize);
        size_t offset = 0;

        for (const auto &chunkCompressed : compressedBlocks[compIdx]) {
            size_t remaining = expectedCompSize - offset;
            size_t originalChunkSize = std::min(chunkBlockSize, remaining);
            std::vector<uint8_t> chunkDecompressed;
            decompressWithZstd(chunkCompressed, chunkDecompressed, originalChunkSize);
            std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
                      compDecompressed.begin() + offset);
            offset += originalChunkSize;
        }
        decompressedComponents[compIdx] = compDecompressed;
    }
    double overallEnd = omp_get_wtime();
    pi.total_time_decompressed = overallEnd - overallStart;

    std::vector<uint8_t> reassembled(originalBlockSize, 0);
    reassembleBytesFromComponentsNested1(decompressedComponents,
                                         reassembled.data(),
                                         originalBlockSize,
                                         allComponentSizes,
                                         numThreads);


    std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
}

//=============================================================================
// Fast fused block x component decompression
//=============================================================================
inline void zstdFusedBlockComponentDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    const std::vector<size_t>& originalBlockSizes,
    size_t nominalBlockSize,
    int numThreads,
    uint8_t* finalReconstructed
) {
    const size_t numBlocks = allCompressedBlocks.size();
    const size_t numComponents = allComponentSizes.size();

    if (numBlocks == 0 ||
        numComponents == 0 ||
        finalReconstructed == nullptr ||
        numThreads <= 0) {
        return;
    }

    if (originalBlockSizes.size() != numBlocks) {
        std::cerr
            << "zstdFusedBlockComponentDecompression: "
            << "block-size metadata mismatch\n";
        return;
    }

    // -------------------------------------------------------------------------
    // Determine original element width and validate the component partition.
    // -------------------------------------------------------------------------
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        if (group.empty()) {
            std::cerr
                << "zstdFusedBlockComponentDecompression: "
                << "empty component group\n";
            return;
        }
        totalBytesPerElement += group.size();
    }

    if (totalBytesPerElement == 0) {
        return;
    }

    // Fast direct byte-position mapping for 32-bit and 64-bit data.
    size_t srcComp[8]   = {};
    size_t srcOffset[8] = {};
    size_t srcStride[8] = {};
    bool seen[8] = {
        false, false, false, false,
        false, false, false, false
    };

    const bool fast32or64 =
        (totalBytesPerElement == 4 ||
         totalBytesPerElement == 8);

    if (fast32or64) {
        for (size_t c = 0; c < numComponents; ++c) {
            const auto& group = allComponentSizes[c];
            const size_t groupSize = group.size();

            for (size_t sub = 0; sub < groupSize; ++sub) {
                const size_t byteIndex = group[sub];

                if (byteIndex < 1 ||
                    byteIndex > totalBytesPerElement) {
                    std::cerr
                        << "zstdFusedBlockComponentDecompression: "
                        << "invalid byte index\n";
                    return;
                }

                const size_t bytePos = byteIndex - 1;

                if (seen[bytePos]) {
                    std::cerr
                        << "zstdFusedBlockComponentDecompression: "
                        << "duplicate byte index\n";
                    return;
                }

                seen[bytePos] = true;
                srcComp[bytePos] = c;
                srcOffset[bytePos] = sub;
                srcStride[bytePos] = groupSize;
            }
        }

        for (size_t i = 0; i < totalBytesPerElement; ++i) {
            if (!seen[i]) {
                std::cerr
                    << "zstdFusedBlockComponentDecompression: "
                    << "missing byte index\n";
                return;
            }
        }
    }

    // Validate block metadata before entering the parallel region.
    for (size_t b = 0; b < numBlocks; ++b) {
        if (allCompressedBlocks[b].size() != numComponents) {
            std::cerr
                << "zstdFusedBlockComponentDecompression: "
                << "component-count mismatch for block "
                << b << "\n";
            return;
        }

        if (originalBlockSizes[b] % totalBytesPerElement != 0) {
            std::cerr
                << "zstdFusedBlockComponentDecompression: "
                << "block is not aligned to element width\n";
            return;
        }
    }

    // -------------------------------------------------------------------------
    // One shared OpenMP team.
    //
    // Outer tasks: blocks.
    // Child tasks: Zstd component decompressions inside each block.
    //
    // This preserves parallelism even when there are only a few large blocks,
    // but avoids the old global two-phase design that kept every block's
    // decompressed components alive until a second reconstruction pass.
    // -------------------------------------------------------------------------
    #pragma omp parallel num_threads(numThreads)
    {
        #pragma omp single nowait
        {
            for (size_t b = 0; b < numBlocks; ++b) {
                #pragma omp task firstprivate(b)
                {
                    const size_t blockSize = originalBlockSizes[b];
                    const size_t numElements =
                        blockSize / totalBytesPerElement;

                    // Block-local temporary component buffers only.
                    std::vector<std::vector<uint8_t>>
                        decompressed(numComponents);

                    // Decompress all TDT components of this block in parallel
                    // using child tasks from the same OpenMP team.
                    #pragma omp taskgroup
                    {
                        for (size_t c = 0; c < numComponents; ++c) {
                            #pragma omp task firstprivate(c) shared(decompressed)
                            {
                                const size_t groupSize =
                                    allComponentSizes[c].size();

                                const size_t componentOutputSize =
                                    numElements * groupSize;

                                auto& componentBuffer =
                                    decompressed[c];

                                componentBuffer.resize(
                                    componentOutputSize);

                                const auto& compressedComponent =
                                    allCompressedBlocks[b][c];

                                const size_t dSize =
                                    ZSTD_decompress(
                                        componentBuffer.data(),
                                        componentOutputSize,
                                        compressedComponent.data(),
                                        compressedComponent.size());

                                if (ZSTD_isError(dSize) ||
                                    dSize != componentOutputSize) {
                                    #pragma omp critical
                                    {
                                        std::cerr
                                            << "Zstd decompression failed. block="
                                            << b
                                            << " component="
                                            << c;

                                        if (ZSTD_isError(dSize)) {
                                            std::cerr
                                                << " error="
                                                << ZSTD_getErrorName(dSize);
                                        } else {
                                            std::cerr
                                                << " expected="
                                                << componentOutputSize
                                                << " got="
                                                << dSize;
                                        }

                                        std::cerr << "\n";
                                    }

                                    std::abort();
                                }
                            }
                        }
                    }

                    // All components for this block are ready now.
                    // Reconstruct immediately while they are still cache-hot.
                    uint8_t* blockDest =
                        finalReconstructed + b * nominalBlockSize;

                    if (totalBytesPerElement == 4) {
                        const uint8_t* p0 =
                            decompressed[srcComp[0]].data();
                        const uint8_t* p1 =
                            decompressed[srcComp[1]].data();
                        const uint8_t* p2 =
                            decompressed[srcComp[2]].data();
                        const uint8_t* p3 =
                            decompressed[srcComp[3]].data();

                        const size_t s0 = srcStride[0];
                        const size_t s1 = srcStride[1];
                        const size_t s2 = srcStride[2];
                        const size_t s3 = srcStride[3];

                        const size_t o0 = srcOffset[0];
                        const size_t o1 = srcOffset[1];
                        const size_t o2 = srcOffset[2];
                        const size_t o3 = srcOffset[3];

                        for (size_t elem = 0;
                             elem < numElements;
                             ++elem) {
                            const size_t out = elem * 4;

                            blockDest[out + 0] =
                                p0[elem * s0 + o0];
                            blockDest[out + 1] =
                                p1[elem * s1 + o1];
                            blockDest[out + 2] =
                                p2[elem * s2 + o2];
                            blockDest[out + 3] =
                                p3[elem * s3 + o3];
                        }
                    }
                    else if (totalBytesPerElement == 8) {
                        const uint8_t* p0 =
                            decompressed[srcComp[0]].data();
                        const uint8_t* p1 =
                            decompressed[srcComp[1]].data();
                        const uint8_t* p2 =
                            decompressed[srcComp[2]].data();
                        const uint8_t* p3 =
                            decompressed[srcComp[3]].data();
                        const uint8_t* p4 =
                            decompressed[srcComp[4]].data();
                        const uint8_t* p5 =
                            decompressed[srcComp[5]].data();
                        const uint8_t* p6 =
                            decompressed[srcComp[6]].data();
                        const uint8_t* p7 =
                            decompressed[srcComp[7]].data();

                        const size_t s0 = srcStride[0];
                        const size_t s1 = srcStride[1];
                        const size_t s2 = srcStride[2];
                        const size_t s3 = srcStride[3];
                        const size_t s4 = srcStride[4];
                        const size_t s5 = srcStride[5];
                        const size_t s6 = srcStride[6];
                        const size_t s7 = srcStride[7];

                        const size_t o0 = srcOffset[0];
                        const size_t o1 = srcOffset[1];
                        const size_t o2 = srcOffset[2];
                        const size_t o3 = srcOffset[3];
                        const size_t o4 = srcOffset[4];
                        const size_t o5 = srcOffset[5];
                        const size_t o6 = srcOffset[6];
                        const size_t o7 = srcOffset[7];

                        for (size_t elem = 0;
                             elem < numElements;
                             ++elem) {
                            const size_t out = elem * 8;

                            blockDest[out + 0] =
                                p0[elem * s0 + o0];
                            blockDest[out + 1] =
                                p1[elem * s1 + o1];
                            blockDest[out + 2] =
                                p2[elem * s2 + o2];
                            blockDest[out + 3] =
                                p3[elem * s3 + o3];
                            blockDest[out + 4] =
                                p4[elem * s4 + o4];
                            blockDest[out + 5] =
                                p5[elem * s5 + o5];
                            blockDest[out + 6] =
                                p6[elem * s6 + o6];
                            blockDest[out + 7] =
                                p7[elem * s7 + o7];
                        }
                    }
                    else {
                        // Generic fallback for non-32/64-bit element widths.
                        for (size_t elem = 0;
                             elem < numElements;
                             ++elem) {
                            const size_t elemBase =
                                elem * totalBytesPerElement;

                            for (size_t c = 0;
                                 c < numComponents;
                                 ++c) {
                                const auto& indices =
                                    allComponentSizes[c];

                                const auto& componentData =
                                    decompressed[c];

                                const size_t groupSize =
                                    indices.size();

                                const size_t readPos =
                                    elem * groupSize;

                                for (size_t sub = 0;
                                     sub < groupSize;
                                     ++sub) {
                                    const size_t idxInElem =
                                        indices[sub] - 1;

                                    blockDest[
                                        elemBase + idxInElem
                                    ] =
                                        componentData[
                                            readPos + sub
                                        ];
                                }
                            }
                        }
                    }

                    // 'decompressed' is destroyed here, immediately after this
                    // block is reconstructed. No global decompressed-block pool.
                }
            }

            #pragma omp taskwait
        }
    }
}

#endif // TDT_ZSTD_PARALLEL_H