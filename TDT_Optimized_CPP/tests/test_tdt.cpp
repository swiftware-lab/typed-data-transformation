// Unit and round-trip tests. Reconstruction is always verified on raw bytes
// (memcmp + independent checksum), never with floating-point comparison.
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

#include "data_gen.hpp"
#include "harness.hpp"
#include "tdt/tdt.hpp"

#ifdef _OPENMP
#include <omp.h>
#endif

using tdt::Grouping;
using tdt::Packing;
using Buf = std::vector<std::uint8_t>;

namespace {

// Independent FNV-1a checksum (deliberately not the library's XXH64).
std::uint64_t fnv1a(const std::uint8_t* p, std::size_t n) {
  std::uint64_t h = 1469598103934665603ULL;
  for (std::size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 1099511628211ULL;
  return h;
}

bool same_bytes(const std::uint8_t* a, std::size_t na, const std::uint8_t* b, std::size_t nb) {
  return na == nb && (na == 0 || std::memcmp(a, b, na) == 0) && fnv1a(a, na) == fnv1a(b, nb);
}

/// All set partitions of {0..w-1} as label vectors (restricted growth strings).
void partitions(int w, std::vector<std::vector<std::uint8_t>>& out, std::vector<std::uint8_t>& cur, int mx) {
  if (static_cast<int>(cur.size()) == w) {
    out.push_back(cur);
    return;
  }
  for (int l = 0; l <= mx + 1; ++l) {
    cur.push_back(static_cast<std::uint8_t>(l));
    partitions(w, out, cur, l > mx ? l : mx);
    cur.pop_back();
  }
}

std::vector<Grouping> all_groupings(int w, std::size_t limit) {
  std::vector<std::vector<std::uint8_t>> labs;
  std::vector<std::uint8_t> cur;
  partitions(w, labs, cur, -1);
  std::vector<Grouping> out;
  const std::size_t step = labs.size() > limit ? labs.size() / limit : 1;
  for (std::size_t i = 0; i < labs.size(); i += step) out.push_back(Grouping::from_labels(labs[i].data(), w));
  out.push_back(Grouping::singletons(w));
  return out;
}

Buf random_bytes(std::size_t n, std::uint64_t seed) {
  th::Rng r(seed);
  Buf b(n);
  for (auto& x : b) x = static_cast<std::uint8_t>(r.next());
  return b;
}

void roundtrip(const Buf& data, const tdt::Config& cfg, const char* what) {
  tdt::Stats cs, ds;
  const tdt::Bytes c = tdt::compress(data.data(), data.size(), cfg, &cs);
  CHECK_MSG(tdt::decompressed_size(c.data(), c.size()) == data.size(), std::string(what) + ": size header");
  CHECK_MSG(cs.compressed_bytes == c.size(), std::string(what) + ": stats size");
  CHECK_MSG(cs.metadata_bytes + cs.payload_bytes == c.size(), std::string(what) + ": metadata accounting");
  const tdt::Bytes d = tdt::decompress(c.data(), c.size(), cfg.threads, &ds);
  CHECK_MSG(same_bytes(d.data(), d.size(), data.data(), data.size()), std::string(what) + ": bytes differ");
  CHECK_MSG(c.size() <= tdt::max_compressed_size(data.size(), cfg), std::string(what) + ": bound");
}

std::string tmp_path(const char* name) {
  const char* dir = std::getenv("TMPDIR");
  return std::string(dir ? dir : "/tmp") + "/tdt_test_" + name;
}

void write_file(const std::string& path, const Buf& b) {
  std::ofstream f(path, std::ios::binary | std::ios::trunc);
  f.write(reinterpret_cast<const char*>(b.data()), static_cast<std::streamsize>(b.size()));
  CHECK(f.good());
}

Buf read_file(const std::string& path) {
  std::ifstream f(path, std::ios::binary | std::ios::ate);
  CHECK(f.good());
  Buf b(static_cast<std::size_t>(f.tellg()));
  f.seekg(0);
  if (!b.empty()) f.read(reinterpret_cast<char*>(b.data()), static_cast<std::streamsize>(b.size()));
  return b;
}

}  // namespace

// ------------------------------------------------------------------ types ---

TEST(grouping_parse_and_canonical_form) {
  const Grouping g = Grouping::parse("[[0,1],[2],[3]]", 4);
  CHECK(g.num_groups == 3 && g.group_size[0] == 2);
  CHECK(g.to_string() == "[[0,1],[2],[3]]");
  CHECK(g.to_paper_string() == "(1,2)|(3)|(4)");
  CHECK(Grouping::parse("(1,2)|(3)|(4)", 4) == g);
  const std::uint8_t labels[4] = {5, 9, 5, 9};
  CHECK(Grouping::from_labels(labels, 4).to_string() == "[[0,2],[1,3]]");
  CHECK(Grouping::parse("[[2],[0,1],[3]]", 4).same_partition(g));
  CHECK(!(Grouping::parse("[[2],[0,1],[3]]", 4) == g));
  CHECK_THROWS(Grouping::parse("[[0,1],[1],[3]]", 4), tdt::Error);
  CHECK_THROWS(Grouping::parse("[[0,1],[2]]", 4), tdt::Error);
  CHECK_THROWS(Grouping::parse("[[0,1],[2],[4]]", 4), tdt::Error);
  CHECK_THROWS(Grouping::parse("[[0,1],[2],[3]", 4), tdt::Error);
  CHECK_THROWS(Grouping::single(3), tdt::Error);
  CHECK(tdt::parse_data_type("f64") == tdt::DataType::Float64);
  CHECK_THROWS(tdt::parse_data_type("f80"), tdt::Error);
}

// -------------------------------------------------------------- transform ---

TEST(pack_unpack_all_groupings_scalar_and_simd) {
  const std::size_t sizes[] = {0, 1, 2, 15, 16, 17, 31, 32, 33, 63, 64, 65, 100, 1000, 4099};
  const tdt::SimdLevel hw = tdt::set_simd_level(tdt::SimdLevel::Avx2);
  for (int w : {2, 4, 8}) {
    const auto groupings = all_groupings(w, 60);
    for (std::size_t n : sizes) {
      const Buf src = random_bytes(n * static_cast<std::size_t>(w), 1000 + n);
      for (const Grouping& g : groupings) {
        for (Packing pk : {Packing::SameComponent, Packing::SameValue}) {
          // Reference layout computed directly from the definition.
          Buf ref(src.size());
          for (int k = 0, pos = 0; k < g.num_groups; pos += g.group_size[static_cast<std::size_t>(k)], ++k) {
            const int gs = g.group_size[static_cast<std::size_t>(k)];
            for (std::size_t j = 0; j < n; ++j)
              for (int i = 0; i < gs; ++i) {
                const std::uint8_t v = src[j * static_cast<std::size_t>(w) + g.order[static_cast<std::size_t>(pos + i)]];
                const std::size_t at = pk == Packing::SameComponent
                                           ? static_cast<std::size_t>(pos + i) * n + j
                                           : static_cast<std::size_t>(pos) * n + j * static_cast<std::size_t>(gs) + static_cast<std::size_t>(i);
                ref[at] = v;
              }
          }
          for (tdt::SimdLevel lvl : {tdt::SimdLevel::Scalar, tdt::SimdLevel::Ssse3, hw}) {
            tdt::set_simd_level(lvl);
            // Guard bytes detect any write outside the destination.
            Buf packed(src.size() + 64, 0xA5), back(src.size() + 64, 0x5A);
            tdt::pack_block(src.data(), n, g, pk, packed.data() + 32);
            CHECK(ref.empty() || std::memcmp(packed.data() + 32, ref.data(), ref.size()) == 0);
            tdt::unpack_block(packed.data() + 32, n, g, pk, back.data() + 32);
            CHECK(src.empty() || std::memcmp(back.data() + 32, src.data(), src.size()) == 0);
            for (std::size_t i = 0; i < 32; ++i) {
              CHECK(packed[i] == 0xA5 && packed[32 + src.size() + i] == 0xA5);
              CHECK(back[i] == 0x5A && back[32 + src.size() + i] == 0x5A);
            }
            // Non-temporal variant at several destination alignments.
            for (std::size_t shift : {std::size_t{0}, std::size_t{1}, std::size_t{4}, std::size_t{8}, std::size_t{16}, std::size_t{24}}) {
              Buf nt(src.size() + 96, 0x3C);
              tdt::unpack_block(packed.data() + 32, n, g, pk, nt.data() + 32 + shift, true);
              CHECK(src.empty() || std::memcmp(nt.data() + 32 + shift, src.data(), src.size()) == 0);
              for (std::size_t i = 0; i < 32; ++i) CHECK(nt[i + shift] == 0x3C && nt[32 + shift + src.size() + i] == 0x3C);
            }
          }
          // Group-wise kernels must produce the same layout.
          Buf by_group(src.size()), restored(src.size(), 0);
          for (int k = 0; k < g.num_groups; ++k) {
            const std::size_t off = static_cast<std::size_t>(g.group_begin(k)) * n;
            tdt::pack_group(src.data(), n, g, k, pk, by_group.data() + off);
            tdt::unpack_group(ref.data() + off, n, g, k, pk, restored.data());
          }
          CHECK(by_group == ref);
          CHECK(restored == src);
        }
      }
    }
  }
  tdt::set_simd_level(tdt::SimdLevel::Avx2);
}

// --------------------------------------------------------------- features ---

TEST(sampling_rule) {
  using V = std::vector<std::uint64_t>;
  CHECK(tdt::select_sample_blocks(0, 100, 0.01).empty());
  CHECK(tdt::select_sample_blocks(50, 100, 0.01) == V{0});          // smaller than a block
  CHECK(tdt::select_sample_blocks(1000, 100, 0.01) == V{4});        // one sample: middle of 10
  CHECK(tdt::select_sample_blocks(100 * 300, 100, 0.01) == (V{0, 149, 299}));
  CHECK(tdt::select_sample_blocks(100 * 300 + 7, 100, 0.01) == (V{0, 149, 299}));  // partial tail skipped
  CHECK(tdt::select_sample_blocks(250, 100, 1.0) == (V{0, 1, 2}));  // exhaustive includes the tail
  const V big = tdt::select_sample_blocks(1000000ULL * 64, 64, 0.01);
  CHECK(big.size() == 10000 && big.front() == 0 && big.back() == 999999);
  for (std::size_t i = 1; i < big.size(); ++i) CHECK(big[i] > big[i - 1]);
}

TEST(entropy_and_feature_values) {
  // Component 0 constant, component 1 uniform over 256 values, 2 and 3 two-valued.
  const std::size_t n = 256 * 64;
  Buf d(n * 4);
  for (std::size_t i = 0; i < n; ++i) {
    d[i * 4 + 0] = 7;
    d[i * 4 + 1] = static_cast<std::uint8_t>(i);
    d[i * 4 + 2] = static_cast<std::uint8_t>(i & 1);
    d[i * 4 + 3] = static_cast<std::uint8_t>((i / 256) & 1 ? 200 : 100);
  }
  tdt::FeatureConfig fc;
  fc.block_values = 256;
  fc.sample_fraction = 1.0;
  fc.standardize = false;
  const tdt::FeatureMatrix fm = tdt::extract_features(d.data(), n, 4, fc);
  CHECK(fm.sampled_blocks == 64 && fm.sampled_values == n && fm.dim == 260);
  CHECK(fm.raw[0][0] == 0.0 && fm.raw[0][1] == 0.0);
  CHECK(std::abs(fm.raw[1][0] - 8.0) < 1e-12 && std::abs(fm.raw[1][2] - 8.0) < 1e-12);
  CHECK(std::abs(fm.raw[2][0] - 1.0) < 1e-12);
  // Component 3 is constant inside every block (entropy 0) but two-valued globally.
  CHECK(fm.raw[3][0] == 0.0 && fm.raw[3][2] == 0.0);
  CHECK(std::abs(fm.raw[3][4 + 100] - 0.5) < 1e-15 && std::abs(fm.raw[3][4 + 200] - 0.5) < 1e-15);
  CHECK(fm.raw[0][4 + 7] == 1.0);
  for (int c = 0; c < 4; ++c) {
    double s = 0;
    for (int v = 0; v < 256; ++v) s += fm.raw[static_cast<std::size_t>(c)][static_cast<std::size_t>(4 + v)];
    CHECK(std::abs(s - 1.0) < 1e-12);
  }
  // Standardised columns have zero mean and unit (population) variance, or are all zero.
  fc.standardize = true;
  const tdt::FeatureMatrix fz = tdt::extract_features(d.data(), n, 4, fc);
  for (int k = 0; k < fz.dim; ++k) {
    double m = 0, v = 0;
    for (int i = 0; i < 4; ++i) m += fz.x[static_cast<std::size_t>(i)][static_cast<std::size_t>(k)];
    for (int i = 0; i < 4; ++i) v += std::pow(fz.x[static_cast<std::size_t>(i)][static_cast<std::size_t>(k)] - m / 4, 2);
    CHECK(std::abs(m) < 1e-9);
    CHECK(std::abs(v / 4 - 1.0) < 1e-9 || v == 0.0);
  }
}

TEST(features_independent_of_thread_count) {
  for (int w : {2, 4, 8}) {
    const Buf d = gen::make("mixed", 400000, w, 11);
    tdt::FeatureConfig fc;
    fc.block_values = 4096;
    fc.sample_fraction = 0.25;
    fc.threads = 1;
    const tdt::FeatureMatrix a = tdt::extract_features(d.data(), d.size() / static_cast<std::size_t>(w), w, fc);
    for (int t : {2, 3, 8}) {
      fc.threads = t;
      const tdt::FeatureMatrix b = tdt::extract_features(d.data(), d.size() / static_cast<std::size_t>(w), w, fc);
      CHECK(std::memcmp(a.raw.data(), b.raw.data(), sizeof(a.raw)) == 0);  // bitwise
      CHECK(std::memcmp(a.x.data(), b.x.data(), sizeof(a.x)) == 0);
    }
  }
}

// ------------------------------------------------------------- clustering ---

namespace {
tdt::FeatureMatrix scalar_features(const std::vector<double>& v) {
  tdt::FeatureMatrix fm;
  fm.n = static_cast<int>(v.size());
  fm.dim = 1;
  for (std::size_t i = 0; i < v.size(); ++i) fm.raw[i][0] = fm.x[i][0] = v[i];
  return fm;
}
}  // namespace

TEST(paper_example_section_3_3_1) {
  // x1 = 5, x2 = 6, x3 = 8, x4 = 3: at k = 3 the unique optimum is {{x1,x2},{x3},{x4}}.
  const tdt::FeatureMatrix fm = scalar_features({5, 6, 8, 3});
  const tdt::DistanceMatrix dm = tdt::pairwise_distances(fm);
  CHECK(dm.d[0][1] == 1.0 && dm.d[2][3] == 5.0);
  const tdt::Linkage l = tdt::complete_linkage(dm);
  CHECK(l.merges[0].a == 0 && l.merges[0].b == 1 && l.merges[0].height == 1.0 && l.merges[0].size == 2);
  // complete linkage: d({x1,x2}, x4) = 3, d({x1,x2}, x3) = 3 -> tie, first pair wins
  CHECK(l.merges[1].height == 3.0);
  CHECK(l.merges[2].height == 5.0 && l.merges[2].size == 4);
  const tdt::Labels k3 = tdt::cut_linkage(l, 3);
  CHECK(Grouping::from_labels(k3.data(), 4).to_paper_string() == "(1,2)|(3)|(4)");
  // Calinski-Harabasz by hand for {{5,6},{8},{3}}: mean 5.5, B = 2*0 + 6.25 + 6.25 = 12.5, W = 0.5
  CHECK(std::abs(tdt::calinski_harabasz_score(fm, k3, 3) - (12.5 / 2) / (0.5 / 1)) < 1e-12);
  CHECK(tdt::cut_linkage(l, 1) == tdt::Labels{});
  const tdt::Labels k4 = tdt::cut_linkage(l, 4);
  CHECK(k4[0] == 0 && k4[1] == 1 && k4[2] == 2 && k4[3] == 3);
}

TEST(linkage_heights_monotone_and_deterministic) {
  th::Rng r(3);
  for (int trial = 0; trial < 500; ++trial) {
    tdt::FeatureMatrix fm;
    fm.n = trial % 2 ? 8 : 4;
    fm.dim = 1 + static_cast<int>(r.below(5));
    for (int i = 0; i < fm.n; ++i)
      for (int d = 0; d < fm.dim; ++d)  // small integer grid: many exact ties
        fm.x[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)] = static_cast<double>(r.below(3));
    const tdt::DistanceMatrix dm = tdt::pairwise_distances(fm);
    const tdt::Linkage a = tdt::complete_linkage(dm), b = tdt::complete_linkage(dm);
    for (int s = 0; s < fm.n - 1; ++s) {
      const auto us = static_cast<std::size_t>(s);
      CHECK(a.merges[us].a == b.merges[us].a && a.merges[us].b == b.merges[us].b);
      CHECK(a.merges[us].a < a.merges[us].b);
      if (s) CHECK(a.merges[us].height >= a.merges[us - 1].height);
    }
    CHECK(a.merges[static_cast<std::size_t>(fm.n - 2)].size == fm.n);
    for (int k = 1; k <= fm.n; ++k) {  // every cut has exactly k clusters
      const tdt::Labels lab = tdt::cut_linkage(a, k);
      int mx = 0;
      for (int i = 0; i < fm.n; ++i) mx = std::max<int>(mx, lab[static_cast<std::size_t>(i)]);
      CHECK(mx == k - 1);
    }
  }
}

