import sys
import os
import numpy as np
import itertools
import pandas as pd

from utils import (
    tuple_to_string, compute_entropy, list_to_string,
    find_max_consecutive_similar_values
)

try:
    import openzl.ext as zl
    _HAS_OPENZL = True
except Exception:
    zl = None
    _HAS_OPENZL = False


# ============================================================
# OpenZL compressors
# ============================================================

class _OpenZLSerialCompress:
    """OpenZL: Serial -> graphs.Compress()"""
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        graph = zl.graphs.Compress()(self._comp)
        self._comp.select_starting_graph(graph)

    def __call__(self, np_bytes: np.ndarray) -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")
        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLSerialZstd:
    """OpenZL: Serial -> graphs.Zstd()"""
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        graph = zl.graphs.Zstd()(self._comp)
        self._comp.select_starting_graph(graph)

    def __call__(self, np_bytes: np.ndarray) -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")
        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLFloatDeconstruct:
    """
    OpenZL: Numeric(float32/float64) -> Float{32,64}Deconstruct(sign_frac=Compress, exponent=Compress)

    IMPORTANT:
    Your decomposition pipeline produces byte chunks; some of those chunks are not divisible by m.
    In that case we fall back to Serial->Compress so the sweep does not crash.
    """
    def __init__(self, m: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        if m not in (4, 8):
            raise ValueError("FloatDeconstruct only valid for m=4 or m=8")
        self.m = m

        self._comp = zl.Compressor()
        if m == 4:
            graph = zl.nodes.Float32Deconstruct()(
                self._comp,
                sign_frac=zl.graphs.Compress(),
                exponent=zl.graphs.Compress(),
            )
        else:
            graph = zl.nodes.Float64Deconstruct()(
                self._comp,
                sign_frac=zl.graphs.Compress(),
                exponent=zl.graphs.Compress(),
            )
        self._comp.select_starting_graph(graph)

        self._fallback = zl.Compressor()
        g2 = zl.graphs.Compress()(self._fallback)
        self._fallback.select_starting_graph(g2)

    def __call__(self, np_bytes: np.ndarray) -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        u8 = np_bytes.view(np.uint8)

        if u8.nbytes % self.m != 0:
            b = np_bytes.tobytes(order="C")
            cctx = zl.CCtx()
            cctx.ref_compressor(self._fallback)
            cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
            return cctx.compress([zl.Input(zl.Type.Serial, b)])

        if self.m == 4:
            x = u8.view(np.float32)
        else:
            x = u8.view(np.float64)

        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Numeric, x)])


class _OpenZLNumericOnly:
    """
    ONLY Numeric:
    takes the real numeric array (float16/float32/float64) directly and uses zl.Type.Numeric.
    This bypasses your byte wrapper entirely.
    """
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        g = zl.graphs.Compress()(self._comp)
        self._comp.select_starting_graph(g)

    def __call__(self, x: np.ndarray) -> bytes:
        if not isinstance(x, np.ndarray):
            raise TypeError("OpenZL numeric-only expects a NumPy array")
        if x.dtype not in (np.float16, np.float32, np.float64):
            raise TypeError(f"Numeric-only expects float16/float32/float64, got {x.dtype}")

        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Numeric, x)])


