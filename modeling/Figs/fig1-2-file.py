#
# import pandas as pd
# import ast
# import os
#
# file_path = r"C:\Users\jamalids\Downloads\fig1\jw_mirimage_f32_decomposition_stats.csv"
#
#
# # Sanity check: does the file exist?
# if not os.path.exists(file_path):
#     raise FileNotFoundError(f"Could not find decomposition file at {file_path!r}")
#
# # Function to generate all set partitions
# def generate_partitions(elements):
#     if len(elements) == 0:
#         return [[]]
#     first, rest = elements[0], elements[1:]
#     partitions = []
#     for smaller in generate_partitions(rest):
#         # Add first to each existing subset
#         for i in range(len(smaller)):
#             new_part = smaller[:i] + [[first] + smaller[i]] + smaller[i+1:]
#             partitions.append(new_part)
#         # Or as its own subset
#         partitions.append([[first]] + smaller)
#     return partitions
#
# # Normalize a partition to tuple-of-tuples
# def normalize(part):
#     sorted_subsets = sorted((tuple(sorted(s)) for s in part), key=lambda x: (len(x), x))
#     return tuple(sorted_subsets)
#
# # 1) Generate and normalize all partitions for [0,1,2,3]
# raw_parts = generate_partitions([0, 1, 2, 3])
# norm_partitions = {normalize(p) for p in raw_parts}
#
# # 2) Load the CSV
# df = pd.read_csv(file_path)
#
# # 3) Parse and normalize the 'decomposition' column
# def parse_decomposition(s):
#     tup = ast.literal_eval(s)
#     return normalize([list(sub) for sub in tup])
#
# df['parsed_decomp'] = df['decomposition'].apply(parse_decomposition)
#
# # 4) Filter rows matching the generated partitions
# filtered_df = df[df['parsed_decomp'].isin(norm_partitions)].reset_index(drop=True)
#
# # 5) Collapse to one row per unique partition (15 total)
# unique_filtered = filtered_df.drop_duplicates(subset='parsed_decomp').reset_index(drop=True)
#
# # 6) Display results
# print(f"Total rows before filtering: {len(df)}")
# print(f"Rows matching any of the 15 partitions: {len(filtered_df)}")
# print(f"Unique partitions after collapsing duplicates: {len(unique_filtered)} (should be 15)")
#
#
#
# unique_filtered.to_csv(r"C:\Users\jamalids\Downloads\fig1\jw_mirimage_filterd.csv")
import os
import math
import ast
import numpy as np
import pandas as pd
from collections import Counter
from itertools import combinations
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import pdist, squareform
from scipy.special import rel_entr
from sklearn.metrics import davies_bouldin_score

# Your compression methods
from modeling.compression_tools import (
    fastlz_compress, huffman_compress, zstd_comp,
    zlib_comp, bz2_comp, snappy_comp
)

# ────────────────────────────── Helpers ────────────────────────────── #

def compute_entropy(arr):
    freq, total = Counter(arr), len(arr)
    return -sum((cnt/total)*math.log2(cnt/total) for cnt in freq.values() if cnt>0)

def compute_kth_entropy(arr, k=2):
    if len(arr) < k: return 0.0
    grams = [tuple(arr[i:i+k]) for i in range(len(arr)-k+1)]
    freq, total = Counter(grams), len(grams)
    return -sum((cnt/total)*math.log2(cnt/total) for cnt in freq.values())

def compute_joint_entropy(groups):
    pairs = list(zip(*groups))
    freq, total = Counter(pairs), len(pairs)
    return -sum((cnt/total)*math.log2(cnt/total) for cnt in freq.values())

def delta_k_entropy(global_stream, cluster_streams, k=2):
    H_gl = compute_kth_entropy(global_stream, k)
    total = len(global_stream)
    Hw = sum(len(c)*compute_kth_entropy(c, k) for c in cluster_streams)/total
    return H_gl - Hw

def delta_H0(global_stream, cluster_streams):
    H0_gl = compute_entropy(global_stream)
    total = len(global_stream)
    H0w   = sum(len(c)*compute_entropy(c) for c in cluster_streams)/total
    return H0_gl - H0w

def ratio(orig_size, comp_bytes):
    return orig_size / len(comp_bytes) if len(comp_bytes)>0 else float('inf')

def interleave_bytes(arrs):
    maxlen = max(len(a) for a in arrs)
    out = bytearray()
    for i in range(maxlen):
        for a in arrs:
            if i < len(a): out.append(int(a[i]))
    return bytes(out)

def transform_data(data_list, order='C'):
    arrays = [np.frombuffer(d.flatten(order).tobytes(), dtype=np.uint8) for d in data_list]
    return np.concatenate(arrays, axis=0)

