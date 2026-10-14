// #include <fstream>
// #include <iostream>
// #include <vector>
// #include <string>
// #include <zlib.h>             // Use zlib for compression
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
// // Global data (defined elsewhere)
// extern std::vector<uint8_t> globalByteArray;
//
// //=============================================================================
// // Basic Zlib Compression/Decompression
// //=============================================================================
// inline size_t compressWithZlib(
//     const std::vector<uint8_t>& data,
//     std::vector<uint8_t>& compressedData,
//     int compressionLevel = Z_DEFAULT_COMPRESSION
// ) {
//     // Determine worst-case (maximum) compressed size.
//     uLongf destLen = compressBound(data.size());
//     compressedData.resize(destLen);
//
//     // compress2() returns Z_OK (0) on success.
//     int ret = compress2(
//         reinterpret_cast<Bytef*>(compressedData.data()),
//         &destLen,
//         reinterpret_cast<const Bytef*>(data.data()),
//         data.size(),
//         compressionLevel
//     );
//     if (ret != Z_OK) {
//         std::cerr << "Zlib compression error: " << ret << std::endl;
//         return 0;
//     }
//     compressedData.resize(destLen);
//     return destLen;
// }
//
// inline size_t decompressWithZlib(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     size_t originalSize
// ) {
//     decompressedData.resize(originalSize);
//     uLongf destLen = originalSize;
//     int ret = uncompress(
//         reinterpret_cast<Bytef*>(decompressedData.data()),
//         &destLen,
//         reinterpret_cast<const Bytef*>(compressedData.data()),
//         compressedData.size()
//     );
//     if (ret != Z_OK) {
//         std::cerr << "Zlib decompression error: " << ret << std::endl;
//         return 0;
//     }
//     return destLen;
// }
//
// //=============================================================================
// // Splitting and Reassembly Functions (unchanged)
// //=============================================================================
// inline void splitBytesIntoComponentsNestedzlib(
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
// inline void reassembleBytesFromComponentsNestedzlib(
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
//
// //=============================================================================
// // Full (Non-decomposed) Compression/Decompression using Zlib
// //=============================================================================
// inline size_t zlibCompression(
//     const std::vector<uint8_t>& data,
//     ProfilingInfo &pi,
//     std::vector<uint8_t>& compressedData
// ) {
//     size_t cSize = compressWithZlib(data, compressedData, Z_DEFAULT_COMPRESSION);
//     pi.type = "FullCompression";
//     return cSize;
// }
//
// inline void zlibDecompression(
//     const std::vector<uint8_t>& compressedData,
//     std::vector<uint8_t>& decompressedData,
//     ProfilingInfo &pi
// ) {
//     decompressWithZlib(compressedData, decompressedData, globalByteArray.size());
// }
//
// //=============================================================================
// // Decomposed Compression/Decompression using Zlib
// //
// inline size_t zlibFusedDecomposedParallel(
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
//     // Vectors to store per-component timing.
//     std::vector<double> splitTimes(allComponentSizes.size(), 0.0);
//     std::vector<double> compressTimes(allComponentSizes.size(), 0.0);
//     size_t totalCompressedSize = 0;
//
//     omp_set_num_threads(numThreads);
//     double overallStart = omp_get_wtime();
//
//     #pragma omp parallel
//     {
//         size_t threadCompressedSize = 0;
//         #pragma omp for schedule(static)
//         for (int compIdx = 0; compIdx < static_cast<int>(allComponentSizes.size()); compIdx++) {
//             double localSplitTime = 0.0, localCompTime = 0.0;
//             const auto &groupIndices = allComponentSizes[compIdx];
//             const size_t groupSize = groupIndices.size();
//
//             // --- Splitting Phase ---
//             double t1 = omp_get_wtime();
//             std::vector<uint8_t> componentBuffer(numElements * groupSize);
//             for (size_t elem = 0; elem < numElements; elem++) {
//                 const size_t baseIndex = elem * totalBytesPerElement;
//                 const size_t writePos = elem * groupSize;
//                 for (size_t sub = 0; sub < groupSize; sub++) {
//                     // Adjust from 1-based index to 0-based.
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
//             size_t cSize = compressWithZlib(componentBuffer, compData, Z_DEFAULT_COMPRESSION);
//             double t4 = omp_get_wtime();
//             localCompTime = t4 - t3;
//
//             compressedComponents[compIdx] = std::move(compData);
//             threadCompressedSize += cSize;
//             splitTimes[compIdx] = localSplitTime;
//             compressTimes[compIdx] = localCompTime;
//         }
//         #pragma omp critical
//         {
//             totalCompressedSize += threadCompressedSize;
//         }
//     } // End of parallel region
//
//     // Declare and compute the maximum split and compress times.
//     double maxSplitTime = 0.0, maxCompressTime = 0.0;
//     for (size_t i = 0; i < allComponentSizes.size(); i++) {
//         if (splitTimes[i] > maxSplitTime)
//             maxSplitTime = splitTimes[i];
//         if (compressTimes[i] > maxCompressTime)
//             maxCompressTime = compressTimes[i];
//     }
//
//     // Update profiling information.
//     pi.split_time = maxSplitTime;
//     pi.compress_time = maxCompressTime;
//     double overallEnd = omp_get_wtime();
//     pi.total_time_compressed = overallEnd - overallStart;
//
//     return totalCompressedSize;
// }
//
//
// inline void zlibDecomposedParallelDecompression(
//     const std::vector<std::vector<uint8_t>>& compressedComponents,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize,    // Original block size (before compression)
//     uint8_t* finalReconstructed  // Preallocated destination buffer
// ) {
//     auto startAll = std::chrono::high_resolution_clock::now();
//
//     // 1) Determine total bytes per element.
//     size_t totalBytesPerElement = 0;
//     for (const auto &group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     size_t numElements = originalBlockSize / totalBytesPerElement;
//
//     // 2) Compute expected uncompressed size for each component.
//     std::vector<size_t> chunkSizes;
//     chunkSizes.reserve(allComponentSizes.size());
//     for (const auto &group : allComponentSizes) {
//         chunkSizes.push_back(numElements * group.size());
//     }
//
//     // 3) Decompress each compressed component in parallel.
//     std::vector<std::vector<uint8_t>> decompressedSubChunks(compressedComponents.size());
//     omp_set_num_threads(numThreads);
//     #pragma omp parallel for
//     for (int i = 0; i < static_cast<int>(compressedComponents.size()); i++) {
//         std::vector<uint8_t> temp(chunkSizes[i]);
//         decompressWithZlib(compressedComponents[i], temp, chunkSizes[i]);
//         decompressedSubChunks[i] = temp;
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
// //=============================================================================
// // New Functions: Decomposed Then Chunked Parallel Compression/Decompression using Zlib
// //=============================================================================
// inline size_t zlibDecomposedThenChunkedParallelCompression(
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
//     splitBytesIntoComponentsNested2(inputData, decomposedComponents, allComponentSizes, numThreads);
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
//             size_t cSize = compressWithZlib(chunkData, compBlock, Z_DEFAULT_COMPRESSION);
//             compCompressed[chunk] = compBlock;
//             totalCompressedSize += cSize;
//         }
//         compressedBlocks[compIdx] = compCompressed;
//     }
//     double overallEnd = omp_get_wtime();
//     pi.total_time_compressed = overallEnd - overallStart;
//     return totalCompressedSize;
// }
//
// inline void zlibDecomposedThenChunkedParallelDecompression(
//     const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
//     ProfilingInfo &pi,
//     const std::vector<std::vector<size_t>>& allComponentSizes,
//     int numThreads,
//     size_t originalBlockSize, // original full data size (before decomposition)
//     size_t chunkBlockSize,    // must match the size used during compression
//     uint8_t* finalReconstructed // pointer to preallocated destination buffer
// ) {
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
//             decompressWithZlib(chunkCompressed, chunkDecompressed, originalChunkSize);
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
//     reassembleBytesFromComponentsNested2(decompressedComponents,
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
// // serial Zlib decompression for one component and scatters the bytes directly
// // into that block's final output region. This avoids nested OpenMP regions.
// inline void zlibFusedBlockComponentDecompression(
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
//     if (originalBlockSizes.size() != numBlocks) {
//         throw std::runtime_error(
//             "zlibFusedBlockComponentDecompression: block-size metadata mismatch");
//     }
//
//     size_t totalBytesPerElement = 0;
//     for (const auto& group : allComponentSizes) {
//         totalBytesPerElement += group.size();
//     }
//     if (totalBytesPerElement == 0) {
//         throw std::runtime_error(
//             "zlibFusedBlockComponentDecompression: empty component configuration");
//     }
//
//     for (size_t b = 0; b < numBlocks; ++b) {
//         if (allCompressedBlocks[b].size() != numComponents) {
//             throw std::runtime_error(
//                 "zlibFusedBlockComponentDecompression: component-count mismatch");
//         }
//         if (originalBlockSizes[b] % totalBytesPerElement != 0) {
//             throw std::runtime_error(
//                 "zlibFusedBlockComponentDecompression: block size is not aligned to element size");
//         }
//     }
//
//     const size_t totalTasks = numBlocks * numComponents;
//
//     #pragma omp parallel for schedule(static) num_threads(numThreads)
//     for (long long task = 0; task < static_cast<long long>(totalTasks); ++task) {
//         const size_t blockIdx = static_cast<size_t>(task) / numComponents;
//         const size_t compIdx  = static_cast<size_t>(task) % numComponents;
//
//         const size_t originalBlockSize = originalBlockSizes[blockIdx];
//         const size_t numElements = originalBlockSize / totalBytesPerElement;
//         const auto& groupIndices = allComponentSizes[compIdx];
//         const size_t groupSize = groupIndices.size();
//         const size_t expectedCompSize = numElements * groupSize;
//
//         std::vector<uint8_t> componentData;
//         decompressWithZlib(
//             allCompressedBlocks[blockIdx][compIdx],
//             componentData,
//             expectedCompSize);
//
//         uint8_t* blockDest = finalReconstructed + blockIdx * blockStride;
//
//         for (size_t elem = 0; elem < numElements; ++elem) {
//             const size_t readPos = elem * groupSize;
//             const size_t elemBase = elem * totalBytesPerElement;
//             for (size_t sub = 0; sub < groupSize; ++sub) {
//                 const size_t idxInElem = groupIndices[sub] - 1;
//                 blockDest[elemBase + idxInElem] = componentData[readPos + sub];
//             }
//         }
//     }
// }
//
#ifndef TDT_ZLIB_PARALLEL_H
#define TDT_ZLIB_PARALLEL_H

