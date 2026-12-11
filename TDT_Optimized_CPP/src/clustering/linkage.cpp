// Complete-linkage agglomerative clustering for at most 8 points
// (paper Section 3.3.2, Algorithm 1 lines 2 and 5).
//
// With n <= 8 the textbook O(n^3) procedure on a stack-allocated distance
// matrix is both the simplest and the fastest option: the whole hierarchy
// costs a few hundred nanoseconds, so nearest-neighbour chains, priority
// queues or a general-purpose clustering library would only add overhead.
#include <cmath>
#include <limits>

#include "tdt/clustering.hpp"

namespace tdt {

DistanceMatrix pairwise_distances(const FeatureMatrix& fm) {
  DistanceMatrix dm;
  dm.n = fm.n;
  for (int i = 0; i < fm.n; ++i) {
    const double* a = fm.x[static_cast<std::size_t>(i)].data();
    for (int j = i + 1; j < fm.n; ++j) {
      const double* b = fm.x[static_cast<std::size_t>(j)].data();
      double s = 0.0;
      // Plain left-to-right accumulation: no reassociation, so the value is
      // identical on every platform and build type (-ffast-math is never used).
      for (int d = 0; d < fm.dim; ++d) {
        const double t = a[d] - b[d];
        s += t * t;
      }
      const double dist = std::sqrt(s);
      dm.d[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)] = dist;
      dm.d[static_cast<std::size_t>(j)][static_cast<std::size_t>(i)] = dist;
    }
  }
  return dm;
}

Linkage complete_linkage(const DistanceMatrix& dm) {
  const int n = dm.n;
  Linkage out;
  out.n = n;
  if (n < 2) return out;

  // Slot i initially holds component i. A merged cluster lives in the slot of
  // its smallest member, so slot index == smallest member and iterating slots
  // in ascending order visits clusters ordered by smallest member.
  double cd[kMaxWidth][kMaxWidth];
  int id[kMaxWidth];
  int size[kMaxWidth];
  bool active[kMaxWidth];
  for (int i = 0; i < n; ++i) {
    id[i] = i;
    size[i] = 1;
    active[i] = true;
    for (int j = 0; j < n; ++j) cd[i][j] = dm.d[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)];
  }

  for (int step = 0; step < n - 1; ++step) {
    int bi = -1, bj = -1;
    double best = std::numeric_limits<double>::infinity();
    for (int i = 0; i < n; ++i) {
      if (!active[i]) continue;
      for (int j = i + 1; j < n; ++j) {
        if (!active[j]) continue;
        if (cd[i][j] < best) {  // strict: the lexicographically first pair wins ties
          best = cd[i][j];
          bi = i;
          bj = j;
        }
      }
    }
    Merge& m = out.merges[static_cast<std::size_t>(step)];
    m.a = id[bi] < id[bj] ? id[bi] : id[bj];
    m.b = id[bi] < id[bj] ? id[bj] : id[bi];
    m.height = best;
    m.size = size[bi] + size[bj];
    // Lance-Williams update for complete linkage: d(A u B, K) = max(d(A,K), d(B,K)).
    for (int k = 0; k < n; ++k) {
      if (!active[k] || k == bi || k == bj) continue;
      const double d = cd[bi][k] > cd[bj][k] ? cd[bi][k] : cd[bj][k];
      cd[bi][k] = d;
      cd[k][bi] = d;
    }
    active[bj] = false;
    id[bi] = n + step;
    size[bi] = m.size;
  }
  return out;
}

Labels cut_linkage(const Linkage& l, int k) {
  const int n = l.n;
  Labels labels{};
  if (k < 1) k = 1;
  if (k > n) k = n;
  int parent[2 * kMaxWidth];
  for (int i = 0; i < 2 * n; ++i) parent[i] = i;
  auto find = [&](int x) {
    while (parent[x] != x) x = parent[x];
    return x;
  };
  for (int s = 0; s < n - k; ++s) {
    const Merge& m = l.merges[static_cast<std::size_t>(s)];
    parent[find(m.a)] = n + s;
    parent[find(m.b)] = n + s;
  }
  int root_label[2 * kMaxWidth];
  for (int i = 0; i < 2 * n; ++i) root_label[i] = -1;
  int next = 0;
  for (int i = 0; i < n; ++i) {
    const int r = find(i);
    if (root_label[r] < 0) root_label[r] = next++;
    labels[static_cast<std::size_t>(i)] = static_cast<std::uint8_t>(root_label[r]);
  }
  return labels;
}

}  // namespace tdt
