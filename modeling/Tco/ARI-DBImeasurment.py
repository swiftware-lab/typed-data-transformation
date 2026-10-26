# import os
# import math
# import numpy as np
# import pandas as pd
# from collections import Counter
#
# from scipy.cluster.hierarchy import linkage, fcluster
# from sklearn.metrics import davies_bouldin_score, adjusted_rand_score
# from sklearn.preprocessing import StandardScaler
#
# from modeling.utils import compute_entropy
#
#
# # Each entropy window contains 65,536 bytes from one byte component.
# # Because every numeric value contributes one byte to each component,
# # this is also 65,536 numeric values per sampled block.
# ENTROPY_WINDOW_SIZE = 65536
#
#
# ################## Loader ##################
#
# def load_numeric_series(fpath, dtype=np.float64):
#     ext = os.path.splitext(fpath)[1].lower()
#
#     if ext == ".bin":
#         arr = np.fromfile(fpath, dtype=dtype)
#         return arr[np.isfinite(arr)]
#
#     if ext == ".tsv":
#         try:
#             df = pd.read_csv(fpath, sep="\t", engine="python")
#         except Exception:
#             df = pd.read_csv(
#                 fpath,
#                 sep="\t",
#                 header=None,
#                 engine="python",
#             )
#
#         if df.shape[1] < 2:
#             raise ValueError(
#                 f"{os.path.basename(fpath)} has fewer than 2 columns."
#             )
#
#         col = pd.to_numeric(
#             df.iloc[:, 1],
#             errors="coerce",
#         ).dropna()
#
#         arr = col.to_numpy(dtype=dtype)
#         return arr[np.isfinite(arr)]
#
#     raise ValueError(
#         f"Unsupported file extension: {fpath}. Expected .bin or .tsv."
#     )
#
#
# def split_byte_components(numeric_vals, dtype=np.float64):
#     values = np.asarray(numeric_vals, dtype=dtype)
#     byte_arr = np.frombuffer(values.tobytes(), dtype=np.uint8)
#     width = np.dtype(dtype).itemsize
#
#     return [byte_arr[i::width] for i in range(width)]
#
#
# ################## Feature Extraction ##################
#
# def split_into_windows(byte_group, window_size=ENTROPY_WINDOW_SIZE):
#     return [
#         byte_group[start_idx:start_idx + window_size]
#         for start_idx in range(0, len(byte_group), window_size)
#         if len(byte_group[start_idx:start_idx + window_size]) > 0
#     ]
#
#
# def entropy_stats(
#     byte_group,
#     window_size=ENTROPY_WINDOW_SIZE,
#     explicit_windows=None,
# ):
#     """
#     Return entropy mean, standard deviation, maximum, and minimum.
#
#     For full-data evaluation, the byte component is divided into contiguous
#     windows of ``window_size`` bytes.
#
#     For sampled evaluation, ``explicit_windows`` contains the selected
#     contiguous blocks. This prevents entropy windows from crossing artificial
#     boundaries between nonadjacent sampled blocks.
#     """
#     windows = (
#         explicit_windows
#         if explicit_windows is not None
#         else split_into_windows(byte_group, window_size)
#     )
#
#     entropies = []
#
#     for window in windows:
#         if len(window) == 0:
#             continue
#
#         try:
#             value = float(compute_entropy(window))
#         except Exception:
#             continue
#
#         if np.isfinite(value):
#             entropies.append(value)
#
#     if not entropies:
#         return np.array(
#             [np.nan, np.nan, np.nan, np.nan],
#             dtype=float,
#         )
#
#     entropies = np.asarray(entropies, dtype=float)
#
#     # Entropy variation across blocks is not defined from only one block.
#     entropy_std = (
#         float(np.std(entropies))
#         if len(entropies) >= 2
#         else np.nan
#     )
#
#     return np.array(
#         [
#             float(np.mean(entropies)),
#             entropy_std,
#             float(np.max(entropies)),
#             float(np.min(entropies)),
#         ],
#         dtype=float,
#     )
#
#
# def normalized_frequency(byte_group):
#     if len(byte_group) == 0:
#         return np.zeros(256, dtype=float)
#
#     freq_counter = Counter(byte_group)
#
#     return np.array(
#         [
#             freq_counter.get(i, 0) / len(byte_group)
#             for i in range(256)
#         ],
#         dtype=float,
#     )
#
#
# def entropy_global_features(byte_groups, entropy_windows=None):
#     rows = []
#
#     for component_id, byte_group in enumerate(byte_groups):
#         try:
#             rows.append([float(compute_entropy(byte_group))])
#         except Exception:
#             rows.append([np.nan])
#
#     return np.asarray(rows, dtype=float)
#
#
# def entropy_stats_features(byte_groups, entropy_windows=None):
#     return np.vstack(
#         [
#             entropy_stats(
#                 byte_group,
#                 explicit_windows=(
#                     entropy_windows[component_id]
#                     if entropy_windows is not None
#                     else None
#                 ),
#             )
#             for component_id, byte_group in enumerate(byte_groups)
#         ]
#     )
#
#
# def entropy_mean_features(byte_groups, entropy_windows=None):
#     stats = entropy_stats_features(byte_groups, entropy_windows)
#     return stats[:, [0]]
#
#
# def entropy_std_features(byte_groups, entropy_windows=None):
#     stats = entropy_stats_features(byte_groups, entropy_windows)
#     return stats[:, [1]]
#
#
# def entropy_max_features(byte_groups, entropy_windows=None):
#     stats = entropy_stats_features(byte_groups, entropy_windows)
#     return stats[:, [2]]
#
#
# def entropy_min_features(byte_groups, entropy_windows=None):
#     stats = entropy_stats_features(byte_groups, entropy_windows)
#     return stats[:, [3]]
#
#
# def frequency_features(byte_groups, entropy_windows=None):
#     return np.vstack(
#         [normalized_frequency(byte_group) for byte_group in byte_groups]
#     )
#
#
# def all_features(byte_groups, entropy_windows=None):
#     entropy_features = entropy_stats_features(
#         byte_groups,
#         entropy_windows,
#     )
#     frequency_matrix = frequency_features(byte_groups)
#
#     return np.hstack([entropy_features, frequency_matrix])
#
#
# def raw_byte_features(
#     byte_groups,
#     entropy_windows=None,
#     max_values=20000,
# ):
#     valid_lengths = [
#         len(byte_group)
#         for byte_group in byte_groups
#         if len(byte_group) > 0
#     ]
#
#     if not valid_lengths:
#         return np.zeros((len(byte_groups), 1), dtype=float)
#
#     min_len = min(valid_lengths)
#     use_len = min(min_len, max_values)
#
#     if use_len <= 0:
#         return np.zeros((len(byte_groups), 1), dtype=float)
#
#     idx = np.linspace(
#         0,
#         min_len - 1,
#         use_len,
#         dtype=int,
#     )
#
#     rows = []
#
#     for byte_group in byte_groups:
#         if len(byte_group) < min_len:
#             rows.append(np.zeros(use_len, dtype=float))
#         else:
#             rows.append(
#                 byte_group[idx].astype(float) / 255.0
#             )
#
#     return np.vstack(rows)
#
#
# def correlation_only_features(
#     byte_groups,
#     entropy_windows=None,
#     max_values=20000,
# ):
#     valid_lengths = [
#         len(byte_group)
#         for byte_group in byte_groups
#         if len(byte_group) > 0
#     ]
#     n_components = len(byte_groups)
#
#     if not valid_lengths:
#         return np.eye(n_components, dtype=float)
#
#     min_len = min(valid_lengths)
#     use_len = min(min_len, max_values)
#
#     if use_len <= 1:
#         return np.eye(n_components, dtype=float)
#
#     idx = np.linspace(
#         0,
#         min_len - 1,
#         use_len,
#         dtype=int,
#     )
#
#     rows = []
#
#     for byte_group in byte_groups:
#         if len(byte_group) < min_len:
#             rows.append(np.zeros(use_len, dtype=float))
#         else:
#             rows.append(byte_group[idx].astype(float))
#
#     mat = np.vstack(rows)
#
#     try:
#         corr = np.corrcoef(mat)
#     except Exception:
#         corr = np.eye(n_components, dtype=float)
#
#     corr = np.nan_to_num(
#         corr,
#         nan=0.0,
#         posinf=0.0,
#         neginf=0.0,
#     )
#
#     if corr.shape != (n_components, n_components):
#         corr = np.eye(n_components, dtype=float)
#
#     np.fill_diagonal(corr, 1.0)
#     return corr
#
#
# FEATURE_EXTRACTORS_FOR_VALIDATION = {
#     "Raw_Bytes": raw_byte_features,
#     "Correlation_Only": correlation_only_features,
#     "Entropy_Global": entropy_global_features,
#     "Entropy_Stats": entropy_stats_features,
#     "Entropy_Mean": entropy_mean_features,
#     "Entropy_Std": entropy_std_features,
#     "Entropy_Max": entropy_max_features,
#     "Entropy_Min": entropy_min_features,
#     "Frequency": frequency_features,
#     "All_Features": all_features,
# }
#
#
# def extract_entropy_frequency_records(
#     byte_groups,
#     dataset_name,
#     dtype_name,
# ):
#     records = []
#     num_components = len(byte_groups)
#
#     for component_id, byte_group in enumerate(byte_groups):
#         try:
#             ent = entropy_stats(byte_group)
#             freq = normalized_frequency(byte_group)
#
#             record = {
#                 "Dataset": dataset_name,
#                 "DType": dtype_name,
#                 "NumByteComponents": num_components,
#                 "ByteComponent": component_id,
#                 "EntropyMean": float(ent[0]),
#                 "EntropyStd": float(ent[1]),
#                 "EntropyMax": float(ent[2]),
#                 "EntropyMin": float(ent[3]),
#                 "NumEntropyWindows": int(
#                     math.ceil(len(byte_group) / ENTROPY_WINDOW_SIZE)
#                 ),
#             }
#
#             for i in range(256):
#                 record[f"Freq_{i}"] = float(freq[i])
#
#             records.append(record)
#
#         except Exception as exc:
#             record = {
#                 "Dataset": dataset_name,
#                 "DType": dtype_name,
#                 "NumByteComponents": num_components,
#                 "ByteComponent": component_id,
#                 "EntropyMean": np.nan,
#                 "EntropyStd": np.nan,
#                 "EntropyMax": np.nan,
#                 "EntropyMin": np.nan,
#                 "NumEntropyWindows": 0,
#                 "Error": str(exc),
#             }
#
#             for i in range(256):
#                 record[f"Freq_{i}"] = np.nan
#
#             records.append(record)
#
#     return records
#
#
# ################## Clustering ##################
#
# def standardize_feature_matrix(feature_matrix):
#     X = np.asarray(feature_matrix, dtype=float)
#
#     if X.ndim == 1:
#         X = X.reshape(-1, 1)
#
#     if X.shape[0] == 0:
#         return X
#
#     if X.shape[1] == 0:
#         return np.zeros((X.shape[0], 1), dtype=float)
#
#     # Remove feature columns that contain no finite values. For example,
#     # Entropy_Std is unavailable when a sample contains only one block.
#     valid_columns = np.any(np.isfinite(X), axis=0)
#     X = X[:, valid_columns]
#
#     if X.shape[1] == 0:
#         return np.zeros((X.shape[0], 1), dtype=float)
#
#     # Replace occasional nonfinite values using the finite column mean.
#     for column_id in range(X.shape[1]):
#         finite_mask = np.isfinite(X[:, column_id])
#
#         if not np.any(finite_mask):
#             X[:, column_id] = 0.0
#             continue
#
#         fill_value = float(np.mean(X[finite_mask, column_id]))
#         X[~finite_mask, column_id] = fill_value
#
#     try:
#         X = StandardScaler().fit_transform(X)
#     except Exception:
#         X = np.nan_to_num(
#             X,
#             nan=0.0,
#             posinf=0.0,
#             neginf=0.0,
#         )
#
#     return np.nan_to_num(
#         X,
#         nan=0.0,
#         posinf=0.0,
#         neginf=0.0,
#     )
#
#
# def cluster_string(labels):
#     if labels is None:
#         return "UNDEFINED"
#
#     labels = np.asarray(labels)
#     parts = []
#
#     for cluster_id in sorted(set(labels)):
#         members = np.where(labels == cluster_id)[0] + 1
#         parts.append(
#             "(" + ",".join(str(member) for member in members) + ")"
#         )
#
#     return "|".join(parts)
#
#
# def undefined_clustering_result(config, error):
#     return {
#         "k": np.nan,
#         "labels": None,
#         "DaviesBouldin": np.nan,
#         "ClusterConfig": config,
#         "Error": error,
#     }
#
#
# def best_clustering_by_dbi(
#     feature_matrix,
#     linkage_method="complete",
# ):
#     X = standardize_feature_matrix(feature_matrix)
#     n_components = X.shape[0]
#
#     if n_components < 3:
#         return undefined_clustering_result(
#             "UNDEFINED_TOO_FEW_COMPONENTS",
#             "Need at least 3 byte components.",
#         )
#
#     # Do not manufacture an arbitrary k=2 partition when every component
#     # has the same feature vector.
#     if np.allclose(X, X[0]):
#         return undefined_clustering_result(
#             "UNDEFINED_IDENTICAL_FEATURES",
#             "All feature vectors are identical or nearly identical.",
#         )
#
#     try:
#         linked = linkage(X, method=linkage_method)
#     except Exception as exc:
#         return undefined_clustering_result(
#             "FAILED_LINKAGE",
#             str(exc),
#         )
#
#     best = None
#
#     for requested_k in range(2, n_components):
#         try:
#             labels = fcluster(
#                 linked,
#                 requested_k,
#                 criterion="maxclust",
#             ).astype(int)
#
#             unique_labels = np.unique(labels)
#
#             if (
#                 len(unique_labels) < 2
#                 or len(unique_labels) >= n_components
#             ):
#                 continue
#
#             dbi = float(davies_bouldin_score(X, labels))
#
#             if not np.isfinite(dbi):
#                 continue
#
#             record = {
#                 "k": int(len(unique_labels)),
#                 "labels": labels,
#                 "DaviesBouldin": dbi,
#                 "ClusterConfig": cluster_string(labels),
#                 "Error": "",
#             }
#
#             if (
#                 best is None
#                 or record["DaviesBouldin"]
#                 < best["DaviesBouldin"]
#             ):
#                 best = record
#
#         except Exception:
#             continue
#
#     if best is not None:
#         return best
#
#     return undefined_clustering_result(
#         "UNDEFINED_DBI",
#         "DBI could not be computed for any valid cut level.",
#     )
#
#
# ################## Contiguous-Block Sampling ##################
#
# def create_contiguous_block_samples(
#     numeric_vals,
#     fraction,
#     n_repeats,
#     seed,
#     block_size_values=ENTROPY_WINDOW_SIZE,
# ):
#     """
#     Select random contiguous blocks rather than isolated numeric values.
#
#     The requested number of blocks is:
#
#         ceil(fraction * number_of_values / block_size_values)
#
#     At least one complete or partial block is selected. Therefore, for a
#     small dataset, the actual sampled percentage can be slightly larger
#     than the requested percentage. Both percentages are written to CSV.
#     """
#     if not 0 < fraction <= 1:
#         raise ValueError(
#             "sample_fraction must be in the interval (0, 1]."
#         )
#
#     if n_repeats < 1:
#         raise ValueError("n_repeats must be at least 1.")
#
#     n_values = len(numeric_vals)
#
#     if n_values == 0:
#         return []
#
#     n_available_blocks = int(
#         math.ceil(n_values / block_size_values)
#     )
#     target_values = int(math.ceil(n_values * fraction))
#     n_selected_blocks = max(
#         1,
#         int(math.ceil(target_values / block_size_values)),
#     )
#     n_selected_blocks = min(
#         n_selected_blocks,
#         n_available_blocks,
#     )
#
#     rng = np.random.default_rng(seed)
#     sample_sets = []
#
#     for repeat_id in range(1, n_repeats + 1):
#         block_ids = np.sort(
#             rng.choice(
#                 n_available_blocks,
#                 size=n_selected_blocks,
#                 replace=False,
#             )
#         )
#
#         numeric_blocks = []
#
#         for block_id in block_ids:
#             start_idx = int(block_id * block_size_values)
#             end_idx = min(
#                 start_idx + block_size_values,
#                 n_values,
#             )
#
#             block = numeric_vals[start_idx:end_idx]
#
#             if len(block) > 0:
#                 numeric_blocks.append(block)
#
#         if numeric_blocks:
#             sample_values = np.concatenate(numeric_blocks)
#         else:
#             sample_values = np.asarray([], dtype=numeric_vals.dtype)
#
#         sample_sets.append(
#             {
#                 "Repeat": repeat_id,
#                 "BlockIDs": [int(value) for value in block_ids],
#                 "NumericBlocks": numeric_blocks,
#                 "SampleValues": sample_values,
#                 "SampleNumBlocks": int(len(numeric_blocks)),
#                 "SampleNumValues": int(len(sample_values)),
#                 "RequestedSampleFraction": float(fraction),
#                 "RequestedSamplePercent": float(fraction * 100.0),
#                 "ActualSampleFraction": float(
#                     len(sample_values) / n_values
#                 ),
#                 "ActualSamplePercent": float(
#                     100.0 * len(sample_values) / n_values
#                 ),
#                 "BlockSizeValues": int(block_size_values),
#                 "AvailableBlocks": int(n_available_blocks),
#             }
#         )
#
#     return sample_sets
#
#
# def build_sample_byte_data(numeric_blocks, dtype):
#     """
#     Convert sampled numeric blocks to byte components while preserving
#     the selected block boundaries for entropy-statistic calculation.
#     """
#     width = np.dtype(dtype).itemsize
#     component_windows = [[] for _ in range(width)]
#
#     for numeric_block in numeric_blocks:
#         block_components = split_byte_components(
#             numeric_block,
#             dtype=dtype,
#         )
#
#         for component_id, component_values in enumerate(
#             block_components
#         ):
#             component_windows[component_id].append(component_values)
#
#     byte_groups = []
#
#     for windows in component_windows:
#         if windows:
#             byte_groups.append(np.concatenate(windows))
#         else:
#             byte_groups.append(
#                 np.asarray([], dtype=np.uint8)
#             )
#
#     return byte_groups, component_windows
#
#
# ################## Full-Data and Sample Evaluation ##################
#
# def finite_summary(values):
#     values = np.asarray(values, dtype=float)
#     values = values[np.isfinite(values)]
#
#     if len(values) == 0:
#         return {
#             "Mean": np.nan,
#             "Std": np.nan,
#             "Min": np.nan,
#             "Max": np.nan,
#         }
#
#     return {
#         "Mean": float(np.mean(values)),
#         "Std": float(np.std(values)),
#         "Min": float(np.min(values)),
#         "Max": float(np.max(values)),
#     }
#
#
# def evaluate_sampled_clustering(
#     sample_sets,
#     extractor,
#     dtype,
#     full_labels,
#     dataset_name,
#     dtype_name,
#     feature_name,
# ):
#     """
#     Evaluate one feature scenario on precomputed contiguous-block samples.
#
#     Reusing the same sample sets for every feature scenario makes the
#     feature comparison fair and removes variation caused by different
#     sampled values.
#     """
#     repeat_records = []
#     sampled_labels = []
#     sampled_dbis = []
#     ari_vs_full_scores = []
#
#     for sample_set in sample_sets:
#         record = {
#             "Dataset": dataset_name,
#             "DType": dtype_name,
#             "FeatureScenario": feature_name,
#             "Repeat": sample_set["Repeat"],
#             "RequestedSampleFraction": (
#                 sample_set["RequestedSampleFraction"]
#             ),
#             "RequestedSamplePercent": (
#                 sample_set["RequestedSamplePercent"]
#             ),
#             "ActualSampleFraction": (
#                 sample_set["ActualSampleFraction"]
#             ),
#             "ActualSamplePercent": (
#                 sample_set["ActualSamplePercent"]
#             ),
#             "SampleNumValues": sample_set["SampleNumValues"],
#             "SampleNumBlocks": sample_set["SampleNumBlocks"],
#             "AvailableBlocks": sample_set["AvailableBlocks"],
#             "BlockSizeValues": sample_set["BlockSizeValues"],
#             "SampleBlockIDs": ",".join(
#                 str(block_id)
#                 for block_id in sample_set["BlockIDs"]
#             ),
#             "EntropyWindowsPerComponent": (
#                 sample_set["SampleNumBlocks"]
#             ),
#             "FeatureDim": np.nan,
#             "k_selected_by_DBI_1Percent": np.nan,
#             "DaviesBouldin_1Percent": np.nan,
#             "ARI_1Percent_vs_Full": np.nan,
#             "ClusterConfig_1Percent": "UNDEFINED",
#             "Error": "",
#         }
#
#         try:
#             (
#                 sample_byte_groups,
#                 sample_entropy_windows,
#             ) = build_sample_byte_data(
#                 sample_set["NumericBlocks"],
#                 dtype=dtype,
#             )
#
#             sample_feature_matrix = extractor(
#                 sample_byte_groups,
#                 sample_entropy_windows,
#             )
#             sample_result = best_clustering_by_dbi(
#                 sample_feature_matrix
#             )
#
#             sample_labels = sample_result.get("labels")
#             sample_dbi = sample_result.get(
#                 "DaviesBouldin",
#                 np.nan,
#             )
#
#             record.update(
#                 {
#                     "FeatureDim": int(
#                         sample_feature_matrix.shape[1]
#                     ),
#                     "k_selected_by_DBI_1Percent": (
#                         sample_result.get("k", np.nan)
#                     ),
#                     "DaviesBouldin_1Percent": sample_dbi,
#                     "ClusterConfig_1Percent": (
#                         sample_result.get(
#                             "ClusterConfig",
#                             "UNDEFINED",
#                         )
#                     ),
#                     "Error": sample_result.get("Error", ""),
#                 }
#             )
#
#             if np.isfinite(sample_dbi):
#                 sampled_dbis.append(float(sample_dbi))
#
#             if sample_labels is not None:
#                 sample_labels = np.asarray(
#                     sample_labels,
#                     dtype=int,
#                 )
#                 sampled_labels.append(sample_labels)
#
#                 if full_labels is not None:
#                     ari_vs_full = float(
#                         adjusted_rand_score(
#                             np.asarray(full_labels, dtype=int),
#                             sample_labels,
#                         )
#                     )
#
#                     record["ARI_1Percent_vs_Full"] = (
#                         ari_vs_full
#                     )
#                     ari_vs_full_scores.append(ari_vs_full)
#
#         except Exception as exc:
#             record["Error"] = str(exc)
#
#         repeat_records.append(record)
#
#     pairwise_ari_scores = []
#
#     for first_id in range(len(sampled_labels)):
#         for second_id in range(
#             first_id + 1,
#             len(sampled_labels),
#         ):
#             try:
#                 score = adjusted_rand_score(
#                     sampled_labels[first_id],
#                     sampled_labels[second_id],
#                 )
#                 pairwise_ari_scores.append(float(score))
#             except Exception:
#                 continue
#
#     dbi_summary = finite_summary(sampled_dbis)
#     ari_full_summary = finite_summary(ari_vs_full_scores)
#     ari_pairwise_summary = finite_summary(
#         pairwise_ari_scores
#     )
#
#     actual_fractions = [
#         sample_set["ActualSampleFraction"]
#         for sample_set in sample_sets
#     ]
#     sample_value_counts = [
#         sample_set["SampleNumValues"]
#         for sample_set in sample_sets
#     ]
#     sample_block_counts = [
#         sample_set["SampleNumBlocks"]
#         for sample_set in sample_sets
#     ]
#
#     actual_fraction_summary = finite_summary(
#         actual_fractions
#     )
#     value_count_summary = finite_summary(
#         sample_value_counts
#     )
#     block_count_summary = finite_summary(
#         sample_block_counts
#     )
#
#     summary = {
#         "ValidSampleDBIRuns": int(len(sampled_dbis)),
#         "ValidSampleARIRuns": int(
#             len(ari_vs_full_scores)
#         ),
#         "ActualSamplePercent_Mean": (
#             actual_fraction_summary["Mean"] * 100.0
#             if np.isfinite(actual_fraction_summary["Mean"])
#             else np.nan
#         ),
#         "SampleNumValues_Mean": value_count_summary["Mean"],
#         "SampleNumValues_Min": value_count_summary["Min"],
#         "SampleNumValues_Max": value_count_summary["Max"],
#         "SampleNumBlocks_Mean": block_count_summary["Mean"],
#         "SampleNumBlocks_Min": block_count_summary["Min"],
#         "SampleNumBlocks_Max": block_count_summary["Max"],
#         "DaviesBouldin_1Percent_Mean": dbi_summary["Mean"],
#         "DaviesBouldin_1Percent_Std": dbi_summary["Std"],
#         "DaviesBouldin_1Percent_Min": dbi_summary["Min"],
#         "DaviesBouldin_1Percent_Max": dbi_summary["Max"],
#         "ARI_1Percent_vs_Full_Mean": (
#             ari_full_summary["Mean"]
#         ),
#         "ARI_1Percent_vs_Full_Std": (
#             ari_full_summary["Std"]
#         ),
#         "ARI_1Percent_vs_Full_Min": (
#             ari_full_summary["Min"]
#         ),
#         "ARI_1Percent_vs_Full_Max": (
#             ari_full_summary["Max"]
#         ),
#         "ARI_1Percent_Pairwise_Mean": (
#             ari_pairwise_summary["Mean"]
#         ),
#         "ARI_1Percent_Pairwise_Std": (
#             ari_pairwise_summary["Std"]
#         ),
#         "ARI_1Percent_Pairwise_Min": (
#             ari_pairwise_summary["Min"]
#         ),
#         "ARI_1Percent_Pairwise_Max": (
#             ari_pairwise_summary["Max"]
#         ),
#         "ClusterConfigs_1Percent": "; ".join(
#             record["ClusterConfig_1Percent"]
#             for record in repeat_records
#         ),
#     }
#
#     return summary, repeat_records
#
#
# ################## Main Analysis ##################
#
# def run_analysis(
#     folder_path,
#     dtype=np.float64,
#     sample_fraction=0.01,
#     n_repeats=10,
#     random_seed=42,
#     run_metrics=True,
#     sample_block_size_values=ENTROPY_WINDOW_SIZE,
# ):
#     dtype_name = np.dtype(dtype).name
#     num_bytes = np.dtype(dtype).itemsize
#
#     main_cluster_records = []
#     entropy_frequency_records = []
#     validation_records = []
#     sample_repeat_records = []
#     error_records = []
#
#     if not os.path.isdir(folder_path):
#         print(f"Folder does not exist: {folder_path}")
#         return
#
#     all_files = sorted(
#         filename
#         for filename in os.listdir(folder_path)
#         if filename.lower().endswith((".bin", ".tsv"))
#     )
#
#     if not all_files:
#         print(
#             "No .bin or .tsv files found in:",
#             folder_path,
#         )
#         return
#
#     print(
#         f"Running with dtype={dtype_name}, "
#         f"num_bytes={num_bytes}"
#     )
#     print(f"Folder: {folder_path}")
#     print(f"Files found: {len(all_files)}")
#     print(
#         f"Requested sample: {sample_fraction * 100:.2f}% "
#         f"using contiguous blocks of "
#         f"{sample_block_size_values:,} values, "
#         f"{n_repeats} repeats"
#     )
#
#     for filename in all_files:
#         dataset_name = os.path.splitext(filename)[0]
#         fpath = os.path.join(folder_path, filename)
#
#         print(f"\nProcessing dataset: {dataset_name}")
#
#         try:
#             numeric_vals = load_numeric_series(
#                 fpath,
#                 dtype=dtype,
#             )
#         except Exception as exc:
#             print(f"  Failed to load {filename}: {exc}")
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": "load_numeric_series",
#                     "Error": str(exc),
#                 }
#             )
#             continue
#
#         if len(numeric_vals) == 0:
#             print(f"  Skipping empty dataset: {filename}")
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": "empty_dataset",
#                     "Error": (
#                         "Dataset is empty after loading or "
#                         "filtering finite values."
#                     ),
#                 }
#             )
#             continue
#
#         try:
#             byte_groups = split_byte_components(
#                 numeric_vals,
#                 dtype=dtype,
#             )
#         except Exception as exc:
#             print(
#                 f"  Failed byte split for {filename}: "
#                 f"{exc}"
#             )
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": "split_byte_components",
#                     "Error": str(exc),
#                 }
#             )
#             continue
#
#         try:
#             entropy_frequency_records.extend(
#                 extract_entropy_frequency_records(
#                     byte_groups=byte_groups,
#                     dataset_name=dataset_name,
#                     dtype_name=dtype_name,
#                 )
#             )
#         except Exception as exc:
#             print(
#                 "  Failed entropy/frequency record "
#                 f"extraction: {exc}"
#             )
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": (
#                         "extract_entropy_frequency_records"
#                     ),
#                     "Error": str(exc),
#                 }
#             )
#
#         # Generate one common collection of sampled blocks for all
#         # feature scenarios in this dataset.
#         try:
#             sample_sets = create_contiguous_block_samples(
#                 numeric_vals=numeric_vals,
#                 fraction=sample_fraction,
#                 n_repeats=n_repeats,
#                 seed=random_seed,
#                 block_size_values=(
#                     sample_block_size_values
#                 ),
#             )
#
#             actual_percentages = [
#                 sample_set["ActualSamplePercent"]
#                 for sample_set in sample_sets
#             ]
#
#             print(
#                 "  Actual sampled percentage: "
#                 f"{np.mean(actual_percentages):.4f}% "
#                 f"across {n_repeats} repeats"
#             )
#
#         except Exception as exc:
#             print(f"  Failed sample generation: {exc}")
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": "sample_generation",
#                     "Error": str(exc),
#                 }
#             )
#             continue
#
#         # Main All_Features output.
#         try:
#             proposed_features = all_features(byte_groups)
#             best_main = best_clustering_by_dbi(
#                 proposed_features
#             )
#
#             (
#                 main_sample_summary,
#                 main_sample_repeats,
#             ) = evaluate_sampled_clustering(
#                 sample_sets=sample_sets,
#                 extractor=all_features,
#                 dtype=dtype,
#                 full_labels=best_main.get("labels"),
#                 dataset_name=dataset_name,
#                 dtype_name=dtype_name,
#                 feature_name="All_Features_Main",
#             )
#             sample_repeat_records.extend(
#                 main_sample_repeats
#             )
#
#             main_record = {
#                 "Dataset": dataset_name,
#                 "DType": dtype_name,
#                 "NumValues": int(len(numeric_vals)),
#                 "NumByteComponents": int(
#                     len(byte_groups)
#                 ),
#                 "FeatureScenario": "All_Features",
#                 "FeatureDim": int(
#                     proposed_features.shape[1]
#                 ),
#                 "k_selected_by_DBI_Full": (
#                     best_main.get("k", np.nan)
#                 ),
#                 "DaviesBouldin_Full": (
#                     best_main.get(
#                         "DaviesBouldin",
#                         np.nan,
#                     )
#                 ),
#                 "ClusterConfig_Full": (
#                     best_main.get(
#                         "ClusterConfig",
#                         "UNDEFINED",
#                     )
#                 ),
#                 "RequestedSampleFraction": (
#                     sample_fraction
#                 ),
#                 "RequestedSamplePercent": (
#                     sample_fraction * 100.0
#                 ),
#                 "SampleRepeats": n_repeats,
#                 "SampleBlockSizeValues": (
#                     sample_block_size_values
#                 ),
#                 "Error": best_main.get("Error", ""),
#             }
#             main_record.update(main_sample_summary)
#             main_cluster_records.append(main_record)
#
#             print(
#                 "  Main All_Features: "
#                 f"Full DBI="
#                 f"{best_main.get('DaviesBouldin', np.nan)}, "
#                 f"sample DBI mean="
#                 f"{main_sample_summary['DaviesBouldin_1Percent_Mean']}, "
#                 f"sample ARI vs full mean="
#                 f"{main_sample_summary['ARI_1Percent_vs_Full_Mean']}, "
#                 f"full clusters="
#                 f"{best_main.get('ClusterConfig', 'UNDEFINED')}"
#             )
#
#         except Exception as exc:
#             print(
#                 "  Failed main All_Features "
#                 f"clustering: {exc}"
#             )
#             main_cluster_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "DType": dtype_name,
#                     "NumValues": int(len(numeric_vals)),
#                     "NumByteComponents": int(
#                         len(byte_groups)
#                     ),
#                     "FeatureScenario": "All_Features",
#                     "FeatureDim": np.nan,
#                     "k_selected_by_DBI_Full": np.nan,
#                     "DaviesBouldin_Full": np.nan,
#                     "ClusterConfig_Full": "FAILED",
#                     "RequestedSampleFraction": (
#                         sample_fraction
#                     ),
#                     "RequestedSamplePercent": (
#                         sample_fraction * 100.0
#                     ),
#                     "SampleRepeats": n_repeats,
#                     "SampleBlockSizeValues": (
#                         sample_block_size_values
#                     ),
#                     "Error": str(exc),
#                 }
#             )
#             error_records.append(
#                 {
#                     "Dataset": dataset_name,
#                     "Stage": "main_clustering",
#                     "Error": str(exc),
#                 }
#             )
#
#         if run_metrics:
#             for feature_name, extractor in (
#                 FEATURE_EXTRACTORS_FOR_VALIDATION.items()
#             ):
#                 try:
#                     feature_matrix = extractor(byte_groups)
#                     best_full = best_clustering_by_dbi(
#                         feature_matrix
#                     )
#
#                     (
#                         sample_summary,
#                         repeat_records,
#                     ) = evaluate_sampled_clustering(
#                         sample_sets=sample_sets,
#                         extractor=extractor,
#                         dtype=dtype,
#                         full_labels=best_full.get("labels"),
#                         dataset_name=dataset_name,
#                         dtype_name=dtype_name,
#                         feature_name=feature_name,
#                     )
#                     sample_repeat_records.extend(
#                         repeat_records
#                     )
#
#                     validation_record = {
#                         "Dataset": dataset_name,
#                         "DType": dtype_name,
#                         "NumValues": int(
#                             len(numeric_vals)
#                         ),
#                         "NumByteComponents": int(
#                             len(byte_groups)
#                         ),
#                         "FeatureScenario": feature_name,
#                         "FeatureDim": int(
#                             feature_matrix.shape[1]
#                         ),
#                         "k_selected_by_DBI_Full": (
#                             best_full.get("k", np.nan)
#                         ),
#                         "DaviesBouldin_Full": (
#                             best_full.get(
#                                 "DaviesBouldin",
#                                 np.nan,
#                             )
#                         ),
#                         "ClusterConfig_Full": (
#                             best_full.get(
#                                 "ClusterConfig",
#                                 "UNDEFINED",
#                             )
#                         ),
#                         "RequestedSampleFraction": (
#                             sample_fraction
#                         ),
#                         "RequestedSamplePercent": (
#                             sample_fraction * 100.0
#                         ),
#                         "SampleRepeats": n_repeats,
#                         "SampleBlockSizeValues": (
#                             sample_block_size_values
#                         ),
#                         "Error": best_full.get(
#                             "Error",
#                             "",
#                         ),
#                     }
#                     validation_record.update(
#                         sample_summary
#                     )
#                     validation_records.append(
#                         validation_record
#                     )
#
#                     print(
#                         f"  Validation {feature_name}: "
#                         f"Full DBI="
#                         f"{best_full.get('DaviesBouldin', np.nan)}, "
#                         f"sample DBI mean="
#                         f"{sample_summary['DaviesBouldin_1Percent_Mean']}, "
#                         f"sample ARI vs full mean="
#                         f"{sample_summary['ARI_1Percent_vs_Full_Mean']}, "
#                         f"sample pairwise ARI mean="
#                         f"{sample_summary['ARI_1Percent_Pairwise_Mean']}"
#                     )
#
#                 except Exception as exc:
#                     print(
#                         "  Failed validation for "
#                         f"{feature_name}: {exc}"
#                     )
#                     validation_records.append(
#                         {
#                             "Dataset": dataset_name,
#                             "DType": dtype_name,
#                             "NumValues": int(
#                                 len(numeric_vals)
#                             ),
#                             "NumByteComponents": int(
#                                 len(byte_groups)
#                             ),
#                             "FeatureScenario": (
#                                 feature_name
#                             ),
#                             "FeatureDim": np.nan,
#                             "k_selected_by_DBI_Full": (
#                                 np.nan
#                             ),
#                             "DaviesBouldin_Full": (
#                                 np.nan
#                             ),
#                             "ClusterConfig_Full": (
#                                 "FAILED"
#                             ),
#                             "RequestedSampleFraction": (
#                                 sample_fraction
#                             ),
#                             "RequestedSamplePercent": (
#                                 sample_fraction * 100.0
#                             ),
#                             "SampleRepeats": n_repeats,
#                             "SampleBlockSizeValues": (
#                                 sample_block_size_values
#                             ),
#                             "Error": str(exc),
#                         }
#                     )
#                     error_records.append(
#                         {
#                             "Dataset": dataset_name,
#                             "Stage": (
#                                 f"validation_{feature_name}"
#                             ),
#                             "Error": str(exc),
#                         }
#                     )
#
#     main_cluster_csv = os.path.join(
#         folder_path,
#         f"main_clustering_full_and_1percent_{dtype_name}.csv",
#     )
#     feature_csv = os.path.join(
#         folder_path,
#         f"entropy_frequency_feature_values_{dtype_name}.csv",
#     )
#     validation_csv = os.path.join(
#         folder_path,
#         (
#             "feature_selection_full_and_1percent_"
#             f"dbi_ari_{dtype_name}.csv"
#         ),
#     )
#     sample_repeats_csv = os.path.join(
#         folder_path,
#         (
#             "feature_selection_1percent_repeat_"
#             f"details_{dtype_name}.csv"
#         ),
#     )
#     error_csv = os.path.join(
#         folder_path,
#         (
#             "errors_feature_selection_clustering_"
#             f"{dtype_name}.csv"
#         ),
#     )
#
#     pd.DataFrame(main_cluster_records).to_csv(
#         main_cluster_csv,
#         index=False,
#     )
#     pd.DataFrame(entropy_frequency_records).to_csv(
#         feature_csv,
#         index=False,
#     )
#     pd.DataFrame(validation_records).to_csv(
#         validation_csv,
#         index=False,
#     )
#     pd.DataFrame(sample_repeat_records).to_csv(
#         sample_repeats_csv,
#         index=False,
#     )
#     pd.DataFrame(error_records).to_csv(
#         error_csv,
#         index=False,
#     )
#
#     print(
#         "\nSaved main full/sample clustering results to:",
#         main_cluster_csv,
#     )
#     print(
#         "Saved entropy/frequency feature values to:",
#         feature_csv,
#     )
#     print(
#         "Saved full/sample DBI and ARI summary to:",
#         validation_csv,
#     )
#     print(
#         "Saved each sampled repeat to:",
#         sample_repeats_csv,
#     )
#     print("Saved error log to:", error_csv)
#
#
# ################## Entry Point ##################
#
# if __name__ == "__main__":
#     folder_path = (
#         "/home/jamalids/Documents/2D/data1/Fcbench/dataset/Low-Entropy/32"
#
#     )
#
#     run_analysis(
#         folder_path=folder_path,
#         dtype=np.float32,
#         sample_fraction=0.01,
#         n_repeats=10,
#         random_seed=42,
#         run_metrics=True,
#         sample_block_size_values=65536,
#     )
#
#     # For float64:
#     #
#     # folder_path = "/mnt/c/Users/jamalids/Downloads/64"
#     #
#     # run_analysis(
#     #     folder_path=folder_path,
#     #     dtype=np.float64,
#     #     sample_fraction=0.01,
#     #     n_repeats=10,
#     #     random_seed=42,
#     #     run_metrics=True,
#     #     sample_block_size_values=65536,
#     # )
import os
import math
import sys
import csv
import gc
import shutil
import argparse
import subprocess
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
from collections import Counter

