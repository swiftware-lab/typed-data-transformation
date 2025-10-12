# import os
# import math
# import numpy as np
# import pandas as pd
# from collections import Counter
# from scipy.cluster.hierarchy import linkage, fcluster
# from scipy.spatial.distance import cdist
# from sklearn.cluster import KMeans
# from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score
#
# from modeling.utils import compute_entropy, find_max_consecutive_similar_values
# from modeling.compression_tools import zstd_comp, zlib_comp, bz2_comp, fastlz_compress
#
# ################## Compression Helper ##################
#
# def ratio_or_inf(orig_size, comp_size):
#     return float(orig_size) / comp_size if comp_size else float('inf')
#
# def bits_per_value(total_compressed_bytes, total_float_values):
#     return (total_compressed_bytes * 8) / total_float_values if total_float_values else float('inf')
#
# ################## Feature Extraction ##################
#
# def extract_entropy_features(byte_group, window_size=65536):
#     entropies = []
#     for start_idx in range(0, len(byte_group), window_size):
#         window = byte_group[start_idx:start_idx + window_size]
#         entropies.append(compute_entropy(window))
#     return np.array([np.mean(entropies), np.std(entropies), np.max(entropies), np.min(entropies)])
#
# def extract_entropy(byte_group): return np.array([compute_entropy(byte_group)])
# def extract_entropy_mean(byte_group): return np.array([extract_entropy_features(byte_group)[0]])
# def extract_entropy_std(byte_group): return np.array([extract_entropy_features(byte_group)[1]])
# def extract_entropy_max(byte_group): return np.array([extract_entropy_features(byte_group)[2]])
# def extract_entropy_min(byte_group): return np.array([extract_entropy_features(byte_group)[3]])
#
# def extract_frequency(byte_group):
#     freq_counter = Counter(byte_group)
#     byte_freqs = np.array([freq_counter.get(i, 0) / len(byte_group) for i in range(256)])
#     return np.array([np.std(byte_freqs)])
#
# def extract_all_features(byte_group):
#     ent_features = extract_entropy_features(byte_group)
#     freq_feature = extract_frequency(byte_group)
#     return np.concatenate([ent_features, freq_feature])
#
# ################## Clustering ##################
#
# def compute_gap_statistic(feature_matrix, labels_k, k_val, n_refs=10):
#     actual_disp = np.sum([np.mean(cdist(feature_matrix[labels_k == c],
#                                         np.mean(feature_matrix[labels_k == c], axis=0, keepdims=True)))
#                           for c in np.unique(labels_k)])
#     random_disps = []
#     for _ in range(n_refs):
#         random_ref = np.random.uniform(np.min(feature_matrix, axis=0),
#                                        np.max(feature_matrix, axis=0),
#                                        feature_matrix.shape)
#         random_kmeans = KMeans(n_clusters=k_val, n_init=10, random_state=42)
#         random_labels = random_kmeans.fit_predict(random_ref)
#         ref_disp = np.sum([np.mean(cdist(random_ref[random_labels == c],
#                                          np.mean(random_ref[random_labels == c], axis=0, keepdims=True)))
#                            for c in np.unique(random_labels)])
#         random_disps.append(ref_disp)
#     gap_value = np.log(np.mean(random_disps)) - np.log(actual_disp)
#     return gap_value
#
# def build_comp_list_from_clusters(byte_groups, labels):
#     from collections import defaultdict
#     cluster_dict = defaultdict(list)
#     for i, lab in enumerate(labels):
#         cluster_dict[lab].append(i)
#     comp_list = []
#     for lab in sorted(cluster_dict.keys()):
#         indices_in_cluster = cluster_dict[lab]
#         if not indices_in_cluster:
#             continue
#         min_length = min(len(byte_groups[i]) for i in indices_in_cluster)
#         arr2d = np.zeros((len(indices_in_cluster), min_length), dtype=np.uint8)
#         for row_idx, grp_i in enumerate(indices_in_cluster):
#             arr2d[row_idx] = byte_groups[grp_i][:min_length]
#         comp_list.append(arr2d)
#     return comp_list
#
# def compress_data(data_set_list, compress_method, order='F'):
#     compressed_data = []
#     total_size = 0
#     total_values = 0
#
#     for cmp in data_set_list:
#         bytes_ = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.uint8).tobytes()
#         comp_size = compress_method(bytes_)
#         compressed_data.append(comp_size)
#         total_size += comp_size
#         total_values += cmp.size
#
#     return compressed_data, total_size, total_values
#
# ################## Main Analysis ##################
#
# def run_analysis(folder_path):
#     results_records = []
#
#     comp_tools = {
#         "zstd": zstd_comp,
#     }
#
#     feature_scenarios = {
#         "Entropy": extract_entropy,
#         "Entropy_Mean": extract_entropy_mean,
#         "Entropy_Std": extract_entropy_std,
#         "Entropy_Max": extract_entropy_max,
#         "Entropy_Min": extract_entropy_min,
#         "Frequency": extract_frequency,
#         "All_Features": extract_all_features
#     }
#
#     bin_files = [f for f in os.listdir(folder_path) if f.lower().endswith('.bin')]
#     if not bin_files:
#         print("No .bin files found in", folder_path)
#         return
#
#     for fname in bin_files:
#         dataset_name = os.path.splitext(fname)[0]
#         fpath = os.path.join(folder_path, fname)
#         print(f"Processing: {dataset_name}")
#
#         try:
#             numeric_vals = np.fromfile(fpath, dtype=np.float64)
#         except Exception as e:
#             print("Failed to load", fname, e)
#             continue
#
#         flattened = numeric_vals.flatten().tobytes()
#         arr = np.frombuffer(flattened, dtype=np.uint8)
#         byte_groups = [arr[i::8] for i in range(8)]
#         entire_arr_2d = [arr.reshape(1, -1)]
#
#         for scenario_name, extractor in feature_scenarios.items():
#             feature_matrix = np.array([extractor(grp) for grp in byte_groups])
#             if feature_matrix.shape[0] < 2:
#                 continue
#
#             linked = linkage(feature_matrix, method='complete')
#             max_k = min(8, feature_matrix.shape[0])
#             for k_val in range(2, max_k + 1):
#                 labels_k = fcluster(linked, k_val, criterion='maxclust')
#
#                 try:
#                     sil_val = silhouette_score(feature_matrix, labels_k)
#                     db_score = davies_bouldin_score(feature_matrix, labels_k)
#                     ch_score = calinski_harabasz_score(feature_matrix, labels_k)
#                     gap_stat = compute_gap_statistic(feature_matrix, labels_k, k_val)
#                 except Exception:
#                     sil_val, db_score, ch_score, gap_stat = -1, -1, -1, -1
#
#                 cluster_str = "|".join([f"({','.join(str(x) for x in np.where(labels_k == c)[0] + 1)})"
#                                          for c in sorted(set(labels_k))])
#                 comp_list = build_comp_list_from_clusters(byte_groups, labels_k)
#                 total_float_values = numeric_vals.size
#
#                 for ctool_name, ctool_func in comp_tools.items():
#                     _, full_size, _ = compress_data(entire_arr_2d, ctool_func)
#                     std_ratio = ratio_or_inf(len(arr), full_size)
#                     standard_bpv = bits_per_value(full_size, total_float_values)
#
#                     _, dec_size, _ = compress_data(comp_list, ctool_func, order='F')
#                     dec_ratio = ratio_or_inf(len(arr), dec_size)
#                     decomposed_bpv_col = bits_per_value(dec_size, total_float_values)
#
#                     _, dec_size_row, _ = compress_data(comp_list, ctool_func, order='C')
#                     dec_ratio_row = ratio_or_inf(len(arr), dec_size_row)
#                     decomposed_bpv_row = bits_per_value(dec_size_row, total_float_values)
#
#                     results_records.append({
#                         "Dataset": dataset_name,
#                         "FeatureScenario": scenario_name,
#                         "k": k_val,
#                         "Silhouette": sil_val,
#                         "DaviesBouldin": db_score,
#                         "CalinskiHarabasz": ch_score,
#                         "GapStatistic": gap_stat,
#                         "ClusterConfig": cluster_str,
#                         "CompressionTool": ctool_name,
#                         "TotalFloatValues": total_float_values,
#                         "StandardSize(B)": full_size,
#                         "StandardRatio": std_ratio,
#                         "StandardBPV": standard_bpv,
#                         "DecomposedSize(B)_ColOrder": dec_size,
#                         "DecomposedRatio_ColOrder": dec_ratio,
#                         "DecomposedBPV_ColOrder": decomposed_bpv_col,
#                         "DecomposedSize(B)_RowOrder": dec_size_row,
#                         "DecomposedRatio_RowOrder": dec_ratio_row,
#                         "DecomposedBPV_RowOrder": decomposed_bpv_row,
#                     })
#
#     df_results = pd.DataFrame(results_records)
#     out_csv = os.path.join(folder_path, "clustering_compression_results-all.csv")
#     df_results.to_csv(out_csv, index=False)
#     print(f"✅ Results saved to: {out_csv}")
#
# ################## Entry Point ##################
#
# if __name__ == "__main__":
#     folder_path = "/home/jamalids/Downloads/GM/tsv"
#     run_analysis(folder_path)
import os
import math
import numpy as np
import pandas as pd
from collections import Counter
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score

