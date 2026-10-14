// #ifndef LZ4_PARALLEL_H
// #define LZ4_PARALLEL_H
//
// #include <fstream>
// #include <iostream>
// #include <vector>
// #include <string>
// #include <lz4.h>
// #include <lz4hc.h>
// #include <chrono>
// #include <cstdint>
// #include <omp.h>
// #include <numeric>
// #include <algorithm>
// #include <cstring>
// #include <stdexcept>
//
// #include "profiling_info.h"
//
// extern std::vector<uint8_t> globalByteArray;
//
// //=============================================================================
// // Basic LZ4 Compression/Decompression
// //=============================================================================
// inline size_t compressWithLZ4(
//     const std::vector<uint8_t>& data,
//     std::vector<uint8_t>& compressedData,
//     int compressionLevel = 3
// ) {
//     int maxCompressedSize = LZ4_compressBound(data.size());
//     compressedData.resize(maxCompressedSize);
//
//     int compressedSize;
//     if (compressionLevel > 0) {
//         // Use high-compression mode.
//         compressedSize = LZ4_compress_HC(
//             reinterpret_cast<const char*>(data.data()),
//             reinterpret_cast<char*>(compressedData.data()),
//             data.size(),
//             maxCompressedSize,
//             compressionLevel
//         );
//     } else {
//         // Use fast compression mode.
//         compressedSize = LZ4_compress_default(
//             reinterpret_cast<const char*>(data.data()),
//             reinterpret_cast<char*>(compressedData.data()),
//             data.size(),
//             maxCompressedSize
//         );
//     }
//
//     if (compressedSize <= 0) {
//         std::cerr << "LZ4 compression error." << std::endl;
//         return 0;
//     }
//     compressedData.resize(compressedSize);
//     return compressedSize;
// }
//
// inline size_t decompressWithLZ4(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     size_t originalSize
// ) {
//     decompressedData.resize(originalSize);
//     int decompressedSize = LZ4_decompress_safe(
//         reinterpret_cast<const char*>(compressedData.data()),
//         reinterpret_cast<char*>(decompressedData.data()),
//         compressedData.size(),
//         originalSize
//     );
//     if (decompressedSize < 0) {
//         std::cerr << "LZ4 decompression error." << std::endl;
//         return 0;
//     }
//     return decompressedSize;
// }
//
// //=============================================================================
// // Splitting and Reassembly Functions
// //=============================================================================
// inline void splitBytesIntoComponentsNestedlz4(
//     const std::vector<uint8_t>& byteArray,
//     std::vector<std::vector<uint8_t>>& outputComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes)
//         totalBytesPerElement += group.size();
//
//     size_t numElements = byteArray.size() / totalBytesPerElement;
//     outputComponents.resize(allComponentSizes.size());
//
//     // Make a temporary copy.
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
//                 // Adjust from 1-based index if needed.
//                 size_t idxInElem = groupIndices[sub] - 1;
//                 size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
//                 outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
//             }
//         }
//     }
// }
//
// inline void reassembleBytesFromComponentsNestedlz4(
//     const std::vector<std::vector<uint8_t>>& inputComponents,
//     uint8_t* byteArray,           // destination buffer pointer
//     size_t byteArraySize,         // total size of the destination buffer
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes)
//         totalBytesPerElement += group.size();
//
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
// inline size_t lz4Compression(
//     const std::vector<uint8_t>& data,
//     ProfilingInfo &pi,
//     std::vector<uint8_t>& compressedData
// ) {
//     size_t cSize = compressWithLZ4(data, compressedData, 3);
//     pi.type = "LZ4 Full Compression";
//     return cSize;
// }
//
// inline void lz4Decompression(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     ProfilingInfo &pi
// ) {
//     decompressWithLZ4(compressedData, decompressedData, globalByteArray.size());
// }
//
// //=============================================================================
// // Decomposed Compression/Decompression
// //=============================================================================
// // Fused LZ4 Decomposed Parallel Compression
// inline size_t lz4FusedDecomposedParallel(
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
//     // Compute the number of elements.
//     const size_t numElements = dataSize / totalBytesPerElement;
//     compressedComponents.resize(allComponentSizes.size());
//
//     // Timing vectors.
//     std::vector<double> splitTimes(allComponentSizes.size(), 0.0);
//     std::vector<double> compressTimes(allComponentSizes.size(), 0.0);
//     size_t totalCompressedSize = 0;
//     omp_set_num_threads(numThreads);
//     double overallStart = omp_get_wtime();
//
//     // Parallel over components.
//     #pragma omp parallel
//     {
//         size_t threadCompressedSize = 0;
//         #pragma omp for schedule(static)
//         for (int compIdx = 0; compIdx < static_cast<int>(allComponentSizes.size()); compIdx++) {
//             double localSplitTime = 0.0, localCompTime = 0.0;
//             const auto &groupIndices = allComponentSizes[compIdx];
//             const size_t groupSize = groupIndices.size();
//
//             // Splitting Phase.
//             double t1 = omp_get_wtime();
//             std::vector<uint8_t> componentBuffer(numElements * groupSize);
//             for (size_t elem = 0; elem < numElements; elem++) {
//                 const size_t baseIndex = elem * totalBytesPerElement;
//                 const size_t writePos = elem * groupSize;
//                 for (size_t sub = 0; sub < groupSize; sub++) {
//                     const size_t idxInElem = groupIndices[sub] - 1;
//                     componentBuffer[writePos + sub] = data[baseIndex + idxInElem];
//                 }
//             }
//             double t2 = omp_get_wtime();
//             localSplitTime = t2 - t1;
//
//             // Compression Phase.
//             double t3 = omp_get_wtime();
//             std::vector<uint8_t> compData;
//             size_t cSize = compressWithLZ4(componentBuffer, compData, 3);
//             double t4 = omp_get_wtime();
//             localCompTime = t4 - t3;
//
//             compressedComponents[compIdx] = std::move(compData);
//             threadCompressedSize += cSize;
//
//             splitTimes[compIdx] = localSplitTime;
//             compressTimes[compIdx] = localCompTime;
//         }
//         #pragma omp critical
//         {
//             totalCompressedSize += threadCompressedSize;
//         }
//     }
//
//     double overallEnd = omp_get_wtime();
//     double overallTime = overallEnd - overallStart;
//     double maxSplitTime = 0.0, maxCompressTime = 0.0;
//     for (size_t i = 0; i < allComponentSizes.size(); i++) {
//         if (splitTimes[i] > maxSplitTime)
//             maxSplitTime = splitTimes[i];
//         if (compressTimes[i] > maxCompressTime)
//             maxCompressTime = compressTimes[i];
//     }
//     pi.split_time = maxSplitTime;
//     pi.compress_time = maxCompressTime;
//     pi.total_time_compressed = overallTime;
//
//     return totalCompressedSize;
// }
//
// //////////////////////////////////////////////////
// inline void lz4DecomposedParallelDecompression(
//     const std::vector<std::vector<uint8_t>>& compressedComponents,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,    // Original block size before compression
//     uint8_t* finalReconstructed  // Preallocated destination buffer
// ) {
//     auto startAll = std::chrono::high_resolution_clock::now();
//
//     // Determine total bytes per element.
//     size_t totalBytesPerElement = 0;
//     for (const auto &group : allComponentSizes)
//         totalBytesPerElement += group.size();
//     size_t numElements = originalBlockSize / totalBytesPerElement;
//
//     // Compute expected uncompressed size for each component.
//     std::vector<size_t> chunkSizes;
//     chunkSizes.reserve(allComponentSizes.size());
//     for (const auto &group : allComponentSizes)
//         chunkSizes.push_back(numElements * group.size());
//
//     omp_set_num_threads(numThreads);
// #pragma omp parallel for
//     for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
//         std::vector<uint8_t> temp(chunkSizes[i]);
//         decompressWithLZ4(compressedComponents[i], temp, chunkSizes[i]);
//
//         // Directly interleave decompressed data into the final buffer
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
// //=============================================================================
// // New Functions: Decomposed Then Chunked Parallel Compression/Decompression
// //=============================================================================
// inline size_t lz4DecomposedThenChunkedParallelCompression(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t chunkBlockSize
// ) {
//     // 1. Decompose the full data into its components.
//     std::vector<uint8_t> inputData(data, data + dataSize);
//     std::vector<std::vector<uint8_t>> decomposedComponents;
//     splitBytesIntoComponentsNestedlz4(inputData, decomposedComponents, allComponentSizes, numThreads);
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
//             size_t cSize = compressWithLZ4(chunkData, compBlock, 3);
//             compCompressed[chunk] = compBlock;
// #pragma omp atomic
//             totalCompressedSize += cSize;
//         }
//         compressedBlocks[compIdx] = compCompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_compressed = overallEnd - overallStart;
//     return totalCompressedSize;
// }
//
// inline void lz4DecomposedThenChunkedParallelDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize, // original full data size (before decomposition)
//     size_t chunkBlockSize,    // must match the size used during compression
//     uint8_t* finalReconstructed // pointer to preallocated destination buffer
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
//             decompressWithLZ4(chunkCompressed, chunkDecompressed, originalChunkSize);
//             std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
//                       compDecompressed.begin() + offset);
//             offset += originalChunkSize;
//         }
//         decompressedComponents[compIdx] = compDecompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_decompressed = overallEnd - overallStart;
//
//     // Reassemble the full data.
//     std::vector<uint8_t> reassembled(originalBlockSize, 0);
//     reassembleBytesFromComponentsNestedlz4(decompressedComponents,
//                                          reassembled.data(),
//                                          originalBlockSize,
//                                          allComponentSizes,
//                                          numThreads);
//     std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
// }
//
//
// //=============================================================================
// // Fused Block x Component Decompression
// //=============================================================================
// // Flatten (block, component) into one OpenMP work queue. Each task performs a
// // serial LZ4 decompression for one component and scatters the bytes directly
// // into that block's final output region. This avoids nested OpenMP regions.
// inline void lz4FusedBlockComponentDecompression(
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
//     if (numBlocks == 0 || numComponents == 0 ||
//         finalReconstructed == nullptr || numThreads <= 0) {
//         return;
//     }
//
//     if (originalBlockSizes.size() != numBlocks) {
//         throw std::runtime_error(
//             "lz4FusedBlockComponentDecompression: block-size metadata mismatch");
//     }
//
//     size_t bytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         if (group.empty()) {
//             throw std::runtime_error(
//                 "lz4FusedBlockComponentDecompression: empty component group");
//         }
//         bytesPerElement += group.size();
//     }
//
//     if (bytesPerElement == 0) {
//         throw std::runtime_error(
//             "lz4FusedBlockComponentDecompression: empty component configuration");
//     }
//
//     // Build byte-position -> component mapping once. This makes reconstruction
//     // much cheaper for the common f32/f64 cases.
//     size_t srcComp[8] = {};
//     size_t srcOffset[8] = {};
//     size_t srcStride[8] = {};
//     bool seen[8] = {false, false, false, false, false, false, false, false};
//
//     const bool fast32or64 = (bytesPerElement == 4 || bytesPerElement == 8);
//     if (fast32or64) {
//         for (size_t c = 0; c < numComponents; ++c) {
//             const auto& group = allComponentSizes[c];
//             const size_t groupSize = group.size();
//             for (size_t sub = 0; sub < groupSize; ++sub) {
//                 const size_t byteIndex = group[sub];
//                 if (byteIndex < 1 || byteIndex > bytesPerElement) {
//                     throw std::runtime_error(
//                         "lz4FusedBlockComponentDecompression: invalid byte index");
//                 }
//                 const size_t pos = byteIndex - 1;
//                 if (seen[pos]) {
//                     throw std::runtime_error(
//                         "lz4FusedBlockComponentDecompression: duplicate byte index");
//                 }
//                 seen[pos] = true;
//                 srcComp[pos] = c;
//                 srcOffset[pos] = sub;
//                 srcStride[pos] = groupSize;
//             }
//         }
//         for (size_t i = 0; i < bytesPerElement; ++i) {
//             if (!seen[i]) {
//                 throw std::runtime_error(
//                     "lz4FusedBlockComponentDecompression: missing byte index");
//             }
//         }
//     }
//
//     for (size_t b = 0; b < numBlocks; ++b) {
//         if (allCompressedBlocks[b].size() != numComponents) {
//             throw std::runtime_error(
//                 "lz4FusedBlockComponentDecompression: component-count mismatch");
//         }
//         if (originalBlockSizes[b] % bytesPerElement != 0) {
//             throw std::runtime_error(
//                 "lz4FusedBlockComponentDecompression: block size is not element aligned");
//         }
//         if (b + 1 < numBlocks && originalBlockSizes[b] != blockStride) {
//             throw std::runtime_error(
//                 "lz4FusedBlockComponentDecompression: non-final block size differs from stride");
//         }
//     }
//
//     // Phase 1: flat (block, component) work queue.
//     // No nested OpenMP. Every compressed TDT component is an independent task.
//     std::vector<std::vector<std::vector<uint8_t>>> decompressed(numBlocks);
//     for (size_t b = 0; b < numBlocks; ++b) {
//         decompressed[b].resize(numComponents);
//     }
//
//     const size_t totalTasks = numBlocks * numComponents;
//
//     #pragma omp parallel for schedule(dynamic, 1) num_threads(numThreads)
//     for (long long taskLL = 0;
//          taskLL < static_cast<long long>(totalTasks);
//          ++taskLL) {
//         const size_t task = static_cast<size_t>(taskLL);
//         const size_t block = task / numComponents;
//         const size_t component = task % numComponents;
//
//         const size_t numElements =
//             originalBlockSizes[block] / bytesPerElement;
//         const size_t groupSize = allComponentSizes[component].size();
//         const size_t expectedSize = numElements * groupSize;
//
//         auto& out = decompressed[block][component];
//         out.resize(expectedSize);
//
//         const auto& compressed = allCompressedBlocks[block][component];
//         const int decoded = LZ4_decompress_safe(
//             reinterpret_cast<const char*>(compressed.data()),
//             reinterpret_cast<char*>(out.data()),
//             static_cast<int>(compressed.size()),
//             static_cast<int>(expectedSize));
//
//         if (decoded < 0 || static_cast<size_t>(decoded) != expectedSize) {
//             #pragma omp critical
//             {
//                 std::cerr << "LZ4 decompression failed. block=" << block
//                           << " component=" << component
//                           << " expected=" << expectedSize
//                           << " got=" << decoded << std::endl;
//             }
//             std::abort();
//         }
//     }
//
//     // Phase 2: one writer per block. This avoids races and false sharing in
//     // the reconstructed output while still preserving component-level
//     // decompression parallelism above.
//     #pragma omp parallel for schedule(static) num_threads(numThreads)
//     for (long long bLL = 0;
//          bLL < static_cast<long long>(numBlocks);
//          ++bLL) {
//         const size_t b = static_cast<size_t>(bLL);
//         const size_t numElements = originalBlockSizes[b] / bytesPerElement;
//         uint8_t* blockDst = finalReconstructed + b * blockStride;
//
//         if (bytesPerElement == 4) {
//             const uint8_t* p0 = decompressed[b][srcComp[0]].data();
//             const uint8_t* p1 = decompressed[b][srcComp[1]].data();
//             const uint8_t* p2 = decompressed[b][srcComp[2]].data();
//             const uint8_t* p3 = decompressed[b][srcComp[3]].data();
//             const size_t s0 = srcStride[0], s1 = srcStride[1];
//             const size_t s2 = srcStride[2], s3 = srcStride[3];
//             const size_t o0 = srcOffset[0], o1 = srcOffset[1];
//             const size_t o2 = srcOffset[2], o3 = srcOffset[3];
//
//             for (size_t e = 0; e < numElements; ++e) {
//                 const size_t out = e * 4;
//                 blockDst[out + 0] = p0[e * s0 + o0];
//                 blockDst[out + 1] = p1[e * s1 + o1];
//                 blockDst[out + 2] = p2[e * s2 + o2];
//                 blockDst[out + 3] = p3[e * s3 + o3];
//             }
//         }
//         else if (bytesPerElement == 8) {
//             const uint8_t* p0 = decompressed[b][srcComp[0]].data();
//             const uint8_t* p1 = decompressed[b][srcComp[1]].data();
//             const uint8_t* p2 = decompressed[b][srcComp[2]].data();
//             const uint8_t* p3 = decompressed[b][srcComp[3]].data();
//             const uint8_t* p4 = decompressed[b][srcComp[4]].data();
//             const uint8_t* p5 = decompressed[b][srcComp[5]].data();
//             const uint8_t* p6 = decompressed[b][srcComp[6]].data();
//             const uint8_t* p7 = decompressed[b][srcComp[7]].data();
//             const size_t s0 = srcStride[0], s1 = srcStride[1];
//             const size_t s2 = srcStride[2], s3 = srcStride[3];
//             const size_t s4 = srcStride[4], s5 = srcStride[5];
//             const size_t s6 = srcStride[6], s7 = srcStride[7];
//             const size_t o0 = srcOffset[0], o1 = srcOffset[1];
//             const size_t o2 = srcOffset[2], o3 = srcOffset[3];
//             const size_t o4 = srcOffset[4], o5 = srcOffset[5];
//             const size_t o6 = srcOffset[6], o7 = srcOffset[7];
//
//             for (size_t e = 0; e < numElements; ++e) {
//                 const size_t out = e * 8;
//                 blockDst[out + 0] = p0[e * s0 + o0];
//                 blockDst[out + 1] = p1[e * s1 + o1];
//                 blockDst[out + 2] = p2[e * s2 + o2];
//                 blockDst[out + 3] = p3[e * s3 + o3];
//                 blockDst[out + 4] = p4[e * s4 + o4];
//                 blockDst[out + 5] = p5[e * s5 + o5];
//                 blockDst[out + 6] = p6[e * s6 + o6];
//                 blockDst[out + 7] = p7[e * s7 + o7];
//             }
//         }
//         else {
//             for (size_t e = 0; e < numElements; ++e) {
//                 uint8_t* dst = blockDst + e * bytesPerElement;
//                 for (size_t c = 0; c < numComponents; ++c) {
//                     const auto& group = allComponentSizes[c];
//                     const auto& src = decompressed[b][c];
//                     const size_t groupSize = group.size();
//                     const size_t srcBase = e * groupSize;
//                     for (size_t sub = 0; sub < groupSize; ++sub) {
//                         dst[group[sub] - 1] = src[srcBase + sub];
//                     }
//                 }
//             }
//         }
//     }
// }
//
// #endif // LZ4_PARALLEL_H