from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.metrics import davies_bouldin_score, adjusted_rand_score
from sklearn.preprocessing import StandardScaler

from modeling.utils import compute_entropy


# Each entropy window contains 65,536 bytes from one byte component.
# Because every numeric value contributes one byte to each component,
# this is also 65,536 numeric values per sampled block.
ENTROPY_WINDOW_SIZE = 65536


################## Loader ##################

def load_numeric_series(fpath, dtype=np.float64):
    ext = os.path.splitext(fpath)[1].lower()

    if ext == ".bin":
        arr = np.fromfile(fpath, dtype=dtype)
        return arr[np.isfinite(arr)]

    if ext == ".tsv":
        try:
            df = pd.read_csv(fpath, sep="\t", engine="python")
        except Exception:
            df = pd.read_csv(
                fpath,
                sep="\t",
                header=None,
                engine="python",
            )

        if df.shape[1] < 2:
            raise ValueError(
                f"{os.path.basename(fpath)} has fewer than 2 columns."
            )

        col = pd.to_numeric(
            df.iloc[:, 1],
            errors="coerce",
        ).dropna()

        arr = col.to_numpy(dtype=dtype)
        return arr[np.isfinite(arr)]

    raise ValueError(
        f"Unsupported file extension: {fpath}. Expected .bin or .tsv."
    )