def generate_partitions(elements):
    if not elements:
        return [[]]
    first, rest = elements[0], elements[1:]
    parts = []
    for sp in generate_partitions(rest):
        for i in range(len(sp)):
            parts.append(sp[:i] + [[first]+sp[i]] + sp[i+1:])
        parts.append([[first]] + sp)
    return parts

def normalize_partition(part):
    return tuple(sorted(tuple(sorted(g)) for g in part))

# ───────────────────────── Synthetic‐Data Pipeline ───────────────────────── #

def test_synthetic_all_modes(
    SIZE=65536, ENT=[3,1,6,5],
    compress_method=None, comp_name="FastLZ"
):
    if compress_method is None:
        compress_method = fastlz_compress
        comp_name = "FastLZ"

    # generate 4‐byte streams
    comps = [np.random.choice(2**e, size=SIZE, p=None).astype(np.uint8) for e in ENT]
    packed = np.zeros(SIZE*4, dtype=np.uint8)
    for i in range(SIZE):
        packed[4*i:4*i+4] = [c[i] for c in comps]
    orig_size = len(packed)

    # features for HClust configs
    feats = np.vstack([
        np.array([compute_entropy(c), compute_kth_entropy(c,2)])
        for c in comps
    ])
    linked = linkage(feats, method='complete')
    hclust_norms = set(
        normalize_partition({lab: [i for i,l in enumerate(fcluster(linked, k, criterion='maxclust')) if l==lab]
            for lab in set(fcluster(linked, k, criterion='maxclust'))}.values())
        for k in range(1,5)
    )

    records = []
    for part in generate_partitions([0,1,2,3]):
        norm = normalize_partition(part)
        cfg_label = "|".join(f"({','.join(map(str,g))})" for g in part)
        label_type = "HClust" if norm in hclust_norms else "Non-HClust"

        # compress standard
        r_std = ratio(orig_size, compress_method(packed.tobytes()))

        # per‐group decomposed
        dec_C, dec_F, all_C, all_F = [], [], [], []
        for grp in part:
            arr2d = np.stack([comps[i] for i in grp], axis=1)
            cC = transform_data([arr2d], order='C')
            cF = transform_data([arr2d], order='F')
            dec_C.append(len(compress_method(cC)))
            dec_F.append(len(compress_method(cF)))
            all_C.append(cC); all_F.append(cF)
        r_dec_C = orig_size/sum(dec_C)
        r_dec_F = orig_size/sum(dec_F)
        r_re_C  = ratio(orig_size, compress_method(b"".join(all_C)))
        r_re_F  = ratio(orig_size, compress_method(b"".join(all_F)))

        # entropy metrics
        streams = [np.frombuffer(s, dtype=np.uint8) for s in all_C]
        HC1 = [compute_entropy(s) for s in streams]
        HC2 = [compute_kth_entropy(s,2) for s in streams]
        jh  = compute_joint_entropy(streams)
        mi  = max(sum(compute_entropy(s) for s in streams)-jh,0)
        dm  = delta_k_entropy(packed, streams,2)
        d0  = delta_H0(packed, streams)

        # DB & Dunn
        labels = np.zeros(len(feats),int)
        for cid, grp in enumerate(part):
            labels[grp] = cid
        db = davies_bouldin_score(feats, labels) if 1<len(part)<4 else np.nan
        D  = squareform(pdist(feats))
        # Dunn index:
        intra, inter = 0, np.inf
        for i in set(labels):
            idx = np.where(labels==i)[0]
            intra = max(intra, D[np.ix_(idx,idx)].max() if len(idx)>1 else 0)
            for j in set(labels):
                if i<j:
                    i_idx, j_idx = np.where(labels==i)[0], np.where(labels==j)[0]
                    inter = min(inter, D[np.ix_(i_idx,j_idx)].min())
        dunn = np.inf if intra==0 else inter/intra

        records.append({
            "CompressionTool": comp_name,
            "ClusterConfig": cfg_label,
            "ConfigType": label_type,
            "StandardRatio": r_std,
            "DecomposedRatio_Row_C": r_dec_C,
            "DecomposedRatio_Row_F": r_dec_F,
            "ReorderedRatio_Row_C": r_re_C,
            "ReorderedRatio_Row_F": r_re_F,
            "JointEntropy": jh,
            "MutualInfo": mi,
            "DeltaMatchEntropy": dm,
            "DeltaH0": d0,
            "DaviesBouldin": db,
            "Dunn": dunn
        })

    df = pd.DataFrame(records)
    # pick best Δ‐metric
    key = "DeltaMatchEntropy" if comp_name.lower() in {"fastlz","lz4","snappy"} else "DeltaH0"
    df["SeparationScore_final"] = df[key]
    out = f"synthetic_all_partitions_{comp_name}.csv"
    df.to_csv(out, index=False)
    print(f"Written {out}")
    return df

