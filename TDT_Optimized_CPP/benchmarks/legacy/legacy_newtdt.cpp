// Adapter for typed-data-transformation/new_tdt (compiled only when
// -DTDT_LEGACY_NEWTDT_DIR=<path> is given). The legacy headers are included
// verbatim from that directory.
#include "legacy.hpp"

#ifdef TDT_HAVE_LEGACY_NEWTDT
#include <cstring>
#include <omp.h>
#include <zstd.h>

#include "tdt_zstd_bench.h"  // from TDT_LEGACY_NEWTDT_DIR

namespace legacy {

Result newtdt_zstd(const std::uint8_t* data, std::size_t values, int width, std::size_t block_values,
                   const std::vector<std::vector<int>>& grouping, int level, int threads) {
  Result r;
  r.available = true;
  const std::size_t num_blocks = values / block_values;  // the legacy code drops a partial block
  if (num_blocks == 0) {
    r.note = "input smaller than one block";
    return r;
  }
  omp_set_num_threads(threads);
  const MethodResult m = run_tdt_blocked(data, num_blocks, block_values, static_cast<std::size_t>(width), grouping, level);
  r.ok = m.verified;
  r.processed_bytes = num_blocks * block_values * static_cast<std::size_t>(width);
  r.compressed_bytes = m.compressed_bytes;
  r.compress_seconds = m.compress_seconds;
  r.decompress_seconds = m.decompress_seconds;
  r.note = "same-value packing; no container/metadata; decompress time includes its own verification";
  return r;
}

}  // namespace legacy
#else
namespace legacy {
Result newtdt_zstd(const std::uint8_t*, std::size_t, int, std::size_t, const std::vector<std::vector<int>>&, int, int) {
  return {};
}
}  // namespace legacy
#endif

namespace legacy {
bool newtdt_available() {
#ifdef TDT_HAVE_LEGACY_NEWTDT
  return true;
#else
  return false;
#endif
}
}  // namespace legacy