def split_byte_components(numeric_vals, dtype=np.float64):
    values = np.asarray(numeric_vals, dtype=dtype)
    byte_arr = np.frombuffer(values.tobytes(), dtype=np.uint8)
    width = np.dtype(dtype).itemsize

    return [byte_arr[i::width] for i in range(width)]


################## Feature Extraction ##################

def split_into_windows(byte_group, window_size=ENTROPY_WINDOW_SIZE):
    return [
        byte_group[start_idx:start_idx + window_size]
        for start_idx in range(0, len(byte_group), window_size)
        if len(byte_group[start_idx:start_idx + window_size]) > 0
    ]


def entropy_stats(
    byte_group,
    window_size=ENTROPY_WINDOW_SIZE,
    explicit_windows=None,
):
    """
    Return entropy mean, standard deviation, maximum, and minimum.

    For full-data evaluation, the byte component is divided into contiguous
    windows of ``window_size`` bytes.

    For sampled evaluation, ``explicit_windows`` contains the selected
    contiguous blocks. This prevents entropy windows from crossing artificial
    boundaries between nonadjacent sampled blocks.
    """
    windows = (
        explicit_windows
        if explicit_windows is not None
        else split_into_windows(byte_group, window_size)
    )

    entropies = []

    for window in windows:
        if len(window) == 0:
            continue

        try:
            value = float(compute_entropy(window))
        except Exception:
            continue

        if np.isfinite(value):
            entropies.append(value)

    if not entropies:
        return np.array(
            [np.nan, np.nan, np.nan, np.nan],
            dtype=float,
        )

    entropies = np.asarray(entropies, dtype=float)

    # Entropy variation across blocks is not defined from only one block.
    entropy_std = (
        float(np.std(entropies))
        if len(entropies) >= 2
        else np.nan
    )

    return np.array(
        [
            float(np.mean(entropies)),
            entropy_std,
            float(np.max(entropies)),
            float(np.min(entropies)),
        ],
        dtype=float,
    )


