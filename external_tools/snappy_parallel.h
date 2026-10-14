// #ifndef SNAPPY_PARALLEL_H
// #define SNAPPY_PARALLEL_H
//
// #include <fstream>
// #include <iostream>
// #include <vector>
// #include <string>
// #include <snappy.h>
// #include <chrono>
// #include <cstdint>
// #include <omp.h>
// #include <numeric>
// #include <algorithm>
// #include <cstring>
// #include <cstdlib>
// #include <stdexcept>
// #include <immintrin.h>
//
// #include "profiling_info.h"
//
// // Global data (defined elsewhere)
// extern std::vector<uint8_t> globalByteArray;
//
// //=============================================================================
// // Basic Snappy Compression/Decompression
// //=============================================================================
//
// inline size_t compressWithSnappy(
//     const std::vector<uint8_t>& data,
//     std::vector<uint8_t>& compressedData
// ) {
//     size_t maxCompressedSize = snappy::MaxCompressedLength(data.size());
//     compressedData.resize(maxCompressedSize);
//
//     size_t compressedSize = 0;
//     snappy::RawCompress(reinterpret_cast<const char*>(data.data()),
//                         data.size(),
//                         reinterpret_cast<char*>(compressedData.data()),
//                         &compressedSize);
//     compressedData.resize(compressedSize);
//     return compressedSize;
// }
//
// // Decompress data using Snappy.
// inline size_t decompressWithSnappy(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     size_t originalSize
// ) {
//     decompressedData.resize(originalSize);
//     bool success = snappy::RawUncompress(reinterpret_cast<const char*>(compressedData.data()),
//                                          compressedData.size(),
//                                          reinterpret_cast<char*>(decompressedData.data()));
//     if (!success) {
//         std::cerr << "Snappy decompression error." << std::endl;
//         return 0;
//     }
//     return originalSize;
// }
//
// //=============================================================================
// // Splitting and Reassembly Functions (Nested Decomposition)
// //=============================================================================
//
// inline void splitBytesIntoComponentsNestedsanppy(
//     const std::vector<uint8_t>& byteArray,
//     std::vector<std::vector<uint8_t>>& outputComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     // Compute total bytes per element from all groups.
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     size_t numElements = byteArray.size() / totalBytesPerElement;
//     outputComponents.resize(allComponentSizes.size());
//     std::vector<uint8_t> temp(byteArray);
//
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
//                 // Adjust from 1-based index if necessary.
//                 size_t idxInElem = groupIndices[sub] - 1;
//                 size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
//                 outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
//             }
//         }
//     }
// }
//
// inline void reassembleBytesFromComponentsNestedsnappy(
//     const std::vector<std::vector<uint8_t>>& inputComponents,
//     uint8_t* byteArray,
//     size_t byteArraySize,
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
//
// //=============================================================================
// // Full (Non-decomposed) Compression/Decompression
// //=============================================================================
//
// inline size_t snappyCompression(
//     const std::vector<uint8_t>& data,
//     ProfilingInfo &pi,
//     std::vector<uint8_t>& compressedData
// ) {
//     size_t cSize = compressWithSnappy(data, compressedData);
//     pi.type = "FullCompression";
//     return cSize;
// }
//
// inline void snappyDecompression(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     ProfilingInfo &pi
// ) {
//     decompressWithSnappy(compressedData, decompressedData, globalByteArray.size());
// }
//
// //=============================================================================
// // Decomposed Compression/Decompression
// //=============================================================================
//
// // Fused Snappy Decomposed Parallel Compression
// inline size_t snappyFusedDecomposedParallel(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<uint8_t>>& compressedComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     // IMPORTANT:
//     // The caller already parallelizes across blocks. Do NOT create another
//     // OpenMP region here. Doing so creates nested/oversubscribed parallelism
//     // and hurts compression throughput for fast codecs such as Snappy.
//     //
//     // This function therefore processes the clusters of ONE block
//     // sequentially, while immediately doing:
//     //
//     //      gather cluster -> Snappy compress -> next cluster
//     //
//     // The block-level caller supplies the parallelism.
//     (void)numThreads;
//
//     const size_t numComponents = allComponentSizes.size();
//     compressedComponents.clear();
//     compressedComponents.resize(numComponents);
//
//     if (data == nullptr || dataSize == 0 || numComponents == 0) {
//         if (!omp_in_parallel()) {
//             pi.split_time = 0.0;
//             pi.compress_time = 0.0;
//             pi.total_time_compressed = 0.0;
//         }
//         return 0;
//     }
//
//     size_t totalBytesPerElement = 0;
//     size_t maxGroupSize = 0;
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//         maxGroupSize = std::max(maxGroupSize, group.size());
//     }
//
//     if (totalBytesPerElement == 0) {
//         if (!omp_in_parallel()) {
//             pi.split_time = 0.0;
//             pi.compress_time = 0.0;
//             pi.total_time_compressed = 0.0;
//         }
//         return 0;
//     }
//
//     const size_t numElements = dataSize / totalBytesPerElement;
//
//     // Reused scratch storage for every cluster in this block.
//     // This removes one allocation per cluster for the gather buffer.
//     std::vector<uint8_t> componentBuffer;
//     componentBuffer.reserve(numElements * maxGroupSize);
//
//     size_t totalCompressedSize = 0;
//     double totalSplitTime = 0.0;
//     double totalCompressTime = 0.0;
//
//     const double overallStart = omp_get_wtime();
//
//     for (size_t compIdx = 0; compIdx < numComponents; ++compIdx) {
//         const auto& groupIndices = allComponentSizes[compIdx];
//         const size_t groupSize = groupIndices.size();
//         const size_t componentBytes = numElements * groupSize;
//
//         // ------------------------------------------------------------
//         // Gather this cluster into contiguous scratch memory.
//         // ------------------------------------------------------------
//         const double splitStart = omp_get_wtime();
//
//         componentBuffer.resize(componentBytes);
//
//         if (groupSize == 1) {
//             // Common fast path: one byte position per cluster.
//             const size_t idx0 = groupIndices[0] - 1;
//             uint8_t* dst = componentBuffer.data();
//             for (size_t elem = 0; elem < numElements; ++elem) {
//                 dst[elem] = data[elem * totalBytesPerElement + idx0];
//             }
//         } else if (groupSize == 2) {
//             // Common fast path for configurations such as {1,2},{3,4},...
//             const size_t idx0 = groupIndices[0] - 1;
//             const size_t idx1 = groupIndices[1] - 1;
//             uint8_t* dst = componentBuffer.data();
//             for (size_t elem = 0; elem < numElements; ++elem) {
//                 const uint8_t* src = data + elem * totalBytesPerElement;
//                 const size_t w = elem * 2;
//                 dst[w]     = src[idx0];
//                 dst[w + 1] = src[idx1];
//             }
//         } else if (groupSize == totalBytesPerElement) {
//             // Entire element belongs to this cluster. No gather loop is needed.
//             std::memcpy(componentBuffer.data(), data, componentBytes);
//         } else {
//             // General configuration.
//             uint8_t* dst = componentBuffer.data();
//             for (size_t elem = 0; elem < numElements; ++elem) {
//                 const uint8_t* src = data + elem * totalBytesPerElement;
//                 const size_t writePos = elem * groupSize;
//                 for (size_t sub = 0; sub < groupSize; ++sub) {
//                     dst[writePos + sub] = src[groupIndices[sub] - 1];
//                 }
//             }
//         }
//
//         const double splitEnd = omp_get_wtime();
//         totalSplitTime += splitEnd - splitStart;
//
//         // ------------------------------------------------------------
//         // Compress immediately. Write directly into the final component
//         // vector so there is no extra temporary compressed vector + move.
//         // ------------------------------------------------------------
//         const double compressStart = omp_get_wtime();
//
//         auto& out = compressedComponents[compIdx];
//         const size_t maxCompressedSize = snappy::MaxCompressedLength(componentBytes);
//         out.resize(maxCompressedSize);
//
//         size_t compressedSize = 0;
//         snappy::RawCompress(
//             reinterpret_cast<const char*>(componentBuffer.data()),
//             componentBytes,
//             reinterpret_cast<char*>(out.data()),
//             &compressedSize
//         );
//
//         out.resize(compressedSize);
//         totalCompressedSize += compressedSize;
//
//         const double compressEnd = omp_get_wtime();
//         totalCompressTime += compressEnd - compressStart;
//     }
//
//     const double overallEnd = omp_get_wtime();
//
//     // These are local per-block timings. The benchmark's externally measured
//     // end-to-end compression time remains the value used for throughput.
//     // The fused benchmark calls this function from an outer block-parallel
//     // region and passes one shared ProfilingInfo object. Writing it from every
//     // worker is a data race. End-to-end CT is measured by the caller, so only
//     // publish these local timings when this function is used outside a parallel
//     // region.
//     if (!omp_in_parallel()) {
//         pi.split_time = totalSplitTime;
//         pi.compress_time = totalCompressTime;
//         pi.total_time_compressed = overallEnd - overallStart;
//     }
//
//     return totalCompressedSize;
// }
//
// // Parallel Decompression with Decomposition using Snappy.
//
// inline void snappyDecomposedParallelDecompression(
//     const std::vector<std::vector<uint8_t>>& compressedComponents,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,    // original block size before compression
//     uint8_t* finalReconstructed  // preallocated destination buffer
// ) {
//     auto startAll = std::chrono::high_resolution_clock::now();
//
//     // Determine total bytes per element.
//     size_t totalBytesPerElement = 0;
//     for (const auto &group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     size_t numElements = originalBlockSize / totalBytesPerElement;
//
//     omp_set_num_threads(numThreads);
// #pragma omp parallel for
//     for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
//         std::vector<uint8_t> temp(numElements * allComponentSizes[i].size());
//         decompressWithSnappy(compressedComponents[i], temp, temp.size());
//
//         // Interleave the decompressed data directly into the final buffer
//         for (size_t elem = 0; elem < numElements; elem++) {
//             size_t readPos = elem * allComponentSizes[i].size();
//             for (size_t sub = 0; sub < allComponentSizes[i].size(); sub++) {
//                 size_t idxInElem = allComponentSizes[i][sub] - 1;
//                 size_t globalIndex = elem * totalBytesPerElement + idxInElem;
//                 finalReconstructed[globalIndex] = temp[readPos + sub];
//             }
//         }
//     }
//
//     auto endAll = std::chrono::high_resolution_clock::now();
//     pi.total_time_decompressed = std::chrono::duration<double>(endAll - startAll).count();
// }
//
//
//
//
//
// //=============================================================================
// // Decomposed Then Chunked Parallel Compression/Decompression
// //=============================================================================
//
// inline size_t snappyDecomposedThenChunkedParallelCompression(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t chunkBlockSize  // desired chunk size for each component
// ) {
//     // 1) Decompose the full data into its components.
//     std::vector<uint8_t> inputData(data, data + dataSize);
//     std::vector<std::vector<uint8_t>> decomposedComponents;
//     splitBytesIntoComponentsNestedsanppy(inputData, decomposedComponents, allComponentSizes, numThreads);
//
//     // 2) For each component, divide its data into chunks and compress each chunk.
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
//             size_t cSize = compressWithSnappy(chunkData, compBlock);
//             compCompressed[chunk] = compBlock;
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
// // Decomposed then Chunked Parallel Decompression using Snappy.
// inline void snappyDecomposedThenChunkedParallelDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,
//     size_t chunkBlockSize,
//     uint8_t* finalReconstructed
// ) {
//     // Determine per-element size.
//     size_t totalBytesPerElement = 0;
//     for (const auto &group : allComponentSizes)
//         totalBytesPerElement += group.size();
//     size_t numElements = originalBlockSize / totalBytesPerElement;
//
//     // For each component, decompress each chunk sequentially.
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
//             decompressWithSnappy(chunkCompressed, chunkDecompressed, originalChunkSize);
//             std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
//                       compDecompressed.begin() + offset);
//             offset += originalChunkSize;
//         }
//         decompressedComponents[compIdx] = compDecompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_decompressed = overallEnd - overallStart;
//
//     // Reassemble the full data from the decomposed components.
//     std::vector<uint8_t> reassembled(originalBlockSize, 0);
//     reassembleBytesFromComponentsNestedsnappy(decompressedComponents,
//                                          reassembled.data(),
//                                          originalBlockSize,
//                                          allComponentSizes,
//                                          numThreads);
//     std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
// }
//
//
// //=============================================================================
// // Optimized Fused Block-Component Decompression (32-bit + 64-bit)
// //=============================================================================
//
// inline void snappyFusedBlockComponentDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     const std::vector<size_t>& originalBlockSizes,
//     size_t blockStride,
//     int numThreads,
//     uint8_t* finalReconstructed
// ) {
//     const size_t numBlocks = allCompressedBlocks.size();
//     const size_t numComponents = allComponentSizes.size();
//
//     if (numBlocks == 0) return;
//     if (finalReconstructed == nullptr) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: null output pointer"
//         );
//     }
//     if (numThreads <= 0) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: invalid thread count"
//         );
//     }
//     if (originalBlockSizes.size() != numBlocks) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: block-size mismatch"
//         );
//     }
//     if (numComponents == 0) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: no components"
//         );
//     }
//
//     // Build byte-layout metadata once, outside the parallel region.
//     size_t bytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         if (group.empty()) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: empty component"
//             );
//         }
//         bytesPerElement += group.size();
//     }
//
//     if (bytesPerElement != 4 && bytesPerElement != 8) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: only 32-bit and 64-bit layouts are supported"
//         );
//     }
//
//     size_t srcComp[8] = {};
//     size_t srcOffset[8] = {};
//     size_t srcStride[8] = {};
//     bool seen[8] = {
//         false, false, false, false,
//         false, false, false, false
//     };
//
//     for (size_t c = 0; c < numComponents; ++c) {
//         const auto& group = allComponentSizes[c];
//         for (size_t sub = 0; sub < group.size(); ++sub) {
//             const size_t byteIndex = group[sub];
//             if (byteIndex < 1 || byteIndex > bytesPerElement) {
//                 throw std::runtime_error(
//                     "snappyFusedBlockComponentDecompression: invalid byte index"
//                 );
//             }
//             const size_t bytePos = byteIndex - 1;
//             if (seen[bytePos]) {
//                 throw std::runtime_error(
//                     "snappyFusedBlockComponentDecompression: duplicate byte index"
//                 );
//             }
//             seen[bytePos] = true;
//             srcComp[bytePos] = c;
//             srcOffset[bytePos] = sub;
//             srcStride[bytePos] = group.size();
//         }
//     }
//
//     for (size_t i = 0; i < bytesPerElement; ++i) {
//         if (!seen[i]) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: missing byte index"
//             );
//         }
//     }
//
//     for (size_t b = 0; b < numBlocks; ++b) {
//         if (allCompressedBlocks[b].size() != numComponents) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: component-count mismatch"
//             );
//         }
//         if (originalBlockSizes[b] % bytesPerElement != 0) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: block is not aligned to element size"
//             );
//         }
//     }
//
//     // Fastest case: one identity component. No temporary buffer or reconstruction.
//     bool identitySingleComponent =
//         (numComponents == 1 &&
//          allComponentSizes[0].size() == bytesPerElement);
//
//     if (identitySingleComponent) {
//         for (size_t i = 0; i < bytesPerElement; ++i) {
//             if (allComponentSizes[0][i] != i + 1) {
//                 identitySingleComponent = false;
//                 break;
//             }
//         }
//     }
//
//     if (identitySingleComponent) {
//         #pragma omp parallel for schedule(static) num_threads(numThreads)
//         for (long long bLL = 0;
//              bLL < static_cast<long long>(numBlocks);
//              ++bLL)
//         {
//             const size_t b = static_cast<size_t>(bLL);
//             const auto& compressed = allCompressedBlocks[b][0];
//             uint8_t* dst = finalReconstructed + b * blockStride;
//
//             const bool ok = snappy::RawUncompress(
//                 reinterpret_cast<const char*>(compressed.data()),
//                 compressed.size(),
//                 reinterpret_cast<char*>(dst)
//             );
//
//             if (!ok) {
//                 std::cerr << "Snappy decompression failed. block="
//                           << b << " component=0\n";
//                 std::abort();
//             }
//         }
//         return;
//     }
//
//     // Detect common layouts once.
//     bool allSingleton = (numComponents == bytesPerElement);
//     if (allSingleton) {
//         for (size_t c = 0; c < numComponents; ++c) {
//             if (allComponentSizes[c].size() != 1) {
//                 allSingleton = false;
//                 break;
//             }
//         }
//     }
//
//     const bool contiguousPairs32 =
//         bytesPerElement == 4 && numComponents == 2 &&
//         allComponentSizes[0].size() == 2 &&
//         allComponentSizes[1].size() == 2 &&
//         allComponentSizes[0][0] == 1 && allComponentSizes[0][1] == 2 &&
//         allComponentSizes[1][0] == 3 && allComponentSizes[1][1] == 4;
//
//     const bool contiguousPairs64 =
//         bytesPerElement == 8 && numComponents == 4 &&
//         allComponentSizes[0].size() == 2 &&
//         allComponentSizes[1].size() == 2 &&
//         allComponentSizes[2].size() == 2 &&
//         allComponentSizes[3].size() == 2 &&
//         allComponentSizes[0][0] == 1 && allComponentSizes[0][1] == 2 &&
//         allComponentSizes[1][0] == 3 && allComponentSizes[1][1] == 4 &&
//         allComponentSizes[2][0] == 5 && allComponentSizes[2][1] == 6 &&
//         allComponentSizes[3][0] == 7 && allComponentSizes[3][1] == 8;
//
//     // IMPORTANT FOR SNAPPY:
//     // One thread owns one complete block. Components of a block are decompressed
//     // sequentially by that thread and reconstructed immediately. This preserves
//     // cache locality and avoids a second OpenMP region, a global scratch buffer,
//     // dynamic scheduling, and block/component task overhead.
//     #pragma omp parallel num_threads(numThreads)
//     {
//         // Reused by every block handled by this worker.
//         std::vector<std::vector<uint8_t>> componentBuffers(numComponents);
//
//         #pragma omp for schedule(static)
//         for (long long bLL = 0;
//              bLL < static_cast<long long>(numBlocks);
//              ++bLL)
//         {
//             const size_t b = static_cast<size_t>(bLL);
//             const size_t originalBlockSize = originalBlockSizes[b];
//             const size_t numElements = originalBlockSize / bytesPerElement;
//
//             // Decompress every component of this block into thread-local buffers.
//             for (size_t c = 0; c < numComponents; ++c) {
//                 const size_t expectedSize =
//                     numElements * allComponentSizes[c].size();
//
//                 auto& dst = componentBuffers[c];
//                 dst.resize(expectedSize);
//
//                 const auto& compressed = allCompressedBlocks[b][c];
//                 const bool ok = snappy::RawUncompress(
//                     reinterpret_cast<const char*>(compressed.data()),
//                     compressed.size(),
//                     reinterpret_cast<char*>(dst.data())
//                 );
//
//                 if (!ok) {
//                     #pragma omp critical
//                     {
//                         std::cerr << "Snappy decompression failed. block="
//                                   << b << " component=" << c << '\n';
//                     }
//                     std::abort();
//                 }
//             }
//
//             uint8_t* out = finalReconstructed + b * blockStride;
//
//             // -------------------------------------------------------------
//             // 32-bit singleton layout: {1},{2},{3},{4}
//             // SIMD transpose 16 elements at a time.
//             // -------------------------------------------------------------
//             if (bytesPerElement == 4 && allSingleton) {
//                 const uint8_t* q0 = componentBuffers[srcComp[0]].data();
//                 const uint8_t* q1 = componentBuffers[srcComp[1]].data();
//                 const uint8_t* q2 = componentBuffers[srcComp[2]].data();
//                 const uint8_t* q3 = componentBuffers[srcComp[3]].data();
//
//                 size_t n = numElements;
//                 while (n >= 16) {
//                     const __m128i a = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q0));
//                     const __m128i bb = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q1));
//                     const __m128i c = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q2));
//                     const __m128i d = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q3));
//
//                     const __m128i abLo = _mm_unpacklo_epi8(a, bb);
//                     const __m128i abHi = _mm_unpackhi_epi8(a, bb);
//                     const __m128i cdLo = _mm_unpacklo_epi8(c, d);
//                     const __m128i cdHi = _mm_unpackhi_epi8(c, d);
//
//                     const __m128i r0 = _mm_unpacklo_epi16(abLo, cdLo);
//                     const __m128i r1 = _mm_unpackhi_epi16(abLo, cdLo);
//                     const __m128i r2 = _mm_unpacklo_epi16(abHi, cdHi);
//                     const __m128i r3 = _mm_unpackhi_epi16(abHi, cdHi);
//
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 32), r2);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 48), r3);
//
//                     q0 += 16; q1 += 16; q2 += 16; q3 += 16;
//                     out += 64;
//                     n -= 16;
//                 }
//
//                 while (n--) {
//                     out[0] = *q0++;
//                     out[1] = *q1++;
//                     out[2] = *q2++;
//                     out[3] = *q3++;
//                     out += 4;
//                 }
//                 continue;
//             }
//
//             // -------------------------------------------------------------
//             // 64-bit singleton layout: 8 singleton byte streams.
//             // SIMD transpose 16 elements at a time.
//             // -------------------------------------------------------------
//             if (bytesPerElement == 8 && allSingleton) {
//                 const uint8_t* q0 = componentBuffers[srcComp[0]].data();
//                 const uint8_t* q1 = componentBuffers[srcComp[1]].data();
//                 const uint8_t* q2 = componentBuffers[srcComp[2]].data();
//                 const uint8_t* q3 = componentBuffers[srcComp[3]].data();
//                 const uint8_t* q4 = componentBuffers[srcComp[4]].data();
//                 const uint8_t* q5 = componentBuffers[srcComp[5]].data();
//                 const uint8_t* q6 = componentBuffers[srcComp[6]].data();
//                 const uint8_t* q7 = componentBuffers[srcComp[7]].data();
//
//                 size_t n = numElements;
//                 while (n >= 16) {
//                     const __m128i a0 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q0));
//                     const __m128i a1 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q1));
//                     const __m128i a2 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q2));
//                     const __m128i a3 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q3));
//                     const __m128i a4 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q4));
//                     const __m128i a5 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q5));
//                     const __m128i a6 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q6));
//                     const __m128i a7 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q7));
//
//                     const __m128i u01Lo = _mm_unpacklo_epi8(a0, a1);
//                     const __m128i u01Hi = _mm_unpackhi_epi8(a0, a1);
//                     const __m128i u23Lo = _mm_unpacklo_epi8(a2, a3);
//                     const __m128i u23Hi = _mm_unpackhi_epi8(a2, a3);
//                     const __m128i u45Lo = _mm_unpacklo_epi8(a4, a5);
//                     const __m128i u45Hi = _mm_unpackhi_epi8(a4, a5);
//                     const __m128i u67Lo = _mm_unpacklo_epi8(a6, a7);
//                     const __m128i u67Hi = _mm_unpackhi_epi8(a6, a7);
//
//                     const __m128i v0123_0 = _mm_unpacklo_epi16(u01Lo, u23Lo);
//                     const __m128i v0123_1 = _mm_unpackhi_epi16(u01Lo, u23Lo);
//                     const __m128i v0123_2 = _mm_unpacklo_epi16(u01Hi, u23Hi);
//                     const __m128i v0123_3 = _mm_unpackhi_epi16(u01Hi, u23Hi);
//                     const __m128i v4567_0 = _mm_unpacklo_epi16(u45Lo, u67Lo);
//                     const __m128i v4567_1 = _mm_unpackhi_epi16(u45Lo, u67Lo);
//                     const __m128i v4567_2 = _mm_unpacklo_epi16(u45Hi, u67Hi);
//                     const __m128i v4567_3 = _mm_unpackhi_epi16(u45Hi, u67Hi);
//
//                     const __m128i r0 = _mm_unpacklo_epi32(v0123_0, v4567_0);
//                     const __m128i r1 = _mm_unpackhi_epi32(v0123_0, v4567_0);
//                     const __m128i r2 = _mm_unpacklo_epi32(v0123_1, v4567_1);
//                     const __m128i r3 = _mm_unpackhi_epi32(v0123_1, v4567_1);
//                     const __m128i r4 = _mm_unpacklo_epi32(v0123_2, v4567_2);
//                     const __m128i r5 = _mm_unpackhi_epi32(v0123_2, v4567_2);
//                     const __m128i r6 = _mm_unpacklo_epi32(v0123_3, v4567_3);
//                     const __m128i r7 = _mm_unpackhi_epi32(v0123_3, v4567_3);
//
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +   0), r0);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  16), r1);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  32), r2);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  48), r3);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  64), r4);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  80), r5);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  96), r6);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 112), r7);
//
//                     q0 += 16; q1 += 16; q2 += 16; q3 += 16;
//                     q4 += 16; q5 += 16; q6 += 16; q7 += 16;
//                     out += 128;
//                     n -= 16;
//                 }
//
//                 while (n--) {
//                     out[0] = *q0++; out[1] = *q1++;
//                     out[2] = *q2++; out[3] = *q3++;
//                     out[4] = *q4++; out[5] = *q5++;
//                     out[6] = *q6++; out[7] = *q7++;
//                     out += 8;
//                 }
//                 continue;
//             }
//
//             // -------------------------------------------------------------
//             // 32-bit pair layout: {{1,2},{3,4}}
//             // Interleave 16-bit lanes with SSE2.
//             // -------------------------------------------------------------
//             if (contiguousPairs32) {
//                 const uint8_t* q0 = componentBuffers[0].data();
//                 const uint8_t* q1 = componentBuffers[1].data();
//
//                 size_t n = numElements;
//                 while (n >= 8) {
//                     const __m128i a = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q0));
//                     const __m128i bb = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q1));
//
//                     const __m128i r0 = _mm_unpacklo_epi16(a, bb);
//                     const __m128i r1 = _mm_unpackhi_epi16(a, bb);
//
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);
//
//                     q0 += 16;
//                     q1 += 16;
//                     out += 32;
//                     n -= 8;
//                 }
//
//                 while (n--) {
//                     std::memcpy(out + 0, q0, 2);
//                     std::memcpy(out + 2, q1, 2);
//                     q0 += 2;
//                     q1 += 2;
//                     out += 4;
//                 }
//                 continue;
//             }
//
//             // -------------------------------------------------------------
//             // 64-bit pair layout: {{1,2},{3,4},{5,6},{7,8}}
//             // This is the new POI layout. Interleave 16-bit lanes with SSE2.
//             // -------------------------------------------------------------
//             if (contiguousPairs64) {
//                 const uint8_t* q0 = componentBuffers[0].data();
//                 const uint8_t* q1 = componentBuffers[1].data();
//                 const uint8_t* q2 = componentBuffers[2].data();
//                 const uint8_t* q3 = componentBuffers[3].data();
//
//                 size_t n = numElements;
//                 while (n >= 8) {
//                     const __m128i a0 = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q0));
//                     const __m128i a1 = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q1));
//                     const __m128i a2 = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q2));
//                     const __m128i a3 = _mm_loadu_si128(
//                         reinterpret_cast<const __m128i*>(q3));
//
//                     const __m128i u01Lo = _mm_unpacklo_epi16(a0, a1);
//                     const __m128i u01Hi = _mm_unpackhi_epi16(a0, a1);
//                     const __m128i u23Lo = _mm_unpacklo_epi16(a2, a3);
//                     const __m128i u23Hi = _mm_unpackhi_epi16(a2, a3);
//
//                     const __m128i r0 = _mm_unpacklo_epi32(u01Lo, u23Lo);
//                     const __m128i r1 = _mm_unpackhi_epi32(u01Lo, u23Lo);
//                     const __m128i r2 = _mm_unpacklo_epi32(u01Hi, u23Hi);
//                     const __m128i r3 = _mm_unpackhi_epi32(u01Hi, u23Hi);
//
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 32), r2);
//                     _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 48), r3);
//
//                     q0 += 16;
//                     q1 += 16;
//                     q2 += 16;
//                     q3 += 16;
//                     out += 64;
//                     n -= 8;
//                 }
//
//                 while (n--) {
//                     std::memcpy(out + 0, q0, 2);
//                     std::memcpy(out + 2, q1, 2);
//                     std::memcpy(out + 4, q2, 2);
//                     std::memcpy(out + 6, q3, 2);
//                     q0 += 2; q1 += 2; q2 += 2; q3 += 2;
//                     out += 8;
//                 }
//                 continue;
//             }
//
//             // -------------------------------------------------------------
//             // Generic 32-bit path. Resolve source pointers once and advance
//             // them with pointer increments in the hot loop.
//             // -------------------------------------------------------------
//             if (bytesPerElement == 4) {
//                 const size_t s0 = srcStride[0];
//                 const size_t s1 = srcStride[1];
//                 const size_t s2 = srcStride[2];
//                 const size_t s3 = srcStride[3];
//
//                 const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
//                 const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
//                 const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
//                 const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];
//
//                 for (size_t elem = 0; elem < numElements; ++elem) {
//                     out[0] = *q0;
//                     out[1] = *q1;
//                     out[2] = *q2;
//                     out[3] = *q3;
//                     q0 += s0; q1 += s1; q2 += s2; q3 += s3;
//                     out += 4;
//                 }
//                 continue;
//             }
//
//             // Generic 64-bit path.
//             const size_t s0 = srcStride[0];
//             const size_t s1 = srcStride[1];
//             const size_t s2 = srcStride[2];
//             const size_t s3 = srcStride[3];
//             const size_t s4 = srcStride[4];
//             const size_t s5 = srcStride[5];
//             const size_t s6 = srcStride[6];
//             const size_t s7 = srcStride[7];
//
//             const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
//             const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
//             const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
//             const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];
//             const uint8_t* q4 = componentBuffers[srcComp[4]].data() + srcOffset[4];
//             const uint8_t* q5 = componentBuffers[srcComp[5]].data() + srcOffset[5];
//             const uint8_t* q6 = componentBuffers[srcComp[6]].data() + srcOffset[6];
//             const uint8_t* q7 = componentBuffers[srcComp[7]].data() + srcOffset[7];
//
//             for (size_t elem = 0; elem < numElements; ++elem) {
//                 out[0] = *q0; out[1] = *q1;
//                 out[2] = *q2; out[3] = *q3;
//                 out[4] = *q4; out[5] = *q5;
//                 out[6] = *q6; out[7] = *q7;
//
//                 q0 += s0; q1 += s1; q2 += s2; q3 += s3;
//                 q4 += s4; q5 += s5; q6 += s6; q7 += s7;
//                 out += 8;
//             }
//         }
//     }
// }
//
// #endif
#ifndef SNAPPY_PARALLEL_H
#define SNAPPY_PARALLEL_H