TEST(selection_rules) {
  // Clear structure: two tight pairs -> k = 2 by Calinski-Harabasz.
  tdt::Selection s = tdt::select_grouping(scalar_features({0.0, 0.1, 10.0, 10.1}));
  CHECK(s.rule == tdt::SelectionRule::Metric && s.k == 2);
  CHECK(s.grouping.to_string() == "[[0,1],[2,3]]");
  CHECK(std::isnan(s.scores[0]) && !std::isnan(s.scores[2]) && !std::isnan(s.scores[3]));
  // Identical components -> single group.
  s = tdt::select_grouping(scalar_features({4, 4, 4, 4}));
  CHECK(s.rule == tdt::SelectionRule::Degenerate && s.grouping == Grouping::single(4));
  // float16 -> each byte is its own cluster.
  s = tdt::select_grouping(scalar_features({1, 2}));
  CHECK(s.rule == tdt::SelectionRule::TooFewComponents && s.grouping == Grouping::singletons(2));
  // Mutually equidistant components (regular simplex): no cluster structure.
  tdt::FeatureMatrix fm;
  fm.n = 4;
  fm.dim = 4;
  for (std::size_t i = 0; i < 4; ++i) fm.x[i][i] = fm.raw[i][i] = 1.0;
  // Default: the unspecified singleton rule is off, a metric cut is returned.
  CHECK(tdt::select_grouping(fm).rule == tdt::SelectionRule::Metric);
  tdt::SelectionConfig sc;
  sc.singleton = tdt::SingletonCriterion::RmsRatio;
  CHECK_THROWS(tdt::select_grouping(fm, sc), tdt::Error);  // a criterion needs an explicit threshold
  sc.singleton_threshold = 0.9;
  s = tdt::select_grouping(fm, sc);
  CHECK(std::abs(s.singleton_statistic - 1.0) < 1e-12);
  CHECK(s.rule == tdt::SelectionRule::Singleton && s.grouping == Grouping::singletons(4));
  sc.singleton = tdt::SingletonCriterion::MaxRatio;
  CHECK(tdt::select_grouping(fm, sc).rule == tdt::SelectionRule::Singleton);
  sc.singleton = tdt::SingletonCriterion::Absolute;
  sc.singleton_threshold = 1.0;  // h1 = sqrt(2) > 1
  CHECK(tdt::select_grouping(fm, sc).rule == tdt::SelectionRule::Singleton);
  sc.singleton_threshold = 2.0;
  CHECK(tdt::select_grouping(fm, sc).rule == tdt::SelectionRule::Metric);
  // With clear structure no criterion at a sensible threshold fires.
  sc.singleton = tdt::SingletonCriterion::RmsRatio;
  sc.singleton_threshold = 0.9;
  CHECK(tdt::select_grouping(scalar_features({0.0, 0.1, 10.0, 10.1}), sc).rule == tdt::SelectionRule::Metric);
  // Every metric yields a valid partition with 2 <= k < n.
  for (tdt::Metric m : {tdt::Metric::CalinskiHarabasz, tdt::Metric::DaviesBouldin, tdt::Metric::Silhouette, tdt::Metric::Gap}) {
    tdt::SelectionConfig c;
    c.metric = m;
    const tdt::Selection r = tdt::select_grouping(scalar_features({1, 1.2, 5, 5.1, 9, 9.3, 20, 21}), c);
    r.grouping.validate();
    CHECK(r.k >= 2 && r.k < 8 && r.grouping.num_groups == r.k);
    CHECK(tdt::select_grouping(scalar_features({1, 1.2, 5, 5.1, 9, 9.3, 20, 21}), c).grouping == r.grouping);
  }
}