def normalized_frequency(byte_group):
    if len(byte_group) == 0:
        return np.zeros(256, dtype=float)

    freq_counter = Counter(byte_group)

    return np.array(
        [
            freq_counter.get(i, 0) / len(byte_group)
            for i in range(256)
        ],
        dtype=float,
    )


def entropy_global_features(byte_groups, entropy_windows=None):
    rows = []

    for component_id, byte_group in enumerate(byte_groups):
        try:
            rows.append([float(compute_entropy(byte_group))])
        except Exception:
            rows.append([np.nan])

    return np.asarray(rows, dtype=float)


def entropy_stats_features(byte_groups, entropy_windows=None):
    return np.vstack(
        [
            entropy_stats(
                byte_group,
                explicit_windows=(
                    entropy_windows[component_id]
                    if entropy_windows is not None
                    else None
                ),
            )
            for component_id, byte_group in enumerate(byte_groups)
        ]
    )


def entropy_mean_features(byte_groups, entropy_windows=None):
    stats = entropy_stats_features(byte_groups, entropy_windows)
    return stats[:, [0]]


def entropy_std_features(byte_groups, entropy_windows=None):
    stats = entropy_stats_features(byte_groups, entropy_windows)
    return stats[:, [1]]


def entropy_max_features(byte_groups, entropy_windows=None):
    stats = entropy_stats_features(byte_groups, entropy_windows)
    return stats[:, [2]]