#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <snappy.h>
#include <chrono>
#include <cstdint>
#include <omp.h>
#include <numeric>
#include <algorithm>
#include <cstring>
#include <cstdlib>
#include <memory>
#include <stdexcept>
#include <immintrin.h>

#include "profiling_info.h"

// Set to 1 (e.g. -DSNAPPY_FUSED_NT_STORES=1) to use non-temporal stores in the
// fused decompression reconstruction. Helps when the output is much larger
// than the last-level cache. Benchmark both settings.
#ifndef SNAPPY_FUSED_NT_STORES
#define SNAPPY_FUSED_NT_STORES 0
#endif

// Global data (defined elsewhere)
extern std::vector<uint8_t> globalByteArray;

//=============================================================================
// Basic Snappy Compression/Decompression
//=============================================================================

inline size_t compressWithSnappy(
    const std::vector<uint8_t>& data,
    std::vector<uint8_t>& compressedData
) {
    size_t maxCompressedSize = snappy::MaxCompressedLength(data.size());
    compressedData.resize(maxCompressedSize);

    size_t compressedSize = 0;
    snappy::RawCompress(reinterpret_cast<const char*>(data.data()),
                        data.size(),
                        reinterpret_cast<char*>(compressedData.data()),
                        &compressedSize);
    compressedData.resize(compressedSize);
    return compressedSize;
}