// ----------------------------------------------------------------- codecs ---

TEST(codecs_roundtrip_and_reject_garbage) {
  const auto codecs = tdt::available_codecs();
  CHECK(codecs.size() >= 3);
  std::vector<Buf> inputs = {Buf(1, 42), Buf(15, 0), Buf(16, 9), Buf(70000, 1), random_bytes(100000, 5)};
  inputs.push_back(gen::make("smooth", 30000, 8, 2));
  inputs.push_back(gen::make("decimal", 50000, 4, 3));
  Buf skew(200000);
  th::Rng r(8);
  for (auto& b : skew) b = static_cast<std::uint8_t>(r.uniform() < 0.97 ? 0 : r.next());  // forces long Huffman codes
  inputs.push_back(skew);
  for (const tdt::Codec* codec : codecs) {
    auto ctx = codec->make_context(tdt::kDefaultLevel);
    for (const Buf& in : inputs) {
      Buf out(codec->bound(in.size()) + 8, 0xEE);
      const std::size_t n = ctx->compress(in.data(), in.size(), out.data(), codec->bound(in.size()));
      CHECK(n <= codec->bound(in.size()));
      for (std::size_t i = codec->bound(in.size()); i < out.size(); ++i) CHECK(out[i] == 0xEE);
      if (n == 0) continue;  // backend declined; the pipeline stores such streams raw
      Buf back(in.size() + 8, 0x77);
      ctx->decompress(out.data(), n, back.data(), in.size());
      CHECK(std::memcmp(back.data(), in.data(), in.size()) == 0);
      for (std::size_t i = in.size(); i < back.size(); ++i) CHECK(back[i] == 0x77);
      // Wrong expected size and corrupted bytes must raise, never crash or overrun.
      if (in.size() > 16) {
        // (Huffman streams carry no length of their own: the container index supplies it)
        if (codec->id() != tdt::CodecId::Huffman)
          CHECK_MSG([&] {
            try {
              ctx->decompress(out.data(), n, back.data(), in.size() - 1);
            } catch (const tdt::FormatError&) {
              return true;
            }
            return false;
          }(), std::string(codec->name()) + ": wrong expected size accepted");
        th::Rng rr(in.size());
        for (int t = 0; t < 50; ++t) {
          Buf bad(out.begin(), out.begin() + static_cast<std::ptrdiff_t>(n));
          bad[rr.below(n)] ^= static_cast<std::uint8_t>(1u << rr.below(8));
          Buf sink(in.size() + 8, 0x33);
          try {
            ctx->decompress(bad.data(), rr.below(4) ? n : rr.below(n) + 1, sink.data(), in.size());
          } catch (const tdt::FormatError&) {
          }
          for (std::size_t i = in.size(); i < sink.size(); ++i) CHECK(sink[i] == 0x33);
        }
      }
    }
    if (codec->id() != tdt::CodecId::Store && codec->id() != tdt::CodecId::Snappy &&
        codec->id() != tdt::CodecId::Huffman)  // these backends have no levels
      CHECK_THROWS(codec->make_context(12345), tdt::Error);
  }
}