#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <zlib.h>
#include <chrono>
#include <cstdint>
#include <omp.h>
#include <numeric>
#include <algorithm>
#include <cstring>
#include <stdexcept>

#include "profiling_info.h"

// Global data
extern std::vector<uint8_t> globalByteArray;

//=============================================================================
// Basic Zlib Compression / Decompression
//=============================================================================

inline size_t compressWithZlib(
    const std::vector<uint8_t>& data,
    std::vector<uint8_t>& compressedData,
    int compressionLevel = Z_DEFAULT_COMPRESSION
) {
    const uLongf bound = compressBound(static_cast<uLong>(data.size()));

    compressedData.resize(static_cast<size_t>(bound));

    uLongf destLen = bound;

    const int ret = compress2(
        reinterpret_cast<Bytef*>(compressedData.data()),
        &destLen,
        reinterpret_cast<const Bytef*>(data.data()),
        static_cast<uLong>(data.size()),
        compressionLevel
    );

    if (ret != Z_OK) {
        std::cerr
            << "Zlib compression error: "
            << ret
            << std::endl;

        compressedData.clear();
        return 0;
    }

    compressedData.resize(static_cast<size_t>(destLen));

    return static_cast<size_t>(destLen);
}

inline size_t decompressWithZlib(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    size_t originalSize
) {
    decompressedData.resize(originalSize);

    uLongf destLen = static_cast<uLongf>(originalSize);

    const int ret = uncompress(
        reinterpret_cast<Bytef*>(decompressedData.data()),
        &destLen,
        reinterpret_cast<const Bytef*>(compressedData.data()),
        static_cast<uLong>(compressedData.size())
    );

    if (ret != Z_OK) {
        std::cerr
            << "Zlib decompression error: "
            << ret
            << std::endl;

        decompressedData.clear();
        return 0;
    }

    if (destLen != static_cast<uLongf>(originalSize)) {
        decompressedData.resize(static_cast<size_t>(destLen));
    }

    return static_cast<size_t>(destLen);
}