// Decompress data using Snappy.
inline size_t decompressWithSnappy(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    size_t originalSize
) {
    decompressedData.resize(originalSize);
    bool success = snappy::RawUncompress(reinterpret_cast<const char*>(compressedData.data()),
                                         compressedData.size(),
                                         reinterpret_cast<char*>(decompressedData.data()));
    if (!success) {
        std::cerr << "Snappy decompression error." << std::endl;
        return 0;
    }
    return originalSize;
}

//=============================================================================
// Splitting and Reassembly Functions (Nested Decomposition)
//=============================================================================

inline void splitBytesIntoComponentsNestedsanppy(
    const std::vector<uint8_t>& byteArray,
    std::vector<std::vector<uint8_t>>& outputComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    // Compute total bytes per element from all groups.
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }
    size_t numElements = byteArray.size() / totalBytesPerElement;
    outputComponents.resize(allComponentSizes.size());
    std::vector<uint8_t> temp(byteArray);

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
                // Adjust from 1-based index if necessary.
                size_t idxInElem = groupIndices[sub] - 1;
                size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
                outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
            }
        }
    }
}

inline void reassembleBytesFromComponentsNestedsnappy(
    const std::vector<std::vector<uint8_t>>& inputComponents,
    uint8_t* byteArray,
    size_t byteArraySize,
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

inline size_t snappyCompression(
    const std::vector<uint8_t>& data,
    ProfilingInfo &pi,
    std::vector<uint8_t>& compressedData
) {
    size_t cSize = compressWithSnappy(data, compressedData);
    pi.type = "FullCompression";
    return cSize;
}

inline void snappyDecompression(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    ProfilingInfo &pi
) {
    decompressWithSnappy(compressedData, decompressedData, globalByteArray.size());
}

//=============================================================================
// Helpers for the fused compressor / decompressor
//=============================================================================

namespace snappy_fused_detail {

// Per-thread raw buffer reused across blocks. new uint8_t[n] (no "()") does
// NOT zero memory, unlike std::vector::resize, and it is allocated only once
// per thread instead of once per block / per component.
struct Scratch {
    std::unique_ptr<uint8_t[]> buf;
    size_t cap = 0;
    uint8_t* get(size_t n) {
        if (n > cap) {
            buf.reset(new uint8_t[n]);
            cap = n;
        }
        return buf.get();
    }
};

inline Scratch& gatherScratch() { static thread_local Scratch s; return s; }
inline Scratch& outScratch()    { static thread_local Scratch s; return s; }

// Compress into warm thread-local memory, then copy out only the real bytes.
// Replaces resize(MaxCompressedLength) (a memset of ~1.17x input) + shrink.
inline size_t compressInto(
    const uint8_t* src,
    size_t len,
    std::vector<uint8_t>& out
) {
    uint8_t* tmp = outScratch().get(snappy::MaxCompressedLength(len));
    size_t cs = 0;
    snappy::RawCompress(reinterpret_cast<const char*>(src), len,
                        reinterpret_cast<char*>(tmp), &cs);
    out.assign(tmp, tmp + cs);
    return cs;
}

// Store used by the fused decompression reconstruction loops.
inline void storeOut(uint8_t* p, __m128i v, bool nt) {
#if SNAPPY_FUSED_NT_STORES
    if (nt) {
        _mm_stream_si128(reinterpret_cast<__m128i*>(p), v);
        return;
    }
#else
    (void)nt;
#endif
    _mm_storeu_si128(reinterpret_cast<__m128i*>(p), v);
}

#if defined(__SSSE3__)
inline __m128i ld(const uint8_t* p) {
    return _mm_loadu_si128(reinterpret_cast<const __m128i*>(p));
}
inline void st(uint8_t* p, __m128i v) {
    _mm_storeu_si128(reinterpret_cast<__m128i*>(p), v);
}

// 32-bit {1},{2},{3},{4}: 16 elements per iteration, one read of the input.
inline void split4x1(const uint8_t* src, size_t n, uint8_t* const* d) {
    const __m128i m = _mm_setr_epi8(0,4,8,12, 1,5,9,13, 2,6,10,14, 3,7,11,15);
    size_t i = 0;
    for (; i + 16 <= n; i += 16, src += 64) {
        const __m128i r0 = _mm_shuffle_epi8(ld(src),      m);
        const __m128i r1 = _mm_shuffle_epi8(ld(src + 16), m);
        const __m128i r2 = _mm_shuffle_epi8(ld(src + 32), m);
        const __m128i r3 = _mm_shuffle_epi8(ld(src + 48), m);
        const __m128i t0 = _mm_unpacklo_epi32(r0, r1);
        const __m128i t1 = _mm_unpackhi_epi32(r0, r1);
        const __m128i t2 = _mm_unpacklo_epi32(r2, r3);
        const __m128i t3 = _mm_unpackhi_epi32(r2, r3);
        st(d[0] + i, _mm_unpacklo_epi64(t0, t2));
        st(d[1] + i, _mm_unpackhi_epi64(t0, t2));
        st(d[2] + i, _mm_unpacklo_epi64(t1, t3));
        st(d[3] + i, _mm_unpackhi_epi64(t1, t3));
    }
    for (; i < n; ++i, src += 4) {
        d[0][i] = src[0];
        d[1][i] = src[1];
        d[2][i] = src[2];
        d[3][i] = src[3];
    }
}

// 64-bit 8 singleton streams: 16 elements per iteration.
inline void split8x1(const uint8_t* src, size_t n, uint8_t* const* d) {
    const __m128i m = _mm_setr_epi8(0,8, 1,9, 2,10, 3,11, 4,12, 5,13, 6,14, 7,15);
    size_t i = 0;
    for (; i + 16 <= n; i += 16, src += 128) {
        __m128i r[8];
        for (int j = 0; j < 8; ++j) {
            r[j] = _mm_shuffle_epi8(ld(src + 16 * j), m);
        }
        const __m128i a0 = _mm_unpacklo_epi16(r[0], r[1]);
        const __m128i a1 = _mm_unpackhi_epi16(r[0], r[1]);
        const __m128i a2 = _mm_unpacklo_epi16(r[2], r[3]);
        const __m128i a3 = _mm_unpackhi_epi16(r[2], r[3]);
        const __m128i a4 = _mm_unpacklo_epi16(r[4], r[5]);
        const __m128i a5 = _mm_unpackhi_epi16(r[4], r[5]);
        const __m128i a6 = _mm_unpacklo_epi16(r[6], r[7]);
        const __m128i a7 = _mm_unpackhi_epi16(r[6], r[7]);

        const __m128i b0 = _mm_unpacklo_epi32(a0, a2);
        const __m128i b1 = _mm_unpackhi_epi32(a0, a2);
        const __m128i b2 = _mm_unpacklo_epi32(a1, a3);
        const __m128i b3 = _mm_unpackhi_epi32(a1, a3);
        const __m128i b4 = _mm_unpacklo_epi32(a4, a6);
        const __m128i b5 = _mm_unpackhi_epi32(a4, a6);
        const __m128i b6 = _mm_unpacklo_epi32(a5, a7);
        const __m128i b7 = _mm_unpackhi_epi32(a5, a7);

        st(d[0] + i, _mm_unpacklo_epi64(b0, b4));
        st(d[1] + i, _mm_unpackhi_epi64(b0, b4));
        st(d[2] + i, _mm_unpacklo_epi64(b1, b5));
        st(d[3] + i, _mm_unpackhi_epi64(b1, b5));
        st(d[4] + i, _mm_unpacklo_epi64(b2, b6));
        st(d[5] + i, _mm_unpackhi_epi64(b2, b6));
        st(d[6] + i, _mm_unpacklo_epi64(b3, b7));
        st(d[7] + i, _mm_unpackhi_epi64(b3, b7));
    }
    for (; i < n; ++i, src += 8) {
        for (int k = 0; k < 8; ++k) d[k][i] = src[k];
    }
}

// 32-bit {{1,2},{3,4}}: 8 elements per iteration.
inline void split4x2(const uint8_t* src, size_t n, uint8_t* const* d) {
    const __m128i m = _mm_setr_epi8(0,1,4,5,8,9,12,13, 2,3,6,7,10,11,14,15);
    size_t i = 0;
    for (; i + 8 <= n; i += 8, src += 32) {
        const __m128i x0 = _mm_shuffle_epi8(ld(src),      m);
        const __m128i x1 = _mm_shuffle_epi8(ld(src + 16), m);
        st(d[0] + 2 * i, _mm_unpacklo_epi64(x0, x1));
        st(d[1] + 2 * i, _mm_unpackhi_epi64(x0, x1));
    }
    for (; i < n; ++i, src += 4) {
        std::memcpy(d[0] + 2 * i, src,     2);
        std::memcpy(d[1] + 2 * i, src + 2, 2);
    }
}

// 64-bit {{1,2},{3,4},{5,6},{7,8}}: 8 elements per iteration.
inline void split8x2(const uint8_t* src, size_t n, uint8_t* const* d) {
    const __m128i m = _mm_setr_epi8(0,1,8,9, 2,3,10,11, 4,5,12,13, 6,7,14,15);
    size_t i = 0;
    for (; i + 8 <= n; i += 8, src += 64) {
        const __m128i x0 = _mm_shuffle_epi8(ld(src),      m);
        const __m128i x1 = _mm_shuffle_epi8(ld(src + 16), m);
        const __m128i x2 = _mm_shuffle_epi8(ld(src + 32), m);
        const __m128i x3 = _mm_shuffle_epi8(ld(src + 48), m);
        const __m128i t0 = _mm_unpacklo_epi32(x0, x1);
        const __m128i t1 = _mm_unpackhi_epi32(x0, x1);
        const __m128i t2 = _mm_unpacklo_epi32(x2, x3);
        const __m128i t3 = _mm_unpackhi_epi32(x2, x3);
        st(d[0] + 2 * i, _mm_unpacklo_epi64(t0, t2));
        st(d[1] + 2 * i, _mm_unpackhi_epi64(t0, t2));
        st(d[2] + 2 * i, _mm_unpacklo_epi64(t1, t3));
        st(d[3] + 2 * i, _mm_unpackhi_epi64(t1, t3));
    }
    for (; i < n; ++i, src += 8) {
        for (int p = 0; p < 4; ++p) std::memcpy(d[p] + 2 * i, src + 2 * p, 2);
    }
}
#endif // __SSSE3__

} // namespace snappy_fused_detail

//=============================================================================
// Decomposed Compression/Decompression
//=============================================================================

// Fused Snappy Decomposed Parallel Compression
inline size_t snappyFusedDecomposedParallel(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    // IMPORTANT:
    // The caller already parallelizes across blocks. Do NOT create another
    // OpenMP region here. This function processes ONE block on the calling
    // thread:
    //
    //      single-pass SIMD split of all clusters -> Snappy compress each
    //
    // The split streams stay hot in L1/L2 while they are compressed.
    using namespace snappy_fused_detail;
    (void)numThreads;

    const size_t numComponents = allComponentSizes.size();
    compressedComponents.resize(numComponents);  // keeps capacity if reused

    if (data == nullptr || dataSize == 0 || numComponents == 0) {
        if (!omp_in_parallel()) {
            pi.split_time = 0.0;
            pi.compress_time = 0.0;
            pi.total_time_compressed = 0.0;
        }
        return 0;
    }

    size_t bpe = 0;
    for (const auto& g : allComponentSizes) bpe += g.size();
    if (bpe == 0) {
        if (!omp_in_parallel()) {
            pi.split_time = 0.0;
            pi.compress_time = 0.0;
            pi.total_time_compressed = 0.0;
        }
        return 0;
    }

    const size_t numElements = dataSize / bpe;
    const size_t usable = numElements * bpe;

    // The fused benchmark calls this from an outer block-parallel region with
    // one shared ProfilingInfo. Only publish local timings when called outside
    // a parallel region to avoid a data race.
    const bool publish = !omp_in_parallel();
    const double t0 = omp_get_wtime();

    // ------------------------------------------------------------
    // Identity layout: nothing to split, compress straight from input.
    // ------------------------------------------------------------
    bool identity = (numComponents == 1);
    for (size_t i = 0; identity && i < bpe; ++i) {
        identity = (allComponentSizes[0][i] == i + 1);
    }
    if (identity) {
        const size_t cs = compressInto(data, usable, compressedComponents[0]);
        if (publish) {
            const double t1 = omp_get_wtime();
            pi.split_time = 0.0;
            pi.compress_time = t1 - t0;
            pi.total_time_compressed = t1 - t0;
        }
        return cs;
    }

    // ------------------------------------------------------------
    // Scratch layout: component c lives at
    //     scratch[compOff[c] .. compOff[c] + numElements * |g_c|)
    // ------------------------------------------------------------
    uint8_t* scratch = gatherScratch().get(usable);
    std::vector<size_t> compOff(numComponents);
    for (size_t c = 0, off = 0; c < numComponents; ++c) {
        compOff[c] = off;
        off += numElements * allComponentSizes[c].size();
    }

    // dst[k] / stride[k]: where byte k of every element goes.
    std::vector<uint8_t*> dst(bpe);
    std::vector<size_t> stride(bpe);
    bool allSingleton = (numComponents == bpe);
    for (size_t c = 0; c < numComponents; ++c) {
        const auto& g = allComponentSizes[c];
        if (g.size() != 1) allSingleton = false;
        for (size_t sub = 0; sub < g.size(); ++sub) {
            dst[g[sub] - 1] = scratch + compOff[c] + sub;
            stride[g[sub] - 1] = g.size();
        }
    }

    auto isPairs = [&](size_t pairs) {
        if (bpe != 2 * pairs || numComponents != pairs) return false;
        for (size_t c = 0; c < pairs; ++c) {
            const auto& g = allComponentSizes[c];
            if (g.size() != 2 || g[0] != 2 * c + 1 || g[1] != 2 * c + 2) return false;
        }
        return true;
    };

    // ------------------------------------------------------------
    // Split the whole block in ONE pass over the input.
    // ------------------------------------------------------------
    bool done = false;
#if defined(__SSSE3__)
    if (allSingleton && bpe == 4) {
        split4x1(data, numElements, dst.data());
        done = true;
    } else if (allSingleton && bpe == 8) {
        split8x1(data, numElements, dst.data());
        done = true;
    } else if (isPairs(2)) {
        uint8_t* p[2] = {dst[0], dst[2]};
        split4x2(data, numElements, p);
        done = true;
    } else if (isPairs(4)) {
        uint8_t* p[4] = {dst[0], dst[2], dst[4], dst[6]};
        split8x2(data, numElements, p);
        done = true;
    }
#else
    (void)allSingleton;
    (void)isPairs;
#endif
    if (!done) {
        // Generic layout: still a single pass over the input.
        for (size_t e = 0; e < numElements; ++e) {
            const uint8_t* s = data + e * bpe;
            for (size_t k = 0; k < bpe; ++k) {
                *dst[k] = s[k];
                dst[k] += stride[k];
            }
        }
    }

    const double t1 = omp_get_wtime();

    // ------------------------------------------------------------
    // Compress each component from the hot scratch buffer.
    // ------------------------------------------------------------
    size_t totalCompressedSize = 0;
    for (size_t c = 0; c < numComponents; ++c) {
        totalCompressedSize += compressInto(
            scratch + compOff[c],
            numElements * allComponentSizes[c].size(),
            compressedComponents[c]);
    }

    if (publish) {
        const double t2 = omp_get_wtime();
        pi.split_time = t1 - t0;
        pi.compress_time = t2 - t1;
        pi.total_time_compressed = t2 - t0;
    }

    return totalCompressedSize;
}

// Parallel Decompression with Decomposition using Snappy.

inline void snappyDecomposedParallelDecompression(
    const std::vector<std::vector<uint8_t>>& compressedComponents,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,    // original block size before compression
    uint8_t* finalReconstructed  // preallocated destination buffer
) {
    auto startAll = std::chrono::high_resolution_clock::now();

    // Determine total bytes per element.
    size_t totalBytesPerElement = 0;
    for (const auto &group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }
    size_t numElements = originalBlockSize / totalBytesPerElement;

    omp_set_num_threads(numThreads);
#pragma omp parallel for
    for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
        std::vector<uint8_t> temp(numElements * allComponentSizes[i].size());
        decompressWithSnappy(compressedComponents[i], temp, temp.size());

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
// Decomposed Then Chunked Parallel Compression/Decompression
//=============================================================================

inline size_t snappyDecomposedThenChunkedParallelCompression(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t chunkBlockSize  // desired chunk size for each component
) {
    // 1) Decompose the full data into its components.
    std::vector<uint8_t> inputData(data, data + dataSize);
    std::vector<std::vector<uint8_t>> decomposedComponents;
    splitBytesIntoComponentsNestedsanppy(inputData, decomposedComponents, allComponentSizes, numThreads);

    // 2) For each component, divide its data into chunks and compress each chunk.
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
            size_t cSize = compressWithSnappy(chunkData, compBlock);
            compCompressed[chunk] = compBlock;
            #pragma omp atomic
            totalCompressedSize += cSize;
        }
        compressedBlocks[compIdx] = compCompressed;
    }
    double overallEnd = omp_get_wtime();
    pi.total_time_compressed = overallEnd - overallStart;
    return totalCompressedSize;
}