// --------------------------------------------------------------- pipeline ---

TEST(roundtrip_special_float_values) {
  for (tdt::DataType t : {tdt::DataType::Float16, tdt::DataType::Float32, tdt::DataType::Float64}) {
    const Buf d = gen::special_values(100003, tdt::width_of(t));
    for (const tdt::Codec* c : tdt::available_codecs()) {
      tdt::Config cfg;
      cfg.dtype = t;
      cfg.codec = c->id();
      cfg.block_bytes = 16 * 1024;
      cfg.threads = 3;
      roundtrip(d, cfg, c->name());
    }
  }
}

TEST(roundtrip_sizes_and_incomplete_blocks) {
  for (tdt::DataType t : {tdt::DataType::Float16, tdt::DataType::Float32, tdt::DataType::Float64}) {
    const auto w = static_cast<std::size_t>(tdt::width_of(t));
    const std::size_t block = 512 * w;
    // empty, sub-element, one element, exact block, block +- 1 element, tails
    const std::size_t sizes[] = {0, 1, w - 1, w, w + 1, 2 * w, block - w, block, block + 1, block + w,
                                 3 * block, 3 * block + w - 1, 7 * block + 5 * w + 1};
    for (std::size_t n : sizes) {
      const Buf d = random_bytes(n, n + w);
      for (tdt::Mode m : {tdt::Mode::Tdt, tdt::Mode::TdtSingleStream, tdt::Mode::Blocked}) {
        tdt::Config cfg;
        cfg.dtype = t;
        cfg.block_bytes = block;
        cfg.mode = m;
        cfg.codec = tdt::CodecId::Huffman;
        cfg.threads = 2;
        roundtrip(d, cfg, "sizes");
      }
    }
  }
}

