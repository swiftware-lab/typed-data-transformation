cmake_minimum_required(VERSION 3.18)
project(TDT_Compression CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenMP REQUIRED)
if(OPENMP_FOUND)
    set(CMAKE_C_FLAGS "${CMAKE_C_FLAGS} ${OpenMP_C_FLAGS}")
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} ${OpenMP_CXX_FLAGS}")
    set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} ${OpenMP_EXE_LINKER_FLAGS}")
endif()

# Required: Zstd
find_library(ZSTD_LIBRARY NAMES zstd REQUIRED)
find_path(ZSTD_INCLUDE_DIR NAMES zstd.h REQUIRED)

# Optional codecs
find_library(BZIP2_LIBRARY NAMES bz2)
find_path(BZIP2_INCLUDE_DIR NAMES bzlib.h)

find_library(LZ4_LIBRARY NAMES lz4)
find_path(LZ4_INCLUDE_DIR NAMES lz4.h)

find_library(SNAPPY_LIBRARY NAMES snappy)
find_path(SNAPPY_INCLUDE_DIR NAMES snappy.h)

find_library(ZLIB_LIBRARY NAMES z)
find_path(ZLIB_INCLUDE_DIR NAMES zlib.h)

find_library(BLOSC_LIBRARY NAMES blosc)
find_path(BLOSC_INCLUDE_DIR NAMES blosc.h)

find_library(FPZIP_LIBRARY NAMES fpzip)
find_path(FPZIP_INCLUDE_DIR NAMES fpzip.h)

find_library(ZFP_LIBRARY NAMES zfp)
find_path(ZFP_INCLUDE_DIR NAMES zfp.h)

set(CLUSTERING_CORE_SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp/clustering_features.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp/clustering_hierarchical.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp/clustering_metrics.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp/clustering_pick.cpp
)

add_library(clustering_for_tdt OBJECT ${CLUSTERING_CORE_SOURCES})
target_include_directories(clustering_for_tdt PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp
)
target_compile_features(clustering_for_tdt PRIVATE cxx_std_17)

add_executable(tdt_bench
    tdt_cpu_bench.cpp
    $<TARGET_OBJECTS:clustering_for_tdt>
)

target_include_directories(tdt_bench PRIVATE
    ${ZSTD_INCLUDE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/../clustering_cpp
)
target_link_libraries(tdt_bench PRIVATE ${ZSTD_LIBRARY} OpenMP::OpenMP_CXX)

if(BZIP2_LIBRARY AND BZIP2_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_BZIP2=1)
    target_include_directories(tdt_bench PRIVATE ${BZIP2_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${BZIP2_LIBRARY})
endif()

if(LZ4_LIBRARY AND LZ4_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_LZ4=1)
    target_include_directories(tdt_bench PRIVATE ${LZ4_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${LZ4_LIBRARY})
endif()

if(SNAPPY_LIBRARY AND SNAPPY_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_SNAPPY=1)
    target_include_directories(tdt_bench PRIVATE ${SNAPPY_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${SNAPPY_LIBRARY})
endif()

if(ZLIB_LIBRARY AND ZLIB_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_ZLIB=1)
    target_include_directories(tdt_bench PRIVATE ${ZLIB_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${ZLIB_LIBRARY})
endif()

if(BLOSC_LIBRARY AND BLOSC_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_BLOSC=1)
    target_include_directories(tdt_bench PRIVATE ${BLOSC_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${BLOSC_LIBRARY})
endif()

if(FPZIP_LIBRARY AND FPZIP_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_FPZIP=1)
    target_include_directories(tdt_bench PRIVATE ${FPZIP_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${FPZIP_LIBRARY})
endif()

if(ZFP_LIBRARY AND ZFP_INCLUDE_DIR)
    target_compile_definitions(tdt_bench PRIVATE HAVE_ZFP=1)
    target_include_directories(tdt_bench PRIVATE ${ZFP_INCLUDE_DIR})
    target_link_libraries(tdt_bench PRIVATE ${ZFP_LIBRARY})
endif()

# Enable optimizations
if(MSVC)
    target_compile_options(tdt_bench PRIVATE /O2 /openmp)
else()
    target_compile_options(tdt_bench PRIVATE -O3 -fopenmp)
endif()

# ─── Optional GPU benchmark via nvcomp ───────────────────────────────────────
# Requires: CUDA toolkit + nvcomp 2.3+
# Install nvcomp: https://github.com/NVIDIA/nvcomp
find_package(CUDAToolkit QUIET)
find_package(nvcomp QUIET)

if(CUDAToolkit_FOUND AND nvcomp_FOUND)
    enable_language(CUDA)
    message(STATUS "CUDA ${CUDAToolkit_VERSION} found  – building tdt_gpu_bench")
    message(STATUS "nvcomp found at: ${nvcomp_DIR}")

    add_executable(tdt_gpu_bench tdt_gpu_bench.cu)

    set_property(TARGET tdt_gpu_bench PROPERTY CUDA_STANDARD 17)
    set_property(TARGET tdt_gpu_bench PROPERTY CXX_STANDARD  17)
    set_property(TARGET tdt_gpu_bench PROPERTY CUDA_ARCHITECTURES native)

    target_include_directories(tdt_gpu_bench PRIVATE
        ${ZSTD_INCLUDE_DIR}
        ${CMAKE_CURRENT_SOURCE_DIR}
    )

    target_link_libraries(tdt_gpu_bench PRIVATE
        nvcomp::nvcomp
        CUDA::cudart
        ${ZSTD_LIBRARY}
        OpenMP::OpenMP_CXX
    )

    target_compile_options(tdt_gpu_bench PRIVATE
        $<$<COMPILE_LANGUAGE:CUDA>:-O3 --use_fast_math>
        $<$<COMPILE_LANGUAGE:CXX>:-O3>
    )
else()
    if(NOT CUDAToolkit_FOUND)
        message(STATUS "CUDAToolkit not found – skipping tdt_gpu_bench")
    endif()
    if(NOT nvcomp_FOUND)
        message(STATUS "nvcomp not found – skipping tdt_gpu_bench")
    endif()
endif()

