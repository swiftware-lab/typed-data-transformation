cmake_minimum_required(VERSION 3.16)
project(TDT VERSION 1.0.0 LANGUAGES C CXX
        DESCRIPTION "Typed Data Transformation for general-purpose lossless floating-point compression")

# ----------------------------------------------------------------- options ---
option(TDT_BUILD_TOOLS      "Build the tdt command-line tool"                 ON)
option(TDT_BUILD_TESTS      "Build the test suite"                            ON)
option(TDT_BUILD_BENCHMARKS "Build the benchmark driver"                      ON)
option(TDT_BUILD_EXAMPLES   "Build the examples"                              ON)
option(TDT_USE_OPENMP       "Parallelise with OpenMP"                         ON)
option(TDT_WITH_ZSTD        "Enable the Zstandard backend (if found)"         ON)
option(TDT_WITH_LZ4         "Enable the LZ4 backend (if found)"               ON)
option(TDT_WITH_SNAPPY      "Enable the Snappy backend (if found)"            ON)
option(TDT_WITH_ZLIB        "Enable the zlib backend (if found)"              ON)
option(TDT_WITH_BZIP2       "Enable the bzip2 backend (if found)"             ON)
option(TDT_FETCH_MISSING    "Download and build backends that are not installed" OFF)
option(TDT_NATIVE           "Tune for the build machine (-march=native)"      OFF)
option(TDT_WERROR           "Treat warnings as errors"                        OFF)
set(TDT_SANITIZE "" CACHE STRING "Sanitizers to enable: address, undefined, thread, or a ;-list")
set(TDT_LEGACY_NEWTDT_DIR "" CACHE PATH
    "Path to the original typed-data-transformation/new_tdt directory (benchmark baseline)")
set(TDT_LEGACY_TACO_DIR "" CACHE PATH
    "Path to the original tdt-taco/external_tools directory (benchmark baseline)")
set(TDT_LEGACY_CLUSTERING_DIR "" CACHE PATH
    "Path to the original typed-data-transformation/clustering_cpp directory (needs mlpack)")

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 99)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")

# Numerical safety: the grouping decision depends on floating-point feature
# arithmetic, so value-changing optimisations (-ffast-math, -Ofast,
# -funsafe-math-optimizations) are never enabled, and contraction of a*b+c into
# FMA is disabled so that every build computes bit-identical features.
add_library(tdt_build_flags INTERFACE)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(tdt_build_flags INTERFACE -Wall -Wextra -Wshadow -Wconversion
                         -Wno-sign-conversion -ffp-contract=off)
  if(TDT_WERROR)
    target_compile_options(tdt_build_flags INTERFACE -Werror)
  endif()
  if(TDT_NATIVE)
    target_compile_options(tdt_build_flags INTERFACE -march=native)
  endif()
elseif(MSVC)
  target_compile_options(tdt_build_flags INTERFACE /W4 /fp:precise)
endif()
if(TDT_SANITIZE)
  string(REPLACE ";" "," _tdt_san "${TDT_SANITIZE}")
  target_compile_options(tdt_build_flags INTERFACE -fsanitize=${_tdt_san} -fno-omit-frame-pointer)
  target_link_options(tdt_build_flags INTERFACE -fsanitize=${_tdt_san})
endif()

# ------------------------------------------------------------ dependencies ---
include(TdtDependencies)

# ----------------------------------------------------------------- library ---
add_library(tdt
  third_party/fastlz/fastlz.c
  src/util/types.cpp
  src/util/options.cpp
  src/util/xxh64.cpp
  src/util/mapped_file.cpp
  src/features/features.cpp
  src/clustering/linkage.cpp
  src/clustering/metrics.cpp
  src/clustering/select.cpp
  src/transform/pack.cpp
  src/compression/registry.cpp
  src/compression/store.cpp
  src/compression/huffman.cpp
  src/compression/fastlz.cpp
  src/parallel/container.cpp
  src/parallel/pipeline.cpp)
add_library(TDT::tdt ALIAS tdt)
target_include_directories(tdt
  PUBLIC  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include> $<INSTALL_INTERFACE:include>
  PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src ${CMAKE_CURRENT_SOURCE_DIR}/third_party/fastlz)
# FastLZ is third-party C code compiled into the library: keep its warnings
# out of this project's -Wall/-Werror build.
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  set_source_files_properties(third_party/fastlz/fastlz.c PROPERTIES COMPILE_OPTIONS "-w")
endif()
target_link_libraries(tdt PRIVATE $<BUILD_INTERFACE:tdt_build_flags>)
if(TDT_OPENMP_TARGET)
  target_link_libraries(tdt PUBLIC ${TDT_OPENMP_TARGET})
endif()
foreach(_b ZSTD LZ4 SNAPPY ZLIB BZIP2)
  if(TDT_HAVE_${_b})
    string(TOLOWER ${_b} _lb)
    target_sources(tdt PRIVATE src/compression/${_lb}.cpp)
    target_compile_definitions(tdt PRIVATE TDT_HAVE_${_b})
    target_link_libraries(tdt PRIVATE ${TDT_${_b}_TARGET})
  endif()
endforeach()

# ---------------------------------------------------------------- binaries ---
if(TDT_BUILD_TOOLS)
  add_executable(tdt_cli tools/tdt_cli.cpp)
  set_target_properties(tdt_cli PROPERTIES OUTPUT_NAME tdt)
  target_link_libraries(tdt_cli PRIVATE tdt tdt_build_flags)
endif()
if(TDT_BUILD_EXAMPLES)
  add_executable(example_roundtrip examples/roundtrip.cpp)
  target_link_libraries(example_roundtrip PRIVATE tdt tdt_build_flags)
endif()
if(TDT_BUILD_BENCHMARKS)
  add_subdirectory(benchmarks)
endif()
if(TDT_BUILD_TESTS)
  enable_testing()
  add_subdirectory(tests)
endif()

# ----------------------------------------------------------------- install ---
include(GNUInstallDirs)
install(DIRECTORY include/tdt DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(TARGETS tdt ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR} LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR})
if(TDT_BUILD_TOOLS)
  install(TARGETS tdt_cli RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
endif()

message(STATUS "TDT backends: store, huffman and fastlz are always built")
foreach(_b ZSTD LZ4 SNAPPY ZLIB BZIP2)
  if(TDT_HAVE_${_b})
    message(STATUS "  ${_b}: enabled (${TDT_${_b}_TARGET})")
  else()
    message(STATUS "  ${_b}: NOT available")
  endif()
endforeach()
