// Minimal dependency-free test harness.
#ifndef TDT_TESTS_HARNESS_HPP
#define TDT_TESTS_HARNESS_HPP

#include <cstdint>
#include <cstdio>
#include <functional>
#include <stdexcept>
#include <string>
#include <vector>

namespace th {

struct Case {
  const char* name;
  std::function<void()> fn;
};
inline std::vector<Case>& registry() {
  static std::vector<Case> r;
  return r;
}
struct Registrar {
  Registrar(const char* name, std::function<void()> fn) { registry().push_back({name, std::move(fn)}); }
};
struct Failure : std::runtime_error {
  using std::runtime_error::runtime_error;
};
inline long& checks() {
  static long c = 0;
  return c;
}

#define TEST(name)                                         \
  static void test_##name();                               \
  static th::Registrar registrar_##name(#name, test_##name); \
  static void test_##name()

#define CHECK(cond)                                                                      \
  do {                                                                                   \
    ++th::checks();                                                                      \
    if (!(cond))                                                                         \
      throw th::Failure(std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": CHECK(" #cond ") failed"); \
  } while (0)

#define CHECK_MSG(cond, msg)                                                             \
  do {                                                                                   \
    ++th::checks();                                                                      \
    if (!(cond))                                                                         \
      throw th::Failure(std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": " + (msg)); \
  } while (0)

#define CHECK_THROWS(expr, Type)                                                         \
  do {                                                                                   \
    ++th::checks();                                                                      \
    bool caught_ = false;                                                                \
    try {                                                                                \
      (void)(expr);                                                                      \
    } catch (const Type&) {                                                              \
      caught_ = true;                                                                    \
    }                                                                                    \
    if (!caught_)                                                                        \
      throw th::Failure(std::string(__FILE__) + ":" + std::to_string(__LINE__) + ": expected " #Type " from " #expr); \
  } while (0)

/// SplitMix64: deterministic test data on every platform.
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
  std::uint64_t below(std::uint64_t n) { return next() % n; }
};

inline int run(int argc, char** argv) {
  const std::string filter = argc > 1 ? argv[1] : "";
  int failed = 0, ran = 0;
  for (const Case& c : registry()) {
    if (!filter.empty() && std::string(c.name).find(filter) == std::string::npos) continue;
    ++ran;
    try {
      c.fn();
      std::printf("[ ok ] %s\n", c.name);
    } catch (const std::exception& e) {
      ++failed;
      std::printf("[FAIL] %s\n       %s\n", c.name, e.what());
    }
    std::fflush(stdout);
  }
  std::printf("%d test(s), %d failed, %ld checks\n", ran, failed, checks());
  return failed ? 1 : 0;
}

}  // namespace th

#endif  // TDT_TESTS_HARNESS_HPP
