// Internal helpers: timing, threads, little-endian I/O, checksums.
#ifndef TDT_SRC_UTIL_INTERNAL_HPP
#define TDT_SRC_UTIL_INTERNAL_HPP

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>

#ifdef _OPENMP
#include <omp.h>
#endif

namespace tdt::detail {

inline double now_seconds() noexcept {
  using clock = std::chrono::steady_clock;
  return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

inline int resolve_threads(int requested) noexcept {
#ifdef _OPENMP
  const int hw = omp_get_max_threads();
  return requested > 0 ? requested : (hw > 0 ? hw : 1);
#else
  (void)requested;
  return 1;
#endif
}

inline int thread_index() noexcept {
#ifdef _OPENMP
  return omp_get_thread_num();
#else
  return 0;
#endif
}

// The container is little-endian. Supported targets (x86-64, AArch64 LE) are
// little-endian, so values are copied verbatim; a big-endian build is refused
// at compile time rather than silently producing incompatible files.
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "TDT container I/O requires a little-endian target"
#endif

template <typename T>
inline T load_le(const std::uint8_t* p) noexcept {
  T v;
  std::memcpy(&v, p, sizeof(T));
  return v;
}
template <typename T>
inline void store_le(std::uint8_t* p, T v) noexcept {
  std::memcpy(p, &v, sizeof(T));
}

/// XXH64 (Yann Collet's public specification), implemented from the spec.
std::uint64_t xxh64(const void* data, std::size_t len, std::uint64_t seed = 0) noexcept;

}  // namespace tdt::detail

#endif  // TDT_SRC_UTIL_INTERNAL_HPP
