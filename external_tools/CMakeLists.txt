cmake_minimum_required(VERSION 3.20)
project(zstd-test-project CXX C)

# Allow old-style FetchContent_Populate calls (if any subdirs use them)
if(POLICY CMP0169)
    cmake_policy(SET CMP0169 OLD)
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Make user installs (~/.local) visible for find_package (e.g., Blosc2)
list(PREPEND CMAKE_PREFIX_PATH "$ENV{HOME}/.local" "/usr/local")

include(FetchContent)

# ---------------------------- Dependencies ----------------------------

# Zlib
find_package(ZLIB REQUIRED)

# OpenMP
find_package(OpenMP REQUIRED)

# ----- ZSTD: prefer system, fallback to building it -----
option(USE_SYSTEM_ZSTD "Use system-installed zstd if available" ON)

unset(ZSTD_TARGET)

if (USE_SYSTEM_ZSTD)
    # 1) Config mode (exported by modern zstd installs)
    find_package(zstd QUIET CONFIG)
    if (TARGET zstd::libzstd_shared)
        set(ZSTD_TARGET zstd::libzstd_shared)
    elseif (TARGET zstd::libzstd_static)
        set(ZSTD_TARGET zstd::libzstd_static)
    endif()

    # 2) Module mode (CMake’s FindZSTD) -> ZSTD::ZSTD
    if (NOT ZSTD_TARGET)
        find_package(ZSTD QUIET)
        if (TARGET ZSTD::ZSTD)
            set(ZSTD_TARGET ZSTD::ZSTD)
        endif()
    endif()

    # 3) pkg-config (most distros use 'libzstd', some use 'zstd')
    if (NOT ZSTD_TARGET)
        find_package(PkgConfig QUIET)
        if (PkgConfig_FOUND)
            pkg_check_modules(LIBZSTD QUIET IMPORTED_TARGET libzstd)
            if (TARGET PkgConfig::LIBZSTD)
                set(ZSTD_TARGET PkgConfig::LIBZSTD)
            else()
                pkg_check_modules(ZSTD QUIET IMPORTED_TARGET zstd)
                if (TARGET PkgConfig::ZSTD)
                    set(ZSTD_TARGET PkgConfig::ZSTD)
                endif()
            endif()
        endif()
    endif()

    # 4) Raw library/include -> create an IMPORTED target
    if (NOT ZSTD_TARGET)
        find_library(ZSTD_LIB NAMES zstd PATHS /usr/local/lib /usr/lib)
        find_path(ZSTD_INCLUDE_DIR NAMES zstd.h PATHS /usr/local/include /usr/include)
        if (ZSTD_LIB AND ZSTD_INCLUDE_DIR)
            add_library(ZSTD::ZSTD UNKNOWN IMPORTED)
            set_target_properties(ZSTD::ZSTD PROPERTIES
                    IMPORTED_LOCATION "${ZSTD_LIB}"
                    INTERFACE_INCLUDE_DIRECTORIES "${ZSTD_INCLUDE_DIR}")
            set(ZSTD_TARGET ZSTD::ZSTD)
        endif()
    endif()
endif()

# 5) Fallback: build zstd from source
if (NOT ZSTD_TARGET)
    include(FetchContent)
    FetchContent_Declare(
            zstd
            GIT_REPOSITORY https://github.com/facebook/zstd.git
            GIT_TAG v1.5.6
    )
    FetchContent_MakeAvailable(zstd)
    # Subdir names used by zstd’s CMake
    if (TARGET libzstd_static)
        set(ZSTD_TARGET libzstd_static)
    elseif (TARGET libzstd_shared)
        set(ZSTD_TARGET libzstd_shared)
    else()
        message(FATAL_ERROR "Could not locate or build a zstd CMake target.")
    endif()
endif()

message(STATUS "Using ZSTD target: ${ZSTD_TARGET}")