//=============================================================================
// Split bytes into TDT components
//=============================================================================

inline void splitBytesIntoComponentsNestedzlib(
    const std::vector<uint8_t>& byteArray,
    std::vector<std::vector<uint8_t>>& outputComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "splitBytesIntoComponentsNestedzlib: invalid element size");
    }

    if (byteArray.size() % totalBytesPerElement != 0) {
        throw std::runtime_error(
            "splitBytesIntoComponentsNestedzlib: input size is not aligned");
    }

    const size_t numElements =
        byteArray.size() / totalBytesPerElement;

    outputComponents.resize(allComponentSizes.size());

    for (size_t compIdx = 0;
         compIdx < allComponentSizes.size();
         ++compIdx)
    {
        const size_t groupSize =
            allComponentSizes[compIdx].size();

        outputComponents[compIdx].resize(
            numElements * groupSize
        );
    }

    #pragma omp parallel for num_threads(numThreads) schedule(static)
    for (long long elem = 0;
         elem < static_cast<long long>(numElements);
         ++elem)
    {
        const size_t element =
            static_cast<size_t>(elem);

        const size_t srcBase =
            element * totalBytesPerElement;

        for (size_t compIdx = 0;
             compIdx < allComponentSizes.size();
             ++compIdx)
        {
            const auto& groupIndices =
                allComponentSizes[compIdx];

            const size_t groupSize =
                groupIndices.size();

            const size_t dstBase =
                element * groupSize;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                const size_t bytePosition =
                    groupIndices[sub] - 1;

                outputComponents[compIdx][dstBase + sub] =
                    byteArray[srcBase + bytePosition];
            }
        }
    }
}

