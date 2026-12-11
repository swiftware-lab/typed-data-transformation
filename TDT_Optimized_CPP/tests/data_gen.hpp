// Deterministic test/benchmark data generators shared by tests and benchmarks.
#ifndef TDT_TESTS_DATA_GEN_HPP
#define TDT_TESTS_DATA_GEN_HPP

#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <string>
#include <vector>

namespace gen {

struct Rng {
  std::uint64_t s;
  explicit Rng(std::uint64_t seed) : s(seed) {}
  std::uint64_t next() {
    std::uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
  }
  double uniform() { return static_cast<double>(next() >> 11) * 0x1.0p-53; }
  double normal() {  // Box-Muller
    const double u = uniform() + 0x1.0p-54, v = uniform();
    return std::sqrt(-2.0 * std::log(u)) * std::cos(6.283185307179586 * v);
  }
};

/// IEEE 754 binary16 encoding of a double (round-to-nearest-even), used only to
/// synthesise float16 test data.
inline std::uint16_t to_half(double d) {
  const float f = static_cast<float>(d);
  std::uint32_t x;
  std::memcpy(&x, &f, 4);
  const std::uint32_t sign = (x >> 16) & 0x8000u;
  const int exp = static_cast<int>((x >> 23) & 0xff) - 127 + 15;
  std::uint32_t man = x & 0x7fffffu;
  if (((x >> 23) & 0xff) == 0xff) return static_cast<std::uint16_t>(sign | 0x7c00u | (man ? 0x200u : 0));
  if (exp >= 31) return static_cast<std::uint16_t>(sign | 0x7c00u);
  if (exp <= 0) {
    if (exp < -10) return static_cast<std::uint16_t>(sign);
    man |= 0x800000u;
    const int shift = 14 - exp;
    std::uint32_t h = man >> shift;
    if ((man >> (shift - 1)) & 1u) ++h;
    return static_cast<std::uint16_t>(sign | h);
  }
  std::uint32_t h = (static_cast<std::uint32_t>(exp) << 10) | (man >> 13);
  if (man & 0x1000u) ++h;
  return static_cast<std::uint16_t>(sign | h);
}

template <typename F>
std::vector<std::uint8_t> fill(std::size_t values, int width, F&& value_at) {
  std::vector<std::uint8_t> out(values * static_cast<std::size_t>(width));
  for (std::size_t i = 0; i < values; ++i) {
    const double v = value_at(i);
    std::uint8_t* p = out.data() + i * static_cast<std::size_t>(width);
    if (width == 8) {
      std::memcpy(p, &v, 8);
    } else if (width == 4) {
      const float f = static_cast<float>(v);
      std::memcpy(p, &f, 4);
    } else {
      const std::uint16_t h = to_half(v);
      std::memcpy(p, &h, 2);
    }
  }
  return out;
}

/// Named synthetic datasets. Every kind is deterministic in (values, width, seed).
///   smooth    slowly varying signal + small noise (time-series like)
///   walk      random walk (HPC/observational like)
///   decimal   values with 2 decimal digits (database prices)
///   sparse    mostly zero with occasional values
///   noise     uniform random bytes (incompressible)
///   constant  a single repeated value
///   mixed     piecewise regimes (stresses per-block entropy variation)
inline std::vector<std::uint8_t> make(const std::string& kind, std::size_t values, int width,
                                      std::uint64_t seed = 1) {
  Rng r(seed);
  if (kind == "noise") {
    std::vector<std::uint8_t> out(values * static_cast<std::size_t>(width));
    for (auto& b : out) b = static_cast<std::uint8_t>(r.next());
    return out;
  }
  if (kind == "constant") return fill(values, width, [](std::size_t) { return 3.141592653589793; });
  if (kind == "smooth")
    return fill(values, width, [&](std::size_t i) {
      return 100.0 + 50.0 * std::sin(static_cast<double>(i) * 1e-3) + 0.05 * r.normal();
    });
  if (kind == "walk") {
    double x = 1000.0;
    return fill(values, width, [&](std::size_t) { return x += r.normal(); });
  }
  if (kind == "decimal")
    return fill(values, width, [&](std::size_t) { return std::floor(r.uniform() * 100000.0) / 100.0; });
  if (kind == "sparse")
    return fill(values, width, [&](std::size_t) { return r.uniform() < 0.05 ? r.normal() * 10.0 : 0.0; });
  if (kind == "mixed") {
    double x = 0.0;
    return fill(values, width, [&](std::size_t i) {
      const std::size_t regime = (i / 50000) % 4;
      if (regime == 0) return 1.0 + 1e-4 * static_cast<double>(i % 1000);
      if (regime == 1) return x += r.normal();
      if (regime == 2) return std::floor(r.uniform() * 1000.0);
      return r.normal() * 1e6;
    });
  }
  return {};
}

inline const char* const kKinds[] = {"smooth", "walk", "decimal", "sparse", "noise", "constant", "mixed"};

/// Bit patterns that must survive unchanged: +-0, +-inf, quiet/signalling NaNs
/// with payloads, subnormals, extremes. Repeated to `values` elements.
inline std::vector<std::uint8_t> special_values(std::size_t values, int width) {
  std::vector<std::uint64_t> pat;
  if (width == 8) {
    pat = {0x0000000000000000ULL, 0x8000000000000000ULL, 0x7FF0000000000000ULL, 0xFFF0000000000000ULL,
           0x7FF8000000000000ULL, 0xFFF8000000000001ULL, 0x7FF0000000000001ULL, 0x7FFFFFFFFFFFFFFFULL,
           0x7FF4DEADBEEF1234ULL, 0x0000000000000001ULL, 0x800FFFFFFFFFFFFFULL, 0x0010000000000000ULL,
           0x7FEFFFFFFFFFFFFFULL, 0x3FF0000000000000ULL, 0xBFF0000000000001ULL};
  } else if (width == 4) {
    pat = {0x00000000u, 0x80000000u, 0x7F800000u, 0xFF800000u, 0x7FC00000u, 0xFFC00001u, 0x7F800001u,
           0x7FFFFFFFu, 0x7FA5A5A5u, 0x00000001u, 0x807FFFFFu, 0x00800000u, 0x7F7FFFFFu, 0x3F800000u, 0xBF800001u};
  } else {
    pat = {0x0000u, 0x8000u, 0x7C00u, 0xFC00u, 0x7E00u, 0xFE01u, 0x7C01u, 0x7FFFu,
           0x7D55u, 0x0001u, 0x83FFu, 0x0400u, 0x7BFFu, 0x3C00u, 0xBC01u};
  }
  std::vector<std::uint8_t> out(values * static_cast<std::size_t>(width));
  for (std::size_t i = 0; i < values; ++i)
    std::memcpy(out.data() + i * static_cast<std::size_t>(width), &pat[(i * 7 + i / 5) % pat.size()], static_cast<std::size_t>(width));
  return out;
}

}  // namespace gen

#endif  // TDT_TESTS_DATA_GEN_HPP