def entropy_min_features(byte_groups, entropy_windows=None):
    stats = entropy_stats_features(byte_groups, entropy_windows)
    return stats[:, [3]]


def frequency_features(byte_groups, entropy_windows=None):
    return np.vstack(
        [normalized_frequency(byte_group) for byte_group in byte_groups]
    )


def all_features(byte_groups, entropy_windows=None):
    entropy_features = entropy_stats_features(
        byte_groups,
        entropy_windows,
    )
    frequency_matrix = frequency_features(byte_groups)

    return np.hstack([entropy_features, frequency_matrix])


def raw_byte_features(
    byte_groups,
    entropy_windows=None,
    max_values=20000,
):
    valid_lengths = [
        len(byte_group)
        for byte_group in byte_groups
        if len(byte_group) > 0
    ]

    if not valid_lengths:
        return np.zeros((len(byte_groups), 1), dtype=float)

    min_len = min(valid_lengths)
    use_len = min(min_len, max_values)

    if use_len <= 0:
        return np.zeros((len(byte_groups), 1), dtype=float)

    idx = np.linspace(
        0,
        min_len - 1,
        use_len,
        dtype=int,
    )

    rows = []

    for byte_group in byte_groups:
        if len(byte_group) < min_len:
            rows.append(np.zeros(use_len, dtype=float))
        else:
            rows.append(
                byte_group[idx].astype(float) / 255.0
            )

    return np.vstack(rows)


def correlation_only_features(
    byte_groups,
    entropy_windows=None,
    max_values=20000,
):
    valid_lengths = [
        len(byte_group)
        for byte_group in byte_groups
        if len(byte_group) > 0
    ]
    n_components = len(byte_groups)

    if not valid_lengths:
        return np.eye(n_components, dtype=float)

    min_len = min(valid_lengths)
    use_len = min(min_len, max_values)

    if use_len <= 1:
        return np.eye(n_components, dtype=float)

    idx = np.linspace(
        0,
        min_len - 1,
        use_len,
        dtype=int,
    )

    rows = []

    for byte_group in byte_groups:
        if len(byte_group) < min_len:
            rows.append(np.zeros(use_len, dtype=float))
        else:
            rows.append(byte_group[idx].astype(float))

    mat = np.vstack(rows)

    try:
        corr = np.corrcoef(mat)
    except Exception:
        corr = np.eye(n_components, dtype=float)

    corr = np.nan_to_num(
        corr,
        nan=0.0,
        posinf=0.0,
        neginf=0.0,
    )

    if corr.shape != (n_components, n_components):
        corr = np.eye(n_components, dtype=float)

    np.fill_diagonal(corr, 1.0)
    return corr


FEATURE_EXTRACTORS_FOR_VALIDATION = {
    "Raw_Bytes": raw_byte_features,
    "Correlation_Only": correlation_only_features,
    "Entropy_Global": entropy_global_features,
    "Entropy_Stats": entropy_stats_features,
    "Entropy_Mean": entropy_mean_features,
    "Entropy_Std": entropy_std_features,
    "Entropy_Max": entropy_max_features,
    "Entropy_Min": entropy_min_features,
    "Frequency": frequency_features,
    "All_Features": all_features,
}


def extract_entropy_frequency_records(
    byte_groups,
    dataset_name,
    dtype_name,
):
    records = []
    num_components = len(byte_groups)

    for component_id, byte_group in enumerate(byte_groups):
        try:
            ent = entropy_stats(byte_group)
            freq = normalized_frequency(byte_group)

            record = {
                "Dataset": dataset_name,
                "DType": dtype_name,
                "NumByteComponents": num_components,
                "ByteComponent": component_id,
                "EntropyMean": float(ent[0]),
                "EntropyStd": float(ent[1]),
                "EntropyMax": float(ent[2]),
                "EntropyMin": float(ent[3]),
                "NumEntropyWindows": int(
                    math.ceil(len(byte_group) / ENTROPY_WINDOW_SIZE)
                ),
            }

            for i in range(256):
                record[f"Freq_{i}"] = float(freq[i])

            records.append(record)

        except Exception as exc:
            record = {
                "Dataset": dataset_name,
                "DType": dtype_name,
                "NumByteComponents": num_components,
                "ByteComponent": component_id,
                "EntropyMean": np.nan,
                "EntropyStd": np.nan,
                "EntropyMax": np.nan,
                "EntropyMin": np.nan,
                "NumEntropyWindows": 0,
                "Error": str(exc),
            }

            for i in range(256):
                record[f"Freq_{i}"] = np.nan

            records.append(record)

    return records


################## Clustering ##################

def standardize_feature_matrix(feature_matrix):
    X = np.asarray(feature_matrix, dtype=float)

    if X.ndim == 1:
        X = X.reshape(-1, 1)

    if X.shape[0] == 0:
        return X

    if X.shape[1] == 0:
        return np.zeros((X.shape[0], 1), dtype=float)

    # Remove feature columns that contain no finite values. For example,
    # Entropy_Std is unavailable when a sample contains only one block.
    valid_columns = np.any(np.isfinite(X), axis=0)
    X = X[:, valid_columns]

    if X.shape[1] == 0:
        return np.zeros((X.shape[0], 1), dtype=float)

    # Replace occasional nonfinite values using the finite column mean.
    for column_id in range(X.shape[1]):
        finite_mask = np.isfinite(X[:, column_id])

        if not np.any(finite_mask):
            X[:, column_id] = 0.0
            continue

        fill_value = float(np.mean(X[finite_mask, column_id]))
        X[~finite_mask, column_id] = fill_value

    try:
        X = StandardScaler().fit_transform(X)
    except Exception:
        X = np.nan_to_num(
            X,
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
        )

    return np.nan_to_num(
        X,
        nan=0.0,
        posinf=0.0,
        neginf=0.0,
    )


def cluster_string(labels):
    if labels is None:
        return "UNDEFINED"

    labels = np.asarray(labels)
    parts = []

    for cluster_id in sorted(set(labels)):
        members = np.where(labels == cluster_id)[0] + 1
        parts.append(
            "(" + ",".join(str(member) for member in members) + ")"
        )

    return "|".join(parts)


def undefined_clustering_result(config, error):
    return {
        "k": np.nan,
        "labels": None,
        "DaviesBouldin": np.nan,
        "ClusterConfig": config,
        "Error": error,
    }


def best_clustering_by_dbi(
    feature_matrix,
    linkage_method="complete",
):
    X = standardize_feature_matrix(feature_matrix)
    n_components = X.shape[0]

    if n_components < 3:
        return undefined_clustering_result(
            "UNDEFINED_TOO_FEW_COMPONENTS",
            "Need at least 3 byte components.",
        )

    # Do not manufacture an arbitrary k=2 partition when every component
    # has the same feature vector.
    if np.allclose(X, X[0]):
        return undefined_clustering_result(
            "UNDEFINED_IDENTICAL_FEATURES",
            "All feature vectors are identical or nearly identical.",
        )

    try:
        linked = linkage(X, method=linkage_method)
    except Exception as exc:
        return undefined_clustering_result(
            "FAILED_LINKAGE",
            str(exc),
        )

    best = None

    for requested_k in range(2, n_components):
        try:
            labels = fcluster(
                linked,
                requested_k,
                criterion="maxclust",
            ).astype(int)

            unique_labels = np.unique(labels)

            if (
                len(unique_labels) < 2
                or len(unique_labels) >= n_components
            ):
                continue

            dbi = float(davies_bouldin_score(X, labels))

            if not np.isfinite(dbi):
                continue

            record = {
                "k": int(len(unique_labels)),
                "labels": labels,
                "DaviesBouldin": dbi,
                "ClusterConfig": cluster_string(labels),
                "Error": "",
            }

            if (
                best is None
                or record["DaviesBouldin"]
                < best["DaviesBouldin"]
            ):
                best = record

        except Exception:
            continue

    if best is not None:
        return best

    return undefined_clustering_result(
        "UNDEFINED_DBI",
        "DBI could not be computed for any valid cut level.",
    )


################## Contiguous-Block Sampling ##################

def create_contiguous_block_samples(
    numeric_vals,
    fraction,
    n_repeats,
    seed,
    block_size_values=ENTROPY_WINDOW_SIZE,
):
    """
    Select random contiguous blocks rather than isolated numeric values.

    The requested number of blocks is:

        ceil(fraction * number_of_values / block_size_values)

    At least one complete or partial block is selected. Therefore, for a
    small dataset, the actual sampled percentage can be slightly larger
    than the requested percentage. Both percentages are written to CSV.
    """
    if not 0 < fraction <= 1:
        raise ValueError(
            "sample_fraction must be in the interval (0, 1]."
        )

    if n_repeats < 1:
        raise ValueError("n_repeats must be at least 1.")

    n_values = len(numeric_vals)

    if n_values == 0:
        return []

    n_available_blocks = int(
        math.ceil(n_values / block_size_values)
    )
    target_values = int(math.ceil(n_values * fraction))
    n_selected_blocks = max(
        1,
        int(math.ceil(target_values / block_size_values)),
    )
    n_selected_blocks = min(
        n_selected_blocks,
        n_available_blocks,
    )

    rng = np.random.default_rng(seed)
    sample_sets = []

    for repeat_id in range(1, n_repeats + 1):
        block_ids = np.sort(
            rng.choice(
                n_available_blocks,
                size=n_selected_blocks,
                replace=False,
            )
        )

        numeric_blocks = []

        for block_id in block_ids:
            start_idx = int(block_id * block_size_values)
            end_idx = min(
                start_idx + block_size_values,
                n_values,
            )

            block = numeric_vals[start_idx:end_idx]

            if len(block) > 0:
                numeric_blocks.append(block)

        if numeric_blocks:
            sample_values = np.concatenate(numeric_blocks)
        else:
            sample_values = np.asarray([], dtype=numeric_vals.dtype)

        sample_sets.append(
            {
                "Repeat": repeat_id,
                "BlockIDs": [int(value) for value in block_ids],
                "NumericBlocks": numeric_blocks,
                "SampleValues": sample_values,
                "SampleNumBlocks": int(len(numeric_blocks)),
                "SampleNumValues": int(len(sample_values)),
                "RequestedSampleFraction": float(fraction),
                "RequestedSamplePercent": float(fraction * 100.0),
                "ActualSampleFraction": float(
                    len(sample_values) / n_values
                ),
                "ActualSamplePercent": float(
                    100.0 * len(sample_values) / n_values
                ),
                "BlockSizeValues": int(block_size_values),
                "AvailableBlocks": int(n_available_blocks),
            }
        )

    return sample_sets


