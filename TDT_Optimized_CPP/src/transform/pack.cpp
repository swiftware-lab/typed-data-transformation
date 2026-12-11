// Packing / unpacking kernels (paper Section 3.4, Algorithm 1 lines 10-15).
//
// Same-component packing of ANY grouping is a byte de-interleave whose W output
// streams are laid out in grouping order. One kernel per element width
// therefore serves all B(n) groupings, and a block is packed in a single
// sequential pass over its input (stride-1 reads, W stride-1 write streams).
//
// Three implementations are provided: portable scalar code, and SSSE3 / AVX2
// code selected at run time (target attributes on individual functions, so the
// library is compiled for the baseline ISA and still runs on any x86-64 CPU).
// At each level the kernel that measured fastest is used: see
// docs/OPTIMIZATIONS.md for the numbers behind every choice.
#include "tdt/transform.hpp"

#include <atomic>
#include <cstring>

#if (defined(__x86_64__) || defined(_M_X64)) && (defined(__GNUC__) || defined(__clang__))
#define TDT_X86_DISPATCH 1
#include <immintrin.h>
#else
#define TDT_X86_DISPATCH 0
#endif

namespace tdt {

namespace {

// ----------------------------------------------------------------- scalar ---

template <int W>
void deinterleave_scalar(const std::uint8_t* src, std::size_t n, std::uint8_t* const* d) noexcept {
  for (std::size_t i = 0; i < n; ++i, src += W)
    for (int c = 0; c < W; ++c) d[c][i] = src[c];
}

template <int W>
void interleave_scalar(const std::uint8_t* const* s, std::size_t n, std::uint8_t* dst) noexcept {
  for (std::size_t i = 0; i < n; ++i, dst += W)
    for (int c = 0; c < W; ++c) dst[c] = s[c][i];
}

// Same-value packing, scalar: group stream byte j*gs+i <- component comp[i] of value j.
void pack_value_scalar(const std::uint8_t* src, std::size_t first, std::size_t n, int width,
                       const Grouping& g, std::uint8_t* const* gdst) noexcept {
  int pos = 0;
  for (int k = 0; k < g.num_groups; ++k) {
    const int gs = g.group_size[static_cast<std::size_t>(k)];
    const std::uint8_t* comp = g.order.data() + pos;
    std::uint8_t* out = gdst[k] + first * static_cast<std::size_t>(gs);
    const std::uint8_t* in = src + first * static_cast<std::size_t>(width);
    for (std::size_t j = first; j < n; ++j, in += width, out += gs)
      for (int i = 0; i < gs; ++i) out[i] = in[comp[i]];
    pos += gs;
  }
}

void unpack_value_scalar(const std::uint8_t* const* gsrc, std::size_t first, std::size_t n,
                         int width, const Grouping& g, std::uint8_t* dst) noexcept {
  int pos = 0;
  for (int k = 0; k < g.num_groups; ++k) {
    const int gs = g.group_size[static_cast<std::size_t>(k)];
    const std::uint8_t* comp = g.order.data() + pos;
    const std::uint8_t* in = gsrc[k] + first * static_cast<std::size_t>(gs);
    std::uint8_t* out = dst + first * static_cast<std::size_t>(width);
    for (std::size_t j = first; j < n; ++j, out += width, in += gs)
      for (int i = 0; i < gs; ++i) out[comp[i]] = in[i];
    pos += gs;
  }
}

// ------------------------------------------------------------------- AVX2 ---
#if TDT_X86_DISPATCH
#define TDT_AVX2 __attribute__((target("avx2")))

inline __m256i TDT_AVX2 ld(const std::uint8_t* p) noexcept {
  return _mm256_loadu_si256(reinterpret_cast<const __m256i*>(p));
}
inline void TDT_AVX2 st(std::uint8_t* p, __m256i v) noexcept {
  _mm256_storeu_si256(reinterpret_cast<__m256i*>(p), v);
}

// ---- 128-bit (SSSE3) de-interleave kernels --------------------------------
// One pshufb per 16 input bytes groups the bytes of each component; unpacks
// then concatenate them. These use only in-lane 128-bit operations, which
// matters on cores where 256-bit lane-crossing permutes are slow (e.g. the
// efficiency cores of hybrid CPUs). The 4- and 8-byte variants follow the
// split4x1 / split8x1 routines of the earlier tdt-taco implementation.
#define TDT_SSSE3 __attribute__((target("ssse3")))

inline __m128i TDT_SSSE3 ld128(const std::uint8_t* p) noexcept {
  return _mm_loadu_si128(reinterpret_cast<const __m128i*>(p));
}
inline void TDT_SSSE3 st128(std::uint8_t* p, __m128i v) noexcept {
  _mm_storeu_si128(reinterpret_cast<__m128i*>(p), v);
}

TDT_SSSE3 void deinterleave2_ssse3(const std::uint8_t* src, std::size_t n, std::uint8_t* const* d) noexcept {
  const __m128i m = _mm_setr_epi8(0, 2, 4, 6, 8, 10, 12, 14, 1, 3, 5, 7, 9, 11, 13, 15);
  std::size_t i = 0;
  for (; i + 16 <= n; i += 16, src += 32) {
    const __m128i a = _mm_shuffle_epi8(ld128(src), m);
    const __m128i b = _mm_shuffle_epi8(ld128(src + 16), m);
    st128(d[0] + i, _mm_unpacklo_epi64(a, b));
    st128(d[1] + i, _mm_unpackhi_epi64(a, b));
  }
  std::uint8_t* t[2] = {d[0] + i, d[1] + i};
  deinterleave_scalar<2>(src, n - i, t);
}

TDT_SSSE3 void deinterleave4_ssse3(const std::uint8_t* src, std::size_t n, std::uint8_t* const* d) noexcept {
  const __m128i m = _mm_setr_epi8(0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15);
  std::size_t i = 0;
  for (; i + 16 <= n; i += 16, src += 64) {
    const __m128i r0 = _mm_shuffle_epi8(ld128(src), m);
    const __m128i r1 = _mm_shuffle_epi8(ld128(src + 16), m);
    const __m128i r2 = _mm_shuffle_epi8(ld128(src + 32), m);
    const __m128i r3 = _mm_shuffle_epi8(ld128(src + 48), m);
    const __m128i t0 = _mm_unpacklo_epi32(r0, r1);
    const __m128i t1 = _mm_unpackhi_epi32(r0, r1);
    const __m128i t2 = _mm_unpacklo_epi32(r2, r3);
    const __m128i t3 = _mm_unpackhi_epi32(r2, r3);
    st128(d[0] + i, _mm_unpacklo_epi64(t0, t2));
    st128(d[1] + i, _mm_unpackhi_epi64(t0, t2));
    st128(d[2] + i, _mm_unpacklo_epi64(t1, t3));
    st128(d[3] + i, _mm_unpackhi_epi64(t1, t3));
  }
  std::uint8_t* t[4] = {d[0] + i, d[1] + i, d[2] + i, d[3] + i};
  deinterleave_scalar<4>(src, n - i, t);
}

TDT_SSSE3 void deinterleave8_ssse3(const std::uint8_t* src, std::size_t n, std::uint8_t* const* d) noexcept {
  const __m128i m = _mm_setr_epi8(0, 8, 1, 9, 2, 10, 3, 11, 4, 12, 5, 13, 6, 14, 7, 15);
  std::size_t i = 0;
  for (; i + 16 <= n; i += 16, src += 128) {
    __m128i r[8];
    for (int j = 0; j < 8; ++j) r[j] = _mm_shuffle_epi8(ld128(src + 16 * j), m);
    const __m128i a0 = _mm_unpacklo_epi16(r[0], r[1]), a1 = _mm_unpackhi_epi16(r[0], r[1]);
    const __m128i a2 = _mm_unpacklo_epi16(r[2], r[3]), a3 = _mm_unpackhi_epi16(r[2], r[3]);
    const __m128i a4 = _mm_unpacklo_epi16(r[4], r[5]), a5 = _mm_unpackhi_epi16(r[4], r[5]);
    const __m128i a6 = _mm_unpacklo_epi16(r[6], r[7]), a7 = _mm_unpackhi_epi16(r[6], r[7]);
    const __m128i b0 = _mm_unpacklo_epi32(a0, a2), b1 = _mm_unpackhi_epi32(a0, a2);
    const __m128i b2 = _mm_unpacklo_epi32(a1, a3), b3 = _mm_unpackhi_epi32(a1, a3);
    const __m128i b4 = _mm_unpacklo_epi32(a4, a6), b5 = _mm_unpackhi_epi32(a4, a6);
    const __m128i b6 = _mm_unpacklo_epi32(a5, a7), b7 = _mm_unpackhi_epi32(a5, a7);
    st128(d[0] + i, _mm_unpacklo_epi64(b0, b4));
    st128(d[1] + i, _mm_unpackhi_epi64(b0, b4));
    st128(d[2] + i, _mm_unpacklo_epi64(b1, b5));
    st128(d[3] + i, _mm_unpackhi_epi64(b1, b5));
    st128(d[4] + i, _mm_unpacklo_epi64(b2, b6));
    st128(d[5] + i, _mm_unpackhi_epi64(b2, b6));
    st128(d[6] + i, _mm_unpacklo_epi64(b3, b7));
    st128(d[7] + i, _mm_unpackhi_epi64(b3, b7));
  }
  std::uint8_t* t[8];
  for (int c = 0; c < 8; ++c) t[c] = d[c] + i;
  deinterleave_scalar<8>(src, n - i, t);
}

// ---- 256-bit (AVX2) kernels -----------------------------------------------
// Only kernels that beat their 128-bit counterpart in measurements are kept
// (docs/OPTIMIZATIONS.md): AVX2 de-interleaving of 2- and 4-byte elements was
// implemented, measured slower than the SSSE3 version on both test machines
// (lane-crossing permutes dominate) and removed again.
// 32 values (256 bytes) per iteration: each 32-byte vector (4 values) is turned
// into 8 dwords, dword k holding byte k of the 4 values; an 8x8 dword
// transpose then yields 32 contiguous bytes for each of the 8 streams.
TDT_AVX2 void deinterleave8_avx2(const std::uint8_t* src, std::size_t n, std::uint8_t* const* d) noexcept {
  const __m256i m1 = _mm256_setr_epi8(0, 8, 1, 9, 2, 10, 3, 11, 4, 12, 5, 13, 6, 14, 7, 15,
                                      0, 8, 1, 9, 2, 10, 3, 11, 4, 12, 5, 13, 6, 14, 7, 15);
  const __m256i m2 = _mm256_setr_epi8(0, 1, 8, 9, 2, 3, 10, 11, 4, 5, 12, 13, 6, 7, 14, 15,
                                      0, 1, 8, 9, 2, 3, 10, 11, 4, 5, 12, 13, 6, 7, 14, 15);
  std::size_t i = 0;
  for (; i + 32 <= n; i += 32, src += 256) {
    __m256i y[8];
    for (int j = 0; j < 8; ++j) {
      const __m256i s = _mm256_shuffle_epi8(ld(src + 32 * j), m1);
      y[j] = _mm256_shuffle_epi8(_mm256_permute4x64_epi64(s, 0xD8), m2);
    }
    const __m256i t0 = _mm256_unpacklo_epi32(y[0], y[1]);
    const __m256i t1 = _mm256_unpackhi_epi32(y[0], y[1]);
    const __m256i t2 = _mm256_unpacklo_epi32(y[2], y[3]);
    const __m256i t3 = _mm256_unpackhi_epi32(y[2], y[3]);
    const __m256i t4 = _mm256_unpacklo_epi32(y[4], y[5]);
    const __m256i t5 = _mm256_unpackhi_epi32(y[4], y[5]);
    const __m256i t6 = _mm256_unpacklo_epi32(y[6], y[7]);
    const __m256i t7 = _mm256_unpackhi_epi32(y[6], y[7]);
    const __m256i u0 = _mm256_unpacklo_epi64(t0, t2);  // d0 | d4, values 0-15
    const __m256i u1 = _mm256_unpackhi_epi64(t0, t2);  // d1 | d5
    const __m256i u2 = _mm256_unpacklo_epi64(t1, t3);  // d2 | d6
    const __m256i u3 = _mm256_unpackhi_epi64(t1, t3);  // d3 | d7
    const __m256i u4 = _mm256_unpacklo_epi64(t4, t6);  // values 16-31
    const __m256i u5 = _mm256_unpackhi_epi64(t4, t6);
    const __m256i u6 = _mm256_unpacklo_epi64(t5, t7);
    const __m256i u7 = _mm256_unpackhi_epi64(t5, t7);
    st(d[0] + i, _mm256_permute2x128_si256(u0, u4, 0x20));
    st(d[1] + i, _mm256_permute2x128_si256(u1, u5, 0x20));
    st(d[2] + i, _mm256_permute2x128_si256(u2, u6, 0x20));
    st(d[3] + i, _mm256_permute2x128_si256(u3, u7, 0x20));
    st(d[4] + i, _mm256_permute2x128_si256(u0, u4, 0x31));
    st(d[5] + i, _mm256_permute2x128_si256(u1, u5, 0x31));
    st(d[6] + i, _mm256_permute2x128_si256(u2, u6, 0x31));
    st(d[7] + i, _mm256_permute2x128_si256(u3, u7, 0x31));
  }
  std::uint8_t* t[8];
  for (int c = 0; c < 8; ++c) t[c] = d[c] + i;
  deinterleave_scalar<8>(src, n - i, t);
}

// The interleave kernels exist in two flavours selected by NT:
//   NT = false  regular stores (destination stays in cache)
//   NT = true   non-temporal stores for destinations much larger than the
//               cache: no read-for-ownership of the output lines, which more
//               than doubles the speed of the DRAM-bound unpack step. Requires
//               a 32-byte aligned destination; unpack_block() arranges that.
template <bool NT>
inline void TDT_AVX2 put(std::uint8_t* p, __m256i v) noexcept {
  if (NT) _mm256_stream_si256(reinterpret_cast<__m256i*>(p), v);
  else _mm256_storeu_si256(reinterpret_cast<__m256i*>(p), v);
}

template <bool NT>
TDT_AVX2 void interleave2_avx2(const std::uint8_t* const* s, std::size_t n, std::uint8_t* dst) noexcept {
  std::size_t i = 0;
  for (; i + 32 <= n; i += 32, dst += 64) {
    const __m256i a = ld(s[0] + i), b = ld(s[1] + i);
    const __m256i lo = _mm256_unpacklo_epi8(a, b);
    const __m256i hi = _mm256_unpackhi_epi8(a, b);
    put<NT>(dst, _mm256_permute2x128_si256(lo, hi, 0x20));
    put<NT>(dst + 32, _mm256_permute2x128_si256(lo, hi, 0x31));
  }
  if (NT) _mm_sfence();
  const std::uint8_t* t[2] = {s[0] + i, s[1] + i};
  interleave_scalar<2>(t, n - i, dst);
}

template <bool NT>
TDT_AVX2 void interleave4_avx2(const std::uint8_t* const* s, std::size_t n, std::uint8_t* dst) noexcept {
  std::size_t i = 0;
  for (; i + 32 <= n; i += 32, dst += 128) {
    const __m256i s0 = ld(s[0] + i), s1 = ld(s[1] + i), s2 = ld(s[2] + i), s3 = ld(s[3] + i);
    const __m256i p0 = _mm256_unpacklo_epi8(s0, s1);
    const __m256i p1 = _mm256_unpackhi_epi8(s0, s1);
    const __m256i p2 = _mm256_unpacklo_epi8(s2, s3);
    const __m256i p3 = _mm256_unpackhi_epi8(s2, s3);
    const __m256i q0 = _mm256_unpacklo_epi16(p0, p2);  // values 0-3   | 16-19
    const __m256i q1 = _mm256_unpackhi_epi16(p0, p2);  // values 4-7   | 20-23
    const __m256i q2 = _mm256_unpacklo_epi16(p1, p3);  // values 8-11  | 24-27
    const __m256i q3 = _mm256_unpackhi_epi16(p1, p3);  // values 12-15 | 28-31
    put<NT>(dst, _mm256_permute2x128_si256(q0, q1, 0x20));
    put<NT>(dst + 32, _mm256_permute2x128_si256(q2, q3, 0x20));
    put<NT>(dst + 64, _mm256_permute2x128_si256(q0, q1, 0x31));
    put<NT>(dst + 96, _mm256_permute2x128_si256(q2, q3, 0x31));
  }
  if (NT) _mm_sfence();
  const std::uint8_t* t[4] = {s[0] + i, s[1] + i, s[2] + i, s[3] + i};
  interleave_scalar<4>(t, n - i, dst);
}

template <bool NT>
TDT_AVX2 void interleave8_avx2(const std::uint8_t* const* s, std::size_t n, std::uint8_t* dst) noexcept {
  std::size_t i = 0;
  for (; i + 32 <= n; i += 32, dst += 256) {
    __m256i v[8];
    for (int c = 0; c < 8; ++c) v[c] = ld(s[c] + i);
    // h = 0: values 0-7 | 16-23, h = 1: values 8-15 | 24-31
    __m256i g[2][4];
    for (int h = 0; h < 2; ++h) {
      const __m256i a = h ? _mm256_unpackhi_epi8(v[0], v[1]) : _mm256_unpacklo_epi8(v[0], v[1]);
      const __m256i b = h ? _mm256_unpackhi_epi8(v[2], v[3]) : _mm256_unpacklo_epi8(v[2], v[3]);
      const __m256i c = h ? _mm256_unpackhi_epi8(v[4], v[5]) : _mm256_unpacklo_epi8(v[4], v[5]);
      const __m256i e = h ? _mm256_unpackhi_epi8(v[6], v[7]) : _mm256_unpacklo_epi8(v[6], v[7]);
      const __m256i elo = _mm256_unpacklo_epi16(a, b), ehi = _mm256_unpackhi_epi16(a, b);
      const __m256i flo = _mm256_unpacklo_epi16(c, e), fhi = _mm256_unpackhi_epi16(c, e);
      g[h][0] = _mm256_unpacklo_epi32(elo, flo);
      g[h][1] = _mm256_unpackhi_epi32(elo, flo);
      g[h][2] = _mm256_unpacklo_epi32(ehi, fhi);
      g[h][3] = _mm256_unpackhi_epi32(ehi, fhi);
    }
    put<NT>(dst, _mm256_permute2x128_si256(g[0][0], g[0][1], 0x20));
    put<NT>(dst + 32, _mm256_permute2x128_si256(g[0][2], g[0][3], 0x20));
    put<NT>(dst + 64, _mm256_permute2x128_si256(g[1][0], g[1][1], 0x20));
    put<NT>(dst + 96, _mm256_permute2x128_si256(g[1][2], g[1][3], 0x20));
    put<NT>(dst + 128, _mm256_permute2x128_si256(g[0][0], g[0][1], 0x31));
    put<NT>(dst + 160, _mm256_permute2x128_si256(g[0][2], g[0][3], 0x31));
    put<NT>(dst + 192, _mm256_permute2x128_si256(g[1][0], g[1][1], 0x31));
    put<NT>(dst + 224, _mm256_permute2x128_si256(g[1][2], g[1][3], 0x31));
  }
  if (NT) _mm_sfence();
  const std::uint8_t* t[8];
  for (int c = 0; c < 8; ++c) t[c] = s[c] + i;
  interleave_scalar<8>(t, n - i, dst);
}

// Same-value packing with byte shuffles (width 4 or 8). Each 16-byte input
// chunk holds 16/width values. For every group one pshufb moves that group's
// bytes to the front of the register; the full register is stored and the
// stream advances by the number of valid bytes, the next store overwriting the
// padding. Stopping 16 values before the end keeps every over-long store
// inside the group's own region, so no slack bytes are needed.
TDT_SSSE3
std::size_t pack_value_simd(const std::uint8_t* src, std::size_t n, int width, const Grouping& g,
                            std::uint8_t* const* gdst) noexcept {
  if (n < 16) return 0;
  const int per = 16 / width;  // values per 16-byte chunk
  __m128i mask[kMaxWidth];
  int adv[kMaxWidth];
  int pos = 0;
  for (int k = 0; k < g.num_groups; ++k) {
    const int gs = g.group_size[static_cast<std::size_t>(k)];
    alignas(16) std::uint8_t mk[16];
    std::memset(mk, 0x80, 16);
    for (int j = 0; j < per; ++j)
      for (int i = 0; i < gs; ++i)
        mk[j * gs + i] = static_cast<std::uint8_t>(j * width + g.order[static_cast<std::size_t>(pos + i)]);
    mask[k] = _mm_load_si128(reinterpret_cast<const __m128i*>(mk));
    adv[k] = per * gs;
    pos += gs;
  }
  std::uint8_t* out[kMaxWidth];
  for (int k = 0; k < g.num_groups; ++k) out[k] = gdst[k];
  const std::size_t limit = n - 16;
  std::size_t i = 0;
  for (; i <= limit; i += static_cast<std::size_t>(per), src += 16) {
    const __m128i x = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
    for (int k = 0; k < g.num_groups; ++k) {
      _mm_storeu_si128(reinterpret_cast<__m128i*>(out[k]), _mm_shuffle_epi8(x, mask[k]));
      out[k] += adv[k];
    }
  }
  return i;
}

TDT_SSSE3
std::size_t unpack_value_simd(const std::uint8_t* const* gsrc, std::size_t n, int width,
                              const Grouping& g, std::uint8_t* dst) noexcept {
  if (n < 16) return 0;
  const int per = 16 / width;
  __m128i mask[kMaxWidth];
  int adv[kMaxWidth];
  int pos = 0;
  for (int k = 0; k < g.num_groups; ++k) {
    const int gs = g.group_size[static_cast<std::size_t>(k)];
    alignas(16) std::uint8_t mk[16];
    std::memset(mk, 0x80, 16);
    for (int j = 0; j < per; ++j)
      for (int i = 0; i < gs; ++i)
        mk[j * width + g.order[static_cast<std::size_t>(pos + i)]] = static_cast<std::uint8_t>(j * gs + i);
    mask[k] = _mm_load_si128(reinterpret_cast<const __m128i*>(mk));
    adv[k] = per * gs;
    pos += gs;
  }
  const std::uint8_t* in[kMaxWidth];
  for (int k = 0; k < g.num_groups; ++k) in[k] = gsrc[k];
  const std::size_t limit = n - 16;
  std::size_t i = 0;
  for (; i <= limit; i += static_cast<std::size_t>(per), dst += 16) {
    __m128i x = _mm_setzero_si128();
    for (int k = 0; k < g.num_groups; ++k) {
      x = _mm_or_si128(x, _mm_shuffle_epi8(_mm_loadu_si128(reinterpret_cast<const __m128i*>(in[k])), mask[k]));
      in[k] += adv[k];
    }
    _mm_storeu_si128(reinterpret_cast<__m128i*>(dst), x);
  }
  return i;
}
// memcpy with non-temporal stores for large copies whose destination will not
// be read again by this thread (compressed output leaving the worker).
TDT_AVX2 void copy_streaming_avx2(std::uint8_t* dst, const std::uint8_t* src, std::size_t n) noexcept {
  const std::size_t head = (32 - (reinterpret_cast<std::uintptr_t>(dst) & 31)) & 31;
  std::memcpy(dst, src, head);
  dst += head;
  src += head;
  n -= head;
  std::size_t i = 0;
  for (; i + 64 <= n; i += 64) {
    _mm256_stream_si256(reinterpret_cast<__m256i*>(dst + i), ld(src + i));
    _mm256_stream_si256(reinterpret_cast<__m256i*>(dst + i + 32), ld(src + i + 32));
  }
  _mm_sfence();
  std::memcpy(dst + i, src + i, n - i);
}
#endif  // TDT_X86_DISPATCH

// --------------------------------------------------------------- dispatch ---

SimdLevel detect() noexcept {
#if TDT_X86_DISPATCH
  __builtin_cpu_init();
  if (__builtin_cpu_supports("avx2")) return SimdLevel::Avx2;
  if (__builtin_cpu_supports("ssse3")) return SimdLevel::Ssse3;
#endif
  return SimdLevel::Scalar;
}

std::atomic<SimdLevel>& level_ref() noexcept {
  static std::atomic<SimdLevel> level{detect()};
  return level;
}

void deinterleave(const std::uint8_t* src, std::size_t n, int width, std::uint8_t* const* d) noexcept {
#if TDT_X86_DISPATCH
  const SimdLevel level = level_ref().load(std::memory_order_relaxed);
  if (level == SimdLevel::Avx2 && width == 8) {
    deinterleave8_avx2(src, n, d);
    return;
  }
  if (level != SimdLevel::Scalar) {
    switch (width) {
      case 2: deinterleave2_ssse3(src, n, d); return;
      case 4: deinterleave4_ssse3(src, n, d); return;
      default: deinterleave8_ssse3(src, n, d); return;
    }
  }
#endif
  switch (width) {
    case 2: deinterleave_scalar<2>(src, n, d); break;
    case 4: deinterleave_scalar<4>(src, n, d); break;
    default: deinterleave_scalar<8>(src, n, d); break;
  }
}

void interleave(const std::uint8_t* const* s, std::size_t n, int width, std::uint8_t* dst,
                bool streaming) noexcept {
#if TDT_X86_DISPATCH
  if (level_ref().load(std::memory_order_relaxed) == SimdLevel::Avx2) {
    if (streaming) {
      // Scalar head until dst is 32-byte aligned; impossible when the
      // misalignment is not a whole number of values (then: regular stores).
      const std::size_t mis = (32 - (reinterpret_cast<std::uintptr_t>(dst) & 31)) & 31;
      const std::size_t head = mis / static_cast<std::size_t>(width);
      if (mis % static_cast<std::size_t>(width) == 0 && head <= n) {
        const std::uint8_t* t[kMaxWidth];
        for (int c = 0; c < width; ++c) t[c] = s[c] + head;
        switch (width) {
          case 2: interleave_scalar<2>(s, head, dst); interleave2_avx2<true>(t, n - head, dst + mis); return;
          case 4: interleave_scalar<4>(s, head, dst); interleave4_avx2<true>(t, n - head, dst + mis); return;
          default: interleave_scalar<8>(s, head, dst); interleave8_avx2<true>(t, n - head, dst + mis); return;
        }
      }
    }
    switch (width) {
      case 2: interleave2_avx2<false>(s, n, dst); return;
      case 4: interleave4_avx2<false>(s, n, dst); return;
      default: interleave8_avx2<false>(s, n, dst); return;
    }
  }
#endif
  (void)streaming;
  switch (width) {
    case 2: interleave_scalar<2>(s, n, dst); break;
    case 4: interleave_scalar<4>(s, n, dst); break;
    default: interleave_scalar<8>(s, n, dst); break;
  }
}

bool is_identity_single(const Grouping& g) noexcept {
  if (g.num_groups != 1) return false;
  for (int i = 0; i < g.width; ++i)
    if (g.order[static_cast<std::size_t>(i)] != i) return false;
  return true;
}

}  // namespace

SimdLevel active_simd_level() noexcept { return level_ref().load(std::memory_order_relaxed); }

SimdLevel set_simd_level(SimdLevel max_level) noexcept {
  const SimdLevel hw = detect();
  const SimdLevel use = static_cast<int>(max_level) < static_cast<int>(hw) ? max_level : hw;
  level_ref().store(use, std::memory_order_relaxed);
  return use;
}

const char* to_string(SimdLevel l) noexcept {
  return l == SimdLevel::Avx2 ? "avx2" : l == SimdLevel::Ssse3 ? "ssse3" : "scalar";
}

namespace {
std::atomic<std::size_t>& streaming_ref() noexcept {
  static std::atomic<std::size_t> v{std::size_t{64} << 20};
  return v;
}
}  // namespace
std::size_t streaming_store_threshold() noexcept { return streaming_ref().load(std::memory_order_relaxed); }
void set_streaming_store_threshold(std::size_t bytes) noexcept { streaming_ref().store(bytes, std::memory_order_relaxed); }

void pack_block(const std::uint8_t* src, std::size_t n, const Grouping& g, Packing packing,
                std::uint8_t* dst) {
  const int w = g.width;
  if (packing == Packing::SameComponent || g.num_groups == w) {
    // Stream p of the packed block holds component order[p].
    std::uint8_t* d[kMaxWidth];
    for (int p = 0; p < w; ++p) d[g.order[static_cast<std::size_t>(p)]] = dst + static_cast<std::size_t>(p) * n;
    deinterleave(src, n, w, d);
    return;
  }
  if (is_identity_single(g)) {
    if (n) std::memcpy(dst, src, n * static_cast<std::size_t>(w));
    return;
  }
  std::uint8_t* gd[kMaxWidth];
  for (int k = 0; k < g.num_groups; ++k) gd[k] = dst + static_cast<std::size_t>(g.group_begin(k)) * n;
  std::size_t done = 0;
#if TDT_X86_DISPATCH
  if (w >= 4 && level_ref().load(std::memory_order_relaxed) != SimdLevel::Scalar)
    done = pack_value_simd(src, n, w, g, gd);
#endif
  pack_value_scalar(src, done, n, w, g, gd);
}

void unpack_block(const std::uint8_t* src, std::size_t n, const Grouping& g, Packing packing,
                  std::uint8_t* dst, bool streaming) {
  const int w = g.width;
  if (packing == Packing::SameComponent || g.num_groups == w) {
    const std::uint8_t* s[kMaxWidth];
    for (int p = 0; p < w; ++p) s[g.order[static_cast<std::size_t>(p)]] = src + static_cast<std::size_t>(p) * n;
    interleave(s, n, w, dst, streaming);
    return;
  }
  if (is_identity_single(g)) {
    if (n) std::memcpy(dst, src, n * static_cast<std::size_t>(w));
    return;
  }
  const std::uint8_t* gs[kMaxWidth];
  for (int k = 0; k < g.num_groups; ++k) gs[k] = src + static_cast<std::size_t>(g.group_begin(k)) * n;
  std::size_t done = 0;
#if TDT_X86_DISPATCH
  if (w >= 4 && level_ref().load(std::memory_order_relaxed) != SimdLevel::Scalar)
    done = unpack_value_simd(gs, n, w, g, dst);
#endif
  unpack_value_scalar(gs, done, n, w, g, dst);
}

void copy_bytes(std::uint8_t* dst, const std::uint8_t* src, std::size_t n, bool streaming) noexcept {
#if TDT_X86_DISPATCH
  if (streaming && n >= 4096 && level_ref().load(std::memory_order_relaxed) == SimdLevel::Avx2) {
    copy_streaming_avx2(dst, src, n);
    return;
  }
#endif
  (void)streaming;
  std::memcpy(dst, src, n);
}

void pack_group(const std::uint8_t* src, std::size_t n, const Grouping& g, int group,
                Packing packing, std::uint8_t* dst) {
  const int w = g.width;
  const int gs = g.group_size[static_cast<std::size_t>(group)];
  const std::uint8_t* comp = g.order.data() + g.group_begin(group);
  if (packing == Packing::SameComponent) {
    for (int i = 0; i < gs; ++i) {
      const std::uint8_t* in = src + comp[i];
      std::uint8_t* out = dst + static_cast<std::size_t>(i) * n;
      for (std::size_t j = 0; j < n; ++j) out[j] = in[j * static_cast<std::size_t>(w)];
    }
  } else {
    for (std::size_t j = 0; j < n; ++j, src += w, dst += gs)
      for (int i = 0; i < gs; ++i) dst[i] = src[comp[i]];
  }
}

void unpack_group(const std::uint8_t* src, std::size_t n, const Grouping& g, int group,
                  Packing packing, std::uint8_t* dst) {
  const int w = g.width;
  const int gs = g.group_size[static_cast<std::size_t>(group)];
  const std::uint8_t* comp = g.order.data() + g.group_begin(group);
  if (packing == Packing::SameComponent) {
    for (int i = 0; i < gs; ++i) {
      const std::uint8_t* in = src + static_cast<std::size_t>(i) * n;
      std::uint8_t* out = dst + comp[i];
      for (std::size_t j = 0; j < n; ++j) out[j * static_cast<std::size_t>(w)] = in[j];
    }
  } else {
    for (std::size_t j = 0; j < n; ++j, dst += w, src += gs)
      for (int i = 0; i < gs; ++i) dst[comp[i]] = src[i];
  }
}

}  // namespace tdt