//=============================================================================
// Reassemble TDT components
//=============================================================================

inline void reassembleBytesFromComponentsNestedzlib(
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

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "reassembleBytesFromComponentsNestedzlib: invalid element size");
    }

    if (byteArraySize % totalBytesPerElement != 0) {
        throw std::runtime_error(
            "reassembleBytesFromComponentsNestedzlib: output size is not aligned");
    }

    if (inputComponents.size() != allComponentSizes.size()) {
        throw std::runtime_error(
            "reassembleBytesFromComponentsNestedzlib: component count mismatch");
    }

    const size_t numElements =
        byteArraySize / totalBytesPerElement;

    #pragma omp parallel for num_threads(numThreads) schedule(static)
    for (long long comp = 0;
         comp < static_cast<long long>(inputComponents.size());
         ++comp)
    {
        const size_t compIdx =
            static_cast<size_t>(comp);

        const auto& groupIndices =
            allComponentSizes[compIdx];

        const auto& componentData =
            inputComponents[compIdx];

        const size_t groupSize =
            groupIndices.size();

        if (componentData.size() != numElements * groupSize) {
            continue;
        }

        for (size_t elem = 0;
             elem < numElements;
             ++elem)
        {
            const size_t srcBase =
                elem * groupSize;

            const size_t dstBase =
                elem * totalBytesPerElement;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                const size_t bytePosition =
                    groupIndices[sub] - 1;

                byteArray[dstBase + bytePosition] =
                    componentData[srcBase + sub];
            }
        }
    }
}

