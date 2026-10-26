# -*- coding: utf-8 -*-
"""
FULL CODE (modified) to actually SHOW which codec/transform ran:
- Enables per-call tracing on CCtx (best-effort, depends on your Python binding).
- Writes .cbor trace files to OPENZL_TRACE_DIR (if the binding exposes tracing).
- Also dumps compressor JSON (still not enough to show runtime choices inside graphs.Compress()).

Important reality:
- graphs.Compress() internal codec selection is runtime/data-dependent.
- JSON serialization often shows only start graph ("zl.compress_generic").
- The only reliable way to see exact executed DAG is trace (.cbor) + Trace Visualizer.
- This file tries to enable tracing from Python; if your binding doesn't expose it, it prints a warning.

Paths:
- traces: /home/jamalids/Documents/4/openzl_traces
- compressor json: /home/jamalids/Documents/4/openzl_graph_json
"""

import os
import itertools
import time
from pathlib import Path

import numpy as np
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
# Debug / inspection knobs
# ============================================================

OPENZL_DUMP_JSON = True
OPENZL_JSON_DIR = "/home/jamalids/Documents/4/openzl_graph_json"

OPENZL_TRACE_ON = True
OPENZL_TRACE_DIR = "/home/jamalids/Documents/4/openzl_traces"


def _ensure_dir(p: str) -> None:
    Path(p).mkdir(parents=True, exist_ok=True)


def _dump_compressor_json_once(comp: "zl.Compressor", tag: str) -> None:
    if not OPENZL_DUMP_JSON:
        return
    try:
        _ensure_dir(OPENZL_JSON_DIR)
        out_path = os.path.join(OPENZL_JSON_DIR, f"{tag}.openzl.json")
        if os.path.exists(out_path):
            return
        if hasattr(comp, "serialize_to_json"):
            js = comp.serialize_to_json()
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(js)
        else:
            print(f"[WARN] Compressor has no serialize_to_json(): {tag}")
    except Exception as e:
        print(f"[WARN] Could not dump OpenZL compressor JSON for {tag}: {e}")


def _trace_filename(dataset_name: str, tool_name: str) -> str:
    ts = time.strftime("%Y%m%d_%H%M%S")
    safe_ds = "".join(ch if ch.isalnum() or ch in ("_", "-", ".") else "_" for ch in str(dataset_name))
    safe_tool = "".join(ch if ch.isalnum() or ch in ("_", "-", ".") else "_" for ch in str(tool_name))
    return os.path.join(OPENZL_TRACE_DIR, f"{safe_ds}.{safe_tool}.{ts}.cbor")


def _enable_openzl_trace_on_cctx(cctx, trace_path: str) -> bool:
    """
    Best-effort tracing enabling for Python bindings.
    Different wheels expose different method names.
    We try a small set; if none exist, returns False.

    If True is returned:
    - Either the binding will write the trace to trace_path,
    - or it will expose trace buffers somewhere (less common).
    """
    # Variant A: writeTraces(True) + setTraceFile(path)
    if hasattr(cctx, "writeTraces"):
        try:
            cctx.writeTraces(True)
            for setter in ("setTraceFile", "set_trace_file", "setTracePath", "set_trace_path"):
                if hasattr(cctx, setter):
                    getattr(cctx, setter)(trace_path)
                    return True
            # If we can enable but not set a file, still return True; user may still get trace in default location.
            return True
        except Exception:
            pass

    # Variant B: enableTracing(True) + setTraceFile(path)
    for en in ("enableTracing", "enable_tracing", "setTracing", "set_tracing"):
        if hasattr(cctx, en):
            try:
                getattr(cctx, en)(True)
                for setter in ("setTraceFile", "set_trace_file", "setTracePath", "set_trace_path"):
                    if hasattr(cctx, setter):
                        getattr(cctx, setter)(trace_path)
                        return True
                return True
            except Exception:
                pass

    # Variant C: direct "trace_file" attribute or setter
    for setter in ("traceFile", "trace_file"):
        if hasattr(cctx, setter):
            try:
                setattr(cctx, setter, trace_path)
                return True
            except Exception:
                pass

    return False


def _maybe_enable_trace(cctx, dataset_name: str, tool_name: str) -> None:
    if not OPENZL_TRACE_ON:
        return
    _ensure_dir(OPENZL_TRACE_DIR)
    tpath = _trace_filename(dataset_name, tool_name)
    ok = _enable_openzl_trace_on_cctx(cctx, tpath)
    if ok:
        print(f"[TRACE] enabled (binding-dependent). target: {tpath}")
    else:
        print("[TRACE] CCtx tracing not exposed in this Python binding. Use zli --trace for exact DAG.")


