# import os
# import tempfile
# import pandas as pd
# import numpy as np
# import fpzip  # pip install fpzip
#
# # -----------------------------------------------------------------------------
# # FPZIP Compression Helper (in-memory via Python binding)
# # -----------------------------------------------------------------------------
# def fpzip_comp(raw_path: str, bits=64,precision: int = 0, order: str = 'C') -> float:
#     """
#     Compress `raw_path` (a binary float64 file) losslessly with fpzip Python binding
#     and return original_size / compressed_size.
#
#     Args:
#         raw_path:   Path to a .f64 file containing float64 binary data.
#         precision:  Number of least-significant mantissa bits to discard (0 = lossless).
#         order:      Memory order for compression ('C' or 'F').
#     """
#     arr = np.fromfile(raw_path, dtype=np.float64)
#     orig_size = arr.nbytes
#     if orig_size == 0:
#         raise ValueError(f"{raw_path!r} is empty")
#
#     compressed_bytes = fpzip.compress(arr, precision=precision, order=order)
#     comp_size = len(compressed_bytes)
#     if comp_size == 0:
#         raise RuntimeError("fpzip.compress returned empty output")
#
#     return orig_size / comp_size
#
#
# # -----------------------------------------------------------------------------
# # Analysis: measure FPZIP ratios for all .tsv files in a folder
# # -----------------------------------------------------------------------------
# def run_analysis_fpzip(folder_path: str,
#                        output_csv: str,
#                        precision: int = 0,
#                        order: str = 'C'):
#     """
#     For each .tsv in `folder_path`:
#       1. Load column 1 as float64
#       2. Dump to a temp .f64 file
#       3. Compress in-memory via fpzip.compress()
#       4. Record ratio and TSV path
#       5. Save all results to `output_csv`
#
#     Args:
#         folder_path:  Directory containing .tsv files.
#         output_csv:   Path to write results CSV.
#         precision:    Mantissa bits to discard (0 = lossless).
#         order:        Memory order for compression ('C' or 'F').
#     """
#     if not os.path.isdir(folder_path):
#         raise FileNotFoundError(f"Invalid folder: {folder_path}")
#
#     records = []
#     for fname in sorted(os.listdir(folder_path)):
#         if not fname.lower().endswith('.tsv'):
#             continue
#         dataset = os.path.splitext(fname)[0]
#         tsv_path = os.path.join(folder_path, fname)
#         print("Processing", dataset)
#
#         # Load TSV (retry Python engine on failure)
#         try:
#             df = pd.read_csv(tsv_path, sep='\t', header=None, skiprows=1)
#         except Exception:
#             df = pd.read_csv(tsv_path, sep='\t', header=None, engine='python', skiprows=1)
#
#         arr = df.iloc[:,1].astype(np.float64).values
#
#         # Write raw bytes to temp .f64 file
#         tmp_path = os.path.join(tempfile.gettempdir(), f"{dataset}.f64")
#         arr.tofile(tmp_path)
#
#         try:
#             ratio = fpzip_comp(tmp_path, precision=precision, order=order)
#         except Exception as e:
#             print(f"  ↳ fpzip failed on {dataset}: {e}")
#             ratio = None
#         finally:
#             try:
#                 os.remove(tmp_path)
#             except OSError:
#                 pass
#
#         records.append({
#             "Dataset":     dataset,
#             "TSV_Path":    tsv_path,
#             "FPZIP_Ratio": ratio
#         })
#
#     pd.DataFrame(records).to_csv(output_csv, index=False)
#     print("Done. Results in", output_csv)
#
# if __name__ == "__main__":
#     # Hardcoded paths; no argparse
#     folder = '/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/final'
#     output = "/home/jamalids/Documents/fpzip_alp64.csv"
#     run_analysis_fpzip(folder, output)

import os
import time  # ← added
import tempfile
import pandas as pd
import numpy as np
import fpzip  # pip install fpzip

# -----------------------------------------------------------------------------
# Robust decompression helper: works across fpzip builds with different APIs
# -----------------------------------------------------------------------------
def _decompress_fpzip(compressed_bytes, like_arr: np.ndarray):
    """
    Return a NumPy array shaped/dtyped like `like_arr`.
    Tries several fpzip.decompress() signatures:
      1) decompress(bytes) -> ndarray
      2) decompress(bytes, out=np.empty_like(...)) -> fills & returns out / or None
      3) decompress(bytes) -> bytes -> np.frombuffer(...).reshape(...)
    """
    # 1) decompress(bytes) -> ndarray
    try:
        out = fpzip.decompress(compressed_bytes)
        if isinstance(out, np.ndarray):
            if out.shape != like_arr.shape or out.dtype != like_arr.dtype:
                try:
                    out = out.astype(like_arr.dtype, copy=False).reshape(like_arr.shape)
                except Exception:
                    pass
            return out
    except TypeError:
        pass
    except Exception:
        pass

    # 2) decompress(bytes, out=...)
    try:
        out_buf = np.empty_like(like_arr)
        maybe = fpzip.decompress(compressed_bytes, out=out_buf)
        return out_buf if maybe is None else maybe
    except TypeError:
        pass
    except Exception:
        pass

    # 3) decompress(bytes) -> bytes
    try:
        raw = fpzip.decompress(compressed_bytes)
        if isinstance(raw, (bytes, bytearray, memoryview)):
            out = np.frombuffer(raw, dtype=like_arr.dtype)
            return out.reshape(like_arr.shape)
    except Exception:
        pass

    raise RuntimeError("Unsupported fpzip.decompress signature for this binding.")

