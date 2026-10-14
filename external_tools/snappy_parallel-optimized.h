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
// #include <stdexcept>
// #include <cstdlib>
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
//
//     snappy::RawCompress(
//         reinterpret_cast<const char*>(data.data()),
//         data.size(),
//         reinterpret_cast<char*>(compressedData.data()),
//         &compressedSize
//     );
//
//     compressedData.resize(compressedSize);
//
//     return compressedSize;
// }
//
// inline size_t decompressWithSnappy(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     size_t originalSize
// ) {
//     decompressedData.resize(originalSize);
//
//     bool success = snappy::RawUncompress(
//         reinterpret_cast<const char*>(compressedData.data()),
//         compressedData.size(),
//         reinterpret_cast<char*>(decompressedData.data())
//     );
//
//     if (!success) {
//         std::cerr << "Snappy decompression error." << std::endl;
//         return 0;
//     }
//
//     return originalSize;
// }
//
// //=============================================================================
// // Splitting and Reassembly Functions
// //=============================================================================
//
// inline void splitBytesIntoComponentsNestedsanppy(
//     const std::vector<uint8_t>& byteArray,
//     std::vector<std::vector<uint8_t>>& outputComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     size_t totalBytesPerElement = 0;
//
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//
//     size_t numElements =
//         byteArray.size() / totalBytesPerElement;
//
//     outputComponents.resize(allComponentSizes.size());
//
//     std::vector<uint8_t> temp(byteArray);
//
//     for (size_t i = 0; i < allComponentSizes.size(); ++i) {
//         outputComponents[i].resize(
//             numElements * allComponentSizes[i].size()
//         );
//     }
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (size_t elem = 0; elem < numElements; ++elem) {
//
//         for (size_t compIdx = 0;
//              compIdx < allComponentSizes.size();
//              ++compIdx)
//         {
//             const auto& groupIndices =
//                 allComponentSizes[compIdx];
//
//             size_t groupSize =
//                 groupIndices.size();
//
//             size_t writePos =
//                 elem * groupSize;
//
//             for (size_t sub = 0;
//                  sub < groupSize;
//                  ++sub)
//             {
//                 size_t idxInElem =
//                     groupIndices[sub] - 1;
//
//                 size_t globalSrcIdx =
//                     elem * totalBytesPerElement +
//                     idxInElem;
//
//                 outputComponents[compIdx][writePos + sub] =
//                     temp[globalSrcIdx];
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
//
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//
//     size_t numElements =
//         byteArraySize / totalBytesPerElement;
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (size_t compIdx = 0;
//          compIdx < inputComponents.size();
//          ++compIdx)
//     {
//         const auto& groupIndices =
//             allComponentSizes[compIdx];
//
//         const auto& componentData =
//             inputComponents[compIdx];
//
//         size_t groupSize =
//             groupIndices.size();
//
//         for (size_t elem = 0;
//              elem < numElements;
//              ++elem)
//         {
//             size_t readPos =
//                 elem * groupSize;
//
//             for (size_t sub = 0;
//                  sub < groupSize;
//                  ++sub)
//             {
//                 size_t idxInElem =
//                     groupIndices[sub] - 1;
//
//                 size_t globalIndex =
//                     elem * totalBytesPerElement +
//                     idxInElem;
//
//                 byteArray[globalIndex] =
//                     componentData[readPos + sub];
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
//     size_t cSize =
//         compressWithSnappy(data, compressedData);
//
//     pi.type = "FullCompression";
//
//     return cSize;
// }
//
// inline void snappyDecompression(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     ProfilingInfo &pi
// ) {
//     (void)pi;
//
//     decompressWithSnappy(
//         compressedData,
//         decompressedData,
//         globalByteArray.size()
//     );
// }
//
// //=============================================================================
// // Decomposed Compression/Decompression
// //=============================================================================
//
// inline size_t snappyFusedDecomposedParallel(
//     const uint8_t* data,
//     size_t dataSize,
//     ProfilingInfo &pi,
//     std::vector<std::vector<uint8_t>>& compressedComponents,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads
// ) {
//     const size_t totalBytesPerElement = [&]() -> size_t {
//         size_t sum = 0;
//
//         for (const auto &group : allComponentSizes) {
//             sum += group.size();
//         }
//
//         return sum;
//     }();
//
//     const size_t numElements =
//         dataSize / totalBytesPerElement;
//
//     compressedComponents.resize(
//         allComponentSizes.size()
//     );
//
//     std::vector<double> splitTimes(
//         allComponentSizes.size(),
//         0.0
//     );
//
//     std::vector<double> compressTimes(
//         allComponentSizes.size(),
//         0.0
//     );
//
//     size_t totalCompressedSize = 0;
//
//     omp_set_num_threads(numThreads);
//
//     double overallStart =
//         omp_get_wtime();
//
//     #pragma omp parallel
//     {
//         size_t threadCompressedSize = 0;
//
//         #pragma omp for schedule(static)
//         for (int compIdx = 0;
//              compIdx <
//                 static_cast<int>(
//                     allComponentSizes.size()
//                 );
//              ++compIdx)
//         {
//             const auto &groupIndices =
//                 allComponentSizes[compIdx];
//
//             const size_t groupSize =
//                 groupIndices.size();
//
//             double t1 =
//                 omp_get_wtime();
//
//             std::vector<uint8_t> componentBuffer(
//                 numElements * groupSize
//             );
//
//             for (size_t elem = 0;
//                  elem < numElements;
//                  ++elem)
//             {
//                 const size_t baseIndex =
//                     elem * totalBytesPerElement;
//
//                 const size_t writePos =
//                     elem * groupSize;
//
//                 for (size_t sub = 0;
//                      sub < groupSize;
//                      ++sub)
//                 {
//                     const size_t idxInElem =
//                         groupIndices[sub] - 1;
//
//                     componentBuffer[
//                         writePos + sub
//                     ] =
//                         data[
//                             baseIndex +
//                             idxInElem
//                         ];
//                 }
//             }
//
//             double t2 =
//                 omp_get_wtime();
//
//             std::vector<uint8_t> compData;
//
//             double t3 =
//                 omp_get_wtime();
//
//             size_t cSize =
//                 compressWithSnappy(
//                     componentBuffer,
//                     compData
//                 );
//
//             double t4 =
//                 omp_get_wtime();
//
//             compressedComponents[compIdx] =
//                 std::move(compData);
//
//             threadCompressedSize +=
//                 cSize;
//
//             splitTimes[compIdx] =
//                 t2 - t1;
//
//             compressTimes[compIdx] =
//                 t4 - t3;
//         }
//
//         #pragma omp critical
//         {
//             totalCompressedSize +=
//                 threadCompressedSize;
//         }
//     }
//
//     double overallEnd =
//         omp_get_wtime();
//
//     double maxSplitTime = 0.0;
//     double maxCompressTime = 0.0;
//
//     for (size_t i = 0;
//          i < allComponentSizes.size();
//          ++i)
//     {
//         maxSplitTime =
//             std::max(
//                 maxSplitTime,
//                 splitTimes[i]
//             );
//
//         maxCompressTime =
//             std::max(
//                 maxCompressTime,
//                 compressTimes[i]
//             );
//     }
//
//     pi.split_time =
//         maxSplitTime;
//
//     pi.compress_time =
//         maxCompressTime;
//
//     pi.total_time_compressed =
//         overallEnd -
//         overallStart;
//
//     return totalCompressedSize;
// }
//
// inline void snappyDecomposedParallelDecompression(
//     const std::vector<std::vector<uint8_t>>& compressedComponents,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,
//     uint8_t* finalReconstructed
// ) {
//     auto startAll =
//         std::chrono::high_resolution_clock::now();
//
//     size_t totalBytesPerElement = 0;
//
//     for (const auto &group : allComponentSizes) {
//         totalBytesPerElement +=
//             group.size();
//     }
//
//     size_t numElements =
//         originalBlockSize /
//         totalBytesPerElement;
//
//     omp_set_num_threads(numThreads);
//
//     #pragma omp parallel for
//     for (int i = 0;
//          i <
//             static_cast<int>(
//                 compressedComponents.size()
//             );
//          ++i)
//     {
//         std::vector<uint8_t> temp(
//             numElements *
//             allComponentSizes[i].size()
//         );
//
//         decompressWithSnappy(
//             compressedComponents[i],
//             temp,
//             temp.size()
//         );
//
//         for (size_t elem = 0;
//              elem < numElements;
//              ++elem)
//         {
//             size_t readPos =
//                 elem *
//                 allComponentSizes[i].size();
//
//             for (size_t sub = 0;
//                  sub <
//                     allComponentSizes[i].size();
//                  ++sub)
//             {
//                 size_t idxInElem =
//                     allComponentSizes[i][sub] - 1;
//
//                 size_t globalIndex =
//                     elem *
//                     totalBytesPerElement +
//                     idxInElem;
//
//                 finalReconstructed[
//                     globalIndex
//                 ] =
//                     temp[
//                         readPos +
//                         sub
//                     ];
//             }
//         }
//     }
//
//     auto endAll =
//         std::chrono::high_resolution_clock::now();
//
//     pi.total_time_decompressed =
//         std::chrono::duration<double>(
//             endAll -
//             startAll
//         ).count();
// }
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
//     size_t chunkBlockSize
// ) {
//     std::vector<uint8_t> inputData(
//         data,
//         data + dataSize
//     );
//
//     std::vector<std::vector<uint8_t>>
//         decomposedComponents;
//
//     splitBytesIntoComponentsNestedsanppy(
//         inputData,
//         decomposedComponents,
//         allComponentSizes,
//         numThreads
//     );
//
//     compressedBlocks.resize(
//         decomposedComponents.size()
//     );
//
//     size_t totalCompressedSize = 0;
//
//     double overallStart =
//         omp_get_wtime();
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (int compIdx = 0;
//          compIdx <
//             static_cast<int>(
//                 decomposedComponents.size()
//             );
//          ++compIdx)
//     {
//         const auto& compData =
//             decomposedComponents[compIdx];
//
//         size_t compDataSize =
//             compData.size();
//
//         size_t numChunks =
//             (
//                 compDataSize +
//                 chunkBlockSize -
//                 1
//             ) /
//             chunkBlockSize;
//
//         std::vector<std::vector<uint8_t>>
//             compCompressed(
//                 numChunks
//             );
//
//         for (size_t chunk = 0;
//              chunk < numChunks;
//              ++chunk)
//         {
//             size_t offset =
//                 chunk *
//                 chunkBlockSize;
//
//             size_t currentBlockSize =
//                 std::min(
//                     chunkBlockSize,
//                     compDataSize -
//                     offset
//                 );
//
//             std::vector<uint8_t>
//                 chunkData(
//                     compData.begin() +
//                         offset,
//                     compData.begin() +
//                         offset +
//                         currentBlockSize
//                 );
//
//             std::vector<uint8_t>
//                 compBlock;
//
//             size_t cSize =
//                 compressWithSnappy(
//                     chunkData,
//                     compBlock
//                 );
//
//             compCompressed[chunk] =
//                 std::move(compBlock);
//
//             #pragma omp atomic
//             totalCompressedSize +=
//                 cSize;
//         }
//
//         compressedBlocks[compIdx] =
//             std::move(compCompressed);
//     }
//
//     double overallEnd =
//         omp_get_wtime();
//
//     pi.total_time_compressed =
//         overallEnd -
//         overallStart;
//
//     return totalCompressedSize;
// }
//
// inline void snappyDecomposedThenChunkedParallelDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,
//     size_t chunkBlockSize,
//     uint8_t* finalReconstructed
// ) {
//     size_t totalBytesPerElement = 0;
//
//     for (const auto &group : allComponentSizes) {
//         totalBytesPerElement +=
//             group.size();
//     }
//
//     size_t numElements =
//         originalBlockSize /
//         totalBytesPerElement;
//
//     std::vector<std::vector<uint8_t>>
//         decompressedComponents(
//             compressedBlocks.size()
//         );
//
//     double overallStart =
//         omp_get_wtime();
//
//     #pragma omp parallel for num_threads(numThreads)
//     for (int compIdx = 0;
//          compIdx <
//             static_cast<int>(
//                 compressedBlocks.size()
//             );
//          ++compIdx)
//     {
//         size_t compElementSize =
//             allComponentSizes[
//                 compIdx
//             ].size();
//
//         size_t expectedCompSize =
//             numElements *
//             compElementSize;
//
//         std::vector<uint8_t>
//             compDecompressed(
//                 expectedCompSize
//             );
//
//         size_t offset = 0;
//
//         for (const auto &chunkCompressed :
//              compressedBlocks[compIdx])
//         {
//             size_t remaining =
//                 expectedCompSize -
//                 offset;
//
//             size_t originalChunkSize =
//                 std::min(
//                     chunkBlockSize,
//                     remaining
//                 );
//
//             std::vector<uint8_t>
//                 chunkDecompressed;
//
//             decompressWithSnappy(
//                 chunkCompressed,
//                 chunkDecompressed,
//                 originalChunkSize
//             );
//
//             std::copy(
//                 chunkDecompressed.begin(),
//                 chunkDecompressed.end(),
//                 compDecompressed.begin() +
//                     offset
//             );
//
//             offset +=
//                 originalChunkSize;
//         }
//
//         decompressedComponents[compIdx] =
//             std::move(compDecompressed);
//     }
//
//     double overallEnd =
//         omp_get_wtime();
//
//     pi.total_time_decompressed =
//         overallEnd -
//         overallStart;
//
//     std::vector<uint8_t>
//         reassembled(
//             originalBlockSize,
//             0
//         );
//
//     reassembleBytesFromComponentsNestedsnappy(
//         decompressedComponents,
//         reassembled.data(),
//         originalBlockSize,
//         allComponentSizes,
//         numThreads
//     );
//
//     std::memcpy(
//         finalReconstructed,
//         reassembled.data(),
//         originalBlockSize
//     );
// }
//
// //=============================================================================
// // Fast Generic Fused Block-Component Decompression
// //
// // 64-bit only.
// //
// // Works with ANY valid partition of byte positions 1..8, including:
// //   { [1 3 4]- [5]- [2]- [6]- [7]- [8] }
// //   { [6]- [7]- [2 3 4]- [1]- [5]- [8] }
// //   { [2 3]- [4]- [8]- [1]- [5]- [7]- [6] }
// //
// // Optimizations:
// //   - Parallelize across blocks.
// //   - One thread owns one output block.
// //   - Reuse decompression buffers per thread.
// //   - Build byte-to-component mapping once.
// //   - No component/sub loops in the hot reconstruction loop.
// //   - Exactly 8 mapped byte loads/stores per 64-bit element.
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
//     const size_t numBlocks =
//         allCompressedBlocks.size();
//
//     const size_t numComponents =
//         allComponentSizes.size();
//
//     if (numBlocks == 0) {
//         return;
//     }
//
//     if (finalReconstructed == nullptr) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: null output pointer"
//         );
//     }
//
//     if (numThreads <= 0) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: invalid thread count"
//         );
//     }
//
//     if (originalBlockSizes.size() != numBlocks) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: block-size mismatch"
//         );
//     }
//
//     if (numComponents == 0) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: no components"
//         );
//     }
//
//     constexpr size_t bytesPerElement = 8;
//
//     // Mapping for each output byte:
//     // which component, position in component, and component stride.
//     size_t srcComp[8] = {};
//     size_t srcOffset[8] = {};
//     size_t srcStride[8] = {};
//
//     bool seen[8] = {
//         false, false, false, false,
//         false, false, false, false
//     };
//
//     size_t totalBytesPerElement = 0;
//
//     for (size_t c = 0;
//          c < numComponents;
//          ++c)
//     {
//         const auto& group =
//             allComponentSizes[c];
//
//         const size_t groupSize =
//             group.size();
//
//         if (groupSize == 0) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: empty component"
//             );
//         }
//
//         totalBytesPerElement +=
//             groupSize;
//
//         for (size_t sub = 0;
//              sub < groupSize;
//              ++sub)
//         {
//             const size_t byteIndex =
//                 group[sub];
//
//             if (byteIndex < 1 ||
//                 byteIndex > bytesPerElement)
//             {
//                 throw std::runtime_error(
//                     "snappyFusedBlockComponentDecompression: invalid byte index"
//                 );
//             }
//
//             const size_t bytePos =
//                 byteIndex - 1;
//
//             if (seen[bytePos]) {
//                 throw std::runtime_error(
//                     "snappyFusedBlockComponentDecompression: duplicate byte index"
//                 );
//             }
//
//             seen[bytePos] =
//                 true;
//
//             srcComp[bytePos] =
//                 c;
//
//             srcOffset[bytePos] =
//                 sub;
//
//             srcStride[bytePos] =
//                 groupSize;
//         }
//     }
//
//     if (totalBytesPerElement != bytesPerElement) {
//         throw std::runtime_error(
//             "snappyFusedBlockComponentDecompression: configuration must cover exactly 8 bytes"
//         );
//     }
//
//     for (size_t i = 0;
//          i < bytesPerElement;
//          ++i)
//     {
//         if (!seen[i]) {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: missing byte index"
//             );
//         }
//     }
//
//     for (size_t b = 0;
//          b < numBlocks;
//          ++b)
//     {
//         if (allCompressedBlocks[b].size() !=
//             numComponents)
//         {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: component-count mismatch"
//             );
//         }
//
//         if (originalBlockSizes[b] %
//             bytesPerElement != 0)
//         {
//             throw std::runtime_error(
//                 "snappyFusedBlockComponentDecompression: block size is not divisible by 8"
//             );
//         }
//     }
//
//     omp_set_num_threads(numThreads);
//
//     #pragma omp parallel
//     {
//         // Reused across block iterations handled by this thread.
//         std::vector<std::vector<uint8_t>>
//             componentBuffers(
//                 numComponents
//             );
//
//         #pragma omp for schedule(static)
//         for (long long bLL = 0;
//              bLL <
//                 static_cast<long long>(
//                     numBlocks
//                 );
//              ++bLL)
//         {
//             const size_t b =
//                 static_cast<size_t>(
//                     bLL
//                 );
//
//             const size_t originalBlockSize =
//                 originalBlockSizes[b];
//
//             const size_t numElements =
//                 originalBlockSize /
//                 bytesPerElement;
//
//             // ---------------------------------------------------------------
//             // Decompress all components for this block.
//             // ---------------------------------------------------------------
//             for (size_t c = 0;
//                  c < numComponents;
//                  ++c)
//             {
//                 const size_t groupSize =
//                     allComponentSizes[c].size();
//
//                 const size_t expectedSize =
//                     numElements *
//                     groupSize;
//
//                 auto& dst =
//                     componentBuffers[c];
//
//                 dst.resize(
//                     expectedSize
//                 );
//
//                 const auto& compressed =
//                     allCompressedBlocks[b][c];
//
//                 const bool ok =
//                     snappy::RawUncompress(
//                         reinterpret_cast<const char*>(
//                             compressed.data()
//                         ),
//                         compressed.size(),
//                         reinterpret_cast<char*>(
//                             dst.data()
//                         )
//                     );
//
//                 if (!ok) {
//                     std::cerr
//                         << "Snappy decompression failed. block="
//                         << b
//                         << " component="
//                         << c
//                         << std::endl;
//
//                     std::abort();
//                 }
//             }
//
//             uint8_t* blockDest =
//                 finalReconstructed +
//                 b * blockStride;
//
//             // Resolve the eight source pointers once per block.
//             const uint8_t* p0 =
//                 componentBuffers[
//                     srcComp[0]
//                 ].data();
//
//             const uint8_t* p1 =
//                 componentBuffers[
//                     srcComp[1]
//                 ].data();
//
//             const uint8_t* p2 =
//                 componentBuffers[
//                     srcComp[2]
//                 ].data();
//
//             const uint8_t* p3 =
//                 componentBuffers[
//                     srcComp[3]
//                 ].data();
//
//             const uint8_t* p4 =
//                 componentBuffers[
//                     srcComp[4]
//                 ].data();
//
//             const uint8_t* p5 =
//                 componentBuffers[
//                     srcComp[5]
//                 ].data();
//
//             const uint8_t* p6 =
//                 componentBuffers[
//                     srcComp[6]
//                 ].data();
//
//             const uint8_t* p7 =
//                 componentBuffers[
//                     srcComp[7]
//                 ].data();
//
//             const size_t s0 = srcStride[0];
//             const size_t s1 = srcStride[1];
//             const size_t s2 = srcStride[2];
//             const size_t s3 = srcStride[3];
//             const size_t s4 = srcStride[4];
//             const size_t s5 = srcStride[5];
//             const size_t s6 = srcStride[6];
//             const size_t s7 = srcStride[7];
//
//             const size_t o0 = srcOffset[0];
//             const size_t o1 = srcOffset[1];
//             const size_t o2 = srcOffset[2];
//             const size_t o3 = srcOffset[3];
//             const size_t o4 = srcOffset[4];
//             const size_t o5 = srcOffset[5];
//             const size_t o6 = srcOffset[6];
//             const size_t o7 = srcOffset[7];
//
//             // ---------------------------------------------------------------
//             // Hot reconstruction loop.
//             //
//             // No loops over components.
//             // No loops over sub-indices.
//             // ---------------------------------------------------------------
//             for (size_t elem = 0;
//                  elem < numElements;
//                  ++elem)
//             {
//                 const size_t out =
//                     elem * bytesPerElement;
//
//                 blockDest[out + 0] =
//                     p0[
//                         elem * s0 +
//                         o0
//                     ];
//
//                 blockDest[out + 1] =
//                     p1[
//                         elem * s1 +
//                         o1
//                     ];
//
//                 blockDest[out + 2] =
//                     p2[
//                         elem * s2 +
//                         o2
//                     ];
//
//                 blockDest[out + 3] =
//                     p3[
//                         elem * s3 +
//                         o3
//                     ];
//
//                 blockDest[out + 4] =
//                     p4[
//                         elem * s4 +
//                         o4
//                     ];
//
//                 blockDest[out + 5] =
//                     p5[
//                         elem * s5 +
//                         o5
//                     ];
//
//                 blockDest[out + 6] =
//                     p6[
//                         elem * s6 +
//                         o6
//                     ];
//
//                 blockDest[out + 7] =
//                     p7[
//                         elem * s7 +
//                         o7
//                     ];
//             }
//         }
//     }
// }
//
// #endif // SNAPPY_PARALLEL_H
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
#include <stdexcept>
#include <cstdlib>
#include <immintrin.h>
#include "profiling_info.h"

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

    snappy::RawCompress(
        reinterpret_cast<const char*>(data.data()),
        data.size(),
        reinterpret_cast<char*>(compressedData.data()),
        &compressedSize
    );

    compressedData.resize(compressedSize);

    return compressedSize;
}

inline size_t decompressWithSnappy(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    size_t originalSize
) {
    decompressedData.resize(originalSize);

    bool success = snappy::RawUncompress(
        reinterpret_cast<const char*>(compressedData.data()),
        compressedData.size(),
        reinterpret_cast<char*>(decompressedData.data())
    );

    if (!success) {
        std::cerr << "Snappy decompression error." << std::endl;
        return 0;
    }

    return originalSize;
}

//=============================================================================
// Splitting and Reassembly Functions
//=============================================================================

inline void splitBytesIntoComponentsNestedsanppy(
    const std::vector<uint8_t>& byteArray,
    std::vector<std::vector<uint8_t>>& outputComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }

    size_t numElements =
        byteArray.size() / totalBytesPerElement;

    outputComponents.resize(allComponentSizes.size());

    std::vector<uint8_t> temp(byteArray);

    for (size_t i = 0; i < allComponentSizes.size(); ++i) {
        outputComponents[i].resize(
            numElements * allComponentSizes[i].size()
        );
    }

    #pragma omp parallel for num_threads(numThreads)
    for (size_t elem = 0; elem < numElements; ++elem) {

        for (size_t compIdx = 0;
             compIdx < allComponentSizes.size();
             ++compIdx)
        {
            const auto& groupIndices =
                allComponentSizes[compIdx];

            size_t groupSize =
                groupIndices.size();

            size_t writePos =
                elem * groupSize;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                size_t idxInElem =
                    groupIndices[sub] - 1;

                size_t globalSrcIdx =
                    elem * totalBytesPerElement +
                    idxInElem;

                outputComponents[compIdx][writePos + sub] =
                    temp[globalSrcIdx];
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

    size_t numElements =
        byteArraySize / totalBytesPerElement;

    #pragma omp parallel for num_threads(numThreads)
    for (size_t compIdx = 0;
         compIdx < inputComponents.size();
         ++compIdx)
    {
        const auto& groupIndices =
            allComponentSizes[compIdx];

        const auto& componentData =
            inputComponents[compIdx];

        size_t groupSize =
            groupIndices.size();

        for (size_t elem = 0;
             elem < numElements;
             ++elem)
        {
            size_t readPos =
                elem * groupSize;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                size_t idxInElem =
                    groupIndices[sub] - 1;

                size_t globalIndex =
                    elem * totalBytesPerElement +
                    idxInElem;

                byteArray[globalIndex] =
                    componentData[readPos + sub];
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
    size_t cSize =
        compressWithSnappy(data, compressedData);

    pi.type = "FullCompression";

    return cSize;
}

inline void snappyDecompression(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    ProfilingInfo &pi
) {
    (void)pi;

    decompressWithSnappy(
        compressedData,
        decompressedData,
        globalByteArray.size()
    );
}

//=============================================================================
// Decomposed Compression/Decompression
//=============================================================================

inline size_t snappyFusedDecomposedParallel(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo &pi,
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    const size_t totalBytesPerElement = [&]() -> size_t {
        size_t sum = 0;

        for (const auto &group : allComponentSizes) {
            sum += group.size();
        }

        return sum;
    }();

    const size_t numElements =
        dataSize / totalBytesPerElement;

    compressedComponents.resize(
        allComponentSizes.size()
    );

    std::vector<double> splitTimes(
        allComponentSizes.size(),
        0.0
    );

    std::vector<double> compressTimes(
        allComponentSizes.size(),
        0.0
    );

    size_t totalCompressedSize = 0;

    omp_set_num_threads(numThreads);

    double overallStart =
        omp_get_wtime();

    #pragma omp parallel
    {
        size_t threadCompressedSize = 0;

        #pragma omp for schedule(static)
        for (int compIdx = 0;
             compIdx <
                static_cast<int>(
                    allComponentSizes.size()
                );
             ++compIdx)
        {
            const auto &groupIndices =
                allComponentSizes[compIdx];

            const size_t groupSize =
                groupIndices.size();

            double t1 =
                omp_get_wtime();

            std::vector<uint8_t> componentBuffer(
                numElements * groupSize
            );

            for (size_t elem = 0;
                 elem < numElements;
                 ++elem)
            {
                const size_t baseIndex =
                    elem * totalBytesPerElement;

                const size_t writePos =
                    elem * groupSize;

                for (size_t sub = 0;
                     sub < groupSize;
                     ++sub)
                {
                    const size_t idxInElem =
                        groupIndices[sub] - 1;

                    componentBuffer[
                        writePos + sub
                    ] =
                        data[
                            baseIndex +
                            idxInElem
                        ];
                }
            }

            double t2 =
                omp_get_wtime();

            std::vector<uint8_t> compData;

            double t3 =
                omp_get_wtime();

            size_t cSize =
                compressWithSnappy(
                    componentBuffer,
                    compData
                );

            double t4 =
                omp_get_wtime();

            compressedComponents[compIdx] =
                std::move(compData);

            threadCompressedSize +=
                cSize;

            splitTimes[compIdx] =
                t2 - t1;

            compressTimes[compIdx] =
                t4 - t3;
        }

        #pragma omp critical
        {
            totalCompressedSize +=
                threadCompressedSize;
        }
    }

    double overallEnd =
        omp_get_wtime();

    double maxSplitTime = 0.0;
    double maxCompressTime = 0.0;

    for (size_t i = 0;
         i < allComponentSizes.size();
         ++i)
    {
        maxSplitTime =
            std::max(
                maxSplitTime,
                splitTimes[i]
            );

        maxCompressTime =
            std::max(
                maxCompressTime,
                compressTimes[i]
            );
    }

    pi.split_time =
        maxSplitTime;

    pi.compress_time =
        maxCompressTime;

    pi.total_time_compressed =
        overallEnd -
        overallStart;

    return totalCompressedSize;
}

inline void snappyDecomposedParallelDecompression(
    const std::vector<std::vector<uint8_t>>& compressedComponents,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,
    uint8_t* finalReconstructed
) {
    auto startAll =
        std::chrono::high_resolution_clock::now();

    size_t totalBytesPerElement = 0;

    for (const auto &group : allComponentSizes) {
        totalBytesPerElement +=
            group.size();
    }

    size_t numElements =
        originalBlockSize /
        totalBytesPerElement;

    omp_set_num_threads(numThreads);

    #pragma omp parallel for
    for (int i = 0;
         i <
            static_cast<int>(
                compressedComponents.size()
            );
         ++i)
    {
        std::vector<uint8_t> temp(
            numElements *
            allComponentSizes[i].size()
        );

        decompressWithSnappy(
            compressedComponents[i],
            temp,
            temp.size()
        );

        for (size_t elem = 0;
             elem < numElements;
             ++elem)
        {
            size_t readPos =
                elem *
                allComponentSizes[i].size();

            for (size_t sub = 0;
                 sub <
                    allComponentSizes[i].size();
                 ++sub)
            {
                size_t idxInElem =
                    allComponentSizes[i][sub] - 1;

                size_t globalIndex =
                    elem *
                    totalBytesPerElement +
                    idxInElem;

                finalReconstructed[
                    globalIndex
                ] =
                    temp[
                        readPos +
                        sub
                    ];
            }
        }
    }

    auto endAll =
        std::chrono::high_resolution_clock::now();

    pi.total_time_decompressed =
        std::chrono::duration<double>(
            endAll -
            startAll
        ).count();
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
    size_t chunkBlockSize
) {
    std::vector<uint8_t> inputData(
        data,
        data + dataSize
    );

    std::vector<std::vector<uint8_t>>
        decomposedComponents;

    splitBytesIntoComponentsNestedsanppy(
        inputData,
        decomposedComponents,
        allComponentSizes,
        numThreads
    );

    compressedBlocks.resize(
        decomposedComponents.size()
    );

    size_t totalCompressedSize = 0;

    double overallStart =
        omp_get_wtime();

    #pragma omp parallel for num_threads(numThreads)
    for (int compIdx = 0;
         compIdx <
            static_cast<int>(
                decomposedComponents.size()
            );
         ++compIdx)
    {
        const auto& compData =
            decomposedComponents[compIdx];

        size_t compDataSize =
            compData.size();

        size_t numChunks =
            (
                compDataSize +
                chunkBlockSize -
                1
            ) /
            chunkBlockSize;

        std::vector<std::vector<uint8_t>>
            compCompressed(
                numChunks
            );

        for (size_t chunk = 0;
             chunk < numChunks;
             ++chunk)
        {
            size_t offset =
                chunk *
                chunkBlockSize;

            size_t currentBlockSize =
                std::min(
                    chunkBlockSize,
                    compDataSize -
                    offset
                );

            std::vector<uint8_t>
                chunkData(
                    compData.begin() +
                        offset,
                    compData.begin() +
                        offset +
                        currentBlockSize
                );

            std::vector<uint8_t>
                compBlock;

            size_t cSize =
                compressWithSnappy(
                    chunkData,
                    compBlock
                );

            compCompressed[chunk] =
                std::move(compBlock);

            #pragma omp atomic
            totalCompressedSize +=
                cSize;
        }

        compressedBlocks[compIdx] =
            std::move(compCompressed);
    }

    double overallEnd =
        omp_get_wtime();

    pi.total_time_compressed =
        overallEnd -
        overallStart;

    return totalCompressedSize;
}

inline void snappyDecomposedThenChunkedParallelDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    ProfilingInfo &pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,
    size_t chunkBlockSize,
    uint8_t* finalReconstructed
) {
    size_t totalBytesPerElement = 0;

    for (const auto &group : allComponentSizes) {
        totalBytesPerElement +=
            group.size();
    }

    size_t numElements =
        originalBlockSize /
        totalBytesPerElement;

    std::vector<std::vector<uint8_t>>
        decompressedComponents(
            compressedBlocks.size()
        );

    double overallStart =
        omp_get_wtime();

    #pragma omp parallel for num_threads(numThreads)
    for (int compIdx = 0;
         compIdx <
            static_cast<int>(
                compressedBlocks.size()
            );
         ++compIdx)
    {
        size_t compElementSize =
            allComponentSizes[
                compIdx
            ].size();

        size_t expectedCompSize =
            numElements *
            compElementSize;

        std::vector<uint8_t>
            compDecompressed(
                expectedCompSize
            );

        size_t offset = 0;

        for (const auto &chunkCompressed :
             compressedBlocks[compIdx])
        {
            size_t remaining =
                expectedCompSize -
                offset;

            size_t originalChunkSize =
                std::min(
                    chunkBlockSize,
                    remaining
                );

            std::vector<uint8_t>
                chunkDecompressed;

            decompressWithSnappy(
                chunkCompressed,
                chunkDecompressed,
                originalChunkSize
            );

            std::copy(
                chunkDecompressed.begin(),
                chunkDecompressed.end(),
                compDecompressed.begin() +
                    offset
            );

            offset +=
                originalChunkSize;
        }

        decompressedComponents[compIdx] =
            std::move(compDecompressed);
    }

    double overallEnd =
        omp_get_wtime();

    pi.total_time_decompressed =
        overallEnd -
        overallStart;

    std::vector<uint8_t>
        reassembled(
            originalBlockSize,
            0
        );

    reassembleBytesFromComponentsNestedsnappy(
        decompressedComponents,
        reassembled.data(),
        originalBlockSize,
        allComponentSizes,
        numThreads
    );

    std::memcpy(
        finalReconstructed,
        reassembled.data(),
        originalBlockSize
    );
}

//=============================================================================
// Fast Generic Fused Block-Component Decompression
//
// Supports both 32-bit and 64-bit data.
// The element width is inferred from allComponentSizes:
//   4 bytes -> 32-bit fast path
//   8 bytes -> 64-bit fast path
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

    if (numBlocks == 0) {
        return;
    }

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

    // Infer the number of bytes in each original element.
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

    // Map each output byte to its source component, offset, and stride.
    // Arrays are size 8; only entries [0..3] are used for 32-bit data.
    size_t srcComp[8] = {};
    size_t srcOffset[8] = {};
    size_t srcStride[8] = {};

    bool seen[8] = {
        false, false, false, false,
        false, false, false, false
    };

    for (size_t c = 0; c < numComponents; ++c) {
        const auto& group = allComponentSizes[c];
        const size_t groupSize = group.size();

        for (size_t sub = 0; sub < groupSize; ++sub) {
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
            srcStride[bytePos] = groupSize;
        }
    }

    for (size_t i = 0; i < bytesPerElement; ++i) {
        if (!seen[i]) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: missing byte index"
            );
        }
    }

    // Validate block metadata.
    for (size_t b = 0; b < numBlocks; ++b) {
        if (allCompressedBlocks[b].size() != numComponents) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: component-count mismatch"
            );
        }

        if (originalBlockSizes[b] % bytesPerElement != 0) {
            throw std::runtime_error(
                "snappyFusedBlockComponentDecompression: block size is not aligned to element size"
            );
        }
    }

    omp_set_num_threads(numThreads);

    #pragma omp parallel
    {
        // Thread-local reusable decompression buffers.
        std::vector<std::vector<uint8_t>> componentBuffers(numComponents);

        #pragma omp for schedule(static)
        for (long long bLL = 0;
             bLL < static_cast<long long>(numBlocks);
             ++bLL)
        {
            const size_t b = static_cast<size_t>(bLL);
            const size_t originalBlockSize = originalBlockSizes[b];
            const size_t numElements = originalBlockSize / bytesPerElement;

            // Decompress all components of this block first.
            for (size_t c = 0; c < numComponents; ++c) {
                const size_t groupSize = allComponentSizes[c].size();
                const size_t expectedSize = numElements * groupSize;

                auto& dst = componentBuffers[c];
                dst.resize(expectedSize);

                const auto& compressed = allCompressedBlocks[b][c];

                const bool ok = snappy::RawUncompress(
                    reinterpret_cast<const char*>(compressed.data()),
                    compressed.size(),
                    reinterpret_cast<char*>(dst.data())
                );

                if (!ok) {
                    std::cerr
                        << "Snappy decompression failed. block="
                        << b
                        << " component="
                        << c
                        << std::endl;
                    std::abort();
                }
            }

            uint8_t* blockDest =
                finalReconstructed + b * blockStride;

            // 32-bit fast path: 4 direct mapped loads/stores per element.
            if (bytesPerElement == 4) {
                const uint8_t* p0 = componentBuffers[srcComp[0]].data();
                const uint8_t* p1 = componentBuffers[srcComp[1]].data();
                const uint8_t* p2 = componentBuffers[srcComp[2]].data();
                const uint8_t* p3 = componentBuffers[srcComp[3]].data();

                const size_t s0 = srcStride[0];
                const size_t s1 = srcStride[1];
                const size_t s2 = srcStride[2];
                const size_t s3 = srcStride[3];

                const size_t o0 = srcOffset[0];
                const size_t o1 = srcOffset[1];
                const size_t o2 = srcOffset[2];
                const size_t o3 = srcOffset[3];

                for (size_t elem = 0; elem < numElements; ++elem) {
                    const size_t out = elem * 4;

                    blockDest[out + 0] = p0[elem * s0 + o0];
                    blockDest[out + 1] = p1[elem * s1 + o1];
                    blockDest[out + 2] = p2[elem * s2 + o2];
                    blockDest[out + 3] = p3[elem * s3 + o3];
                }
            }
            // 64-bit fast path: 8 direct mapped loads/stores per element.
            else {
                const uint8_t* p0 = componentBuffers[srcComp[0]].data();
                const uint8_t* p1 = componentBuffers[srcComp[1]].data();
                const uint8_t* p2 = componentBuffers[srcComp[2]].data();
                const uint8_t* p3 = componentBuffers[srcComp[3]].data();
                const uint8_t* p4 = componentBuffers[srcComp[4]].data();
                const uint8_t* p5 = componentBuffers[srcComp[5]].data();
                const uint8_t* p6 = componentBuffers[srcComp[6]].data();
                const uint8_t* p7 = componentBuffers[srcComp[7]].data();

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

                for (size_t elem = 0; elem < numElements; ++elem) {
                    const size_t out = elem * 8;

                    blockDest[out + 0] = p0[elem * s0 + o0];
                    blockDest[out + 1] = p1[elem * s1 + o1];
                    blockDest[out + 2] = p2[elem * s2 + o2];
                    blockDest[out + 3] = p3[elem * s3 + o3];
                    blockDest[out + 4] = p4[elem * s4 + o4];
                    blockDest[out + 5] = p5[elem * s5 + o5];
                    blockDest[out + 6] = p6[elem * s6 + o6];
                    blockDest[out + 7] = p7[elem * s7 + o7];
                }
            }
        }
    }
}

#endif // SNAPPY_PARALLEL_H