class _OpenZLSerialToStruct:
    """Serial -> struct(k) -> Compress"""
    def __init__(self, k: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        if k < 1:
            raise ValueError("struct size must be >= 1")
        self.k = k
        self._comp = zl.Compressor()
        graph = zl.nodes.ConvertSerialToStruct(struct_size_bytes=k)(
            self._comp,
            zl.graphs.Compress(),
        )
        self._comp.select_starting_graph(graph)

    def __call__(self, np_bytes: np.ndarray) -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")
        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLPackedStruct:
    """
    Pack all decomposed groups back into ONE record per element (total K bytes),
    then interpret the stream as struct(K).
    """
    def __init__(self, K: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        if K < 1:
            raise ValueError("K must be >= 1")
        self.K = K
        self._comp = zl.Compressor()
        graph = zl.nodes.ConvertSerialToStruct(struct_size_bytes=K)(
            self._comp,
            zl.graphs.Compress(),
        )
        self._comp.select_starting_graph(graph)

    def __call__(self, np_bytes: np.ndarray) -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")
        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


# -------------------------------------------------------------------------
compConfigMap = {
    "acs_wht_f32": [[[1, 2], [3], [4]]],
    "g24_78_usb2_f32": [[[1, 2, 3], [4]]],
    "jw_mirimage_f32": [[[1, 2, 3], [4]]],
    "spitzer_irac_f32": [[[1, 2], [3], [4]]],
    "turbulence_f32": [[[1, 2], [3], [4]], [[1, 2, 3], [4]]],
    "wave_f32": [[[1, 2], [3], [4]], [[1, 2, 3], [4]]],
    "hdr_night_f32": [
        [[1, 4], [2], [3]],
    ],
    "ts_gas_f32": [[[1], [2, 3], [4]], [[1, 4], [2], [3]]],
    "solar_wind_f32": [[[1], [2, 3], [4]]],
    "tpch_lineitem_f32": [[[1, 2, 3], [4]]],
    "tpcds_web_f32": [[[1, 2, 3], [4]]],
    "tpcds_store_f32": [[[1, 2, 3], [4]]],
    "tpcds_catalog_f32": [[[1, 2, 3], [4]]],
    "citytemp_f32": [[[1, 2], [3], [4]]],
    "hst_wfc3_ir_f32": [[[1, 2], [3], [4]]],
    "hst_wfc3_uvis_f32": [[[1, 2], [3], [4]]],
    "rsim_f32": [[[1, 2], [3], [4]]],
    "astro_mhd_f64": [[[1, 2, 3, 4, 5, 6], [7], [8]]],
    "astro_pt_f64": [[[1, 2, 3, 4, 5, 6], [7], [8]]],
    "jane_street_f64": [[[1, 2, 3, 4, 5, 6], [7], [8]]],
    "msg_bt_f64": [[[1, 2, 3, 4, 5], [6], [7], [8]]],
    "num_brain_f64": [[[3, 2, 4, 5, 1, 6], [7], [8]]],
    "num_control_f64": [[[1, 2, 3, 4, 5, 6], [7], [8]]],
    "nyc_taxi2015_f64": [[[7, 4, 6], [5], [3, 2, 1, 8]]],
    "phone_gyro_f64": [[[4, 6], [8], [3, 2, 1, 7], [5]]],
    "tpch_order_f64": [[[1, 2, 3, 4], [7], [6, 5], [8]]],
    "tpcxbb_store_f64": [[[4, 2, 3], [1], [5], [7], [6], [8]]],
    "tpcxbb_web_f64": [[[4, 2, 3], [1], [5], [7], [6], [8]]],
    "wesad_chest_f64": [[[7, 5, 6], [8, 4, 1, 3, 2]]],
    "default": [[[1], [2], [3], [4]]],
}

def possible_sum(m):
    possible_sets = []
    for i in range(1, m + 1):
        if i == m:
            possible_sets.append([i])
        else:
            for j in possible_sum(m - i):
                possible_sets.append([i] + j)
    return possible_sets

def merge_order_with_decomposition(order, decomposition):
    cur_len = 0
    merged_order = set()
    for i in range(len(decomposition)):
        comp_len = decomposition[i]
        cur_comp = order[cur_len:cur_len + comp_len]
        merged_order.add(cur_comp)
        cur_len += comp_len
    return merged_order

def find_all_combinations(all_possible_consecutive_comp, m, contiguous=True):
    byte_loc = np.arange(0, m)
    if contiguous:
        all_permutations = [tuple(range(0, m))]
    else:
        all_permutations = list(itertools.permutations(byte_loc))
    all_decomposition = []
    for composition in all_possible_consecutive_comp:
        for permutation in all_permutations:
            cur_comp = merge_order_with_decomposition(permutation, composition)
            all_decomposition.append(cur_comp)
    all_perm_length = len(all_decomposition)
    all_decomposition = list(set([tuple(x) for x in all_decomposition]))
    return all_decomposition, all_perm_length

def compress_data(data_set_list, compress_method, order='F'):
    compressed_data, compressed_size = [], 0
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        compressed_comp = compress_method(data_set_bytes)
        compressed_data.append(compressed_comp)
        compressed_size += len(compressed_comp)
    return compressed_data, compressed_size

def compress_data_numeric(data_set_list, compress_method):
    compressed_size = 0
    for x in data_set_list:
        compressed_size += len(compress_method(x))
    return compressed_size

def transform_data(data_set_list, order='C'):
    data_out = []
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        data_out.append(data_set_bytes)
    data_out = np.concatenate(data_out, axis=0)
    return data_out

def test_decomposition(data_set, dataset_name, comp_tool_dict={}, given_decomp=None,
                       m=4, chuck_no=-1, contig_order=True, out_log_dir='/home/jamalids/Documents/1'):
    type_byte = np.uint8
    if not given_decomp:
        all_possible = possible_sum(m)
        all_4, len_4 = find_all_combinations(all_possible, m, contig_order)
    else:
        all_4, len_4 = given_decomp, len(given_decomp)

    data_set_bytes = data_set.view(type_byte)
    len_bytes = len(data_set_bytes)

    comps = np.zeros((m, len(data_set)), dtype=type_byte)
    for i in range(m):
        comps[i] = data_set_bytes[i:len_bytes:m]

    numeric_fallback = comp_tool_dict.get("openzl_serial", None)

    # caches
    struct_cache = {}          # group_len -> Serial->Struct(group_len)->Compress
    packed_struct_cache = {}   # K -> Packed struct(K)

    def get_struct_tool(group_len: int):
        if group_len not in struct_cache:
            struct_cache[group_len] = _OpenZLSerialToStruct(group_len)
        return struct_cache[group_len]

    def get_packed_struct_tool(K: int):
        if K not in packed_struct_cache:
            packed_struct_cache[K] = _OpenZLPackedStruct(K)
        return packed_struct_cache[K]

    def ratio(orig, comp):
        return float('inf') if comp == 0 else orig / comp

    stat_array = []
    for idx, decomp in enumerate(all_4):
        stats = {
            'dataset name': dataset_name,
            'original size': len_bytes,
            'type width': m,
            'Dimension': len(data_set),
            'decomposition': tuple_to_string(decomp),
            'chunk no': chuck_no
        }

        comp_list = []
        group_lens = []
        for group_tuple in decomp:
            group_len = len(group_tuple)
            group_lens.append(group_len)
            cur_comp_data = np.zeros((group_len, len(data_set)), dtype=type_byte)
            for idx2, byte_idx in enumerate(group_tuple):
                cur_comp_data[idx2] = comps[byte_idx]
            comp_list.append(cur_comp_data)

        # makes "struct" visible in CSV
        stats["struct_groups_schema"] = "[" + ",".join([f"struct{gl}" for gl in group_lens]) + "]"
        stats["packed_struct_schema"] = "[" + ",".join([f"field{gl}B" for gl in group_lens]) + f"] -> struct{sum(group_lens)}"

        # -----------------------------
        # existing tools (unchanged)
        # -----------------------------
        for comp_name, comp_tool in comp_tool_dict.items():
            if comp_name == "openzl_numeric_only":
                full_comp_size = compress_data_numeric([data_set], comp_tool)
            else:
                _, full_comp_size = compress_data([data_set], comp_tool)

            if comp_name == "openzl_numeric_only":
                if numeric_fallback is None:
                    raise RuntimeError("openzl_numeric_only needs openzl_serial as fallback for decomposed chunks")
                _, decomp_col = compress_data(comp_list, numeric_fallback, order='F')
                _, decomp_row = compress_data(comp_list, numeric_fallback, order='C')
            else:
                _, decomp_col = compress_data(comp_list, comp_tool, order='F')
                _, decomp_row = compress_data(comp_list, comp_tool, order='C')

            stats[f'standard {comp_name} ratio'] = ratio(len_bytes, full_comp_size)
            stats[f'decomposed {comp_name} col-order ratio'] = ratio(len_bytes, decomp_col)
            stats[f'decomposed {comp_name} row-order ratio'] = ratio(len_bytes, decomp_row)

        # -----------------------------
        # option 1 (previous): per-group struct(k), sum sizes
        # -----------------------------
        struct_sum_col = 0
        struct_sum_row = 0
        for chunk in comp_list:
            gl = int(chunk.shape[0])
            tool = get_struct_tool(gl)
            _, s_col = compress_data([chunk], tool, order='F')
            _, s_row = compress_data([chunk], tool, order='C')
            struct_sum_col += s_col
            struct_sum_row += s_row

        stats["decomposed openzl_struct_groups col-order ratio"] = ratio(len_bytes, struct_sum_col)
        stats["decomposed openzl_struct_groups row-order ratio"] = ratio(len_bytes, struct_sum_row)

        # -----------------------------
        # option 2 (new): pack into ONE struct(K)
        # -----------------------------
        K = int(sum(group_lens))
        packed = np.zeros((K, len(data_set)), dtype=type_byte)
        off = 0
        for chunk in comp_list:
            gl = int(chunk.shape[0])
            packed[off:off + gl, :] = chunk
            off += gl

        packed_tool = get_packed_struct_tool(K)
        _, packed_col = compress_data([packed], packed_tool, order="F")  # record-major, meaningful
        _, packed_row = compress_data([packed], packed_tool, order="C")  # valid, but byte-plane

        stats["decomposed openzl_struct_packed col-order ratio"] = ratio(len_bytes, packed_col)
        stats["decomposed openzl_struct_packed row-order ratio"] = ratio(len_bytes, packed_row)

        stat_array.append(stats)

        if out_log_dir != '' and (((idx + 1) % 20 == 0) or ((idx + 1) == len_4)):
            stats_df = pd.DataFrame(stat_array)
            stats_df.to_csv(f'{out_log_dir}/{dataset_name}_decomposition_stats.csv', index=False)

    return stat_array


def main():
    dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/openzl-test"
    #dataset_folder ="/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/final"
    m = 4
    chunk_size = -1
    contig_order = False

    if not os.path.isdir(dataset_folder):
        print(f"Error: {dataset_folder} is not a valid directory.")
        return

    for file_name in sorted(os.listdir(dataset_folder)):
        dataset_path = os.path.join(dataset_folder, file_name)
        if not os.path.isfile(dataset_path) or not dataset_path.endswith(".tsv"):
            continue

        dataset_name = os.path.splitext(file_name)[0]
        print("Processing Dataset:", dataset_name)

        data_df = pd.read_csv(dataset_path, sep='\t')

        if m == 2:
            sliced_data = data_df.values[:, 1].astype(np.float16)
        elif m == 4:
            sliced_data = data_df.values[:, 1].astype(np.float32)
        else:
            sliced_data = data_df.values[:, 1].astype(np.float64)

        dataset_configs = compConfigMap.get(dataset_name, compConfigMap["default"])

        converted_decomps = []
        for grouping in dataset_configs:
            zero_based_groups = []
            for group in grouping:
                zero_based_groups.append(tuple(g - 1 for g in group))
            converted_decomps.append(tuple(zero_based_groups))

        comp_tool_dict = {}

        if _HAS_OPENZL:
            comp_tool_dict['openzl_serial'] = _OpenZLSerialCompress()
            comp_tool_dict['openzl_zstd'] = _OpenZLSerialZstd()
            if m in (4, 8):
                try:
                    comp_tool_dict[f'openzl_float_deconstruct_m{m}'] = _OpenZLFloatDeconstruct(m=m)
                except Exception as e:
                    print(f"[WARN] Could not init OpenZL float deconstruct for m={m}: {e}")

            comp_tool_dict["openzl_numeric_only"] = _OpenZLNumericOnly()
        else:
            print("[WARN] OpenZL not available; skipping OpenZL")
            return

        if chunk_size == -1:
            _ = test_decomposition(
                data_set=sliced_data,
                dataset_name=dataset_name,
                m=m,
                comp_tool_dict=comp_tool_dict,
                given_decomp=converted_decomps,
                contig_order=contig_order,
                out_log_dir='/home/jamalids/Documents/2'
            )
            print(f"Done: wrote stats in /home/jamalids/Documents/2/{dataset_name}_decomposition_stats.csv")
        else:
            raise NotImplementedError("chunk_size path not updated in this snippet")

if __name__ == "__main__":
    main()