TEST(roundtrip_matrix_codecs_modes_packings_threads) {
  for (tdt::DataType t : {tdt::DataType::Float16, tdt::DataType::Float32, tdt::DataType::Float64}) {
    const int w = tdt::width_of(t);
    for (const char* kind : gen::kKinds) {
      const Buf d = gen::make(kind, 60000, w, 17);
      for (const tdt::Codec* c : tdt::available_codecs()) {
        for (tdt::Mode m : {tdt::Mode::Tdt, tdt::Mode::TdtSingleStream, tdt::Mode::Blocked}) {
          for (Packing pk : {Packing::SameComponent, Packing::SameValue}) {
            if (m == tdt::Mode::Blocked && pk == Packing::SameValue) continue;
            tdt::Config cfg;
            cfg.dtype = t;
            cfg.codec = c->id();
            cfg.mode = m;
            cfg.packing = pk;
            cfg.block_bytes = 32 * 1024;
            cfg.threads = (c->id() == tdt::CodecId::Bzip2) ? 4 : 1 + static_cast<int>(d[0] % 4);
            roundtrip(d, cfg, kind);
          }
        }
      }
    }
  }
}

TEST(roundtrip_block_sizes_threads_and_group_tasks) {
  const Buf d = gen::make("walk", 300000, 8, 5);
  std::uint64_t reference = 0;
  for (std::size_t block : {std::size_t{8}, std::size_t{1000}, std::size_t{4096}, std::size_t{65536},
                            std::size_t{1} << 20, std::size_t{1} << 30}) {
    for (int threads : {1, 2, 4, 7, 16}) {
      tdt::Config cfg;
      cfg.dtype = tdt::DataType::Float64;
      cfg.block_bytes = block;
      cfg.threads = threads;
      cfg.codec = tdt::CodecId::FastLz;
      cfg.grouping = Grouping::parse("[[0,1,2],[3,4],[5],[6,7]]", 8);
      tdt::Stats st;
      const tdt::Bytes c = tdt::compress(d.data(), d.size(), cfg, &st);
      // Few large blocks with several threads must switch to (block, group) tasks.
      if (block >= (std::size_t{1} << 20) && st.threads > 1) CHECK(st.group_tasks);
      const tdt::Bytes back = tdt::decompress(c.data(), c.size(), threads);
      CHECK(same_bytes(back.data(), back.size(), d.data(), d.size()));
      // The container must not depend on the number of threads.
      if (threads == 1) reference = fnv1a(c.data(), c.size());
      else CHECK(fnv1a(c.data(), c.size()) == reference);
    }
  }
}

TEST(float16_uses_one_group_per_byte_without_inspection) {
  // Two byte components leave no candidate cut (2 <= k < n is empty): every
  // configuration yields one group per byte and runs no sampling/clustering.
  for (const char* kind : {"smooth", "constant", "noise"}) {
    const Buf d = gen::make(kind, 200000, 2, 5);
    for (const char* preset : {"default", "legacy-python"}) {
      for (const char* metric : {"ch", "db", "silhouette", "gap"}) {
        tdt::Config cfg;
        cfg.dtype = tdt::DataType::Float16;
        cfg.codec = tdt::CodecId::Huffman;
        tdt::set_option(cfg, "preset", preset);
        tdt::set_option(cfg, "metric", metric);
        tdt::Stats st;
        const tdt::Bytes c = tdt::compress(d.data(), d.size(), cfg, &st);
        CHECK(st.grouping == Grouping::singletons(2) && st.k == 2);
        CHECK(st.rule == tdt::SelectionRule::TooFewComponents);
        CHECK(st.sampled_blocks == 0 && st.sample_seconds == 0 && st.feature_seconds == 0);
        const tdt::Bytes back = tdt::decompress(c.data(), c.size());
        CHECK(same_bytes(back.data(), back.size(), d.data(), d.size()));
        CHECK(tdt::inspect(d.data(), d.size(), cfg).grouping == Grouping::singletons(2));
      }
    }
  }
  // The stand-alone selection step agrees, also for identical feature vectors.
  tdt::FeatureMatrix fm;
  fm.n = 2;
  fm.dim = 4;
  CHECK(tdt::select_grouping(fm).rule == tdt::SelectionRule::TooFewComponents);
  CHECK(tdt::select_grouping(fm).grouping == Grouping::singletons(2));
}

