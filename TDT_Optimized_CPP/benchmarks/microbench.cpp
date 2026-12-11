// tdt_microbench: KERNEL-LEVEL measurements (single thread, data resident in
// memory, no backend compressor) that justify the individual optimisations.
// These numbers are NOT end-to-end throughput; use tdt_bench for that.
//
//   pack / unpack     scalar vs. AVX2 kernels, one-pass block packing vs. the
//                     group-by-group strided packing of the earlier code
//   histogram         alternating two-table byte histogram vs. a single table
//   inspection        feature extraction and clustering/selection
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../tests/data_gen.hpp"
#include "tdt/tdt.hpp"
#include "util/internal.hpp"

namespace {

using tdt::detail::now_seconds;

template <typename F>
double best_seconds(F&& fn, int repeats = 9) {
  double best = 1e300;
  fn();  // warm-up
  for (int i = 0; i < repeats; ++i) {
    const double t0 = now_seconds();
    fn();
    best = std::min(best, now_seconds() - t0);
  }
  return best;
}

volatile std::uint64_t g_sink = 0;

template <int W>
void histogram_single_table(const std::uint8_t* p, std::size_t n, std::uint32_t (*h)[256]) {
  for (std::size_t i = 0; i < n; ++i, p += W)
    for (int c = 0; c < W; ++c) ++h[c][p[c]];
}
template <int W>
void histogram_two_tables(const std::uint8_t* p, std::size_t n, std::uint32_t (*h)[256]) {
  std::size_t i = 0;
  for (; i + 2 <= n; i += 2, p += 2 * W)
    for (int c = 0; c < W; ++c) {
      ++h[c][p[c]];
      ++h[W + c][p[W + c]];
    }
  if (i < n)
    for (int c = 0; c < W; ++c) ++h[c][p[c]];
}

}  // namespace

