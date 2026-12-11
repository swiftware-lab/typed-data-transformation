# Locates OpenMP and the backend compression libraries.
#
# Every backend is optional. For each one the search order is
#   1. CMake package config (zstd::libzstd_*, lz4::lz4, Snappy::snappy, ...)
#   2. pkg-config
#   3. plain find_library / find_path
#   4. (only with -DTDT_FETCH_MISSING=ON) FetchContent from the upstream repository
# Result variables: TDT_HAVE_<NAME> and TDT_<NAME>_TARGET.

set(TDT_OPENMP_TARGET "")
if(TDT_USE_OPENMP)
  find_package(OpenMP COMPONENTS CXX)
  if(OpenMP_CXX_FOUND)
    set(TDT_OPENMP_TARGET OpenMP::OpenMP_CXX)
  else()
    message(WARNING "OpenMP not found: TDT will be built single-threaded")
  endif()
endif()

find_package(PkgConfig QUIET)
include(FetchContent)
if(TDT_FETCH_MISSING AND NOT DEFINED CMAKE_POLICY_VERSION_MINIMUM)
  # Some upstream build files still declare cmake_minimum_required(<3.5),
  # which CMake 4 rejects unless this is set.
  set(CMAKE_POLICY_VERSION_MINIMUM 3.5)
endif()

# tdt_find_raw(<NAME> <header> <lib names...>): creates imported target tdt_dep_<name>.
function(tdt_find_raw NAME HEADER)
  string(TOLOWER ${NAME} _l)
  find_path(TDT_${NAME}_INCLUDE_DIR NAMES ${HEADER})
  find_library(TDT_${NAME}_LIBRARY NAMES ${ARGN})
  if(TDT_${NAME}_INCLUDE_DIR AND TDT_${NAME}_LIBRARY)
    add_library(tdt_dep_${_l} UNKNOWN IMPORTED)
    set_target_properties(tdt_dep_${_l} PROPERTIES
      IMPORTED_LOCATION "${TDT_${NAME}_LIBRARY}"
      INTERFACE_INCLUDE_DIRECTORIES "${TDT_${NAME}_INCLUDE_DIR}")
    set(TDT_${NAME}_TARGET tdt_dep_${_l} PARENT_SCOPE)
    set(TDT_HAVE_${NAME} TRUE PARENT_SCOPE)
  endif()
endfunction()