from modeling.utils import compute_entropy, find_max_consecutive_similar_values
from modeling.compression_tools import zstd_comp, zlib_comp, bz2_comp, fastlz_compress

################## Compression Helper ##################

def ratio_or_inf(orig_size, comp_size):
    return float(orig_size) / comp_size if comp_size else float('inf')

def bits_per_value(total_compressed_bytes, total_float_values):
    return (total_compressed_bytes * 8) / total_float_values if total_float_values else float('inf')

################## Feature Extraction ##################

def extract_entropy_features(byte_group, window_size=65536):
    entropies = []
    for start_idx in range(0, len(byte_group), window_size):
        window = byte_group[start_idx:start_idx + window_size]
        entropies.append(compute_entropy(window))
    return np.array([np.mean(entropies), np.std(entropies), np.max(entropies), np.min(entropies)])

def extract_entropy(byte_group): return np.array([compute_entropy(byte_group)])
def extract_entropy_mean(byte_group): return np.array([extract_entropy_features(byte_group)[0]])
def extract_entropy_std(byte_group): return np.array([extract_entropy_features(byte_group)[1]])
def extract_entropy_max(byte_group): return np.array([extract_entropy_features(byte_group)[2]])
def extract_entropy_min(byte_group): return np.array([extract_entropy_features(byte_group)[3]])