# cxxopts
FetchContent_Declare(
        cxxopts
        GIT_REPOSITORY https://github.com/jarro2783/cxxopts.git
        GIT_TAG v2.2.1
)
FetchContent_GetProperties(cxxopts)
if (NOT cxxopts_POPULATED)
    FetchContent_Populate(cxxopts)
    set(CXXOPTS_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    add_subdirectory(${cxxopts_SOURCE_DIR} ${cxxopts_BINARY_DIR} EXCLUDE_FROM_ALL)
endif()

# LZ4 (pin to a release)
FetchContent_Declare(
        lz4
        GIT_REPOSITORY https://github.com/lz4/lz4.git
        GIT_TAG v1.10.0
)
FetchContent_GetProperties(lz4)
if (NOT lz4_POPULATED)
    FetchContent_Populate(lz4)
    add_subdirectory(${lz4_SOURCE_DIR}/build/cmake ${lz4_BINARY_DIR})
endif()

# Snappy
FetchContent_Declare(
        snappy
        GIT_REPOSITORY https://github.com/google/snappy.git
        GIT_TAG 1.1.10
)
FetchContent_GetProperties(snappy)
if (NOT snappy_POPULATED)
    FetchContent_Populate(snappy)
    set(SNAPPY_BUILD_BENCHMARKS OFF CACHE BOOL "" FORCE)
    set(SNAPPY_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    add_subdirectory(${snappy_SOURCE_DIR} ${snappy_BINARY_DIR})
endif()

# Google Benchmark
FetchContent_Declare(
        benchmark
        GIT_REPOSITORY https://github.com/google/benchmark.git
        GIT_TAG v1.9.4
)
FetchContent_GetProperties(benchmark)
if (NOT benchmark_POPULATED)
    FetchContent_Populate(benchmark)
    set(BENCHMARK_ENABLE_TESTING OFF CACHE BOOL "" FORCE)
    add_subdirectory(${benchmark_SOURCE_DIR} ${benchmark_BINARY_DIR})
endif()

# bzip2 (static)
FetchContent_Declare(
        bzip2
        GIT_REPOSITORY https://gitlab.com/bzip2/bzip2.git
        GIT_TAG master
)
FetchContent_GetProperties(bzip2)
if (NOT bzip2_POPULATED)
    FetchContent_Populate(bzip2)
    set(BZIP2_VERSION "1.0.8")
    configure_file(${bzip2_SOURCE_DIR}/bz_version.h.in ${bzip2_SOURCE_DIR}/bz_version.h @ONLY)
    add_library(bzip2 STATIC
            ${bzip2_SOURCE_DIR}/blocksort.c
            ${bzip2_SOURCE_DIR}/huffman.c
            ${bzip2_SOURCE_DIR}/crctable.c
            ${bzip2_SOURCE_DIR}/randtable.c
            ${bzip2_SOURCE_DIR}/compress.c
            ${bzip2_SOURCE_DIR}/decompress.c
            ${bzip2_SOURCE_DIR}/bzlib.c
    )
    target_include_directories(bzip2 PRIVATE ${bzip2_SOURCE_DIR})
endif()

# ---------------------------- Blosc2 detection (optional) ----------------------------
find_package(Blosc2 QUIET CONFIG)
set(BLOSC2_TARGET "")

if (Blosc2_FOUND)
    foreach(cand IN ITEMS
            Blosc2::blosc2             # meta INTERFACE (links to shared)
            Blosc2::blosc2_shared      # shared
            blosc2_shared              # alt name
            blosc2_static              # static
    )
        if (TARGET ${cand})
            set(BLOSC2_TARGET ${cand})
            break()
        endif()
    endforeach()
endif()

if (NOT BLOSC2_TARGET)
    find_package(PkgConfig QUIET)
    if (PkgConfig_FOUND)
        pkg_check_modules(BLOSC2 QUIET IMPORTED_TARGET blosc2)
        if (TARGET PkgConfig::BLOSC2)
            set(BLOSC2_TARGET PkgConfig::BLOSC2)
        endif()
    endif()
endif()

message(STATUS "Blosc2_FOUND=${Blosc2_FOUND}")
message(STATUS "BLOSC2_TARGET='${BLOSC2_TARGET}'")

# ---------------------------- Target ----------------------------
add_executable(parallel-test
        # sources / headers
        zstd_parallel.h
        profiling_info.h
        decompose.h
        decompose-new1.cpp
        lz4_parallel.h
        snappy_parallel.h
        zlib-parallel.h
        bzib_parallel.h
        blosc2_parallel.h # header only; NO blosc2_parallel.cpp
)

# Include dirs
target_include_directories(parallel-test PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/profiles
        ${PROJECT_SOURCE_DIR}/external/gorilla
        ${cxxopts_SOURCE_DIR}/include
        ${lz4_SOURCE_DIR}/lib
        ${bzip2_SOURCE_DIR}
        ${CMAKE_SOURCE_DIR}/external/half
        ${CMAKE_CURRENT_SOURCE_DIR}
        ${PROJECT_SOURCE_DIR}/external_tools
        ${PROJECT_SOURCE_DIR}/external/gorilla
)

# fastlz static lib
add_library(fastlz STATIC fastlz.c)
target_link_libraries(parallel-test PRIVATE fastlz)

# Link the rest
target_link_libraries(parallel-test PRIVATE
        ${ZSTD_TARGET}
        benchmark::benchmark
        OpenMP::OpenMP_CXX
        lz4
        snappy
        ZLIB::ZLIB
        bzip2
        ${BLOSC2_TARGET}
)

# Optional Blosc2 link/define (AFTER the executable exists)
if (BLOSC2_TARGET)
    target_link_libraries(parallel-test PRIVATE ${BLOSC2_TARGET})
    target_compile_definitions(parallel-test PRIVATE TDT_HAVE_BLOSC2=1)
else()
    message(WARNING "Blosc2 not found. That's fine; Blosc section will be disabled if you guard it in code.")
endif()

# ---------------------------- half.hpp downloader ----------------------------
set(HALF_HPP_DIR ${CMAKE_SOURCE_DIR}/external/half)
set(HALF_HPP_FILE ${HALF_HPP_DIR}/half.hpp)
file(MAKE_DIRECTORY ${HALF_HPP_DIR})
if (NOT EXISTS ${HALF_HPP_FILE})
    message(STATUS "Downloading half.hpp from GitHub...")
    file(DOWNLOAD
            https://raw.githubusercontent.com/halffloat/half/master/half.hpp
            ${HALF_HPP_FILE}
            SHOW_PROGRESS
            STATUS status
            LOG log
    )
    list(GET status 0 status_code)
    list(GET status 1 status_string)
    if (NOT status_code EQUAL 0)
        message(FATAL_ERROR "Failed to download half.hpp: ${status_string}\nLog:\n${log}")
    endif()
endif()
target_include_directories(parallel-test PRIVATE ${CMAKE_SOURCE_DIR}/external/half)

# ---------------------------- SIMD flags ----------------------------
include(CheckCXXCompilerFlag)
check_cxx_compiler_flag("-mavx2" HAS_AVX2)
if (HAS_AVX2)
    add_compile_options(-mavx2 -mfma)
endif()