# ───────────────────────────── Real‐Data Pipeline ────────────────────────── #

def split_bytes_into_components(barr, comp_sizes):
    arr = np.frombuffer(barr, dtype=np.uint8)
    stride = sum(comp_sizes)
    comps = []
    for i,size in enumerate(comp_sizes):
        comps.append(arr[i:len(arr):stride])
    return comps
def process_real_tsvs(folder_path, comp_method, comp_name, comp_sizes=[1,1,1,1], window_size=4096):
    if not os.path.isdir(folder_path):
        print(f"Error: folder '{folder_path}' does not exist.")
        return
    tsvs = [f for f in os.listdir(folder_path) if f.lower().endswith('.tsv')]
    if not tsvs:
        print(f"No .tsv files in '{folder_path}'.")
        return

    for tsv in tsvs:
        df = pd.read_csv(os.path.join(folder_path, tsv), sep='\t', header=None)
        name = os.path.splitext(tsv)[0]

        # Load first column as ID, rest as data; flatten in Fortran order
        arr2d = df.iloc[:, 1:].to_numpy().astype(np.float32)
        data   = arr2d.flatten(order='F').tobytes()

        comps     = split_bytes_into_components(data, comp_sizes)
        orig_size = len(data)

        records = []
        for part in generate_partitions(list(range(len(comps)))):
            label = "|".join(f"({','.join(map(str, grp))})" for grp in part)
            r_std = ratio(orig_size, comp_method(data))

            # Decomposed & reordered
            decs, alls = [], []
            for grp in part:
                grp_arr = np.stack([comps[i] for i in grp], axis=1)
                C = transform_data([grp_arr], order='C')
                decs.append(len(comp_method(C)))
                alls.append(C)
            r_dec = orig_size / sum(decs)
            r_re  = ratio(orig_size, comp_method(b"".join(alls)))

            # Build raw byte‐streams per cluster
            streams = [np.frombuffer(s, dtype=np.uint8) for s in alls]

            # Entropy‐based metrics
            jh = compute_joint_entropy(streams)
            mi = max(sum(compute_entropy(s) for s in streams) - jh, 0)
            dm = delta_k_entropy(np.frombuffer(data, dtype=np.uint8), streams, k=2)
            d0 = delta_H0(np.frombuffer(data, dtype=np.uint8), streams)

            # ——— New: windowed entropy stats ———
            cluster_means, cluster_stds = [], []
            for s in streams:
                wins = [compute_entropy(s[i:i+window_size])
                        for i in range(0, len(s), window_size)]
                cluster_means.append(np.mean(wins))
                cluster_stds.append(np.std(wins))
            WithinEntropySTD  = float(np.mean(cluster_stds))
            BetweenEntropySTD = float(np.std(cluster_means))

            records.append({
                "Dataset":            name,
                "CompressionTool":    comp_name,
                "ClusterConfig":      label,
                "StandardRatio":      r_std,
                "DecomposedRatio":    r_dec,
                "ReorderedRatio":     r_re,
                "JointEntropy":       jh,
                "MutualInfo":         mi,
                "DeltaMatchEntropy":  dm,
                "DeltaH0":            d0,
                "WithinEntropySTD":   WithinEntropySTD,
                "BetweenEntropySTD":  BetweenEntropySTD
            })

        out = rf"C:\Users\jamalids\Downloads\{name}_{comp_name}_real.csv"
        pd.DataFrame(records).to_csv(out, index=False)
        print(f"Written {out}")
#──────────────────────────────────── Main ────────────────────────────────────── #

if __name__=="__main__":
    # Synthetic for a few codecs:
    # df_fastlz = test_synthetic_all_modes()
    # df_zstd   = test_synthetic_all_modes(compress_method=zstd_comp,  comp_name="Zstd")
    # df_huff   = test_synthetic_all_modes(compress_method=huffman_compress, comp_name="Huffman")

    # Real .tsv folder (adjust path):
    real_folder = r"C:\Users\jamalids\Downloads\dataset\OBS\test"
    for method,name in [
        # (fastlz_compress, "FastLZ"),
        (zstd_comp,        "Zstd"),
        # (huffman_compress, "Huffman")
    ]:
        process_real_tsvs(real_folder, method, name)

    print("All CSVs written. No plots generated.")