def build_sample_byte_data(numeric_blocks, dtype):
    """
    Convert sampled numeric blocks to byte components while preserving
    the selected block boundaries for entropy-statistic calculation.
    """
    width = np.dtype(dtype).itemsize
    component_windows = [[] for _ in range(width)]

    for numeric_block in numeric_blocks:
        block_components = split_byte_components(
            numeric_block,
            dtype=dtype,
        )

        for component_id, component_values in enumerate(
            block_components
        ):
            component_windows[component_id].append(component_values)

    byte_groups = []

    for windows in component_windows:
        if windows:
            byte_groups.append(np.concatenate(windows))
        else:
            byte_groups.append(
                np.asarray([], dtype=np.uint8)
            )

    return byte_groups, component_windows


################## Full-Data and Sample Evaluation ##################

def finite_summary(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]

    if len(values) == 0:
        return {
            "Mean": np.nan,
            "Std": np.nan,
            "Min": np.nan,
            "Max": np.nan,
        }

    return {
        "Mean": float(np.mean(values)),
        "Std": float(np.std(values)),
        "Min": float(np.min(values)),
        "Max": float(np.max(values)),
    }


def evaluate_sampled_clustering(
    sample_sets,
    extractor,
    dtype,
    full_labels,
    dataset_name,
    dtype_name,
    feature_name,
):
    """
    Evaluate one feature scenario on precomputed contiguous-block samples.

    Reusing the same sample sets for every feature scenario makes the
    feature comparison fair and removes variation caused by different
    sampled values.
    """
    repeat_records = []
    sampled_labels = []
    sampled_dbis = []
    ari_vs_full_scores = []

    for sample_set in sample_sets:
        record = {
            "Dataset": dataset_name,
            "DType": dtype_name,
            "FeatureScenario": feature_name,
            "Repeat": sample_set["Repeat"],
            "RequestedSampleFraction": (
                sample_set["RequestedSampleFraction"]
            ),
            "RequestedSamplePercent": (
                sample_set["RequestedSamplePercent"]
            ),
            "ActualSampleFraction": (
                sample_set["ActualSampleFraction"]
            ),
            "ActualSamplePercent": (
                sample_set["ActualSamplePercent"]
            ),
            "SampleNumValues": sample_set["SampleNumValues"],
            "SampleNumBlocks": sample_set["SampleNumBlocks"],
            "AvailableBlocks": sample_set["AvailableBlocks"],
            "BlockSizeValues": sample_set["BlockSizeValues"],
            "SampleBlockIDs": ",".join(
                str(block_id)
                for block_id in sample_set["BlockIDs"]
            ),
            "EntropyWindowsPerComponent": (
                sample_set["SampleNumBlocks"]
            ),
            "FeatureDim": np.nan,
            "k_selected_by_DBI_1Percent": np.nan,
            "DaviesBouldin_1Percent": np.nan,
            "ARI_1Percent_vs_Full": np.nan,
            "ClusterConfig_1Percent": "UNDEFINED",
            "Error": "",
        }

        try:
            (
                sample_byte_groups,
                sample_entropy_windows,
            ) = build_sample_byte_data(
                sample_set["NumericBlocks"],
                dtype=dtype,
            )

            sample_feature_matrix = extractor(
                sample_byte_groups,
                sample_entropy_windows,
            )
            sample_result = best_clustering_by_dbi(
                sample_feature_matrix
            )

            sample_labels = sample_result.get("labels")
            sample_dbi = sample_result.get(
                "DaviesBouldin",
                np.nan,
            )

            record.update(
                {
                    "FeatureDim": int(
                        sample_feature_matrix.shape[1]
                    ),
                    "k_selected_by_DBI_1Percent": (
                        sample_result.get("k", np.nan)
                    ),
                    "DaviesBouldin_1Percent": sample_dbi,
                    "ClusterConfig_1Percent": (
                        sample_result.get(
                            "ClusterConfig",
                            "UNDEFINED",
                        )
                    ),
                    "Error": sample_result.get("Error", ""),
                }
            )

            if np.isfinite(sample_dbi):
                sampled_dbis.append(float(sample_dbi))

            if sample_labels is not None:
                sample_labels = np.asarray(
                    sample_labels,
                    dtype=int,
                )
                sampled_labels.append(sample_labels)

                if full_labels is not None:
                    ari_vs_full = float(
                        adjusted_rand_score(
                            np.asarray(full_labels, dtype=int),
                            sample_labels,
                        )
                    )

                    record["ARI_1Percent_vs_Full"] = (
                        ari_vs_full
                    )
                    ari_vs_full_scores.append(ari_vs_full)

        except Exception as exc:
            record["Error"] = str(exc)

        repeat_records.append(record)

    pairwise_ari_scores = []

    for first_id in range(len(sampled_labels)):
        for second_id in range(
            first_id + 1,
            len(sampled_labels),
        ):
            try:
                score = adjusted_rand_score(
                    sampled_labels[first_id],
                    sampled_labels[second_id],
                )
                pairwise_ari_scores.append(float(score))
            except Exception:
                continue

    dbi_summary = finite_summary(sampled_dbis)
    ari_full_summary = finite_summary(ari_vs_full_scores)
    ari_pairwise_summary = finite_summary(
        pairwise_ari_scores
    )

    actual_fractions = [
        sample_set["ActualSampleFraction"]
        for sample_set in sample_sets
    ]
    sample_value_counts = [
        sample_set["SampleNumValues"]
        for sample_set in sample_sets
    ]
    sample_block_counts = [
        sample_set["SampleNumBlocks"]
        for sample_set in sample_sets
    ]

    actual_fraction_summary = finite_summary(
        actual_fractions
    )
    value_count_summary = finite_summary(
        sample_value_counts
    )
    block_count_summary = finite_summary(
        sample_block_counts
    )

    summary = {
        "ValidSampleDBIRuns": int(len(sampled_dbis)),
        "ValidSampleARIRuns": int(
            len(ari_vs_full_scores)
        ),
        "ActualSamplePercent_Mean": (
            actual_fraction_summary["Mean"] * 100.0
            if np.isfinite(actual_fraction_summary["Mean"])
            else np.nan
        ),
        "SampleNumValues_Mean": value_count_summary["Mean"],
        "SampleNumValues_Min": value_count_summary["Min"],
        "SampleNumValues_Max": value_count_summary["Max"],
        "SampleNumBlocks_Mean": block_count_summary["Mean"],
        "SampleNumBlocks_Min": block_count_summary["Min"],
        "SampleNumBlocks_Max": block_count_summary["Max"],
        "DaviesBouldin_1Percent_Mean": dbi_summary["Mean"],
        "DaviesBouldin_1Percent_Std": dbi_summary["Std"],
        "DaviesBouldin_1Percent_Min": dbi_summary["Min"],
        "DaviesBouldin_1Percent_Max": dbi_summary["Max"],
        "ARI_1Percent_vs_Full_Mean": (
            ari_full_summary["Mean"]
        ),
        "ARI_1Percent_vs_Full_Std": (
            ari_full_summary["Std"]
        ),
        "ARI_1Percent_vs_Full_Min": (
            ari_full_summary["Min"]
        ),
        "ARI_1Percent_vs_Full_Max": (
            ari_full_summary["Max"]
        ),
        "ARI_1Percent_Pairwise_Mean": (
            ari_pairwise_summary["Mean"]
        ),
        "ARI_1Percent_Pairwise_Std": (
            ari_pairwise_summary["Std"]
        ),
        "ARI_1Percent_Pairwise_Min": (
            ari_pairwise_summary["Min"]
        ),
        "ARI_1Percent_Pairwise_Max": (
            ari_pairwise_summary["Max"]
        ),
        "ClusterConfigs_1Percent": "; ".join(
            record["ClusterConfig_1Percent"]
            for record in repeat_records
        ),
    }

    return summary, repeat_records


################## Main Analysis ##################