int main(int argc, char** argv) {
  const std::string csv_path = argc > 1 ? argv[1] : "microbench_results.csv";
  std::FILE* csv = std::fopen(csv_path.c_str(), "w");
  if (!csv) return 1;
  std::fprintf(csv, "kernel,dtype,variant,block_values,gb_per_s,ns_per_call,note\n");
  const tdt::SimdLevel hw = tdt::set_simd_level(tdt::SimdLevel::Avx2);
  std::printf("hardware SIMD level: %s\n", tdt::to_string(hw));

  // ---- packing kernels: one 256 KiB block, repeated (stays in L2) ----
  for (int w : {2, 4, 8}) {
    const std::size_t n = 256 * 1024 / static_cast<std::size_t>(w);
    const std::vector<std::uint8_t> src = gen::make("walk", n, w, 3);
    std::vector<std::uint8_t> packed(src.size()), back(src.size());
    const double gb = static_cast<double>(src.size()) / 1e9;
    const char* type = w == 2 ? "f16" : w == 4 ? "f32" : "f64";
    std::vector<std::pair<std::string, tdt::Grouping>> gs = {{"singletons", tdt::Grouping::singletons(w)}};
    if (w == 4) gs.push_back({"(1,2)|(3)|(4)", tdt::Grouping::parse("(1,2)|(3)|(4)", 4)});
    if (w == 8) gs.push_back({"(1,2,3,4,5,6)|(7)|(8)", tdt::Grouping::parse("(1,2,3,4,5,6)|(7)|(8)", 8)});
    for (const auto& entry : gs) {
      const std::string& gname = entry.first;
      const tdt::Grouping& g = entry.second;
      for (tdt::Packing pk : {tdt::Packing::SameComponent, tdt::Packing::SameValue}) {
        for (tdt::SimdLevel lvl : {tdt::SimdLevel::Scalar, tdt::SimdLevel::Ssse3, tdt::SimdLevel::Avx2}) {
          if (static_cast<int>(lvl) > static_cast<int>(hw)) continue;
          tdt::set_simd_level(lvl);
          const double tp = best_seconds([&] { tdt::pack_block(src.data(), n, g, pk, packed.data()); g_sink += packed[7]; }, 200);
          const double tu = best_seconds([&] { tdt::unpack_block(packed.data(), n, g, pk, back.data()); g_sink += back[7]; }, 200);
          const std::string variant = std::string(tdt::to_string(pk)) + "/" + tdt::to_string(lvl) + "/" + gname;
          std::printf("pack   %-4s %-44s %7.2f GB/s   unpack %7.2f GB/s\n", type, variant.c_str(), gb / tp, gb / tu);
          std::fprintf(csv, "pack_block,%s,\"%s\",%zu,%.3f,%.1f,one pass over the block\n", type, variant.c_str(), n, gb / tp, tp * 1e9);
          std::fprintf(csv, "unpack_block,%s,\"%s\",%zu,%.3f,%.1f,one pass over the block\n", type, variant.c_str(), n, gb / tu, tu * 1e9);
        }
        tdt::set_simd_level(hw);
        // Group-by-group strided packing: the structure of the earlier implementations.
        const double tg = best_seconds([&] {
          for (int k = 0; k < g.num_groups; ++k)
            tdt::pack_group(src.data(), n, g, k, pk, packed.data() + static_cast<std::size_t>(g.group_begin(k)) * n);
          g_sink += packed[7];
        }, 200);
        const std::string variant = std::string(tdt::to_string(pk)) + "/per-group-strided/" + gname;
        std::printf("pack   %-4s %-44s %7.2f GB/s\n", type, variant.c_str(), gb / tg);
        std::fprintf(csv, "pack_group_loop,%s,\"%s\",%zu,%.3f,%.1f,one strided pass per group (earlier structure)\n", type, variant.c_str(), n, gb / tg, tg * 1e9);
      }
    }
  }

  // ---- histogram kernel ----
  for (const char* kind : {"walk", "noise", "sparse"}) {
    const std::size_t n = 65536;
    const std::vector<std::uint8_t> src = gen::make(kind, n, 4, 5);
    const double gb = static_cast<double>(src.size()) / 1e9;
    std::uint32_t h[8][256];
    const double t1 = best_seconds([&] { std::memset(h, 0, sizeof(h)); histogram_single_table<4>(src.data(), n, h); g_sink += h[0][0]; }, 300);
    const double t2 = best_seconds([&] { std::memset(h, 0, sizeof(h)); histogram_two_tables<4>(src.data(), n, h); g_sink += h[0][0]; }, 300);
    std::printf("histogram f32 %-7s single table %6.2f GB/s   two tables %6.2f GB/s\n", kind, gb / t1, gb / t2);
    std::fprintf(csv, "histogram,f32,single-table/%s,%zu,%.3f,%.1f,\n", kind, n, gb / t1, t1 * 1e9);
    std::fprintf(csv, "histogram,f32,two-tables/%s,%zu,%.3f,%.1f,\n", kind, n, gb / t2, t2 * 1e9);
  }

  // ---- inspection: features + clustering on a 256 MiB input (1% sampled) ----
  for (int w : {4, 8}) {
    const std::size_t n = (std::size_t{256} << 20) / static_cast<std::size_t>(w);
    const std::vector<std::uint8_t> src = gen::make("walk", n, w, 7);
    const char* type = w == 4 ? "f32" : "f64";
    tdt::FeatureConfig fc;
    fc.block_values = 256 * 1024 / static_cast<std::size_t>(w);
    for (int threads : {1, 0}) {
      fc.threads = threads;
      tdt::FeatureMatrix fm;
      const double tf = best_seconds([&] { fm = tdt::extract_features(src.data(), n, w, fc); }, 20);
      tdt::Selection sel;
      const double ts = best_seconds([&] { sel = tdt::select_grouping(fm); g_sink += sel.k; }, 2000);
      const tdt::DistanceMatrix dm = tdt::pairwise_distances(fm);
      const double tl = best_seconds([&] { g_sink += static_cast<std::uint64_t>(tdt::complete_linkage(dm).merges[0].a); }, 20000);
      std::printf("inspect %s threads=%-3s features %8.1f us (%llu blocks)   distances+linkage+selection %7.2f us   linkage only %6.0f ns  -> %s\n",
                  type, threads ? "1" : "all", tf * 1e6, static_cast<unsigned long long>(fm.sampled_blocks), ts * 1e6, tl * 1e9,
                  sel.grouping.to_paper_string().c_str());
      std::fprintf(csv, "extract_features,%s,threads=%s,%zu,,%.1f,256 MiB input; 1%% of blocks\n", type, threads ? "1" : "all", fc.block_values, tf * 1e9);
      std::fprintf(csv, "select_grouping,%s,distances+linkage+CH,%zu,,%.1f,\n", type, fc.block_values, ts * 1e9);
      std::fprintf(csv, "complete_linkage,%s,linkage only,%zu,,%.1f,\n", type, fc.block_values, tl * 1e9);
    }
  }
  std::fclose(csv);
  std::printf("results written to %s\n", csv_path.c_str());
  return 0;
}
