#pragma once

#include "clustering_metrics.hpp"

// scipy linkage(method='complete') + fcluster(criterion='maxclust')
ClusterLabels hierarchical_cluster_complete(const FeatureMatrix& feature_matrix, int k);