#ifndef LZ4_PARALLEL_H
#define LZ4_PARALLEL_H

#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <lz4.h>
#include <lz4hc.h>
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

// Compression level used by the fused path. Must match the level used by the
// baselines (compressWithLZ4 default = 3, LZ4 HC) for a fair ratio comparison.
#ifndef LZ4_FUSED_LEVEL
#define LZ4_FUSED_LEVEL 3
#endif

// Set to 1 (e.g. -DLZ4_FUSED_NT_STORES=1) to use non-temporal stores in the
// fused decompression reconstruction. Helps when the output is much larger
// than the last-level cache. Benchmark both settings.
#ifndef LZ4_FUSED_NT_STORES
#define LZ4_FUSED_NT_STORES 0
#endif

extern std::vector<uint8_t> globalByteArray;

//=============================================================================
// Basic LZ4 Compression/Decompression
//=============================================================================
inline size_t compressWithLZ4(
    const std::vector<uint8_t>& data,
    std::vector<uint8_t>& compressedData,
    int compressionLevel = 3
) {
    int maxCompressedSize = LZ4_compressBound(data.size());
    compressedData.resize(maxCompressedSize);

    int compressedSize;
    if (compressionLevel > 0) {
        // Use high-compression mode.
        compressedSize = LZ4_compress_HC(
            reinterpret_cast<const char*>(data.data()),
            reinterpret_cast<char*>(compressedData.data()),
            data.size(),
            maxCompressedSize,
            compressionLevel
        );
    } else {
        // Use fast compression mode.
        compressedSize = LZ4_compress_default(
            reinterpret_cast<const char*>(data.data()),
            reinterpret_cast<char*>(compressedData.data()),
            data.size(),
            maxCompressedSize
        );
    }

    if (compressedSize <= 0) {
        std::cerr << "LZ4 compression error." << std::endl;
        return 0;
    }
    compressedData.resize(compressedSize);
    return compressedSize;
}