def run_analysis(
    folder_path,
    dtype=np.float64,
    sample_fraction=0.01,
    n_repeats=10,
    random_seed=42,
    run_metrics=True,
    sample_block_size_values=ENTROPY_WINDOW_SIZE,
):
    dtype_name = np.dtype(dtype).name
    num_bytes = np.dtype(dtype).itemsize

    main_cluster_records = []
    entropy_frequency_records = []
    validation_records = []
    sample_repeat_records = []
    error_records = []

    if not os.path.isdir(folder_path):
        print(f"Folder does not exist: {folder_path}")
        return

    all_files = sorted(
        filename
        for filename in os.listdir(folder_path)
        if filename.lower().endswith((".bin", ".tsv"))
    )

    if not all_files:
        print(
            "No .bin or .tsv files found in:",
            folder_path,
        )
        return

    print(
        f"Running with dtype={dtype_name}, "
        f"num_bytes={num_bytes}"
    )
    print(f"Folder: {folder_path}")
    print(f"Files found: {len(all_files)}")
    print(
        f"Requested sample: {sample_fraction * 100:.2f}% "
        f"using contiguous blocks of "
        f"{sample_block_size_values:,} values, "
        f"{n_repeats} repeats"
    )

    for filename in all_files:
        dataset_name = os.path.splitext(filename)[0]
        fpath = os.path.join(folder_path, filename)

        print(f"\nProcessing dataset: {dataset_name}")

        try:
            numeric_vals = load_numeric_series(
                fpath,
                dtype=dtype,
            )
        except Exception as exc:
            print(f"  Failed to load {filename}: {exc}")
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": "load_numeric_series",
                    "Error": str(exc),
                }
            )
            continue

        if len(numeric_vals) == 0:
            print(f"  Skipping empty dataset: {filename}")
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": "empty_dataset",
                    "Error": (
                        "Dataset is empty after loading or "
                        "filtering finite values."
                    ),
                }
            )
            continue

        try:
            byte_groups = split_byte_components(
                numeric_vals,
                dtype=dtype,
            )
        except Exception as exc:
            print(
                f"  Failed byte split for {filename}: "
                f"{exc}"
            )
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": "split_byte_components",
                    "Error": str(exc),
                }
            )
            continue

        try:
            entropy_frequency_records.extend(
                extract_entropy_frequency_records(
                    byte_groups=byte_groups,
                    dataset_name=dataset_name,
                    dtype_name=dtype_name,
                )
            )
        except Exception as exc:
            print(
                "  Failed entropy/frequency record "
                f"extraction: {exc}"
            )
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": (
                        "extract_entropy_frequency_records"
                    ),
                    "Error": str(exc),
                }
            )

        # Generate one common collection of sampled blocks for all
        # feature scenarios in this dataset.
        try:
            sample_sets = create_contiguous_block_samples(
                numeric_vals=numeric_vals,
                fraction=sample_fraction,
                n_repeats=n_repeats,
                seed=random_seed,
                block_size_values=(
                    sample_block_size_values
                ),
            )

            actual_percentages = [
                sample_set["ActualSamplePercent"]
                for sample_set in sample_sets
            ]

            print(
                "  Actual sampled percentage: "
                f"{np.mean(actual_percentages):.4f}% "
                f"across {n_repeats} repeats"
            )

        except Exception as exc:
            print(f"  Failed sample generation: {exc}")
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": "sample_generation",
                    "Error": str(exc),
                }
            )
            continue

        # Main All_Features output.
        try:
            proposed_features = all_features(byte_groups)
            best_main = best_clustering_by_dbi(
                proposed_features
            )

            (
                main_sample_summary,
                main_sample_repeats,
            ) = evaluate_sampled_clustering(
                sample_sets=sample_sets,
                extractor=all_features,
                dtype=dtype,
                full_labels=best_main.get("labels"),
                dataset_name=dataset_name,
                dtype_name=dtype_name,
                feature_name="All_Features_Main",
            )
            sample_repeat_records.extend(
                main_sample_repeats
            )

            main_record = {
                "Dataset": dataset_name,
                "DType": dtype_name,
                "NumValues": int(len(numeric_vals)),
                "NumByteComponents": int(
                    len(byte_groups)
                ),
                "FeatureScenario": "All_Features",
                "FeatureDim": int(
                    proposed_features.shape[1]
                ),
                "k_selected_by_DBI_Full": (
                    best_main.get("k", np.nan)
                ),
                "DaviesBouldin_Full": (
                    best_main.get(
                        "DaviesBouldin",
                        np.nan,
                    )
                ),
                "ClusterConfig_Full": (
                    best_main.get(
                        "ClusterConfig",
                        "UNDEFINED",
                    )
                ),
                "RequestedSampleFraction": (
                    sample_fraction
                ),
                "RequestedSamplePercent": (
                    sample_fraction * 100.0
                ),
                "SampleRepeats": n_repeats,
                "SampleBlockSizeValues": (
                    sample_block_size_values
                ),
                "Error": best_main.get("Error", ""),
            }
            main_record.update(main_sample_summary)
            main_cluster_records.append(main_record)

            print(
                "  Main All_Features: "
                f"Full DBI="
                f"{best_main.get('DaviesBouldin', np.nan)}, "
                f"sample DBI mean="
                f"{main_sample_summary['DaviesBouldin_1Percent_Mean']}, "
                f"sample ARI vs full mean="
                f"{main_sample_summary['ARI_1Percent_vs_Full_Mean']}, "
                f"full clusters="
                f"{best_main.get('ClusterConfig', 'UNDEFINED')}"
            )

        except Exception as exc:
            print(
                "  Failed main All_Features "
                f"clustering: {exc}"
            )
            main_cluster_records.append(
                {
                    "Dataset": dataset_name,
                    "DType": dtype_name,
                    "NumValues": int(len(numeric_vals)),
                    "NumByteComponents": int(
                        len(byte_groups)
                    ),
                    "FeatureScenario": "All_Features",
                    "FeatureDim": np.nan,
                    "k_selected_by_DBI_Full": np.nan,
                    "DaviesBouldin_Full": np.nan,
                    "ClusterConfig_Full": "FAILED",
                    "RequestedSampleFraction": (
                        sample_fraction
                    ),
                    "RequestedSamplePercent": (
                        sample_fraction * 100.0
                    ),
                    "SampleRepeats": n_repeats,
                    "SampleBlockSizeValues": (
                        sample_block_size_values
                    ),
                    "Error": str(exc),
                }
            )
            error_records.append(
                {
                    "Dataset": dataset_name,
                    "Stage": "main_clustering",
                    "Error": str(exc),
                }
            )

        if run_metrics:
            for feature_name, extractor in (
                FEATURE_EXTRACTORS_FOR_VALIDATION.items()
            ):
                try:
                    feature_matrix = extractor(byte_groups)
                    best_full = best_clustering_by_dbi(
                        feature_matrix
                    )

                    (
                        sample_summary,
                        repeat_records,
                    ) = evaluate_sampled_clustering(
                        sample_sets=sample_sets,
                        extractor=extractor,
                        dtype=dtype,
                        full_labels=best_full.get("labels"),
                        dataset_name=dataset_name,
                        dtype_name=dtype_name,
                        feature_name=feature_name,
                    )
                    sample_repeat_records.extend(
                        repeat_records
                    )

                    validation_record = {
                        "Dataset": dataset_name,
                        "DType": dtype_name,
                        "NumValues": int(
                            len(numeric_vals)
                        ),
                        "NumByteComponents": int(
                            len(byte_groups)
                        ),
                        "FeatureScenario": feature_name,
                        "FeatureDim": int(
                            feature_matrix.shape[1]
                        ),
                        "k_selected_by_DBI_Full": (
                            best_full.get("k", np.nan)
                        ),
                        "DaviesBouldin_Full": (
                            best_full.get(
                                "DaviesBouldin",
                                np.nan,
                            )
                        ),
                        "ClusterConfig_Full": (
                            best_full.get(
                                "ClusterConfig",
                                "UNDEFINED",
                            )
                        ),
                        "RequestedSampleFraction": (
                            sample_fraction
                        ),
                        "RequestedSamplePercent": (
                            sample_fraction * 100.0
                        ),
                        "SampleRepeats": n_repeats,
                        "SampleBlockSizeValues": (
                            sample_block_size_values
                        ),
                        "Error": best_full.get(
                            "Error",
                            "",
                        ),
                    }
                    validation_record.update(
                        sample_summary
                    )
                    validation_records.append(
                        validation_record
                    )

                    print(
                        f"  Validation {feature_name}: "
                        f"Full DBI="
                        f"{best_full.get('DaviesBouldin', np.nan)}, "
                        f"sample DBI mean="
                        f"{sample_summary['DaviesBouldin_1Percent_Mean']}, "
                        f"sample ARI vs full mean="
                        f"{sample_summary['ARI_1Percent_vs_Full_Mean']}, "
                        f"sample pairwise ARI mean="
                        f"{sample_summary['ARI_1Percent_Pairwise_Mean']}"
                    )

                except Exception as exc:
                    print(
                        "  Failed validation for "
                        f"{feature_name}: {exc}"
                    )
                    validation_records.append(
                        {
                            "Dataset": dataset_name,
                            "DType": dtype_name,
                            "NumValues": int(
                                len(numeric_vals)
                            ),
                            "NumByteComponents": int(
                                len(byte_groups)
                            ),
                            "FeatureScenario": (
                                feature_name
                            ),
                            "FeatureDim": np.nan,
                            "k_selected_by_DBI_Full": (
                                np.nan
                            ),
                            "DaviesBouldin_Full": (
                                np.nan
                            ),
                            "ClusterConfig_Full": (
                                "FAILED"
                            ),
                            "RequestedSampleFraction": (
                                sample_fraction
                            ),
                            "RequestedSamplePercent": (
                                sample_fraction * 100.0
                            ),
                            "SampleRepeats": n_repeats,
                            "SampleBlockSizeValues": (
                                sample_block_size_values
                            ),
                            "Error": str(exc),
                        }
                    )
                    error_records.append(
                        {
                            "Dataset": dataset_name,
                            "Stage": (
                                f"validation_{feature_name}"
                            ),
                            "Error": str(exc),
                        }
                    )

    main_cluster_csv = os.path.join(
        folder_path,
        f"main_clustering_full_and_1percent_{dtype_name}.csv",
    )
    feature_csv = os.path.join(
        folder_path,
        f"entropy_frequency_feature_values_{dtype_name}.csv",
    )
    validation_csv = os.path.join(
        folder_path,
        (
            "feature_selection_full_and_1percent_"
            f"dbi_ari_{dtype_name}.csv"
        ),
    )
    sample_repeats_csv = os.path.join(
        folder_path,
        (
            "feature_selection_1percent_repeat_"
            f"details_{dtype_name}.csv"
        ),
    )
    error_csv = os.path.join(
        folder_path,
        (
            "errors_feature_selection_clustering_"
            f"{dtype_name}.csv"
        ),
    )

    pd.DataFrame(main_cluster_records).to_csv(
        main_cluster_csv,
        index=False,
    )
    pd.DataFrame(entropy_frequency_records).to_csv(
        feature_csv,
        index=False,
    )
    pd.DataFrame(validation_records).to_csv(
        validation_csv,
        index=False,
    )
    pd.DataFrame(sample_repeat_records).to_csv(
        sample_repeats_csv,
        index=False,
    )
    pd.DataFrame(error_records).to_csv(
        error_csv,
        index=False,
    )

    print(
        "\nSaved main full/sample clustering results to:",
        main_cluster_csv,
    )
    print(
        "Saved entropy/frequency feature values to:",
        feature_csv,
    )
    print(
        "Saved full/sample DBI and ARI summary to:",
        validation_csv,
    )
    print(
        "Saved each sampled repeat to:",
        sample_repeats_csv,
    )
    print("Saved error log to:", error_csv)

################## Isolated, Resumable Runner ##################

def dtype_from_name(dtype_name):
    mapping = {
        "float32": np.float32,
        "f32": np.float32,
        "float64": np.float64,
        "f64": np.float64,
    }

    key = str(dtype_name).lower()

    if key not in mapping:
        raise ValueError(
            "dtype must be one of: float32, f32, float64, or f64."
        )

    return mapping[key]


def output_filenames(dtype_name):
    return {
        "main": f"main_clustering_full_and_1percent_{dtype_name}.csv",
        "features": f"entropy_frequency_feature_values_{dtype_name}.csv",
        "validation": (
            "feature_selection_full_and_1percent_"
            f"dbi_ari_{dtype_name}.csv"
        ),
        "repeats": (
            "feature_selection_1percent_repeat_"
            f"details_{dtype_name}.csv"
        ),
        "errors": (
            "errors_feature_selection_clustering_"
            f"{dtype_name}.csv"
        ),
    }


def write_status_record(status_csv, record):
    status_csv = Path(status_csv)
    status_csv.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "Dataset",
        "Filename",
        "Status",
        "ReturnCode",
        "Signal",
        "Message",
        "CheckpointFolder",
    ]

    write_header = not status_csv.exists()

    with status_csv.open(
        "a",
        newline="",
        encoding="utf-8",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )

        if write_header:
            writer.writeheader()

        writer.writerow(
            {
                key: record.get(key, "")
                for key in fieldnames
            }
        )


def read_completed_datasets(status_csv):
    status_csv = Path(status_csv)

    if not status_csv.exists():
        return set()

    completed = set()

    try:
        status_df = pd.read_csv(status_csv)

        if (
            "Dataset" in status_df.columns
            and "Status" in status_df.columns
        ):
            success_rows = status_df[
                status_df["Status"].astype(str).eq("SUCCESS")
            ]
            completed.update(
                success_rows["Dataset"].astype(str).tolist()
            )
    except Exception:
        pass

    return completed