//=============================================================================
// Full non-TDT compression
//=============================================================================

inline size_t zlibCompression(
    const std::vector<uint8_t>& data,
    ProfilingInfo& pi,
    std::vector<uint8_t>& compressedData
) {
    const double start = omp_get_wtime();

    const size_t cSize =
        compressWithZlib(
            data,
            compressedData,
            Z_DEFAULT_COMPRESSION
        );

    const double end = omp_get_wtime();

    pi.type = "FullCompression";
    pi.total_time_compressed = end - start;

    return cSize;
}

inline void zlibDecompression(
    const std::vector<uint8_t>& compressedData,
    std::vector<uint8_t>& decompressedData,
    ProfilingInfo& pi
) {
    const double start = omp_get_wtime();

    decompressWithZlib(
        compressedData,
        decompressedData,
        globalByteArray.size()
    );

    const double end = omp_get_wtime();

    pi.total_time_decompressed = end - start;
}

//=============================================================================
// TDT fused decomposition + compression
// Parallelism: component level
//=============================================================================

inline size_t zlibFusedDecomposedParallel(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo& pi,
    std::vector<std::vector<uint8_t>>& compressedComponents,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads
) {
    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "zlibFusedDecomposedParallel: invalid element size");
    }

    if (dataSize % totalBytesPerElement != 0) {
        throw std::runtime_error(
            "zlibFusedDecomposedParallel: data size not aligned");
    }

    const size_t numElements =
        dataSize / totalBytesPerElement;

    const size_t numComponents =
        allComponentSizes.size();

    compressedComponents.resize(numComponents);

    size_t totalCompressedSize = 0;

    const double overallStart =
        omp_get_wtime();

    #pragma omp parallel for \
        num_threads(numThreads) \
        schedule(dynamic, 1) \
        reduction(+:totalCompressedSize)

    for (long long comp = 0;
         comp < static_cast<long long>(numComponents);
         ++comp)
    {
        const size_t compIdx =
            static_cast<size_t>(comp);

        const auto& groupIndices =
            allComponentSizes[compIdx];

        const size_t groupSize =
            groupIndices.size();

        std::vector<uint8_t> componentBuffer(
            numElements * groupSize
        );

        for (size_t elem = 0;
             elem < numElements;
             ++elem)
        {
            const size_t srcBase =
                elem * totalBytesPerElement;

            const size_t dstBase =
                elem * groupSize;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                const size_t bytePosition =
                    groupIndices[sub] - 1;

                componentBuffer[dstBase + sub] =
                    data[srcBase + bytePosition];
            }
        }

        std::vector<uint8_t> compressed;

        const size_t cSize =
            compressWithZlib(
                componentBuffer,
                compressed,
                Z_DEFAULT_COMPRESSION
            );

        compressedComponents[compIdx] =
            std::move(compressed);

        totalCompressedSize += cSize;
    }

    const double overallEnd =
        omp_get_wtime();

    pi.total_time_compressed =
        overallEnd - overallStart;

    return totalCompressedSize;
}

//=============================================================================
// TDT component-parallel decompression
// Parallelism: cluster/component
// Reconstruction: element loop inside each component
//=============================================================================