# ============================================================
# OpenZL compressors
# ============================================================

class _OpenZLSerialCompress:
    """OpenZL: Serial -> graphs.Compress()"""
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        gid = zl.graphs.Compress()(self._comp)
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, "serial_compress")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_serial") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, tool_name)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLSerialZstd:
    """OpenZL: Serial -> graphs.Zstd()"""
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        gid = zl.graphs.Zstd()(self._comp)
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, "serial_zstd")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_zstd") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, tool_name)
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLFloatDeconstruct:
    """
    Numeric(float32/float64) -> Float{32,64}Deconstruct(sign_frac=Compress, exponent=Compress)
    Fallback: if byte-length not divisible by m, Serial -> Compress
    """
    def __init__(self, m: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        if m not in (4, 8):
            raise ValueError("FloatDeconstruct only valid for m=4 or m=8")
        self.m = int(m)

        self._comp = zl.Compressor()
        if self.m == 4:
            gid = zl.nodes.Float32Deconstruct()(
                self._comp,
                sign_frac=zl.graphs.Compress(),
                exponent=zl.graphs.Compress(),
            )
            tag = "float32_deconstruct"
        else:
            gid = zl.nodes.Float64Deconstruct()(
                self._comp,
                sign_frac=zl.graphs.Compress(),
                exponent=zl.graphs.Compress(),
            )
            tag = "float64_deconstruct"
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, tag)

        self._fallback = zl.Compressor()
        fb_gid = zl.graphs.Compress()(self._fallback)
        self._fallback.select_starting_graph(fb_gid)
        _dump_compressor_json_once(self._fallback, f"{tag}_fallback")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_float_deconstruct") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        u8 = np_bytes.view(np.uint8)

        # fallback branch
        if u8.nbytes % self.m != 0:
            b = np_bytes.tobytes(order="C")
            cctx = zl.CCtx()
            cctx.ref_compressor(self._fallback)
            cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
            _maybe_enable_trace(cctx, dataset_name, f"{tool_name}_fallback_serial")
            return cctx.compress([zl.Input(zl.Type.Serial, b)])

        x = u8.view(np.float32) if self.m == 4 else u8.view(np.float64)

        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, f"{tool_name}_m{self.m}")
        return cctx.compress([zl.Input(zl.Type.Numeric, x)])


class _OpenZLNumericOnly:
    """Numeric-only: directly compress float16/float32/float64 as zl.Type.Numeric."""
    def __init__(self):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        self._comp = zl.Compressor()
        gid = zl.graphs.Compress()(self._comp)
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, "numeric_only")

    def __call__(self, x: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_numeric_only") -> bytes:
        if not isinstance(x, np.ndarray):
            raise TypeError("OpenZL numeric-only expects a NumPy array")
        if x.dtype not in (np.float16, np.float32, np.float64):
            raise TypeError(f"Numeric-only expects float16/float32/float64, got {x.dtype}")

        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, tool_name)
        return cctx.compress([zl.Input(zl.Type.Numeric, x)])


class _OpenZLSerialToStruct:
    """Serial -> struct(k) -> Compress"""
    def __init__(self, k: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        k = int(k)
        if k < 1:
            raise ValueError("struct size must be >= 1")
        self.k = k

        self._comp = zl.Compressor()
        gid = zl.nodes.ConvertSerialToStruct(struct_size_bytes=self.k)(
            self._comp,
            zl.graphs.Compress(),
        )
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, f"serial_to_struct_{self.k}")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_struct") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, f"{tool_name}_k{self.k}")
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


class _OpenZLPackedStruct:
    """Pack groups into ONE record per element (total K bytes), interpret as struct(K), then Compress."""
    def __init__(self, K: int):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        K = int(K)
        if K < 1:
            raise ValueError("K must be >= 1")
        self.K = K

        self._comp = zl.Compressor()
        gid = zl.nodes.ConvertSerialToStruct(struct_size_bytes=self.K)(
            self._comp,
            zl.graphs.Compress(),
        )
        self._comp.select_starting_graph(gid)
        _dump_compressor_json_once(self._comp, f"packed_struct_{self.K}")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_packed_struct") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, f"{tool_name}_K{self.K}")
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


# ============================================================
# SDDL multi-stream (matches decomposition groups)
# ============================================================