def aggregate_checkpoint_csvs(
    checkpoint_root,
    destination_folder,
    dtype_name,
):
    """
    Merge all successful per-dataset checkpoint CSV files.

    Aggregation is performed from the checkpoint folders, so a rerun does
    not lose earlier completed datasets.
    """
    checkpoint_root = Path(checkpoint_root)
    destination_folder = Path(destination_folder)
    destination_folder.mkdir(parents=True, exist_ok=True)

    filenames = output_filenames(dtype_name)

    for output_filename in filenames.values():
        source_files = sorted(
            checkpoint_root.glob(
                f"*/{output_filename}"
            )
        )

        frames = []

        for source_file in source_files:
            try:
                frame = pd.read_csv(source_file)
            except pd.errors.EmptyDataError:
                continue
            except Exception as exc:
                print(
                    f"Warning: could not read checkpoint "
                    f"{source_file}: {exc}"
                )
                continue

            if not frame.empty:
                frames.append(frame)

        destination = destination_folder / output_filename

        if frames:
            merged = pd.concat(
                frames,
                ignore_index=True,
                sort=False,
            )
            merged.to_csv(destination, index=False)
            print(f"Updated aggregate CSV: {destination}")
        else:
            # Preserve a previously aggregated file when no checkpoint
            # exists for this output type.
            print(
                f"No nonempty checkpoint rows for: "
                f"{output_filename}"
            )


def run_worker(
    folder_path,
    dtype,
    sample_fraction,
    n_repeats,
    random_seed,
    run_metrics,
    sample_block_size_values,
):
    """
    Process the single dataset linked into ``folder_path``.

    This function intentionally calls the original analysis routine.
    The worker writes its CSV files only inside its private folder.
    """
    run_analysis(
        folder_path=folder_path,
        dtype=dtype,
        sample_fraction=sample_fraction,
        n_repeats=n_repeats,
        random_seed=random_seed,
        run_metrics=run_metrics,
        sample_block_size_values=sample_block_size_values,
    )


def run_analysis_isolated(
    folder_path,
    dtype=np.float64,
    sample_fraction=0.01,
    n_repeats=10,
    random_seed=42,
    run_metrics=True,
    sample_block_size_values=ENTROPY_WINDOW_SIZE,
    skip_datasets=None,
    resume=True,
    force=False,
):
    """
    Run each dataset in a separate Python process.

    If the operating system kills one worker, including with SIGKILL caused
    by memory pressure, the parent process records the failure and continues
    with the next dataset. Every successful dataset receives its own
    checkpoint folder.

    ``resume=True`` skips datasets already marked SUCCESS. Use ``force=True``
    to recompute every dataset.
    """
    folder_path = Path(folder_path).resolve()
    dtype = np.dtype(dtype).type
    dtype_name = np.dtype(dtype).name
    skip_datasets = set(skip_datasets or [])

    if not folder_path.is_dir():
        print(f"Folder does not exist: {folder_path}")
        return

    all_files = sorted(
        path
        for path in folder_path.iterdir()
        if path.is_file()
        and path.suffix.lower() in {".bin", ".tsv"}
    )

    if not all_files:
        print(f"No .bin or .tsv files found in: {folder_path}")
        return

    checkpoint_root = (
        folder_path
        / f"_ari_dbi_checkpoints_{dtype_name}"
    )
    checkpoint_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    status_csv = (
        checkpoint_root
        / "isolated_run_status.csv"
    )

    completed_datasets = (
        read_completed_datasets(status_csv)
        if resume and not force
        else set()
    )

    print(
        f"Running isolated analysis with dtype={dtype_name}"
    )
    print(f"Folder: {folder_path}")
    print(f"Files found: {len(all_files)}")
    print(f"Checkpoint folder: {checkpoint_root}")
    print(
        "A failed or SIGKILLed dataset will be logged "
        "and skipped."
    )

    for source_file in all_files:
        dataset_name = source_file.stem
        dataset_checkpoint = (
            checkpoint_root / dataset_name
        )

        if dataset_name in skip_datasets:
            print(
                f"\nSkipping dataset by request: "
                f"{dataset_name}"
            )
            write_status_record(
                status_csv,
                {
                    "Dataset": dataset_name,
                    "Filename": source_file.name,
                    "Status": "SKIPPED",
                    "ReturnCode": "",
                    "Signal": "",
                    "Message": "Listed in skip_datasets.",
                    "CheckpointFolder": str(
                        dataset_checkpoint
                    ),
                },
            )
            continue

        if (
            dataset_name in completed_datasets
            and dataset_checkpoint.is_dir()
            and not force
        ):
            print(
                f"\nAlready completed, using checkpoint: "
                f"{dataset_name}"
            )
            continue

        print(
            f"\nStarting isolated worker: "
            f"{dataset_name}"
        )

        # A private directory prevents one worker from overwriting another
        # worker's output files.
        with tempfile.TemporaryDirectory(
            prefix=f"ari_dbi_{dataset_name}_"
        ) as temporary_folder:
            temporary_folder = Path(temporary_folder)
            linked_input = (
                temporary_folder / source_file.name
            )

            try:
                linked_input.symlink_to(source_file)
            except Exception:
                # Fall back to a copy when symbolic links are unavailable.
                shutil.copy2(source_file, linked_input)

            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                "--folder",
                str(temporary_folder),
                "--dtype",
                dtype_name,
                "--sample-fraction",
                str(sample_fraction),
                "--n-repeats",
                str(n_repeats),
                "--random-seed",
                str(random_seed),
                "--sample-block-size-values",
                str(sample_block_size_values),
            ]

            if not run_metrics:
                command.append("--no-metrics")

            try:
                completed_process = subprocess.run(
                    command,
                    check=False,
                )
                return_code = int(
                    completed_process.returncode
                )
            except Exception as exc:
                return_code = -1
                launch_error = str(exc)
            else:
                launch_error = ""

            if return_code == 0:
                dataset_checkpoint.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                copied_any = False

                for output_filename in (
                    output_filenames(dtype_name).values()
                ):
                    source_output = (
                        temporary_folder
                        / output_filename
                    )

                    if source_output.exists():
                        shutil.copy2(
                            source_output,
                            dataset_checkpoint
                            / output_filename,
                        )
                        copied_any = True

                if copied_any:
                    success_marker = (
                        dataset_checkpoint / "SUCCESS"
                    )
                    success_marker.write_text(
                        "completed\n",
                        encoding="utf-8",
                    )

                    print(
                        f"Completed and checkpointed: "
                        f"{dataset_name}"
                    )
                    write_status_record(
                        status_csv,
                        {
                            "Dataset": dataset_name,
                            "Filename": source_file.name,
                            "Status": "SUCCESS",
                            "ReturnCode": return_code,
                            "Signal": "",
                            "Message": "",
                            "CheckpointFolder": str(
                                dataset_checkpoint
                            ),
                        },
                    )
                else:
                    print(
                        f"Worker ended without output: "
                        f"{dataset_name}"
                    )
                    write_status_record(
                        status_csv,
                        {
                            "Dataset": dataset_name,
                            "Filename": source_file.name,
                            "Status": "FAILED",
                            "ReturnCode": return_code,
                            "Signal": "",
                            "Message": (
                                "Worker returned zero but "
                                "created no CSV output."
                            ),
                            "CheckpointFolder": str(
                                dataset_checkpoint
                            ),
                        },
                    )
            else:
                signal_number = (
                    -return_code
                    if return_code < 0
                    else (
                        return_code - 128
                        if return_code >= 128
                        else ""
                    )
                )

                if signal_number == 9:
                    message = (
                        "Worker was killed by SIGKILL. "
                        "This usually indicates memory pressure."
                    )
                elif launch_error:
                    message = launch_error
                else:
                    message = (
                        f"Worker failed with return code "
                        f"{return_code}."
                    )

                print(
                    f"Failed and skipped: {dataset_name}. "
                    f"{message}"
                )
                write_status_record(
                    status_csv,
                    {
                        "Dataset": dataset_name,
                        "Filename": source_file.name,
                        "Status": "FAILED",
                        "ReturnCode": return_code,
                        "Signal": signal_number,
                        "Message": message,
                        "CheckpointFolder": str(
                            dataset_checkpoint
                        ),
                    },
                )

        # The worker process has exited, so most memory is already released.
        # Explicit cleanup keeps the parent process small.
        gc.collect()

        # Rebuild the aggregate files after every dataset. This makes all
        # completed results immediately available even if the parent is
        # interrupted later.
        aggregate_checkpoint_csvs(
            checkpoint_root=checkpoint_root,
            destination_folder=folder_path,
            dtype_name=dtype_name,
        )

    aggregate_checkpoint_csvs(
        checkpoint_root=checkpoint_root,
        destination_folder=folder_path,
        dtype_name=dtype_name,
    )

    print(
        "\nIsolated analysis finished. "
        f"Status log: {status_csv}"
    )


def parse_arguments():
    parser = argparse.ArgumentParser(
        description=(
            "Measure full-data and sampled DBI/ARI "
            "with per-dataset process isolation."
        )
    )

    parser.add_argument(
        "--folder",
        required=True,
        help="Folder containing .bin or .tsv datasets.",
    )
    parser.add_argument(
        "--dtype",
        default="float32",
        choices=["float32", "float64", "f32", "f64"],
    )
    parser.add_argument(
        "--sample-fraction",
        type=float,
        default=0.01,
    )
    parser.add_argument(
        "--n-repeats",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--random-seed",
        type=int,
        default=42,
    )
    parser.add_argument(
        "--sample-block-size-values",
        type=int,
        default=ENTROPY_WINDOW_SIZE,
    )
    parser.add_argument(
        "--skip-dataset",
        action="append",
        default=[],
        help=(
            "Dataset stem to skip. The option may be "
            "provided more than once."
        ),
    )
    parser.add_argument(
        "--no-metrics",
        action="store_true",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Recompute datasets with successful checkpoints.",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Ignore successful status entries.",
    )
    parser.add_argument(
        "--worker",
        action="store_true",
        help=argparse.SUPPRESS,
    )

    return parser.parse_args()


################## Entry Point ##################

if __name__ == "__main__":
    args = parse_arguments()
    selected_dtype = dtype_from_name(args.dtype)

    if args.worker:
        run_worker(
            folder_path=args.folder,
            dtype=selected_dtype,
            sample_fraction=args.sample_fraction,
            n_repeats=args.n_repeats,
            random_seed=args.random_seed,
            run_metrics=not args.no_metrics,
            sample_block_size_values=(
                args.sample_block_size_values
            ),
        )
    else:
        run_analysis_isolated(
            folder_path=args.folder,
            dtype=selected_dtype,
            sample_fraction=args.sample_fraction,
            n_repeats=args.n_repeats,
            random_seed=args.random_seed,
            run_metrics=not args.no_metrics,
            sample_block_size_values=(
                args.sample_block_size_values
            ),
            skip_datasets=args.skip_dataset,
            resume=not args.no_resume,
            force=args.force,
        )

#
# --folder /home/jamalids/Documents/2D/data1/Fcbench/dataset/Low-Entropy/32
# --dtype float32
# --sample-fraction 0.01
# --n-repeats 10
# --skip-dataset solar_wind_f32