inline void zlibDecomposedParallelDecompression(
    const std::vector<std::vector<uint8_t>>& compressedComponents,
    ProfilingInfo& pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,
    uint8_t* finalReconstructed
) {
    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "zlibDecomposedParallelDecompression: invalid element size");
    }

    if (originalBlockSize % totalBytesPerElement != 0) {
        throw std::runtime_error(
            "zlibDecomposedParallelDecompression: block size not aligned");
    }

    if (compressedComponents.size() != allComponentSizes.size()) {
        throw std::runtime_error(
            "zlibDecomposedParallelDecompression: component count mismatch");
    }

    const size_t numElements =
        originalBlockSize / totalBytesPerElement;

    const double startAll =
        omp_get_wtime();

    #pragma omp parallel for \
        num_threads(numThreads) \
        schedule(dynamic, 1)

    for (long long comp = 0;
         comp < static_cast<long long>(compressedComponents.size());
         ++comp)
    {
        const size_t compIdx =
            static_cast<size_t>(comp);

        const auto& groupIndices =
            allComponentSizes[compIdx];

        const size_t groupSize =
            groupIndices.size();

        const size_t expectedCompSize =
            numElements * groupSize;

        std::vector<uint8_t> componentBuffer;

        const size_t actualSize =
            decompressWithZlib(
                compressedComponents[compIdx],
                componentBuffer,
                expectedCompSize
            );

        if (actualSize != expectedCompSize) {
            continue;
        }

        for (size_t elem = 0;
             elem < numElements;
             ++elem)
        {
            const size_t srcBase =
                elem * groupSize;

            const size_t dstBase =
                elem * totalBytesPerElement;

            for (size_t sub = 0;
                 sub < groupSize;
                 ++sub)
            {
                const size_t bytePosition =
                    groupIndices[sub] - 1;

                finalReconstructed[dstBase + bytePosition] =
                    componentBuffer[srcBase + sub];
            }
        }
    }

    const double endAll =
        omp_get_wtime();

    pi.total_time_decompressed =
        endAll - startAll;
}

//=============================================================================
// Decomposed then chunked compression
//=============================================================================

inline size_t zlibDecomposedThenChunkedParallelCompression(
    const uint8_t* data,
    size_t dataSize,
    ProfilingInfo& pi,
    std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t chunkBlockSize
) {
    if (chunkBlockSize == 0) {
        throw std::runtime_error(
            "zlibDecomposedThenChunkedParallelCompression: zero chunk size");
    }

    std::vector<uint8_t> inputData(
        data,
        data + dataSize
    );

    std::vector<std::vector<uint8_t>>
        decomposedComponents;

    splitBytesIntoComponentsNestedzlib(
        inputData,
        decomposedComponents,
        allComponentSizes,
        numThreads
    );

    compressedBlocks.resize(
        decomposedComponents.size()
    );

    size_t totalCompressedSize = 0;

    const double overallStart =
        omp_get_wtime();

    #pragma omp parallel for \
        num_threads(numThreads) \
        schedule(dynamic, 1) \
        reduction(+:totalCompressedSize)

    for (long long comp = 0;
         comp < static_cast<long long>(decomposedComponents.size());
         ++comp)
    {
        const size_t compIdx =
            static_cast<size_t>(comp);

        const auto& compData =
            decomposedComponents[compIdx];

        const size_t compDataSize =
            compData.size();

        const size_t numChunks =
            (compDataSize + chunkBlockSize - 1)
            / chunkBlockSize;

        std::vector<std::vector<uint8_t>>
            compCompressed(numChunks);

        size_t localCompressedSize = 0;

        for (size_t chunk = 0;
             chunk < numChunks;
             ++chunk)
        {
            const size_t offset =
                chunk * chunkBlockSize;

            const size_t currentBlockSize =
                std::min(
                    chunkBlockSize,
                    compDataSize - offset
                );

            std::vector<uint8_t> chunkData(
                compData.begin() + offset,
                compData.begin() + offset + currentBlockSize
            );

            std::vector<uint8_t> compressedChunk;

            const size_t cSize =
                compressWithZlib(
                    chunkData,
                    compressedChunk,
                    Z_DEFAULT_COMPRESSION
                );

            compCompressed[chunk] =
                std::move(compressedChunk);

            localCompressedSize += cSize;
        }

        compressedBlocks[compIdx] =
            std::move(compCompressed);

        totalCompressedSize +=
            localCompressedSize;
    }

    const double overallEnd =
        omp_get_wtime();

    pi.total_time_compressed =
        overallEnd - overallStart;

    return totalCompressedSize;
}

