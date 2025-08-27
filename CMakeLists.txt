cmake_minimum_required(VERSION 3.20)

project(big-data CXX C)

# =========================================
# Basics
# =========================================
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Make user installs (~/.local) visible for find_package (for Blosc2 etc.)
list(PREPEND CMAKE_PREFIX_PATH "$ENV{HOME}/.local")

# We’ll need FetchContent for a few deps
include(FetchContent)

# =========================================
# OpenMP
# =========================================
find_package(OpenMP REQUIRED)

# =========================================
# ZSTD: prefer system package; fallback to a small FetchContent sub-build
# Exposes: project_zstd (INTERFACE) to link against from subdirs
# =========================================
option(USE_SYSTEM_ZSTD "Use system-installed zstd if available" ON)

if (USE_SYSTEM_ZSTD)
    # Try config-mode first (exports zstd::libzstd_shared/static on some distros)
    find_package(zstd QUIET CONFIG)
    if (NOT zstd_FOUND)
        # Then the classic module (FindZSTD.cmake) exporting ZSTD::ZSTD
        find_package(ZSTD QUIET)
    endif()
endif()

if (zstd_FOUND)
    set(ZSTD_FOUND TRUE)
    if (TARGET zstd::libzstd_shared)
        set(ZSTD_TARGET zstd::libzstd_shared)
    elseif (TARGET zstd::libzstd_static)
        set(ZSTD_TARGET zstd::libzstd_static)
    endif()
elseif (ZSTD_FOUND)
    set(ZSTD_TARGET ZSTD::ZSTD)
else()
    # Fallback: fetch zstd repo (more robust than tarball with ExternalProject)
    # Keep sub-build small
    set(ZSTD_BUILD_STATIC ON  CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_SHARED OFF CACHE BOOL "" FORCE)
    set(ZSTD_MULTITHREAD_SUPPORT ON CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_TESTS    OFF CACHE BOOL "" FORCE)
    set(ZSTD_BUILD_CONTRIB  OFF CACHE BOOL "" FORCE)

    FetchContent_Declare(
            zstd
            GIT_REPOSITORY https://github.com/facebook/zstd.git
            GIT_TAG v1.5.6
    )
    FetchContent_MakeAvailable(zstd)

    if (TARGET libzstd_shared)
        set(ZSTD_TARGET libzstd_shared)
    else()
        set(ZSTD_TARGET libzstd_static)
    endif()
endif()

# Create a stable interface target subprojects can link to
add_library(project_zstd INTERFACE)
if (DEFINED ZSTD_TARGET)
    target_link_libraries(project_zstd INTERFACE ${ZSTD_TARGET})
else()
    message(FATAL_ERROR "Zstd not found and fetch failed; cannot continue.")
endif()

# =========================================
# Blosc2 (optional): prefer installed package; fallback to pkg-config
# Exposes: project_blosc2 (INTERFACE) to link; is a no-op if not found
# =========================================
find_package(Blosc2 QUIET CONFIG)            # will find ~/.local if prefix path above is set
if (NOT Blosc2_FOUND)
    find_package(PkgConfig QUIET)
    if (PkgConfig_FOUND)
        pkg_check_modules(BLOSC2 QUIET IMPORTED_TARGET blosc2)
    endif()
endif()

add_library(project_blosc2 INTERFACE)
if (Blosc2_FOUND)
    target_link_libraries(project_blosc2 INTERFACE Blosc2::Blosc2)
    target_compile_definitions(project_blosc2 INTERFACE TDT_HAVE_BLOSC2=1)
elseif (TARGET PkgConfig::BLOSC2)
    target_link_libraries(project_blosc2 INTERFACE PkgConfig::BLOSC2)
    target_compile_definitions(project_blosc2 INTERFACE TDT_HAVE_BLOSC2=1)
else()
    message(WARNING "Blosc2 not found. Set CMAKE_PREFIX_PATH=~/.local or Blosc2_DIR if you need it.")
endif()

# =========================================
# argparse via FetchContent (as you had)
# =========================================
FetchContent_Declare(
        argparse
        GIT_REPOSITORY https://github.com/p-ranav/argparse.git
)
FetchContent_MakeAvailable(argparse)

# Export a simple interface for argparse include dirs (optional)
add_library(project_argparse INTERFACE)
target_include_directories(project_argparse INTERFACE ${argparse_SOURCE_DIR}/include)

# =========================================
# Export OpenMP interface target for consistency (optional)
# =========================================
add_library(project_openmp INTERFACE)
target_link_libraries(project_openmp INTERFACE OpenMP::OpenMP_CXX)

# =========================================
# Subprojects
# In external_tools CMakeLists, you can now link:
#   project_zstd, project_blosc2, project_argparse, project_openmp
# =========================================
add_subdirectory(external_tools)
