add_executable(tdt_bench tdt_bench.cpp
  legacy/legacy_newtdt.cpp legacy/legacy_taco.cpp legacy/legacy_clustering.cpp)
target_link_libraries(tdt_bench PRIVATE tdt tdt_build_flags)

add_executable(tdt_microbench microbench.cpp)
target_link_libraries(tdt_microbench PRIVATE tdt tdt_build_flags)
target_include_directories(tdt_microbench PRIVATE ${PROJECT_SOURCE_DIR}/src)

# ---- optional baselines: the ORIGINAL implementations, compiled in place ----
# Their sources are referenced by path and never copied; warnings from that
# code are silenced so they do not hide warnings from this repository.
function(tdt_legacy_flags file)
  set_source_files_properties(${file} PROPERTIES COMPILE_OPTIONS "-w")
endfunction()

if(TDT_LEGACY_NEWTDT_DIR AND TDT_HAVE_ZSTD)
  if(NOT EXISTS "${TDT_LEGACY_NEWTDT_DIR}/tdt_zstd_bench.h")
    message(FATAL_ERROR "TDT_LEGACY_NEWTDT_DIR does not contain tdt_zstd_bench.h")
  endif()
  set_source_files_properties(legacy/legacy_newtdt.cpp PROPERTIES
    COMPILE_DEFINITIONS TDT_HAVE_LEGACY_NEWTDT
    INCLUDE_DIRECTORIES "${TDT_LEGACY_NEWTDT_DIR}")
  tdt_legacy_flags(legacy/legacy_newtdt.cpp)
  message(STATUS "Benchmark baseline legacy-newtdt: ${TDT_LEGACY_NEWTDT_DIR}")
endif()

if(TDT_LEGACY_TACO_DIR AND TDT_HAVE_ZSTD)
  if(NOT EXISTS "${TDT_LEGACY_TACO_DIR}/zstd_parallel.h")
    message(FATAL_ERROR "TDT_LEGACY_TACO_DIR does not contain zstd_parallel.h")
  endif()
  set_source_files_properties(legacy/legacy_taco.cpp PROPERTIES
    COMPILE_DEFINITIONS TDT_HAVE_LEGACY_TACO
    INCLUDE_DIRECTORIES "${TDT_LEGACY_TACO_DIR}")
  tdt_legacy_flags(legacy/legacy_taco.cpp)
  message(STATUS "Benchmark baseline legacy-taco: ${TDT_LEGACY_TACO_DIR}")
endif()

if(TDT_HAVE_ZSTD)
  target_link_libraries(tdt_bench PRIVATE ${TDT_ZSTD_TARGET})
endif()

if(TDT_LEGACY_CLUSTERING_DIR)
  find_path(TDT_MLPACK_INCLUDE_DIR mlpack/methods/kmeans/kmeans.hpp)
  find_library(TDT_ARMADILLO_LIBRARY armadillo)
  if(TDT_MLPACK_INCLUDE_DIR AND TDT_ARMADILLO_LIBRARY AND EXISTS "${TDT_LEGACY_CLUSTERING_DIR}/clustering_pick.cpp")
    add_library(tdt_legacy_clustering STATIC
      "${TDT_LEGACY_CLUSTERING_DIR}/clustering_features.cpp"
      "${TDT_LEGACY_CLUSTERING_DIR}/clustering_metrics.cpp"
      "${TDT_LEGACY_CLUSTERING_DIR}/clustering_pick.cpp")
    target_include_directories(tdt_legacy_clustering PUBLIC "${TDT_LEGACY_CLUSTERING_DIR}" "${TDT_MLPACK_INCLUDE_DIR}")
    target_compile_options(tdt_legacy_clustering PRIVATE -w)
    target_link_libraries(tdt_legacy_clustering PUBLIC ${TDT_ARMADILLO_LIBRARY} ${TDT_OPENMP_TARGET})
    set_source_files_properties(legacy/legacy_clustering.cpp PROPERTIES COMPILE_DEFINITIONS TDT_HAVE_LEGACY_CLUSTERING)
    tdt_legacy_flags(legacy/legacy_clustering.cpp)
    target_link_libraries(tdt_bench PRIVATE tdt_legacy_clustering)
    message(STATUS "Benchmark baseline legacy-clustering: ${TDT_LEGACY_CLUSTERING_DIR}")
  else()
    message(WARNING "TDT_LEGACY_CLUSTERING_DIR given, but mlpack/armadillo or the sources were not found: baseline disabled")
  endif()
endif()