//=============================================================================
// Decomposed then chunked decompression
// Includes reconstruction in timing
//=============================================================================

inline void zlibDecomposedThenChunkedParallelDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& compressedBlocks,
    ProfilingInfo& pi,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    int numThreads,
    size_t originalBlockSize,
    size_t chunkBlockSize,
    uint8_t* finalReconstructed
) {
    if (chunkBlockSize == 0) {
        throw std::runtime_error(
            "zlibDecomposedThenChunkedParallelDecompression: zero chunk size");
    }

    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement += group.size();
    }

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "zlibDecomposedThenChunkedParallelDecompression: invalid element size");
    }

    if (originalBlockSize % totalBytesPerElement != 0) {
        throw std::runtime_error(
            "zlibDecomposedThenChunkedParallelDecompression: block not aligned");
    }

    const size_t numElements =
        originalBlockSize / totalBytesPerElement;

    std::vector<std::vector<uint8_t>>
        decompressedComponents(
            compressedBlocks.size()
        );

    const double overallStart =
        omp_get_wtime();

    #pragma omp parallel for \
        num_threads(numThreads) \
        schedule(dynamic, 1)

    for (long long comp = 0;
         comp < static_cast<long long>(compressedBlocks.size());
         ++comp)
    {
        const size_t compIdx =
            static_cast<size_t>(comp);

        const size_t groupSize =
            allComponentSizes[compIdx].size();

        const size_t expectedCompSize =
            numElements * groupSize;

        std::vector<uint8_t>
            componentData(expectedCompSize);

        size_t offset = 0;

        for (const auto& compressedChunk :
             compressedBlocks[compIdx])
        {
            const size_t remaining =
                expectedCompSize - offset;

            const size_t expectedChunkSize =
                std::min(
                    chunkBlockSize,
                    remaining
                );

            std::vector<uint8_t> chunkBuffer;

            const size_t actualChunkSize =
                decompressWithZlib(
                    compressedChunk,
                    chunkBuffer,
                    expectedChunkSize
                );

            if (actualChunkSize != expectedChunkSize) {
                break;
            }

            std::memcpy(
                componentData.data() + offset,
                chunkBuffer.data(),
                expectedChunkSize
            );

            offset += expectedChunkSize;
        }

        decompressedComponents[compIdx] =
            std::move(componentData);
    }

    // reconstruction included in timing
    reassembleBytesFromComponentsNestedzlib(
        decompressedComponents,
        finalReconstructed,
        originalBlockSize,
        allComponentSizes,
        numThreads
    );

    const double overallEnd =
        omp_get_wtime();

    pi.total_time_decompressed =
        overallEnd - overallStart;
}

//=============================================================================
// Fused Block × Component Decompression
//
// One OpenMP pool.
// Each task = one (block, component) pair.
//
// No nested OpenMP.
//
// Thread:
//   decompress one component
//       ↓
//   directly scatter into final block
//
// Reconstruction is inside the same task.
//=============================================================================