# -----------------------------------------------------------------------------
# FPZIP Compression Helper (kept from your original; optional)
# -----------------------------------------------------------------------------
def fpzip_comp(raw_path: str, bits=64, precision: int = 0, order: str = 'C') -> float:
    """
    Compress `raw_path` (a binary float64 file) losslessly with fpzip Python binding
    and return original_size / compressed_size.
    """
    arr = np.fromfile(raw_path, dtype=np.float64)
    orig_size = arr.nbytes
    if orig_size == 0:
        raise ValueError(f"{raw_path!r} is empty")

    compressed_bytes = fpzip.compress(arr, precision=precision, order=order)
    comp_size = len(compressed_bytes)
    if comp_size == 0:
        raise RuntimeError("fpzip.compress returned empty output")

    return orig_size / comp_size

# -----------------------------------------------------------------------------
# Analysis: measure FPZIP ratios for all .tsv files in a folder
# -----------------------------------------------------------------------------
def run_analysis_fpzip(folder_path: str,
                       output_csv: str,
                       precision: int = 0,
                       order: str = 'C'):
    """
    For each .tsv in `folder_path`:
      1. Load column 1 as float64 (skipping header row)
      2. Dump to a temp .f64 file
      3. Compress in-memory via fpzip.compress() and time it
      4. Decompress in-memory via fpzip.decompress() and time it
      5. Record ratio, comp/decomp GB/s, TSV path
      6. Save all results to `output_csv`
    """
    if not os.path.isdir(folder_path):
        raise FileNotFoundError(f"Invalid folder: {folder_path}")

    if not hasattr(fpzip, "decompress"):
        raise RuntimeError("This fpzip binding exposes no `decompress` function.")

    records = []
    for fname in sorted(os.listdir(folder_path)):
        if not fname.lower().endswith('.tsv'):
            continue
        dataset = os.path.splitext(fname)[0]
        tsv_path = os.path.join(folder_path, fname)
        print("Processing", dataset)

        # Load TSV (retry Python engine on failure); skip header row as in your code
        try:
            df = pd.read_csv(tsv_path, sep='\t', header=None, skiprows=1)
        except Exception:
            df = pd.read_csv(tsv_path, sep='\t', header=None, engine='python', skiprows=1)

        arr = df.iloc[:, 1].astype(np.float64).values
        orig_size = arr.nbytes  # bytes for throughput calc

        # Write raw bytes to temp .f64 file (kept from your original flow)
        tmp_path = os.path.join(tempfile.gettempdir(), f"{dataset}.f64")
        arr.tofile(tmp_path)

        comp_gbps = None
        decomp_gbps = None
        ratio = None

        try:
            # ---- compression (time + ratio) ----
            t0 = time.perf_counter()
            compressed_bytes = fpzip.compress(arr, precision=precision, order=order)
            t1 = time.perf_counter()
            comp_time = t1 - t0
            if comp_time > 0:
                comp_gbps = (orig_size / 1e9) / comp_time  # GB/s (decimal)

            comp_size = len(compressed_bytes)
            if comp_size == 0:
                raise RuntimeError("fpzip.compress returned empty output")
            ratio = orig_size / comp_size

            # ---- decompression (robust helper) ----
            t0 = time.perf_counter()
            _ = _decompress_fpzip(compressed_bytes, like_arr=arr)
            t1 = time.perf_counter()
            decomp_time = t1 - t0
            if decomp_time > 0:
                decomp_gbps = (orig_size / 1e9) / decomp_time  # GB/s (decimal)

        except Exception as e:
            print(f"  ↳ fpzip failed on {dataset}: {e}")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        records.append({
            "Dataset":           dataset,
            "TSV_Path":          tsv_path,
            "FPZIP_Ratio":       ratio,
            "FPZIP_Comp_GBps":   comp_gbps,
            "FPZIP_Decomp_GBps": decomp_gbps,
        })

    pd.DataFrame(records).to_csv(output_csv, index=False)
    print("Done. Results in", output_csv)

if __name__ == "__main__":
    # Hardcoded paths; no argparse
    folder = '/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/final'
    output = "/home/jamalids/Documents/fpzip_alp64.csv"
    run_analysis_fpzip(folder, output)