// Decomposed then Chunked Parallel Decompression using Snappy.
inline void snappyDecomposedThenChunkedParallelDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,
    size_t chunkBlockSize,
    uint8_t* finalReconstructed
) {
    // Determine per-element size.
    size_t totalBytesPerElement = 0;
    for (const auto &group : allComponentSizes)
        totalBytesPerElement += group.size();
    size_t numElements = originalBlockSize / totalBytesPerElement;

    // For each component, decompress each chunk sequentially.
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
            decompressWithSnappy(chunkCompressed, chunkDecompressed, originalChunkSize);
            std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
                      compDecompressed.begin() + offset);
            offset += originalChunkSize;
        }
        decompressedComponents[compIdx] = compDecompressed;
    }
    double overallEnd = omp_get_wtime();
    pi.total_time_decompressed = overallEnd - overallStart;

    // Reassemble the full data from the decomposed components.
    std::vector<uint8_t> reassembled(originalBlockSize, 0);
    reassembleBytesFromComponentsNestedsnappy(decompressedComponents,
                                         reassembled.data(),
                                         originalBlockSize,
                                         allComponentSizes,
                                         numThreads);
    std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
}


//=============================================================================
// Optimized Fused Block-Component Decompression (32-bit + 64-bit)
//=============================================================================