inline void zlibFusedBlockComponentDecompression(
    const std::vector<std::vector<std::vector<uint8_t>>>& allCompressedBlocks,
    const std::vector<std::vector<size_t>>& allComponentSizes,
    const std::vector<size_t>& originalBlockSizes,
    size_t blockStride,
    int numThreads,
    uint8_t* finalReconstructed
) {
    const size_t numBlocks =
        allCompressedBlocks.size();

    const size_t numComponents =
        allComponentSizes.size();

    if (numBlocks == 0 ||
        numComponents == 0)
    {
        return;
    }

    if (originalBlockSizes.size() != numBlocks) {
        throw std::runtime_error(
            "zlibFusedBlockComponentDecompression: "
            "block-size metadata mismatch");
    }

    size_t totalBytesPerElement = 0;

    for (const auto& group : allComponentSizes) {
        totalBytesPerElement +=
            group.size();
    }

    if (totalBytesPerElement == 0) {
        throw std::runtime_error(
            "zlibFusedBlockComponentDecompression: "
            "empty component configuration");
    }

    // Validate byte indices once.
    for (const auto& group : allComponentSizes) {
        for (const size_t index : group) {
            if (index == 0 ||
                index > totalBytesPerElement)
            {
                throw std::runtime_error(
                    "zlibFusedBlockComponentDecompression: "
                    "invalid byte index");
            }
        }
    }

    for (size_t blockIdx = 0;
         blockIdx < numBlocks;
         ++blockIdx)
    {
        if (allCompressedBlocks[blockIdx].size()
            != numComponents)
        {
            throw std::runtime_error(
                "zlibFusedBlockComponentDecompression: "
                "component-count mismatch");
        }

        if (originalBlockSizes[blockIdx]
            % totalBytesPerElement != 0)
        {
            throw std::runtime_error(
                "zlibFusedBlockComponentDecompression: "
                "block size is not aligned");
        }

        if (originalBlockSizes[blockIdx]
            > blockStride)
        {
            throw std::runtime_error(
                "zlibFusedBlockComponentDecompression: "
                "blockStride too small");
        }
    }

    const size_t totalTasks =
        numBlocks * numComponents;

    int decompressionError = 0;

    // One parallel region only.
    #pragma omp parallel \
        num_threads(numThreads) \
        shared(decompressionError)
    {
        // Thread-local buffer.
        // Reused across tasks handled by this thread.
        std::vector<uint8_t> componentBuffer;

        #pragma omp for schedule(dynamic, 1)
        for (long long task = 0;
             task < static_cast<long long>(totalTasks);
             ++task)
        {
            const size_t taskId =
                static_cast<size_t>(task);

            const size_t blockIdx =
                taskId / numComponents;

            const size_t compIdx =
                taskId % numComponents;

            const size_t originalBlockSize =
                originalBlockSizes[blockIdx];

            const size_t numElements =
                originalBlockSize
                / totalBytesPerElement;

            const auto& groupIndices =
                allComponentSizes[compIdx];

            const size_t groupSize =
                groupIndices.size();

            const size_t expectedCompSize =
                numElements * groupSize;

            const auto& compressed =
                allCompressedBlocks[blockIdx][compIdx];

            componentBuffer.resize(
                expectedCompSize
            );

            uLongf destLen =
                static_cast<uLongf>(
                    expectedCompSize
                );

            const int ret =
                uncompress(
                    reinterpret_cast<Bytef*>(
                        componentBuffer.data()
                    ),
                    &destLen,
                    reinterpret_cast<const Bytef*>(
                        compressed.data()
                    ),
                    static_cast<uLong>(
                        compressed.size()
                    )
                );

            if (ret != Z_OK ||
                destLen !=
                    static_cast<uLongf>(
                        expectedCompSize
                    ))
            {
                #pragma omp atomic write
                decompressionError = 1;

                continue;
            }

            uint8_t* blockDest =
                finalReconstructed
                + blockIdx * blockStride;

            // Direct reconstruction.
            //
            // Parallelism is at:
            //     block × cluster
            //
            // Element reconstruction inside this
            // particular cluster is sequential.
            for (size_t elem = 0;
                 elem < numElements;
                 ++elem)
            {
                const size_t srcBase =
                    elem * groupSize;

                const size_t dstBase =
                    elem * totalBytesPerElement;

                for (size_t sub = 0;
                     sub < groupSize;
                     ++sub)
                {
                    const size_t bytePosition =
                        groupIndices[sub] - 1;

                    blockDest[
                        dstBase + bytePosition
                    ] =
                        componentBuffer[
                            srcBase + sub
                        ];
                }
            }
        }
    }

    if (decompressionError != 0) {
        throw std::runtime_error(
            "zlibFusedBlockComponentDecompression: "
            "one or more Zlib streams failed");
    }
}

//=============================================================================

#endif // TDT_ZLIB_PARALLEL_H