def _make_sddl_record_from_group_lens(group_lens) -> str:
    group_lens = [int(x) for x in group_lens]
    if any(g <= 0 for g in group_lens):
        raise ValueError("group_lens must be positive")

    lines = ["Rec = {"]
    for i, g in enumerate(group_lens, start=1):
        if g == 1:
            lines.append(f"  g{i} : Byte;")
        else:
            lines.append(f"  g{i} : Byte[{g}];")
    lines.append("};")
    lines.append("")
    lines.append(": Rec[_rem / sizeof Rec];")
    return "\n".join(lines)


class _SDDLSuccessorN(zl.FunctionGraph):
    """
    SDDL forwards:
      - 2 numeric control streams
      - + one serial stream per field instance (per group)
    successor inputs = 2 + num_groups
    """
    def __init__(self, num_groups: int):
        super().__init__()
        self._num_groups = int(num_groups)
        if self._num_groups < 1:
            raise ValueError("num_groups must be >= 1")

    def function_graph_description(self) -> zl.FunctionGraphDescription:
        masks = [zl.TypeMask.Numeric, zl.TypeMask.Numeric] + [zl.TypeMask.Serial] * self._num_groups
        return zl.FunctionGraphDescription(
            name=f"sddl_successor_{2 + self._num_groups}",
            input_type_masks=masks,
        )

    def graph(self, state: zl.GraphState) -> None:
        for e in state.edges:
            zl.graphs.Compress().set_destination(e)


class _OpenZLSDDLGroups:
    """Serial -> SDDL(description, successor=function_graph_id)"""
    def __init__(self, group_lens):
        if not _HAS_OPENZL:
            raise RuntimeError("OpenZL not available")
        group_lens = tuple(int(x) for x in group_lens)
        if len(group_lens) < 1:
            raise ValueError("group_lens must be non-empty")
        if any(g <= 0 for g in group_lens):
            raise ValueError("group_lens must be positive")

        self.group_lens = group_lens
        self.K = int(sum(group_lens))
        self._desc = _make_sddl_record_from_group_lens(group_lens)

        self._comp = zl.Compressor()
        succ_gid = self._comp.register_function_graph(_SDDLSuccessorN(num_groups=len(group_lens)))
        sddl_gid = zl.graphs.SDDL(description=self._desc, successor=succ_gid)(self._comp)
        self._comp.select_starting_graph(sddl_gid)
        _dump_compressor_json_once(self._comp, f"sddl_groups_{'_'.join(map(str, group_lens))}")

    def __call__(self, np_bytes: np.ndarray, *, dataset_name: str = "unknown", tool_name: str = "openzl_sddl_groups") -> bytes:
        if not isinstance(np_bytes, np.ndarray):
            raise TypeError("OpenZL expects a NumPy array")
        if np_bytes.dtype not in (np.byte, np.int8, np.uint8):
            raise TypeError("OpenZL expects dtype byte/int8/uint8")

        b = np_bytes.tobytes(order="C")
        cctx = zl.CCtx()
        cctx.ref_compressor(self._comp)
        cctx.set_parameter(zl.CParam.FormatVersion, zl.MAX_FORMAT_VERSION)
        _maybe_enable_trace(cctx, dataset_name, f"{tool_name}_K{self.K}")
        return cctx.compress([zl.Input(zl.Type.Serial, b)])


def compress_serial_in_chunks(serial_bytes: np.ndarray, tool, record_size: int, max_records: int, *, dataset_name: str, tool_name: str) -> int:
    if not isinstance(serial_bytes, np.ndarray):
        raise TypeError("serial_bytes must be a NumPy array")
    if serial_bytes.dtype not in (np.byte, np.int8, np.uint8):
        raise TypeError("serial_bytes must be byte/int8/uint8")

    record_size = int(record_size)
    max_records = int(max_records)
    if record_size <= 0:
        raise ValueError("record_size must be > 0")
    if max_records <= 0:
        raise ValueError("max_records must be > 0")

    nbytes = int(serial_bytes.size)
    if nbytes == 0:
        return 0

    nbytes_aligned = nbytes - (nbytes % record_size)
    if nbytes_aligned == 0:
        return 0

    serial_bytes = serial_bytes[:nbytes_aligned]

    chunk_bytes = record_size * max_records
    total = 0
    off = 0
    chunk_idx = 0
    while off < nbytes_aligned:
        end = min(off + chunk_bytes, nbytes_aligned)
        end = end - ((end - off) % record_size)
        if end <= off:
            break
        total += len(tool(serial_bytes[off:end], dataset_name=dataset_name, tool_name=f"{tool_name}_chunk{chunk_idx}"))
        off = end
        chunk_idx += 1
    return total