def extract_frequency(byte_group):
    freq_counter = Counter(byte_group)
    byte_freqs = np.array([freq_counter.get(i, 0) / len(byte_group) for i in range(256)])
    return np.array([np.std(byte_freqs)])

def extract_all_features(byte_group):
    ent_features = extract_entropy_features(byte_group)
    freq_feature = extract_frequency(byte_group)
    return np.concatenate([ent_features, freq_feature])

################## Clustering ##################

def compute_gap_statistic(feature_matrix, labels_k, k_val, n_refs=10):
    actual_disp = np.sum([np.mean(cdist(feature_matrix[labels_k == c],
                                        np.mean(feature_matrix[labels_k == c], axis=0, keepdims=True)))
                          for c in np.unique(labels_k)])
    random_disps = []
    for _ in range(n_refs):
        random_ref = np.random.uniform(np.min(feature_matrix, axis=0),
                                       np.max(feature_matrix, axis=0),
                                       feature_matrix.shape)
        random_kmeans = KMeans(n_clusters=k_val, n_init=10, random_state=42)
        random_labels = random_kmeans.fit_predict(random_ref)
        ref_disp = np.sum([np.mean(cdist(random_ref[random_labels == c],
                                         np.mean(random_ref[random_labels == c], axis=0, keepdims=True)))
                           for c in np.unique(random_labels)])
        random_disps.append(ref_disp)
    gap_value = np.log(np.mean(random_disps)) - np.log(actual_disp)
    return gap_value