# ---- Zstandard ----
set(TDT_HAVE_ZSTD FALSE)
if(TDT_WITH_ZSTD)
  find_package(zstd CONFIG QUIET)
  if(TARGET zstd::libzstd_shared)
    set(TDT_ZSTD_TARGET zstd::libzstd_shared)
    set(TDT_HAVE_ZSTD TRUE)
  elseif(TARGET zstd::libzstd_static)
    set(TDT_ZSTD_TARGET zstd::libzstd_static)
    set(TDT_HAVE_ZSTD TRUE)
  else()
    tdt_find_raw(ZSTD zstd.h zstd)
  endif()
  if(NOT TDT_HAVE_ZSTD AND TDT_FETCH_MISSING)
    set(ZSTD_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_SHARED OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(zstd GIT_REPOSITORY https://github.com/facebook/zstd.git GIT_TAG v1.5.6
                         GIT_SHALLOW TRUE SOURCE_SUBDIR build/cmake)
    FetchContent_MakeAvailable(zstd)
    target_include_directories(libzstd_static INTERFACE $<BUILD_INTERFACE:${zstd_SOURCE_DIR}/lib>)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(libzstd_static PRIVATE -w)
    endif()
    set(TDT_ZSTD_TARGET libzstd_static)
    set(TDT_HAVE_ZSTD TRUE)
  endif()
endif()

# ---- LZ4 ----
set(TDT_HAVE_LZ4 FALSE)
if(TDT_WITH_LZ4)
  find_package(lz4 CONFIG QUIET)
  if(TARGET lz4::lz4)
    set(TDT_LZ4_TARGET lz4::lz4)
    set(TDT_HAVE_LZ4 TRUE)
  elseif(TARGET LZ4::lz4_shared)
    set(TDT_LZ4_TARGET LZ4::lz4_shared)
    set(TDT_HAVE_LZ4 TRUE)
  elseif(TARGET LZ4::lz4_static)
    set(TDT_LZ4_TARGET LZ4::lz4_static)
    set(TDT_HAVE_LZ4 TRUE)
  else()
    tdt_find_raw(LZ4 lz4hc.h lz4)
  endif()
  if(NOT TDT_HAVE_LZ4 AND TDT_FETCH_MISSING)
    set(LZ4_BUILD_CLI OFF CACHE BOOL "" FORCE)
    set(LZ4_BUILD_LEGACY_LZ4C OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(lz4 GIT_REPOSITORY https://github.com/lz4/lz4.git GIT_TAG v1.9.4
                         GIT_SHALLOW TRUE SOURCE_SUBDIR build/cmake)
    FetchContent_MakeAvailable(lz4)
    set(TDT_LZ4_TARGET lz4_static)
    set(TDT_HAVE_LZ4 TRUE)
  endif()
endif()

# ---- Snappy ----
set(TDT_HAVE_SNAPPY FALSE)
if(TDT_WITH_SNAPPY)
  find_package(Snappy CONFIG QUIET)
  if(TARGET Snappy::snappy)
    set(TDT_SNAPPY_TARGET Snappy::snappy)
    set(TDT_HAVE_SNAPPY TRUE)
  else()
    tdt_find_raw(SNAPPY snappy.h snappy)
  endif()
  if(NOT TDT_HAVE_SNAPPY AND TDT_FETCH_MISSING)
    set(SNAPPY_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(SNAPPY_BUILD_BENCHMARKS OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(snappy GIT_REPOSITORY https://github.com/google/snappy.git GIT_TAG 1.1.10
                         GIT_SHALLOW TRUE)
    FetchContent_MakeAvailable(snappy)
    set(TDT_SNAPPY_TARGET snappy)
    set(TDT_HAVE_SNAPPY TRUE)
  endif()
endif()

# ---- zlib ----
set(TDT_HAVE_ZLIB FALSE)
if(TDT_WITH_ZLIB)
  find_package(ZLIB QUIET)
  if(ZLIB_FOUND)
    set(TDT_ZLIB_TARGET ZLIB::ZLIB)
    set(TDT_HAVE_ZLIB TRUE)
  endif()
endif()

# ---- bzip2 ----
set(TDT_HAVE_BZIP2 FALSE)
if(TDT_WITH_BZIP2)
  find_package(BZip2 QUIET)
  if(BZIP2_FOUND)
    set(TDT_BZIP2_TARGET BZip2::BZip2)
    set(TDT_HAVE_BZIP2 TRUE)
  endif()
  if(NOT TDT_HAVE_BZIP2 AND TDT_FETCH_MISSING)
    # bzip2 1.0.8 ships no CMake build: compile its seven library sources.
    # GitHub mirror of the upstream repository (https://gitlab.com/bzip2/bzip2).
    FetchContent_Declare(bzip2 GIT_REPOSITORY https://github.com/libarchive/bzip2.git GIT_TAG bzip2-1.0.8
                         GIT_SHALLOW TRUE)
    FetchContent_GetProperties(bzip2)
    if(NOT bzip2_POPULATED)
      FetchContent_Populate(bzip2)
    endif()
    add_library(tdt_dep_bzip2 STATIC
      ${bzip2_SOURCE_DIR}/blocksort.c ${bzip2_SOURCE_DIR}/huffman.c ${bzip2_SOURCE_DIR}/crctable.c
      ${bzip2_SOURCE_DIR}/randtable.c ${bzip2_SOURCE_DIR}/compress.c ${bzip2_SOURCE_DIR}/decompress.c
      ${bzip2_SOURCE_DIR}/bzlib.c)
    target_include_directories(tdt_dep_bzip2 PUBLIC ${bzip2_SOURCE_DIR})
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(tdt_dep_bzip2 PRIVATE -w)
    endif()
    set(TDT_BZIP2_TARGET tdt_dep_bzip2)
    set(TDT_HAVE_BZIP2 TRUE)
  endif()
endif()
