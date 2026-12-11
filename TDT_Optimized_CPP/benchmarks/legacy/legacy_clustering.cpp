// Adapter for typed-data-transformation/clustering_cpp pick_clustering()
// (compiled only when -DTDT_LEGACY_CLUSTERING_DIR=<path> is given and mlpack
// is installed; the original sources are compiled unchanged).
#include "legacy.hpp"

#ifdef TDT_HAVE_LEGACY_CLUSTERING
#include <omp.h>

#include "clustering_pick.hpp"  // from TDT_LEGACY_CLUSTERING_DIR

namespace legacy {

ClusterResult pick_clustering(const std::uint8_t* data, std::size_t bytes, int width, int threads) {
  ClusterResult r;
  if (width != 4 && width != 8) return r;  // the legacy picker supports f32/f64 only
  omp_set_num_threads(threads);
  const TdtClusterPickResult p = ::pick_clustering(data, bytes, width);
  r.available = true;
  r.grouping = p.clustering_json;
  r.metric = p.metric;
  r.total_seconds = p.cluster_seconds;
  r.sample_seconds = p.sample_seconds;
  r.feature_seconds = p.feature_seconds;
  r.linkage_seconds = p.hierarchical_seconds;
  r.metric_seconds = p.metric_seconds;
  return r;
}

}  // namespace legacy
#else
namespace legacy {
ClusterResult pick_clustering(const std::uint8_t*, std::size_t, int, int) { return {}; }
}  // namespace legacy
#endif

namespace legacy {
bool clustering_available() {
#ifdef TDT_HAVE_LEGACY_CLUSTERING
  return true;
#else
  return false;
#endif
}
}  // namespace legacy