def build_comp_list_from_clusters(byte_groups, labels):
    from collections import defaultdict
    cluster_dict = defaultdict(list)
    for i, lab in enumerate(labels):
        cluster_dict[lab].append(i)
    comp_list = []
    for lab in sorted(cluster_dict.keys()):
        indices_in_cluster = cluster_dict[lab]
        if not indices_in_cluster:
            continue
        min_length = min(len(byte_groups[i]) for i in indices_in_cluster)
        arr2d = np.zeros((len(indices_in_cluster), min_length), dtype=np.uint8)
        for row_idx, grp_i in enumerate(indices_in_cluster):
            arr2d[row_idx] = byte_groups[grp_i][:min_length]
        comp_list.append(arr2d)
    return comp_list

def compress_data1(data_set_list, compress_method, order='F'):
    compressed_data = []
    total_size = 0
    total_values = 0
    for cmp in data_set_list:
        bytes_ = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.uint8).tobytes()
        comp_size = compress_method(bytes_)
        compressed_data.append(comp_size)
        total_size += comp_size
        total_values += cmp.size
    return compressed_data, total_size, total_values
def _compressed_size(out):
    # normalize compressor output to an integer byte length
    if isinstance(out, int):
        return out
    if isinstance(out, (bytes, bytearray, memoryview)):
        return len(out)
    if isinstance(out, tuple):
        for x in out:
            if isinstance(x, (bytes, bytearray, memoryview)):
                return len(x)
            if isinstance(x, int):
                return x
    if isinstance(out, dict):
        if 'data' in out and isinstance(out['data'], (bytes, bytearray, memoryview)):
            return len(out['data'])
        if 'size' in out and isinstance(out['size'], int):
            return out['size']
    raise TypeError(f"Unsupported compressor return type: {type(out)} -> {out!r}")

def compress_data(data_set_list, compress_method, order='F'):
    compressed_sizes = []
    total_size = 0
    total_values = 0
    for cmp in data_set_list:
        # bytes for this 2D block in the requested memory order
        payload = cmp.flatten(order).tobytes()   # no need for np.frombuffer round-trip
        out = compress_method(payload)           # may be bytes/int/tuple/dict
        sz = _compressed_size(out)               # normalize to int
        compressed_sizes.append(sz)
        total_size += sz
        total_values += cmp.size                 # cmp.size is already an int
    return compressed_sizes, total_size, total_values

################## NEW: Loader that supports .bin and .tsv ##################

def load_numeric_series(fpath):
    """
    Returns: np.ndarray of float64 values from the file.
    - .bin: read raw float64
    - .tsv: use the SECOND column (index 1), robust to header/mixed types
    """
    ext = os.path.splitext(fpath)[1].lower()
    if ext == ".bin":
        # original behavior
        return np.fromfile(fpath, dtype=np.float64)

    if ext == ".tsv":
        # Try with header; if that fails, read no-header.
        try:
            df = pd.read_csv(fpath, sep='\t', engine='python')
        except Exception:
            df = pd.read_csv(fpath, sep='\t', header=None, engine='python')

        if df.shape[1] < 2:
            raise ValueError(f"{os.path.basename(fpath)} has fewer than 2 columns.")

        # Always take the second column by position
        col = df.iloc[:, 1]

        # Coerce to numeric; drop non-numeric rows
        col = pd.to_numeric(col, errors='coerce').dropna()

        if col.empty:
            raise ValueError(f"Second column in {os.path.basename(fpath)} is empty or non-numeric.")

        return col.to_numpy(dtype=np.float64)

    raise ValueError(f"Unsupported file extension for {fpath}. Expected .bin or .tsv")

################## Main Analysis ##################