//=============================================================================
// Fused Block-Component Decompression
// MIXED VERSION: previous decompression implementation retained for better DT.
// Compression above remains the newer optimized implementation for better CT.
//=============================================================================
inline void snappyFusedBlockComponentDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    const std::vector<size_t>& originalBlockSizes,
    size_t blockStride,
    int numThreads,
    uint8_t* finalReconstructed
) {
    const size_t numBlocks = allCompressedBlocks.size();
    const size_t numComponents = allComponentSizes.size();

    if (numBlocks == 0) return;
    if (finalReconstructed == nullptr) {
        throw std::runtime_error(
            "snappyFusedBlockComponentDecompression: null output pointer"
        );
    }
    if (numThreads <= 0) {
        throw std::runtime_error(
            "snappyFusedBlockComponentDecompression: invalid thread count"
        );
    }
    if (originalBlockSizes.size() != numBlocks) {
        throw std::runtime_error(
            "snappyFusedBlockComponentDecompression: block-size mismatch"
        );
    }
    if (numComponents == 0) {
        throw std::runtime_error(
            "snappyFusedBlockComponentDecompression: no components"
        );
    }

    // Build byte-layout metadata once, outside the parallel region.
    size_t bytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        if (group.empty()) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: empty component"
            );
        }
        bytesPerElement += group.size();
    }

    if (bytesPerElement != 4 && bytesPerElement != 8) {
        throw std::runtime_error(
            "snappyFusedBlockComponentDecompression: only 32-bit and 64-bit layouts are supported"
        );
    }

    size_t srcComp[8] = {};
    size_t srcOffset[8] = {};
    size_t srcStride[8] = {};
    bool seen[8] = {
        false, false, false, false,
        false, false, false, false
    };

    for (size_t c = 0; c < numComponents; ++c) {
        const auto& group = allComponentSizes[c];
        for (size_t sub = 0; sub < group.size(); ++sub) {
            const size_t byteIndex = group[sub];
            if (byteIndex < 1 || byteIndex > bytesPerElement) {
                throw std::runtime_error(
                    "snappyFusedBlockComponentDecompression: invalid byte index"
                );
            }
            const size_t bytePos = byteIndex - 1;
            if (seen[bytePos]) {
                throw std::runtime_error(
                    "snappyFusedBlockComponentDecompression: duplicate byte index"
                );
            }
            seen[bytePos] = true;
            srcComp[bytePos] = c;
            srcOffset[bytePos] = sub;
            srcStride[bytePos] = group.size();
        }
    }

    for (size_t i = 0; i < bytesPerElement; ++i) {
        if (!seen[i]) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: missing byte index"
            );
        }
    }

    for (size_t b = 0; b < numBlocks; ++b) {
        if (allCompressedBlocks[b].size() != numComponents) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: component-count mismatch"
            );
        }
        if (originalBlockSizes[b] % bytesPerElement != 0) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: block is not aligned to element size"
            );
        }
    }

    // Fastest case: one identity component. No temporary buffer or reconstruction.
    bool identitySingleComponent =
        (numComponents == 1 &&
         allComponentSizes[0].size() == bytesPerElement);

    if (identitySingleComponent) {
        for (size_t i = 0; i < bytesPerElement; ++i) {
            if (allComponentSizes[0][i] != i + 1) {
                identitySingleComponent = false;
                break;
            }
        }
    }

    if (identitySingleComponent) {
        #pragma omp parallel for schedule(static) num_threads(numThreads)
        for (long long bLL = 0;
             bLL < static_cast<long long>(numBlocks);
             ++bLL)
        {
            const size_t b = static_cast<size_t>(bLL);
            const auto& compressed = allCompressedBlocks[b][0];
            uint8_t* dst = finalReconstructed + b * blockStride;

            const bool ok = snappy::RawUncompress(
                reinterpret_cast<const char*>(compressed.data()),
                compressed.size(),
                reinterpret_cast<char*>(dst)
            );

            if (!ok) {
                std::cerr << "Snappy decompression failed. block="
                          << b << " component=0\n";
                std::abort();
            }
        }
        return;
    }

    // Detect common layouts once.
    bool allSingleton = (numComponents == bytesPerElement);
    if (allSingleton) {
        for (size_t c = 0; c < numComponents; ++c) {
            if (allComponentSizes[c].size() != 1) {
                allSingleton = false;
                break;
            }
        }
    }

    const bool contiguousPairs32 =
        bytesPerElement == 4 && numComponents == 2 &&
        allComponentSizes[0].size() == 2 &&
        allComponentSizes[1].size() == 2 &&
        allComponentSizes[0][0] == 1 && allComponentSizes[0][1] == 2 &&
        allComponentSizes[1][0] == 3 && allComponentSizes[1][1] == 4;

    const bool contiguousPairs64 =
        bytesPerElement == 8 && numComponents == 4 &&
        allComponentSizes[0].size() == 2 &&
        allComponentSizes[1].size() == 2 &&
        allComponentSizes[2].size() == 2 &&
        allComponentSizes[3].size() == 2 &&
        allComponentSizes[0][0] == 1 && allComponentSizes[0][1] == 2 &&
        allComponentSizes[1][0] == 3 && allComponentSizes[1][1] == 4 &&
        allComponentSizes[2][0] == 5 && allComponentSizes[2][1] == 6 &&
        allComponentSizes[3][0] == 7 && allComponentSizes[3][1] == 8;

    // IMPORTANT FOR SNAPPY:
    // One thread owns one complete block. Components of a block are decompressed
    // sequentially by that thread and reconstructed immediately. This preserves
    // cache locality and avoids a second OpenMP region, a global scratch buffer,
    // dynamic scheduling, and block/component task overhead.
    #pragma omp parallel num_threads(numThreads)
    {
        // Reused by every block handled by this worker.
        std::vector<std::vector<uint8_t>> componentBuffers(numComponents);

        #pragma omp for schedule(static)
        for (long long bLL = 0;
             bLL < static_cast<long long>(numBlocks);
             ++bLL)
        {
            const size_t b = static_cast<size_t>(bLL);
            const size_t originalBlockSize = originalBlockSizes[b];
            const size_t numElements = originalBlockSize / bytesPerElement;

            // Decompress every component of this block into thread-local buffers.
            for (size_t c = 0; c < numComponents; ++c) {
                const size_t expectedSize =
                    numElements * allComponentSizes[c].size();

                auto& dst = componentBuffers[c];
                dst.resize(expectedSize);

                const auto& compressed = allCompressedBlocks[b][c];
                const bool ok = snappy::RawUncompress(
                    reinterpret_cast<const char*>(compressed.data()),
                    compressed.size(),
                    reinterpret_cast<char*>(dst.data())
                );

                if (!ok) {
                    #pragma omp critical
                    {
                        std::cerr << "Snappy decompression failed. block="
                                  << b << " component=" << c << '\n';
                    }
                    std::abort();
                }
            }

            uint8_t* out = finalReconstructed + b * blockStride;

            // -------------------------------------------------------------
            // 32-bit singleton layout: {1},{2},{3},{4}
            // SIMD transpose 16 elements at a time.
            // -------------------------------------------------------------
            if (bytesPerElement == 4 && allSingleton) {
                const uint8_t* q0 = componentBuffers[srcComp[0]].data();
                const uint8_t* q1 = componentBuffers[srcComp[1]].data();
                const uint8_t* q2 = componentBuffers[srcComp[2]].data();
                const uint8_t* q3 = componentBuffers[srcComp[3]].data();

                size_t n = numElements;
                while (n >= 16) {
                    const __m128i a = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q0));
                    const __m128i bb = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q1));
                    const __m128i c = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q2));
                    const __m128i d = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q3));

                    const __m128i abLo = _mm_unpacklo_epi8(a, bb);
                    const __m128i abHi = _mm_unpackhi_epi8(a, bb);
                    const __m128i cdLo = _mm_unpacklo_epi8(c, d);
                    const __m128i cdHi = _mm_unpackhi_epi8(c, d);

                    const __m128i r0 = _mm_unpacklo_epi16(abLo, cdLo);
                    const __m128i r1 = _mm_unpackhi_epi16(abLo, cdLo);
                    const __m128i r2 = _mm_unpacklo_epi16(abHi, cdHi);
                    const __m128i r3 = _mm_unpackhi_epi16(abHi, cdHi);

                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 32), r2);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 48), r3);

                    q0 += 16; q1 += 16; q2 += 16; q3 += 16;
                    out += 64;
                    n -= 16;
                }

                while (n--) {
                    out[0] = *q0++;
                    out[1] = *q1++;
                    out[2] = *q2++;
                    out[3] = *q3++;
                    out += 4;
                }
                continue;
            }

            // -------------------------------------------------------------
            // 64-bit singleton layout: 8 singleton byte streams.
            // SIMD transpose 16 elements at a time.
            // -------------------------------------------------------------
            if (bytesPerElement == 8 && allSingleton) {
                const uint8_t* q0 = componentBuffers[srcComp[0]].data();
                const uint8_t* q1 = componentBuffers[srcComp[1]].data();
                const uint8_t* q2 = componentBuffers[srcComp[2]].data();
                const uint8_t* q3 = componentBuffers[srcComp[3]].data();
                const uint8_t* q4 = componentBuffers[srcComp[4]].data();
                const uint8_t* q5 = componentBuffers[srcComp[5]].data();
                const uint8_t* q6 = componentBuffers[srcComp[6]].data();
                const uint8_t* q7 = componentBuffers[srcComp[7]].data();

                size_t n = numElements;
                while (n >= 16) {
                    const __m128i a0 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q0));
                    const __m128i a1 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q1));
                    const __m128i a2 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q2));
                    const __m128i a3 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q3));
                    const __m128i a4 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q4));
                    const __m128i a5 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q5));
                    const __m128i a6 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q6));
                    const __m128i a7 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q7));

                    const __m128i u01Lo = _mm_unpacklo_epi8(a0, a1);
                    const __m128i u01Hi = _mm_unpackhi_epi8(a0, a1);
                    const __m128i u23Lo = _mm_unpacklo_epi8(a2, a3);
                    const __m128i u23Hi = _mm_unpackhi_epi8(a2, a3);
                    const __m128i u45Lo = _mm_unpacklo_epi8(a4, a5);
                    const __m128i u45Hi = _mm_unpackhi_epi8(a4, a5);
                    const __m128i u67Lo = _mm_unpacklo_epi8(a6, a7);
                    const __m128i u67Hi = _mm_unpackhi_epi8(a6, a7);

                    const __m128i v0123_0 = _mm_unpacklo_epi16(u01Lo, u23Lo);
                    const __m128i v0123_1 = _mm_unpackhi_epi16(u01Lo, u23Lo);
                    const __m128i v0123_2 = _mm_unpacklo_epi16(u01Hi, u23Hi);
                    const __m128i v0123_3 = _mm_unpackhi_epi16(u01Hi, u23Hi);
                    const __m128i v4567_0 = _mm_unpacklo_epi16(u45Lo, u67Lo);
                    const __m128i v4567_1 = _mm_unpackhi_epi16(u45Lo, u67Lo);
                    const __m128i v4567_2 = _mm_unpacklo_epi16(u45Hi, u67Hi);
                    const __m128i v4567_3 = _mm_unpackhi_epi16(u45Hi, u67Hi);

                    const __m128i r0 = _mm_unpacklo_epi32(v0123_0, v4567_0);
                    const __m128i r1 = _mm_unpackhi_epi32(v0123_0, v4567_0);
                    const __m128i r2 = _mm_unpacklo_epi32(v0123_1, v4567_1);
                    const __m128i r3 = _mm_unpackhi_epi32(v0123_1, v4567_1);
                    const __m128i r4 = _mm_unpacklo_epi32(v0123_2, v4567_2);
                    const __m128i r5 = _mm_unpackhi_epi32(v0123_2, v4567_2);
                    const __m128i r6 = _mm_unpacklo_epi32(v0123_3, v4567_3);
                    const __m128i r7 = _mm_unpackhi_epi32(v0123_3, v4567_3);

                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +   0), r0);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  16), r1);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  32), r2);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  48), r3);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  64), r4);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  80), r5);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  96), r6);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 112), r7);

                    q0 += 16; q1 += 16; q2 += 16; q3 += 16;
                    q4 += 16; q5 += 16; q6 += 16; q7 += 16;
                    out += 128;
                    n -= 16;
                }

                while (n--) {
                    out[0] = *q0++; out[1] = *q1++;
                    out[2] = *q2++; out[3] = *q3++;
                    out[4] = *q4++; out[5] = *q5++;
                    out[6] = *q6++; out[7] = *q7++;
                    out += 8;
                }
                continue;
            }

            // -------------------------------------------------------------
            // 32-bit pair layout: {{1,2},{3,4}}
            // Interleave 16-bit lanes with SSE2.
            // -------------------------------------------------------------
            if (contiguousPairs32) {
                const uint8_t* q0 = componentBuffers[0].data();
                const uint8_t* q1 = componentBuffers[1].data();

                size_t n = numElements;
                while (n >= 8) {
                    const __m128i a = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q0));
                    const __m128i bb = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q1));

                    const __m128i r0 = _mm_unpacklo_epi16(a, bb);
                    const __m128i r1 = _mm_unpackhi_epi16(a, bb);

                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);

                    q0 += 16;
                    q1 += 16;
                    out += 32;
                    n -= 8;
                }

                while (n--) {
                    std::memcpy(out + 0, q0, 2);
                    std::memcpy(out + 2, q1, 2);
                    q0 += 2;
                    q1 += 2;
                    out += 4;
                }
                continue;
            }

            // -------------------------------------------------------------
            // 64-bit pair layout: {{1,2},{3,4},{5,6},{7,8}}
            // This is the new POI layout. Interleave 16-bit lanes with SSE2.
            // -------------------------------------------------------------
            if (contiguousPairs64) {
                const uint8_t* q0 = componentBuffers[0].data();
                const uint8_t* q1 = componentBuffers[1].data();
                const uint8_t* q2 = componentBuffers[2].data();
                const uint8_t* q3 = componentBuffers[3].data();

                size_t n = numElements;
                while (n >= 8) {
                    const __m128i a0 = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q0));
                    const __m128i a1 = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q1));
                    const __m128i a2 = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q2));
                    const __m128i a3 = _mm_loadu_si128(
                        reinterpret_cast<const __m128i*>(q3));

                    const __m128i u01Lo = _mm_unpacklo_epi16(a0, a1);
                    const __m128i u01Hi = _mm_unpackhi_epi16(a0, a1);
                    const __m128i u23Lo = _mm_unpacklo_epi16(a2, a3);
                    const __m128i u23Hi = _mm_unpackhi_epi16(a2, a3);

                    const __m128i r0 = _mm_unpacklo_epi32(u01Lo, u23Lo);
                    const __m128i r1 = _mm_unpackhi_epi32(u01Lo, u23Lo);
                    const __m128i r2 = _mm_unpacklo_epi32(u01Hi, u23Hi);
                    const __m128i r3 = _mm_unpackhi_epi32(u01Hi, u23Hi);

                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out +  0), r0);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 16), r1);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 32), r2);
                    _mm_storeu_si128(reinterpret_cast<__m128i*>(out + 48), r3);

                    q0 += 16;
                    q1 += 16;
                    q2 += 16;
                    q3 += 16;
                    out += 64;
                    n -= 8;
                }

                while (n--) {
                    std::memcpy(out + 0, q0, 2);
                    std::memcpy(out + 2, q1, 2);
                    std::memcpy(out + 4, q2, 2);
                    std::memcpy(out + 6, q3, 2);
                    q0 += 2; q1 += 2; q2 += 2; q3 += 2;
                    out += 8;
                }
                continue;
            }

            // -------------------------------------------------------------
            // Generic 32-bit path. Resolve source pointers once and advance
            // them with pointer increments in the hot loop.
            // -------------------------------------------------------------
            if (bytesPerElement == 4) {
                const size_t s0 = srcStride[0];
                const size_t s1 = srcStride[1];
                const size_t s2 = srcStride[2];
                const size_t s3 = srcStride[3];

                const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
                const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
                const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
                const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];

                for (size_t elem = 0; elem < numElements; ++elem) {
                    out[0] = *q0;
                    out[1] = *q1;
                    out[2] = *q2;
                    out[3] = *q3;
                    q0 += s0; q1 += s1; q2 += s2; q3 += s3;
                    out += 4;
                }
                continue;
            }

            // Generic 64-bit path.
            const size_t s0 = srcStride[0];
            const size_t s1 = srcStride[1];
            const size_t s2 = srcStride[2];
            const size_t s3 = srcStride[3];
            const size_t s4 = srcStride[4];
            const size_t s5 = srcStride[5];
            const size_t s6 = srcStride[6];
            const size_t s7 = srcStride[7];

            const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
            const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
            const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
            const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];
            const uint8_t* q4 = componentBuffers[srcComp[4]].data() + srcOffset[4];
            const uint8_t* q5 = componentBuffers[srcComp[5]].data() + srcOffset[5];
            const uint8_t* q6 = componentBuffers[srcComp[6]].data() + srcOffset[6];
            const uint8_t* q7 = componentBuffers[srcComp[7]].data() + srcOffset[7];

            for (size_t elem = 0; elem < numElements; ++elem) {
                out[0] = *q0; out[1] = *q1;
                out[2] = *q2; out[3] = *q3;
                out[4] = *q4; out[5] = *q5;
                out[6] = *q6; out[7] = *q7;

                q0 += s0; q1 += s1; q2 += s2; q3 += s3;
                q4 += s4; q5 += s5; q6 += s6; q7 += s7;
                out += 8;
            }
        }
    }
}

#endif
