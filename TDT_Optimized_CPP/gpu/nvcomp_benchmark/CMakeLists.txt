# Standalone build of the ORIGINAL GPU benchmark (nvCOMP). It is deliberately
# not part of the top-level project: the CPU library never depends on CUDA.
#
#   cmake -S gpu/nvcomp_benchmark -B build-gpu -DCMAKE_BUILD_TYPE=Release
#   cmake --build build-gpu
#
# Requires the CUDA toolkit, nvCOMP (https://github.com/NVIDIA/nvcomp) and
# Zstandard. The sources in this directory are unmodified copies of
# typed-data-transformation/new_tdt/{tdt_gpu_bench.cu,tdt.h,io_utils.h,zstd_bench.h}.
cmake_minimum_required(VERSION 3.20)
project(tdt_gpu_bench LANGUAGES CXX)

find_package(CUDAToolkit REQUIRED)
find_package(nvcomp REQUIRED)
find_package(OpenMP REQUIRED)
find_path(ZSTD_INCLUDE_DIR zstd.h REQUIRED)
find_library(ZSTD_LIBRARY zstd REQUIRED)
enable_language(CUDA)

add_executable(tdt_gpu_bench tdt_gpu_bench.cu)
set_property(TARGET tdt_gpu_bench PROPERTY CUDA_STANDARD 17)
set_property(TARGET tdt_gpu_bench PROPERTY CXX_STANDARD 17)
set_property(TARGET tdt_gpu_bench PROPERTY CUDA_ARCHITECTURES native)
target_include_directories(tdt_gpu_bench PRIVATE ${ZSTD_INCLUDE_DIR} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(tdt_gpu_bench PRIVATE nvcomp::nvcomp CUDA::cudart ${ZSTD_LIBRARY} OpenMP::OpenMP_CXX)
# The original build used --use_fast_math for the CUDA translation unit. That is
# harmless here because this benchmark performs no clustering: groupings are
# passed in explicitly (take them from `tdt inspect` on the CPU side).
target_compile_options(tdt_gpu_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:-O3 --use_fast_math>)