TEST(presets_and_options) {
  // A default Config is the paper configuration.
  tdt::Config def, paper;
  paper.features.feature_set = tdt::FeatureSet::Legacy5;
  tdt::apply_preset(paper, tdt::Preset::Default);
  CHECK(tdt::describe(def) == tdt::describe(paper));
  CHECK(def.features.feature_set == tdt::FeatureSet::Paper260 && def.features.standardize);
  CHECK(def.features.sample_fraction == 0.01 && def.features.sampling == tdt::Sampling::Blocks);
  CHECK(def.selection.metric == tdt::Metric::CalinskiHarabasz);
  CHECK(def.selection.singleton == tdt::SingletonCriterion::Disabled);
  CHECK(def.packing == Packing::SameComponent && def.mode == tdt::Mode::Tdt);

  tdt::Config c;
  tdt::set_option(c, "type", "f64");
  tdt::set_option(c, "preset", "legacy-cpp");
  CHECK(c.features.feature_set == tdt::FeatureSet::Legacy5 && c.selection.metric == tdt::Metric::Gap);
  CHECK(c.features.sampling == tdt::Sampling::RowChunks && !c.features.standardize && c.packing == Packing::SameValue);
  tdt::set_option(c, "type", "f32");
  tdt::set_option(c, "preset", "legacy-cpp");
  CHECK(c.features.feature_set == tdt::FeatureSet::LegacyFrequency && c.selection.metric == tdt::Metric::DaviesBouldin);
  tdt::set_option(c, "preset", "legacy-python");
  CHECK(c.features.sample_fraction == 1.0 && c.features.block_values == 65536 && c.selection.metric == tdt::Metric::DaviesBouldin);
  tdt::set_option(c, "sample-percent", "5");
  CHECK(std::abs(c.features.sample_fraction - 0.05) < 1e-15);
  tdt::set_option(c, "singleton", "rms-ratio");
  tdt::set_option(c, "singleton-threshold", "0.8");
  CHECK(c.selection.singleton == tdt::SingletonCriterion::RmsRatio && c.selection.singleton_threshold == 0.8);
  CHECK_THROWS(tdt::set_option(c, "metric", "nope"), tdt::Error);
  CHECK_THROWS(tdt::set_option(c, "no-such-option", "1"), tdt::Error);
  tdt::Config h;
  h.dtype = tdt::DataType::Float16;
  CHECK_THROWS(tdt::apply_preset(h, tdt::Preset::LegacyCpp), tdt::Error);
  for (const tdt::OptionInfo& o : tdt::option_table()) CHECK(o.name && o.values && o.help);

  // Every inspection configuration round-trips and is deterministic.
  const Buf d = gen::make("mixed", 300000, 8, 12);
  for (const char* preset : {"default", "legacy-python", "legacy-cpp"}) {
    for (const char* fs : {"paper", "legacy5", "frequency", "entropy", "entropy-mean", "entropy-std", "entropy-max", "entropy-min"}) {
      for (const char* metric : {"ch", "db", "silhouette", "gap"}) {
        tdt::Config cfg;
        cfg.dtype = tdt::DataType::Float64;
        cfg.codec = tdt::CodecId::Huffman;
        cfg.block_bytes = 64 * 1024;
        tdt::set_option(cfg, "preset", preset);
        tdt::set_option(cfg, "features", fs);
        tdt::set_option(cfg, "metric", metric);
        tdt::Stats a, b;
        cfg.threads = 1;
        const tdt::Bytes ca = tdt::compress(d.data(), d.size(), cfg, &a);
        cfg.threads = 4;
        const tdt::Bytes cb = tdt::compress(d.data(), d.size(), cfg, &b);
        CHECK(a.grouping == b.grouping && same_bytes(ca.data(), ca.size(), cb.data(), cb.size()));
        const tdt::Bytes back = tdt::decompress(ca.data(), ca.size());
        CHECK(same_bytes(back.data(), back.size(), d.data(), d.size()));
      }
    }
  }
}

TEST(legacy_row_chunk_sampling_matches_its_definition) {
  // Reference: copy the sampled rows exactly like clustering_cpp's
  // interval_sample_byte_groups, then window the concatenation.
  const std::size_t n = 1000003, chunk = 16384, window = 65536;
  const Buf d = gen::make("walk", n, 4, 3);
  const std::size_t k = n / 100;
  std::vector<Buf> lanes(4, Buf(k));
  const std::size_t chunks = (k + chunk - 1) / chunk;
  for (std::size_t c = 0; c < chunks; ++c) {
    const std::size_t len = std::min(chunk, k - c * chunk);
    const std::size_t start = chunks == 1 ? (n - len) / 2 : (c * (n - len)) / (chunks - 1);
    for (std::size_t r = 0; r < len; ++r)
      for (std::size_t l = 0; l < 4; ++l) lanes[l][c * chunk + r] = d[(start + r) * 4 + l];
  }
  tdt::FeatureConfig fc;
  fc.sampling = tdt::Sampling::RowChunks;
  fc.block_values = window;
  fc.feature_set = tdt::FeatureSet::Legacy5;
  fc.standardize = false;
  const tdt::FeatureMatrix fm = tdt::extract_features(d.data(), n, 4, fc);
  CHECK(fm.sampled_values == k && fm.sampled_blocks == (k + window - 1) / window);
  for (std::size_t l = 0; l < 4; ++l) {
    std::vector<double> ent;
    std::uint32_t total[256] = {};
    for (std::size_t s = 0; s < k; s += window) {
      std::uint32_t h[256] = {};
      const std::size_t e = std::min(k, s + window);
      for (std::size_t i = s; i < e; ++i) ++h[lanes[l][i]], ++total[lanes[l][i]];
      ent.push_back(tdt::entropy_from_histogram(h, e - s));
    }
    double mean = 0, mx = ent[0], mn = ent[0];
    for (double e : ent) mean += e, mx = std::max(mx, e), mn = std::min(mn, e);
    mean /= static_cast<double>(ent.size());
    CHECK(std::abs(fm.raw[l][0] - mean) < 1e-12 && fm.raw[l][2] == mx && fm.raw[l][3] == mn);
    double fmean = 0, fsq = 0;
    for (int v = 0; v < 256; ++v) fmean += static_cast<double>(total[v]) / static_cast<double>(k);
    fmean /= 256;
    for (int v = 0; v < 256; ++v) fsq += std::pow(static_cast<double>(total[v]) / static_cast<double>(k) - fmean, 2);
    CHECK(std::abs(fm.raw[l][4] - std::sqrt(fsq / 256)) < 1e-12);
  }
}

