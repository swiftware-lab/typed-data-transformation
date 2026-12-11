// XXH64 implemented from the published algorithm description
// (https://github.com/Cyan4973/xxHash/blob/dev/doc/xxhash_spec.md).
#include "util/internal.hpp"

namespace tdt::detail {

namespace {
constexpr std::uint64_t P1 = 0x9E3779B185EBCA87ULL;
constexpr std::uint64_t P2 = 0xC2B2AE3D27D4EB4FULL;
constexpr std::uint64_t P3 = 0x165667B19E3779F9ULL;
constexpr std::uint64_t P4 = 0x85EBCA77C2B2AE63ULL;
constexpr std::uint64_t P5 = 0x27D4EB2F165667C5ULL;

inline std::uint64_t rotl(std::uint64_t x, int r) noexcept { return (x << r) | (x >> (64 - r)); }
inline std::uint64_t round1(std::uint64_t acc, std::uint64_t input) noexcept {
  return rotl(acc + input * P2, 31) * P1;
}
inline std::uint64_t merge(std::uint64_t h, std::uint64_t v) noexcept {
  return (h ^ round1(0, v)) * P1 + P4;
}
}  // namespace

std::uint64_t xxh64(const void* data, std::size_t len, std::uint64_t seed) noexcept {
  const auto* p = static_cast<const std::uint8_t*>(data);
  const std::uint8_t* const end = p + len;
  std::uint64_t h;
  if (len >= 32) {
    std::uint64_t v1 = seed + P1 + P2, v2 = seed + P2, v3 = seed, v4 = seed - P1;
    const std::uint8_t* const limit = end - 32;
    do {
      v1 = round1(v1, load_le<std::uint64_t>(p));
      v2 = round1(v2, load_le<std::uint64_t>(p + 8));
      v3 = round1(v3, load_le<std::uint64_t>(p + 16));
      v4 = round1(v4, load_le<std::uint64_t>(p + 24));
      p += 32;
    } while (p <= limit);
    h = rotl(v1, 1) + rotl(v2, 7) + rotl(v3, 12) + rotl(v4, 18);
    h = merge(h, v1);
    h = merge(h, v2);
    h = merge(h, v3);
    h = merge(h, v4);
  } else {
    h = seed + P5;
  }
  h += static_cast<std::uint64_t>(len);
  while (p + 8 <= end) {
    h ^= round1(0, load_le<std::uint64_t>(p));
    h = rotl(h, 27) * P1 + P4;
    p += 8;
  }
  if (p + 4 <= end) {
    h ^= static_cast<std::uint64_t>(load_le<std::uint32_t>(p)) * P1;
    h = rotl(h, 23) * P2 + P3;
    p += 4;
  }
  while (p < end) {
    h ^= static_cast<std::uint64_t>(*p++) * P5;
    h = rotl(h, 11) * P1;
  }
  h ^= h >> 33;
  h *= P2;
  h ^= h >> 29;
  h *= P3;
  h ^= h >> 32;
  return h;
}

}  // namespace tdt::detail