inline size_t decompressWithLZ4(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    size_t originalSize
) {
    decompressedData.resize(originalSize);
    int decompressedSize = LZ4_decompress_safe(
        reinterpret_cast<const char*>(compressedData.data()),
        reinterpret_cast<char*>(decompressedData.data()),
        compressedData.size(),
        originalSize
    );
    if (decompressedSize < 0) {
        std::cerr << "LZ4 decompression error." << std::endl;
        return 0;
    }
    return decompressedSize;
}

//=============================================================================
// Splitting and Reassembly Functions
//=============================================================================
inline void splitBytesIntoComponentsNestedlz4(
    const std::vector<uint8_t>& byteArray,
    std::vector<std::vector<uint8_t>>& outputComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes)
        totalBytesPerElement += group.size();

    size_t numElements = byteArray.size() / totalBytesPerElement;
    outputComponents.resize(allComponentSizes.size());

    // Make a temporary copy.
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
                // Adjust from 1-based index if needed.
                size_t idxInElem = groupIndices[sub] - 1;
                size_t globalSrcIdx = elem * totalBytesPerElement + idxInElem;
                outputComponents[compIdx][writePos + sub] = temp[globalSrcIdx];
            }
        }
    }
}

inline void reassembleBytesFromComponentsNestedlz4(
    const std::vector<std::vector<uint8_t>>& inputComponents,
    uint8_t* byteArray,           // destination buffer pointer
    size_t byteArraySize,         // total size of the destination buffer
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;
    for (const auto& group : allComponentSizes)
        totalBytesPerElement += group.size();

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
inline size_t lz4Compression(
    const std::vector<uint8_t>& data,
    ProfilingInfo &pi,
    std::vector<uint8_t>& compressedData
) {
    size_t cSize = compressWithLZ4(data, compressedData, 3);
    pi.type = "LZ4 Full Compression";
    return cSize;
}

inline void lz4Decompression(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    ProfilingInfo &pi
) {
    decompressWithLZ4(compressedData, decompressedData, globalByteArray.size());
}

//=============================================================================
// Helpers for the fused compressor / decompressor
//=============================================================================
namespace lz4_fused_detail {

// Per-thread raw buffer reused across calls. new uint8_t[n] (no "()") does
// NOT zero memory, unlike std::vector::resize.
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

// LZ4_compress_HC() mallocs and zeroes a ~256 KB LZ4_streamHC_t on EVERY call.
// With many small components that dominates CT. Keep one state per thread and
// reset it with LZ4_resetStreamHC_fast (no table memset). Requires LZ4 >= 1.9.0.
struct HCStateDeleter {
    void operator()(LZ4_streamHC_t* p) const { LZ4_freeStreamHC(p); }
};
struct FastStateDeleter {
    void operator()(LZ4_stream_t* p) const { LZ4_freeStream(p); }
};

inline LZ4_streamHC_t* hcState() {
    static thread_local std::unique_ptr<LZ4_streamHC_t, HCStateDeleter> s(LZ4_createStreamHC());
    return s.get();
}
inline LZ4_stream_t* fastState() {
    static thread_local std::unique_ptr<LZ4_stream_t, FastStateDeleter> s(LZ4_createStream());
    return s.get();
}

// Compress one independent LZ4 block (decodable with LZ4_decompress_safe) into
// warm thread-local memory, then copy out only the real bytes.
inline size_t compressInto(
    const uint8_t* src,
    size_t len,
    std::vector<uint8_t>& out,
    int level
) {
    const int bound = LZ4_compressBound(static_cast<int>(len));
    char* tmp = reinterpret_cast<char*>(outScratch().get(static_cast<size_t>(bound)));

    int cs;
    if (level > 0) {
        LZ4_streamHC_t* st = hcState();
        LZ4_resetStreamHC_fast(st, level);  // no dictionary: independent block
        cs = LZ4_compress_HC_continue(
            st, reinterpret_cast<const char*>(src), tmp,
            static_cast<int>(len), bound);
    } else {
        cs = LZ4_compress_fast_extState(
            fastState(), reinterpret_cast<const char*>(src), tmp,
            static_cast<int>(len), bound, 1);
    }

    if (cs <= 0) {
        std::cerr << "LZ4 compression error." << std::endl;
        out.clear();
        return 0;
    }
    const uint8_t* p = reinterpret_cast<const uint8_t*>(tmp);
    out.assign(p, p + cs);
    return static_cast<size_t>(cs);
}

// Store used by the fused decompression reconstruction loops.
inline void storeOut(uint8_t* p, __m128i v, bool nt) {
#if LZ4_FUSED_NT_STORES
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

} // namespace lz4_fused_detail

//=============================================================================
// Decomposed Compression/Decompression
//=============================================================================
// Fused LZ4 Decomposed Parallel Compression.
//
// Two calling modes:
//   * Called from inside an outer block-parallel region (recommended): the
//     block is processed entirely on the calling thread, no nested OpenMP.
//   * Called outside a parallel region: components are compressed in parallel
//     (at most numComponents threads are useful in this mode).
//
// In both modes the block is split into all component streams in ONE SIMD
// pass, and every LZ4 call reuses a per-thread compression state.
inline size_t lz4FusedDecomposedParallel(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    using namespace lz4_fused_detail;
    const int level = LZ4_FUSED_LEVEL;

    const size_t numComponents = allComponentSizes.size();
    compressedComponents.resize(numComponents);  // keeps capacity if reused

    const bool publish = !omp_in_parallel();
    auto publishZero = [&]() {
        if (publish) {
            pi.split_time = 0.0;
            pi.compress_time = 0.0;
            pi.total_time_compressed = 0.0;
        }
    };

    if (data == nullptr || dataSize == 0 || numComponents == 0) {
        publishZero();
        return 0;
    }

    size_t bpe = 0;
    for (const auto& g : allComponentSizes) bpe += g.size();
    if (bpe == 0) {
        publishZero();
        return 0;
    }

    const size_t numElements = dataSize / bpe;
    const size_t usable = numElements * bpe;

    const double t0 = omp_get_wtime();

    // ------------------------------------------------------------
    // Identity layout: nothing to split, compress straight from input.
    // ------------------------------------------------------------
    bool identity = (numComponents == 1);
    for (size_t i = 0; identity && i < bpe; ++i) {
        identity = (allComponentSizes[0][i] == i + 1);
    }
    if (identity) {
        const size_t cs = compressInto(data, usable, compressedComponents[0], level);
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
    // Compress each component.
    // ------------------------------------------------------------
    size_t totalCompressedSize = 0;
    const int compThreads = static_cast<int>(
        std::min<size_t>(numComponents, numThreads > 0 ? static_cast<size_t>(numThreads) : 1));

    if (!publish || compThreads <= 1) {
        // Inside the caller's block-parallel region: stay on this thread.
        for (size_t c = 0; c < numComponents; ++c) {
            totalCompressedSize += compressInto(
                scratch + compOff[c],
                numElements * allComponentSizes[c].size(),
                compressedComponents[c], level);
        }
    } else {
        // Standalone call: compress components in parallel. Each worker uses
        // its own thread-local LZ4 state and output scratch.
        #pragma omp parallel for schedule(dynamic, 1) num_threads(compThreads) \
            reduction(+:totalCompressedSize)
        for (long long cLL = 0; cLL < static_cast<long long>(numComponents); ++cLL) {
            const size_t c = static_cast<size_t>(cLL);
            totalCompressedSize += compressInto(
                scratch + compOff[c],
                numElements * allComponentSizes[c].size(),
                compressedComponents[c], level);
        }
    }

    if (publish) {
        const double t2 = omp_get_wtime();
        pi.split_time = t1 - t0;
        pi.compress_time = t2 - t1;
        pi.total_time_compressed = t2 - t0;
    }

    return totalCompressedSize;
}

//////////////////////////////////////////////////
inline void lz4DecomposedParallelDecompression(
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
    for (const auto &group : allComponentSizes)
        totalBytesPerElement += group.size();
    size_t numElements = originalBlockSize / totalBytesPerElement;

    // Compute expected uncompressed size for each component.
    std::vector<size_t> chunkSizes;
    chunkSizes.reserve(allComponentSizes.size());
    for (const auto &group : allComponentSizes)
        chunkSizes.push_back(numElements * group.size());

    omp_set_num_threads(numThreads);
#pragma omp parallel for
    for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
        std::vector<uint8_t> temp(chunkSizes[i]);
        decompressWithLZ4(compressedComponents[i], temp, chunkSizes[i]);

        // Directly interleave decompressed data into the final buffer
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
// New Functions: Decomposed Then Chunked Parallel Compression/Decompression
//=============================================================================
inline size_t lz4DecomposedThenChunkedParallelCompression(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t chunkBlockSize
) {
    // 1. Decompose the full data into its components.
    std::vector<uint8_t> inputData(data, data + dataSize);
    std::vector<std::vector<uint8_t>> decomposedComponents;
    splitBytesIntoComponentsNestedlz4(inputData, decomposedComponents, allComponentSizes, numThreads);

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
            size_t cSize = compressWithLZ4(chunkData, compBlock, 3);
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

inline void lz4DecomposedThenChunkedParallelDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize, // original full data size (before decomposition)
    size_t chunkBlockSize,    // must match the size used during compression
    uint8_t* finalReconstructed // pointer to preallocated destination buffer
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
            decompressWithLZ4(chunkCompressed, chunkDecompressed, originalChunkSize);
            std::copy(chunkDecompressed.begin(), chunkDecompressed.end(),
                      compDecompressed.begin() + offset);
            offset += originalChunkSize;
        }
        decompressedComponents[compIdx] = compDecompressed;
    }
    double overallEnd = omp_get_wtime();
    pi.total_time_decompressed = overallEnd - overallStart;

    // Reassemble the full data.
    std::vector<uint8_t> reassembled(originalBlockSize, 0);
    reassembleBytesFromComponentsNestedlz4(decompressedComponents,
                                         reassembled.data(),
                                         originalBlockSize,
                                         allComponentSizes,
                                         numThreads);
    std::memcpy(finalReconstructed, reassembled.data(), originalBlockSize);
}


//=============================================================================
// Fused Block x Component Decompression
//=============================================================================
// One thread owns one complete block: it decompresses that block's components
// into reused thread-local buffers (L1/L2 resident) and immediately rebuilds
// the block in the final output with a SIMD transpose. No full-size temporary
// copy of the dataset, no second pass over DRAM, no nested OpenMP.
inline void lz4FusedBlockComponentDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    const std::vector<size_t>& originalBlockSizes,
    size_t blockStride,
    int numThreads,
    uint8_t* finalReconstructed
) {
    using lz4_fused_detail::storeOut;

    const size_t numBlocks = allCompressedBlocks.size();
    const size_t numComponents = allComponentSizes.size();

    if (numBlocks == 0 || numComponents == 0 ||
        finalReconstructed == nullptr || numThreads <= 0) {
        return;
    }

    if (originalBlockSizes.size() != numBlocks) {
        throw std::runtime_error(
            "lz4FusedBlockComponentDecompression: block-size metadata mismatch");
    }

    size_t bytesPerElement = 0;
    for (const auto& group : allComponentSizes) {
        if (group.empty()) {
            throw std::runtime_error(
                "lz4FusedBlockComponentDecompression: empty component group");
        }
        bytesPerElement += group.size();
    }

    if (bytesPerElement == 0) {
        throw std::runtime_error(
            "lz4FusedBlockComponentDecompression: empty component configuration");
    }

    // Build byte-position -> component mapping once (f32/f64 layouts).
    size_t srcComp[8] = {};
    size_t srcOffset[8] = {};
    size_t srcStride[8] = {};
    bool seen[8] = {false, false, false, false, false, false, false, false};

    const bool fast32or64 = (bytesPerElement == 4 || bytesPerElement == 8);
    if (fast32or64) {
        for (size_t c = 0; c < numComponents; ++c) {
            const auto& group = allComponentSizes[c];
            const size_t groupSize = group.size();
            for (size_t sub = 0; sub < groupSize; ++sub) {
                const size_t byteIndex = group[sub];
                if (byteIndex < 1 || byteIndex > bytesPerElement) {
                    throw std::runtime_error(
                        "lz4FusedBlockComponentDecompression: invalid byte index");
                }
                const size_t pos = byteIndex - 1;
                if (seen[pos]) {
                    throw std::runtime_error(
                        "lz4FusedBlockComponentDecompression: duplicate byte index");
                }
                seen[pos] = true;
                srcComp[pos] = c;
                srcOffset[pos] = sub;
                srcStride[pos] = groupSize;
            }
        }
        for (size_t i = 0; i < bytesPerElement; ++i) {
            if (!seen[i]) {
                throw std::runtime_error(
                    "lz4FusedBlockComponentDecompression: missing byte index");
            }
        }
    }

    for (size_t b = 0; b < numBlocks; ++b) {
        if (allCompressedBlocks[b].size() != numComponents) {
            throw std::runtime_error(
                "lz4FusedBlockComponentDecompression: component-count mismatch");
        }
        if (originalBlockSizes[b] % bytesPerElement != 0) {
            throw std::runtime_error(
                "lz4FusedBlockComponentDecompression: block size is not element aligned");
        }
        if (b + 1 < numBlocks && originalBlockSizes[b] != blockStride) {
            throw std::runtime_error(
                "lz4FusedBlockComponentDecompression: non-final block size differs from stride");
        }
    }

    // Fastest case: one identity component. Decode straight into the output.
    bool identitySingleComponent =
        (numComponents == 1 && allComponentSizes[0].size() == bytesPerElement);
    for (size_t i = 0; identitySingleComponent && i < bytesPerElement; ++i) {
        identitySingleComponent = (allComponentSizes[0][i] == i + 1);
    }

    if (identitySingleComponent) {
        #pragma omp parallel for schedule(static) num_threads(numThreads)
        for (long long bLL = 0; bLL < static_cast<long long>(numBlocks); ++bLL) {
            const size_t b = static_cast<size_t>(bLL);
            const auto& compressed = allCompressedBlocks[b][0];
            const int expected = static_cast<int>(originalBlockSizes[b]);
            const int decoded = LZ4_decompress_safe(
                reinterpret_cast<const char*>(compressed.data()),
                reinterpret_cast<char*>(finalReconstructed + b * blockStride),
                static_cast<int>(compressed.size()),
                expected);
            if (decoded != expected) {
                #pragma omp critical
                {
                    std::cerr << "LZ4 decompression failed. block=" << b
                              << " component=0 expected=" << expected
                              << " got=" << decoded << std::endl;
                }
                std::abort();
            }
        }
        return;
    }

    // Detect common layouts once.
    bool allSingleton = (numComponents == bytesPerElement);
    for (size_t c = 0; allSingleton && c < numComponents; ++c) {
        allSingleton = (allComponentSizes[c].size() == 1);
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

    #pragma omp parallel num_threads(numThreads)
    {
        // Reused by every block handled by this worker.
        std::vector<std::vector<uint8_t>> componentBuffers(numComponents);

        #pragma omp for schedule(static)
        for (long long bLL = 0; bLL < static_cast<long long>(numBlocks); ++bLL) {
            const size_t b = static_cast<size_t>(bLL);
            const size_t numElements = originalBlockSizes[b] / bytesPerElement;

            // Decompress every component of this block into thread-local buffers.
            for (size_t c = 0; c < numComponents; ++c) {
                const size_t expectedSize = numElements * allComponentSizes[c].size();
                auto& buf = componentBuffers[c];
                buf.resize(expectedSize);

                const auto& compressed = allCompressedBlocks[b][c];
                const int decoded = LZ4_decompress_safe(
                    reinterpret_cast<const char*>(compressed.data()),
                    reinterpret_cast<char*>(buf.data()),
                    static_cast<int>(compressed.size()),
                    static_cast<int>(expectedSize));

                if (decoded < 0 || static_cast<size_t>(decoded) != expectedSize) {
                    #pragma omp critical
                    {
                        std::cerr << "LZ4 decompression failed. block=" << b
                                  << " component=" << c
                                  << " expected=" << expectedSize
                                  << " got=" << decoded << std::endl;
                    }
                    std::abort();
                }
            }

            uint8_t* out = finalReconstructed + b * blockStride;

            // Non-temporal stores need a 16-byte aligned destination.
            const bool nt = (reinterpret_cast<std::uintptr_t>(out) & 15u) == 0;

            // -------------------------------------------------------------
            // 32-bit singleton layout: SIMD transpose 16 elements at a time.
            // -------------------------------------------------------------
            if (bytesPerElement == 4 && allSingleton) {
                const uint8_t* q0 = componentBuffers[srcComp[0]].data();
                const uint8_t* q1 = componentBuffers[srcComp[1]].data();
                const uint8_t* q2 = componentBuffers[srcComp[2]].data();
                const uint8_t* q3 = componentBuffers[srcComp[3]].data();

                size_t n = numElements;
                while (n >= 16) {
                    const __m128i a  = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q0));
                    const __m128i bb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q1));
                    const __m128i c  = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q2));
                    const __m128i d  = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q3));

                    const __m128i abLo = _mm_unpacklo_epi8(a, bb);
                    const __m128i abHi = _mm_unpackhi_epi8(a, bb);
                    const __m128i cdLo = _mm_unpacklo_epi8(c, d);
                    const __m128i cdHi = _mm_unpackhi_epi8(c, d);

                    storeOut(out +  0, _mm_unpacklo_epi16(abLo, cdLo), nt);
                    storeOut(out + 16, _mm_unpackhi_epi16(abLo, cdLo), nt);
                    storeOut(out + 32, _mm_unpacklo_epi16(abHi, cdHi), nt);
                    storeOut(out + 48, _mm_unpackhi_epi16(abHi, cdHi), nt);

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
            // 64-bit singleton layout: SIMD transpose 16 elements at a time.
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

                    storeOut(out +   0, _mm_unpacklo_epi32(v0123_0, v4567_0), nt);
                    storeOut(out +  16, _mm_unpackhi_epi32(v0123_0, v4567_0), nt);
                    storeOut(out +  32, _mm_unpacklo_epi32(v0123_1, v4567_1), nt);
                    storeOut(out +  48, _mm_unpackhi_epi32(v0123_1, v4567_1), nt);
                    storeOut(out +  64, _mm_unpacklo_epi32(v0123_2, v4567_2), nt);
                    storeOut(out +  80, _mm_unpackhi_epi32(v0123_2, v4567_2), nt);
                    storeOut(out +  96, _mm_unpacklo_epi32(v0123_3, v4567_3), nt);
                    storeOut(out + 112, _mm_unpackhi_epi32(v0123_3, v4567_3), nt);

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
            // -------------------------------------------------------------
            if (contiguousPairs32) {
                const uint8_t* q0 = componentBuffers[0].data();
                const uint8_t* q1 = componentBuffers[1].data();

                size_t n = numElements;
                while (n >= 8) {
                    const __m128i a  = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q0));
                    const __m128i bb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q1));
                    storeOut(out +  0, _mm_unpacklo_epi16(a, bb), nt);
                    storeOut(out + 16, _mm_unpackhi_epi16(a, bb), nt);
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
            // -------------------------------------------------------------
            if (contiguousPairs64) {
                const uint8_t* q0 = componentBuffers[0].data();
                const uint8_t* q1 = componentBuffers[1].data();
                const uint8_t* q2 = componentBuffers[2].data();
                const uint8_t* q3 = componentBuffers[3].data();

                size_t n = numElements;
                while (n >= 8) {
                    const __m128i a0 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q0));
                    const __m128i a1 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q1));
                    const __m128i a2 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q2));
                    const __m128i a3 = _mm_loadu_si128(reinterpret_cast<const __m128i*>(q3));

                    const __m128i u01Lo = _mm_unpacklo_epi16(a0, a1);
                    const __m128i u01Hi = _mm_unpackhi_epi16(a0, a1);
                    const __m128i u23Lo = _mm_unpacklo_epi16(a2, a3);
                    const __m128i u23Hi = _mm_unpackhi_epi16(a2, a3);

                    storeOut(out +  0, _mm_unpacklo_epi32(u01Lo, u23Lo), nt);
                    storeOut(out + 16, _mm_unpackhi_epi32(u01Lo, u23Lo), nt);
                    storeOut(out + 32, _mm_unpacklo_epi32(u01Hi, u23Hi), nt);
                    storeOut(out + 48, _mm_unpackhi_epi32(u01Hi, u23Hi), nt);

                    q0 += 16; q1 += 16; q2 += 16; q3 += 16;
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
            // Generic 32-bit path: pointer increments, no multiplies.
            // -------------------------------------------------------------
            if (bytesPerElement == 4) {
                const size_t s0 = srcStride[0], s1 = srcStride[1];
                const size_t s2 = srcStride[2], s3 = srcStride[3];
                const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
                const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
                const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
                const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];

                for (size_t e = 0; e < numElements; ++e) {
                    out[0] = *q0; out[1] = *q1; out[2] = *q2; out[3] = *q3;
                    q0 += s0; q1 += s1; q2 += s2; q3 += s3;
                    out += 4;
                }
                continue;
            }

            // -------------------------------------------------------------
            // Generic 64-bit path.
            // -------------------------------------------------------------
            if (bytesPerElement == 8) {
                const size_t s0 = srcStride[0], s1 = srcStride[1];
                const size_t s2 = srcStride[2], s3 = srcStride[3];
                const size_t s4 = srcStride[4], s5 = srcStride[5];
                const size_t s6 = srcStride[6], s7 = srcStride[7];
                const uint8_t* q0 = componentBuffers[srcComp[0]].data() + srcOffset[0];
                const uint8_t* q1 = componentBuffers[srcComp[1]].data() + srcOffset[1];
                const uint8_t* q2 = componentBuffers[srcComp[2]].data() + srcOffset[2];
                const uint8_t* q3 = componentBuffers[srcComp[3]].data() + srcOffset[3];
                const uint8_t* q4 = componentBuffers[srcComp[4]].data() + srcOffset[4];
                const uint8_t* q5 = componentBuffers[srcComp[5]].data() + srcOffset[5];
                const uint8_t* q6 = componentBuffers[srcComp[6]].data() + srcOffset[6];
                const uint8_t* q7 = componentBuffers[srcComp[7]].data() + srcOffset[7];

                for (size_t e = 0; e < numElements; ++e) {
                    out[0] = *q0; out[1] = *q1; out[2] = *q2; out[3] = *q3;
                    out[4] = *q4; out[5] = *q5; out[6] = *q6; out[7] = *q7;
                    q0 += s0; q1 += s1; q2 += s2; q3 += s3;
                    q4 += s4; q5 += s5; q6 += s6; q7 += s7;
                    out += 8;
                }
                continue;
            }

            // -------------------------------------------------------------
            // Any other element width.
            // -------------------------------------------------------------
            for (size_t e = 0; e < numElements; ++e) {
                uint8_t* dstElem = out + e * bytesPerElement;
                for (size_t c = 0; c < numComponents; ++c) {
                    const auto& group = allComponentSizes[c];
                    const uint8_t* src = componentBuffers[c].data() + e * group.size();
                    for (size_t sub = 0; sub < group.size(); ++sub) {
                        dstElem[group[sub] - 1] = src[sub];
                    }
                }
            }
        }

#if LZ4_FUSED_NT_STORES
        // Make non-temporal stores visible before the region ends.
        _mm_sfence();
#endif
    }
}

#endif // LZ4_PARALLEL_H