TEST(streaming_stores_do_not_change_the_result) {
  const std::size_t saved = tdt::streaming_store_threshold();
  for (int w : {2, 4, 8}) {
    Buf d = gen::make("mixed", 200001, w, 31);
    d.resize(d.size() - 1);  // odd length: tail + unaligned final block
    tdt::Config cfg;
    cfg.dtype = static_cast<tdt::DataType>(w);
    cfg.block_bytes = 24 * 1024;
    cfg.codec = tdt::CodecId::FastLz;
    cfg.checksum = false;  // streaming unpack is only used without checksums
    cfg.threads = 3;
    tdt::set_streaming_store_threshold(static_cast<std::size_t>(-1));
    const tdt::Bytes plain = tdt::compress(d.data(), d.size(), cfg);
    tdt::set_streaming_store_threshold(0);
    const tdt::Bytes streamed = tdt::compress(d.data(), d.size(), cfg);
    CHECK(same_bytes(plain.data(), plain.size(), streamed.data(), streamed.size()));
    for (std::size_t shift : {std::size_t{0}, std::size_t{1}, std::size_t{16}}) {  // destination alignment
      Buf out(d.size() + 64, 0x11);
      CHECK(tdt::decompress_into(streamed.data(), streamed.size(), out.data() + shift, d.size(), 3) == d.size());
      CHECK(std::memcmp(out.data() + shift, d.data(), d.size()) == 0);
      CHECK(out[shift + d.size()] == 0x11);
    }
    Buf small(100, 7);
    tdt::copy_bytes(small.data() + 1, d.data(), 90, true);
    CHECK(std::memcmp(small.data() + 1, d.data(), 90) == 0 && small[0] == 7 && small[91] == 7);
    Buf big(70000 + 64, 9);
    for (std::size_t shift : {std::size_t{0}, std::size_t{3}, std::size_t{31}}) {
      tdt::copy_bytes(big.data() + shift, d.data(), 70000, true);
      CHECK(std::memcmp(big.data() + shift, d.data(), 70000) == 0 && big[shift + 70000] == 9);
    }
  }
  tdt::set_streaming_store_threshold(saved);
}

TEST(grouping_is_deterministic_and_recorded) {
  const Buf d = gen::make("smooth", 500000, 4, 9);
  tdt::Config cfg;
  cfg.dtype = tdt::DataType::Float32;
  cfg.block_bytes = 16 * 1024;
  tdt::Stats a, b;
  cfg.threads = 1;
  const tdt::Bytes ca = tdt::compress(d.data(), d.size(), cfg, &a);
  cfg.threads = 8;
  const tdt::Bytes cb = tdt::compress(d.data(), d.size(), cfg, &b);
  CHECK(a.grouping == b.grouping);
  CHECK(same_bytes(ca.data(), ca.size(), cb.data(), cb.size()));
  const tdt::Reader r(ca.data(), ca.size());
  CHECK(r.grouping() == a.grouping && r.dtype() == tdt::DataType::Float32);
  CHECK(a.sampled_blocks >= 1 && a.metadata_bytes < a.compressed_bytes / 50);
}

TEST(compress_into_and_decompress_into) {
  const Buf d = gen::make("decimal", 100000, 8, 4);
  tdt::Config cfg;
  cfg.dtype = tdt::DataType::Float64;
  Buf out(tdt::max_compressed_size(d.size(), cfg));
  const std::size_t n = tdt::compress_into(d.data(), d.size(), cfg, out.data(), out.size());
  const tdt::Bytes ref = tdt::compress(d.data(), d.size(), cfg);
  CHECK(same_bytes(out.data(), n, ref.data(), ref.size()));
  CHECK_THROWS(tdt::compress_into(d.data(), d.size(), cfg, out.data(), n - 1), tdt::Error);
  Buf back(d.size());
  CHECK(tdt::decompress_into(out.data(), n, back.data(), back.size(), 2) == d.size());
  CHECK(back == d);
  CHECK_THROWS(tdt::decompress_into(out.data(), n, back.data(), back.size() - 1), tdt::Error);
}

TEST(random_access_reader) {
  const Buf d = gen::make("mixed", 123457, 8, 6);
  for (Packing pk : {Packing::SameComponent, Packing::SameValue}) {
    for (tdt::Mode m : {tdt::Mode::Tdt, tdt::Mode::TdtSingleStream}) {
      tdt::Config cfg;
      cfg.dtype = tdt::DataType::Float64;
      cfg.block_bytes = 8 * 4096;
      cfg.packing = pk;
      cfg.mode = m;
      cfg.grouping = Grouping::parse("[[7],[0,1,2,3],[4,6],[5]]", 8);
      const tdt::Bytes c = tdt::compress(d.data(), d.size(), cfg);
      const tdt::Reader r(c.data(), c.size());
      CHECK(r.num_blocks() == (123457 + 4095) / 4096);
      Buf block(r.block_bytes()), group(r.block_bytes()), comp(r.block_bytes() / 8), expect(r.block_bytes());
      for (std::uint64_t b : {std::uint64_t{0}, std::uint64_t{7}, r.num_blocks() - 1}) {
        const std::size_t n = r.block_size(b);
        const std::uint8_t* orig = d.data() + b * r.block_bytes();
        r.read_block(b, block.data());
        CHECK(std::memcmp(block.data(), orig, n) == 0);
        for (int g = 0; g < 4; ++g) {
          const std::size_t gn = r.read_group(b, g, group.data());
          tdt::pack_group(orig, n / 8, *cfg.grouping, g, pk, expect.data());
          CHECK(gn == (n / 8) * cfg.grouping->group_size[static_cast<std::size_t>(g)]);
          CHECK(std::memcmp(group.data(), expect.data(), gn) == 0);
        }
        for (int k = 0; k < 8; ++k) {
          CHECK(r.read_component(b, k, comp.data()) == n / 8);
          for (std::size_t j = 0; j < n / 8; ++j) CHECK(comp[j] == orig[j * 8 + static_cast<std::size_t>(k)]);
        }
      }
      CHECK_THROWS(r.read_block(r.num_blocks(), block.data()), tdt::Error);
    }
  }
}