# -------------------------------------------------------------------------
# Your per-dataset decomposition configs
# -------------------------------------------------------------------------
compConfigMap = {
    "acs_wht_f32": [[[1, 2], [3], [4]],[[1, 2, 3], [4]],[[1], [2, 3], [4]],[[1],[ 2],[ 3], [4]]],
    "g24_78_usb2_f32": [[[1, 2, 3], [4]]],
    "jw_mirimage_f32": [[[1, 2, 3], [4]]],
    "spitzer_irac_f32": [[[1, 2], [3], [4]]],
    "turbulence_f32": [[[1, 2], [3], [4]], [[1, 2, 3], [4]]],
    "wave_f32": [[[1, 2], [3], [4]], [[1, 2, 3], [4]]],
    "hdr_night_f32": [[[1, 4], [2], [3]]],
    "ts_gas_f32": [[[1], [2, 3], [4]], [[1, 4], [2], [3]]],
    "solar_wind_f32": [[[1], [2, 3], [4]]],
    "tpch_lineitem_f32": [[[1, 2, 3], [4]]],
    "tpcds_web_f32": [[[4],[1, 2, 3]]],
    "tpcds_store_f32": [[[1, 2, 3], [4]],[[4],[1, 2, 3]]],
    "tpcds_catalog_f32": [[[1, 2], [3], [4]],[[1, 2, 3], [4]],[[1], [2, 3], [4]],[[1],[ 2],[ 3], [4]],[[2, 1], [4], [3]],[[3,2,1,4]]],
    "citytemp_f32": [[[1, 2], [3], [4]],[[1, 2, 3], [4]],[[1], [2, 3], [4]],[[1],[ 2],[ 3], [4]],[[2, 1], [4], [3]],[[3], [2], [1], [4]]],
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


def possible_sum(m: int):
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
    for comp_len in decomposition:
        comp_len = int(comp_len)
        cur_comp = tuple(order[cur_len:cur_len + comp_len])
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


def compress_data(data_set_list, compress_method, order="F", *, dataset_name: str, tool_name: str):
    compressed_size = 0
    for cmp in data_set_list:
        data_set_bytes = np.frombuffer(cmp.flatten(order).tobytes(), dtype=np.byte)
        compressed_comp = compress_method(data_set_bytes, dataset_name=dataset_name, tool_name=tool_name)
        compressed_size += len(compressed_comp)
    return compressed_size


def compress_data_numeric(data_set_list, compress_method, *, dataset_name: str, tool_name: str):
    compressed_size = 0
    for x in data_set_list:
        compressed_size += len(compress_method(x, dataset_name=dataset_name, tool_name=tool_name))
    return compressed_size


def test_decomposition(
    data_set: np.ndarray,
    dataset_name: str,
    comp_tool_dict=None,
    given_decomp=None,
    m=4,
    chunk_no=-1,
    contig_order=True,
    out_log_dir="/home/jamalids/Documents/1",
):
    if comp_tool_dict is None:
        comp_tool_dict = {}

    type_byte = np.uint8
    m = int(m)

    if given_decomp is None:
        all_possible = possible_sum(m)
        all_decomps, total_enum = find_all_combinations(all_possible, m, contig_order)
    else:
        all_decomps = list(given_decomp)
        total_enum = len(all_decomps)

    data_set_bytes = data_set.view(type_byte)
    len_bytes = int(data_set_bytes.nbytes)

    comps = np.zeros((m, len(data_set)), dtype=type_byte)
    for i in range(m):
        comps[i] = data_set_bytes[i:len_bytes:m]

    numeric_fallback = comp_tool_dict.get("openzl_serial", None)

    struct_cache = {}
    packed_struct_cache = {}
    sddl_groups_cache = {}

    def get_struct_tool(group_len: int):
        group_len = int(group_len)
        if group_len not in struct_cache:
            struct_cache[group_len] = _OpenZLSerialToStruct(group_len)
        return struct_cache[group_len]

    def get_packed_struct_tool(K: int):
        K = int(K)
        if K not in packed_struct_cache:
            packed_struct_cache[K] = _OpenZLPackedStruct(K)
        return packed_struct_cache[K]

    def get_sddl_groups_tool(group_lens):
        key = tuple(int(x) for x in group_lens)
        if key not in sddl_groups_cache:
            sddl_groups_cache[key] = _OpenZLSDDLGroups(key)
        return sddl_groups_cache[key]

    def ratio(orig: int, comp: int) -> float:
        return float("inf") if comp == 0 else float(orig) / float(comp)

    SDDL_MAX_RECORDS_PER_CHUNK = 200_000

    stat_array = []
    for idx, decomp in enumerate(all_decomps):
        stats = {
            "dataset name": dataset_name,
            "original size": len_bytes,
            "type width": m,
            "Dimension": int(len(data_set)),
            "decomposition": tuple_to_string(decomp),
            "chunk no": int(chunk_no),
        }

        comp_list = []
        group_lens = []
        for group_tuple in decomp:
            group_tuple = tuple(group_tuple)
            gl = len(group_tuple)
            group_lens.append(gl)
            cur_comp_data = np.zeros((gl, len(data_set)), dtype=type_byte)
            for j, byte_idx in enumerate(group_tuple):
                cur_comp_data[j] = comps[int(byte_idx)]
            comp_list.append(cur_comp_data)

        K = int(sum(group_lens))

        for comp_name, comp_tool in comp_tool_dict.items():
            # Standard compression on the whole dataset
            if comp_name == "openzl_numeric_only":
                full_comp_size = compress_data_numeric([data_set], comp_tool, dataset_name=dataset_name, tool_name=comp_name)
            else:
                full_comp_size = compress_data([data_set], comp_tool, order="F", dataset_name=dataset_name, tool_name=comp_name)

            # Decomposed compression
            if comp_name == "openzl_numeric_only":
                if numeric_fallback is None:
                    raise RuntimeError("openzl_numeric_only needs openzl_serial as fallback for decomposed chunks")
                decomp_col = compress_data(comp_list, numeric_fallback, order="F", dataset_name=dataset_name, tool_name="openzl_numeric_only_fallback_serial_decompF")
                decomp_row = compress_data(comp_list, numeric_fallback, order="C", dataset_name=dataset_name, tool_name="openzl_numeric_only_fallback_serial_decompC")
            else:
                decomp_col = compress_data(comp_list, comp_tool, order="F", dataset_name=dataset_name, tool_name=f"{comp_name}_decompF")
                decomp_row = compress_data(comp_list, comp_tool, order="C", dataset_name=dataset_name, tool_name=f"{comp_name}_decompC")

            stats[f"standard {comp_name} ratio"] = ratio(len_bytes, full_comp_size)
            stats[f"decomposed {comp_name} col-order ratio"] = ratio(len_bytes, decomp_col)
            stats[f"decomposed {comp_name} row-order ratio"] = ratio(len_bytes, decomp_row)

        # struct-groups
        struct_sum_col = 0
        struct_sum_row = 0
        for chunk in comp_list:
            gl = int(chunk.shape[0])
            tool = get_struct_tool(gl)
            struct_sum_col += compress_data([chunk], tool, order="F", dataset_name=dataset_name, tool_name=f"openzl_struct_groups_gl{gl}_F")
            struct_sum_row += compress_data([chunk], tool, order="C", dataset_name=dataset_name, tool_name=f"openzl_struct_groups_gl{gl}_C")

        stats["decomposed openzl_struct_groups col-order ratio"] = ratio(len_bytes, struct_sum_col)
        stats["decomposed openzl_struct_groups row-order ratio"] = ratio(len_bytes, struct_sum_row)

        # packed struct
        packed = np.zeros((K, len(data_set)), dtype=type_byte)
        off = 0
        for chunk in comp_list:
            gl = int(chunk.shape[0])
            packed[off:off + gl, :] = chunk
            off += gl

        packed_tool = get_packed_struct_tool(K)
        packed_col = compress_data([packed], packed_tool, order="F", dataset_name=dataset_name, tool_name=f"openzl_struct_packed_K{K}_F")
        packed_row = compress_data([packed], packed_tool, order="C", dataset_name=dataset_name, tool_name=f"openzl_struct_packed_K{K}_C")

        stats["decomposed openzl_struct_packed col-order ratio"] = ratio(len_bytes, packed_col)
        stats["decomposed openzl_struct_packed row-order ratio"] = ratio(len_bytes, packed_row)

        # SDDL
        sddl_tool = get_sddl_groups_tool(group_lens)
        packed_bytes_F = np.frombuffer(packed.flatten(order="F").tobytes(), dtype=np.byte)
        packed_bytes_C = np.frombuffer(packed.flatten(order="C").tobytes(), dtype=np.byte)

        sddl_size_F = compress_serial_in_chunks(
            packed_bytes_F, sddl_tool, record_size=K, max_records=SDDL_MAX_RECORDS_PER_CHUNK,
            dataset_name=dataset_name, tool_name=f"openzl_sddl_groups_K{K}_F"
        )
        sddl_size_C = compress_serial_in_chunks(
            packed_bytes_C, sddl_tool, record_size=K, max_records=SDDL_MAX_RECORDS_PER_CHUNK,
            dataset_name=dataset_name, tool_name=f"openzl_sddl_groups_K{K}_C"
        )

        stats["decomposed openzl_sddl_groups col-order ratio"] = ratio(len_bytes, sddl_size_F)
        stats["decomposed openzl_sddl_groups row-order ratio"] = ratio(len_bytes, sddl_size_C)

        stat_array.append(stats)

        if out_log_dir and (((idx + 1) % 20 == 0) or ((idx + 1) == total_enum)):
            os.makedirs(out_log_dir, exist_ok=True)
            out_csv = os.path.join(out_log_dir, f"{dataset_name}_decomposition_stats.csv")
            pd.DataFrame(stat_array).to_csv(out_csv, index=False)

    return stat_array


def main():
    dataset_folder = "/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32/34"
    m = 4
    contig_order = False

    if not os.path.isdir(dataset_folder):
        print(f"Error: {dataset_folder} is not a valid directory.")
        return

    if not _HAS_OPENZL:
        print("[WARN] OpenZL not available; cannot run.")
        return

    if OPENZL_TRACE_ON:
        _ensure_dir(OPENZL_TRACE_DIR)
        print(f"[Info] traces will go to: {OPENZL_TRACE_DIR}")
    if OPENZL_DUMP_JSON:
        _ensure_dir(OPENZL_JSON_DIR)
        print(f"[Info] compressor json will go to: {OPENZL_JSON_DIR}")

    for file_name in sorted(os.listdir(dataset_folder)):
        dataset_path = os.path.join(dataset_folder, file_name)
        if (not os.path.isfile(dataset_path)) or (not dataset_path.endswith(".tsv")):
            continue

        dataset_name = os.path.splitext(file_name)[0]
        print("Processing Dataset:", dataset_name)

        data_df = pd.read_csv(dataset_path, sep="\t")

        if m == 2:
            sliced_data = data_df.values[:, 1].astype(np.float16)
        elif m == 4:
            sliced_data = data_df.values[:, 1].astype(np.float32)
        else:
            sliced_data = data_df.values[:, 1].astype(np.float64)
        raw_dir = "/home/jamalids/Documents/4/openzl_raw"
        os.makedirs(raw_dir, exist_ok=True)

        if m == 2:
            raw_path = os.path.join(raw_dir, f"{dataset_name}.f16.raw")
            sliced_data.astype(np.float16).tofile(raw_path)
        elif m == 4:
            raw_path = os.path.join(raw_dir, f"{dataset_name}.f32.raw")
            sliced_data.astype(np.float32).tofile(raw_path)
        else:
            raw_path = os.path.join(raw_dir, f"{dataset_name}.f64.raw")
            sliced_data.astype(np.float64).tofile(raw_path)

        print("[RAW] wrote:", raw_path)

        dataset_configs = compConfigMap.get(dataset_name, compConfigMap["default"])

        converted_decomps = []
        for grouping in dataset_configs:
            zero_based_groups = []
            for group in grouping:
                zero_based_groups.append(tuple(int(g) - 1 for g in group))
            converted_decomps.append(tuple(zero_based_groups))

        comp_tool_dict = {
            "openzl_serial": _OpenZLSerialCompress(),
            "openzl_zstd": _OpenZLSerialZstd(),
            "openzl_numeric_only": _OpenZLNumericOnly(),
        }

        if m in (4, 8):
            try:
                comp_tool_dict[f"openzl_float_deconstruct_m{m}"] = _OpenZLFloatDeconstruct(m=m)
            except Exception as e:
                print(f"[WARN] Could not init OpenZL float deconstruct for m={m}: {e}")

        _ = test_decomposition(
            data_set=sliced_data,
            dataset_name=dataset_name,
            m=m,
            comp_tool_dict=comp_tool_dict,
            given_decomp=converted_decomps,
            contig_order=contig_order,
            out_log_dir="/home/jamalids/Documents/4",
        )
        print(f"Done: wrote stats in /home/jamalids/Documents/4/{dataset_name}_decomposition_stats.csv")


if __name__ == "__main__":
    main()