def run_analysis(folder_path):
    results_records = []

    comp_tools = {
        "zstd": zstd_comp,
        # add more when needed: "zlib": zlib_comp, "bz2": bz2_comp, "fastlz": fastlz_compress
    }

    feature_scenarios = {
        "Entropy": extract_entropy,
        "Entropy_Mean": extract_entropy_mean,
        "Entropy_Std": extract_entropy_std,
        "Entropy_Max": extract_entropy_max,
        "Entropy_Min": extract_entropy_min,
        "Frequency": extract_frequency,
        "All_Features": extract_all_features
    }

    # Support both .bin and .tsv
    all_files = [f for f in os.listdir(folder_path)
                 if f.lower().endswith(('.bin', '.tsv'))]
    if not all_files:
        print("No .bin or .tsv files found in", folder_path)
        return

    for fname in all_files:
        dataset_name = os.path.splitext(fname)[0]
        fpath = os.path.join(folder_path, fname)
        print(f"Processing: {dataset_name}")

        try:
            numeric_vals = load_numeric_series(fpath)
        except Exception as e:
            print("Failed to load", fname, e)
            continue

        # Convert to bytes and split into 8 interleaved byte-planes (LSB..MSB per float64)
        flattened = numeric_vals.flatten().tobytes()
        arr = np.frombuffer(flattened, dtype=np.uint8)

        # 8 byte-planes
        byte_groups = [arr[i::8] for i in range(8)]
        # "Whole" case as a single 2D block with one row
        entire_arr_2d = [arr.reshape(1, -1)]

        for scenario_name, extractor in feature_scenarios.items():
            feature_matrix = np.array([extractor(grp) for grp in byte_groups])
            if feature_matrix.shape[0] < 2:
                continue

            linked = linkage(feature_matrix, method='complete')
            max_k = min(8, feature_matrix.shape[0])
            for k_val in range(2, max_k + 1):
                labels_k = fcluster(linked, k_val, criterion='maxclust')

                try:
                    sil_val = silhouette_score(feature_matrix, labels_k)
                    db_score = davies_bouldin_score(feature_matrix, labels_k)
                    ch_score = calinski_harabasz_score(feature_matrix, labels_k)
                    gap_stat = compute_gap_statistic(feature_matrix, labels_k, k_val)
                except Exception:
                    sil_val, db_score, ch_score, gap_stat = -1, -1, -1, -1

                cluster_str = "|".join([
                    f"({','.join(str(x) for x in np.where(labels_k == c)[0] + 1)})"
                    for c in sorted(set(labels_k))
                ])

                comp_list = build_comp_list_from_clusters(byte_groups, labels_k)
                total_float_values = numeric_vals.size

                for ctool_name, ctool_func in comp_tools.items():
                    # Whole-array compression
                    _, full_size, _ = compress_data(entire_arr_2d, ctool_func)
                    std_ratio = ratio_or_inf(len(arr), full_size)
                    standard_bpv = bits_per_value(full_size, total_float_values)

                    # Decomposed (column-major)
                    _, dec_size, _ = compress_data(comp_list, ctool_func, order='F')
                    dec_ratio = ratio_or_inf(len(arr), dec_size)
                    decomposed_bpv_col = bits_per_value(dec_size, total_float_values)

                    # Decomposed (row-major)
                    _, dec_size_row, _ = compress_data(comp_list, ctool_func, order='C')
                    dec_ratio_row = ratio_or_inf(len(arr), dec_size_row)
                    decomposed_bpv_row = bits_per_value(dec_size_row, total_float_values)

                    results_records.append({
                        "Dataset": dataset_name,
                        "FeatureScenario": scenario_name,
                        "k": k_val,
                        "Silhouette": sil_val,
                        "DaviesBouldin": db_score,
                        "CalinskiHarabasz": ch_score,
                        "GapStatistic": gap_stat,
                        "ClusterConfig": cluster_str,
                        "CompressionTool": ctool_name,
                        "TotalFloatValues": total_float_values,
                        "StandardSize(B)": full_size,
                        "StandardRatio": std_ratio,
                        "StandardBPV": standard_bpv,
                        "DecomposedSize(B)_ColOrder": dec_size,
                        "DecomposedRatio_ColOrder": dec_ratio,
                        "DecomposedBPV_ColOrder": decomposed_bpv_col,
                        "DecomposedSize(B)_RowOrder": dec_size_row,
                        "DecomposedRatio_RowOrder": dec_ratio_row,
                        "DecomposedBPV_RowOrder": decomposed_bpv_row,
                    })

    df_results = pd.DataFrame(results_records)
    out_csv = os.path.join(folder_path, "clustering_compression_results-all.csv")
    df_results.to_csv(out_csv, index=False)
    print(f"✅ Results saved to: {out_csv}")

################## Entry Point ##################

if __name__ == "__main__":
    folder_path = "/home/jamalids/Downloads/tsv/corrected"
    run_analysis(folder_path)