TEST(corrupted_and_truncated_containers_are_rejected) {
  const Buf d = gen::make("smooth", 20000, 4, 3);
  for (const tdt::Codec* codec : tdt::available_codecs()) {
    tdt::Config cfg;
    cfg.dtype = tdt::DataType::Float32;
    cfg.codec = codec->id();
    cfg.block_bytes = 8 * 1024;
    const tdt::Bytes c = tdt::compress(d.data(), d.size(), cfg);
    const Buf good = c.to_vector();
    // Truncation at many lengths.
    for (std::size_t n = 0; n < good.size(); n += 1 + n / 7) CHECK_THROWS(tdt::decompress(good.data(), n), tdt::FormatError);
    CHECK_THROWS(tdt::decompress(nullptr, 0), tdt::FormatError);
    Buf longer = good;
    longer.push_back(0);
    CHECK_THROWS(tdt::decompress(longer.data(), longer.size()), tdt::FormatError);
    // Every single-bit flip in the header, and many in index/payload, is detected.
    th::Rng r(codec->name()[0]);
    for (std::size_t t = 0; t < 88 * 8 + 3000; ++t) {
      Buf bad = good;
      const std::size_t bit = t < 88 * 8 ? t : 88 * 8 + r.below((good.size() - 88) * 8);
      bad[bit / 8] ^= static_cast<std::uint8_t>(1u << (bit % 8));
      bool rejected = false;
      try {
        const tdt::Bytes out = tdt::decompress(bad.data(), bad.size(), 2);
        // A flip may land in bytes the backend ignores; the output must then still be right.
        rejected = !same_bytes(out.data(), out.size(), d.data(), d.size()) ? false : true;
      } catch (const tdt::Error&) {
        rejected = true;
      }
      CHECK_MSG(rejected, std::string(codec->name()) + ": undetected corruption at bit " + std::to_string(bit));
    }
    // Garbage that happens to start with the magic.
    Buf junk = random_bytes(4096, 77);
    std::memcpy(junk.data(), good.data(), 12);
    CHECK_THROWS(tdt::decompress(junk.data(), junk.size()), tdt::FormatError);
  }
}

TEST(invalid_configuration_is_rejected) {
  const Buf d(4000, 1);
  tdt::Config cfg;
  cfg.codec = tdt::CodecId::Huffman;
  cfg.grouping = Grouping::single(8);  // width mismatch with float32
  CHECK_THROWS(tdt::compress(d.data(), d.size(), cfg), tdt::Error);
  cfg.grouping.reset();
  cfg.codec = tdt::CodecId::FastLz;
  cfg.level = 99;
  CHECK_THROWS(tdt::compress(d.data(), d.size(), cfg), tdt::Error);
  CHECK_THROWS(tdt::compress(nullptr, 16, tdt::Config{}), tdt::Error);
  CHECK_THROWS(tdt::get_codec("nope"), tdt::Error);
}

TEST(file_api_roundtrip) {
  const std::string in = tmp_path("in.f64"), mid = tmp_path("mid.tdt"), out = tmp_path("out.f64");
  for (std::size_t values : {std::size_t{0}, std::size_t{1}, std::size_t{250001}}) {
    Buf d = gen::make("walk", values, 8, 21);
    if (values == 250001) d.resize(d.size() - 3);  // not a multiple of the element size
    write_file(in, d);
    tdt::Config cfg;
    cfg.dtype = tdt::DataType::Float64;
    cfg.block_bytes = 64 * 1024;
    cfg.threads = 3;
    tdt::Stats st;
    tdt::compress_file(in, mid, cfg, &st);
    const Buf container = read_file(mid);
    CHECK(container.size() == st.compressed_bytes);
    // The streamed file is byte-identical to the in-memory container.
    const tdt::Bytes mem = tdt::compress(d.data(), d.size(), cfg);
    CHECK(same_bytes(container.data(), container.size(), mem.data(), mem.size()));
    tdt::decompress_file(mid, out, 2);
    const Buf back = read_file(out);
    CHECK(same_bytes(back.data(), back.size(), d.data(), d.size()));
  }
  CHECK_THROWS(tdt::compress_file(tmp_path("does_not_exist"), mid, tdt::Config{}), tdt::Error);
  std::remove(in.c_str());
  std::remove(mid.c_str());
  std::remove(out.c_str());
}

TEST(stored_fallback_bounds_expansion) {
  const Buf d = random_bytes(1 << 20, 99);  // incompressible
  for (const tdt::Codec* c : tdt::available_codecs()) {
    tdt::Config cfg;
    cfg.dtype = tdt::DataType::Float32;
    cfg.codec = c->id();
    tdt::Stats st;
    const tdt::Bytes out = tdt::compress(d.data(), d.size(), cfg, &st);
    CHECK(st.payload_bytes <= d.size());
    CHECK(out.size() <= d.size() + 88 + st.num_blocks * 20);
    const tdt::Bytes back = tdt::decompress(out.data(), out.size());
    CHECK(same_bytes(back.data(), back.size(), d.data(), d.size()));
  }
}

int main(int argc, char** argv) { return th::run(argc, argv); }
