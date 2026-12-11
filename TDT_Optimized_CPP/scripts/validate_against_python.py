#!/usr/bin/env python3
"""Cross-validation of the C++ TDT inspection stage against Python references.

Two independent references are evaluated on the same bytes:

  A. "paper"   A NumPy/SciPy/scikit-learn transcription of the methodology in
               the paper (Sections 3.2-3.3): interval block sampling, 260-d
               features, StandardScaler, scipy `linkage(method="complete")`,
               `fcluster(maxclust)`, scikit-learn validation scores and
               Calinski-Harabasz selection (no singleton stopping rule: the
               paper does not specify one, so the default configuration has none).
  B. "legacy"  The feature set of the ORIGINAL Python script
               (typed-data-transformation/modeling/clustering-p.py,
               `extract_all_features`): 4 entropy statistics over 65536-value
               windows of the whole component + std of the byte frequencies,
               no standardization. The functions below are transcribed from
               that script; if `--original-script` points at it, they are
               additionally compared with the functions loaded from the file.

For every dataset the script compares feature vectors, pairwise distances,
linkage merges and heights, the partition for every k, validation scores, the
selected grouping, the compressed size (Zstandard, when the `zstandard` module
is installed) and the execution time, and writes a CSV report.

Usage:
  python3 scripts/validate_against_python.py --tdt build/tdt [--out report.csv]
          [--data FILE:f32 FILE:f64 ...] [--block-kb 256]

Without --data, deterministic synthetic datasets are generated.
"""
import argparse
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist, squareform
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score
from sklearn.preprocessing import StandardScaler

WIDTH = {"f16": 2, "f32": 4, "f64": 8}
# The default configuration applies no singleton stopping rule (the paper does not
# specify one); set a number here and pass --singleton rms-ratio
# --singleton-threshold X to the tool to cross-check that optional rule.
SINGLETON_THRESHOLD = None


# ----------------------------------------------------------------------------
# Reference A: the paper's methodology
# ----------------------------------------------------------------------------
def sample_blocks(num_values, block_values, fraction):
    full = num_values // block_values
    total = full + (1 if num_values % block_values else 0)
    if fraction >= 1.0:
        return list(range(total))
    if full == 0:
        return [0]
    m = min(max(int(fraction * full), 1), full)
    if m == 1:
        return [(full - 1) // 2]
    return [(i * (full - 1)) // (m - 1) for i in range(m)]


def block_entropy(block):
    counts = np.bincount(block, minlength=256)
    p = counts[counts > 0] / block.size
    return float(-np.sum(p * np.log2(p)))


def paper_features(raw, width, block_values, fraction):
    values = raw[: (raw.size // width) * width].reshape(-1, width)
    blocks = sample_blocks(values.shape[0], block_values, fraction)
    feats = np.zeros((width, 260))
    for c in range(width):
        ent, hist = [], np.zeros(256, dtype=np.int64)
        for b in blocks:
            col = values[b * block_values:(b + 1) * block_values, c]
            ent.append(block_entropy(col))
            hist += np.bincount(col, minlength=256)
        ent = np.array(ent)
        feats[c, :4] = [ent.mean(), ent.std(), ent.max(), ent.min()]
        feats[c, 4:] = hist / hist.sum()
    return feats, blocks


def canonical(labels):
    """Partition as sorted tuple of sorted tuples (group order is irrelevant)."""
    groups = {}
    for i, lab in enumerate(labels):
        groups.setdefault(int(lab), []).append(i)
    return tuple(sorted(tuple(g) for g in groups.values()))


def paper_select(x):
    n = x.shape[0]
    d = pdist(x)
    z = linkage(x, method="complete")
    out = {"dist": squareform(d), "Z": z, "cuts": {}}
    if d.max() <= 1e-12:
        out.update(rule="degenerate", grouping=(tuple(range(n)),))
        return out
    ratio = z[0, 2] / math.sqrt(np.mean(d ** 2))
    out["h1_over_drms"] = ratio
    best_k, best = None, -math.inf
    for k in range(2, n):
        labels = fcluster(z, k, criterion="maxclust")
        cut = {"partition": canonical(labels), "clusters": len(set(labels))}
        if 2 <= len(set(labels)) < n:
            cut["ch"] = calinski_harabasz_score(x, labels)
            cut["db"] = davies_bouldin_score(x, labels)
            cut["sil"] = silhouette_score(x, labels)
            if cut["ch"] > best:
                best, best_k = cut["ch"], k
        out["cuts"][k] = cut
    if n == 2:
        out.update(rule="two", grouping=((0,), (1,)))
    elif SINGLETON_THRESHOLD is not None and ratio >= SINGLETON_THRESHOLD:
        out.update(rule="singleton", grouping=tuple((i,) for i in range(n)))
    else:
        out.update(rule="metric", grouping=out["cuts"][best_k]["partition"], k=best_k)
    return out


# ----------------------------------------------------------------------------
# Reference B: transcription of the original clustering-p.py feature functions
# ----------------------------------------------------------------------------
def orig_compute_entropy(data_set):  # modeling/utils.py: compute_entropy
    counts = Counter(data_set)
    probs = np.array(list(counts.values())) / len(data_set)
    return -np.sum(probs * np.log2(probs))


def orig_extract_entropy_features(byte_group, window_size=65536):
    ent = [orig_compute_entropy(byte_group[s:s + window_size].tolist())
           for s in range(0, len(byte_group), window_size)]
    return np.array([np.mean(ent), np.std(ent), np.max(ent), np.min(ent)])


def orig_extract_frequency(byte_group):
    c = Counter(byte_group.tolist())
    freqs = np.array([c.get(i, 0) / len(byte_group) for i in range(256)])
    return np.array([np.std(freqs)])


def orig_all_features(raw, width):
    arr = raw[: (raw.size // width) * width]
    groups = [arr[i::width] for i in range(width)]
    return np.array([np.concatenate([orig_extract_entropy_features(g), orig_extract_frequency(g)])
                     for g in groups])


# ----------------------------------------------------------------------------
def run_cpp(tdt, path, dtype, block_kb, extra):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        js = tmp.name
    cmd = [tdt, "inspect", "-i", path, "-t", dtype, "-b", str(block_kb), "--json", js] + extra
    t0 = time.perf_counter()
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    wall = time.perf_counter() - t0
    with open(js) as f:
        rep = json.load(f)
    os.unlink(js)
    rep["process_wall"] = wall
    return rep


def compare_selection(ref, rep, n):
    """Compares a Python selection dict with a C++ report.

    Near-duplicate components (pairwise distance at rounding-noise level) make
    merge order, low-level cuts and validation scores numerically arbitrary in
    BOTH implementations: summation order alone decides them. Such inputs are
    flagged `ill_conditioned`; for them only the quantities that are well
    defined are compared (distances, heights, and every cut whose two
    neighbouring merge heights are clearly separated).
    """
    res = {}
    d_ref = ref["dist"]
    res["dist_maxabs"] = float(np.max(np.abs(d_ref - np.array(rep["distances"]))))
    zc = np.array(rep["linkage"], dtype=float)
    h = ref["Z"][:, 2]
    res["linkage_height_maxabs"] = float(np.max(np.abs(h - zc[:, 2])))
    scale = max(float(d_ref.max()), 1e-300)
    off = d_ref[np.triu_indices(n, 1)]
    tol = 1e-9 * scale
    ill = bool(np.any(off < tol)) or bool(np.any(np.diff(h) < tol))
    res["ill_conditioned"] = ill
    merges_equal = bool(np.array_equal(ref["Z"][:, [0, 1, 3]], zc[:, [0, 1, 3]]))
    res["linkage_merges_equal"] = merges_equal
    part_ok, score_err, compared = True, 0.0, 0
    for k, cut in ref["cuts"].items():
        cc = rep["cuts"][str(k)]
        # The k-cut applies merges 0 .. n-k-1. It is unambiguous when the last
        # applied height is clearly below the next one. (scipy's
        # fcluster(maxclust) also returns fewer than k clusters on exact ties,
        # whereas the C++ cut always has exactly k.)
        separated = h[n - k] - h[n - k - 1] > tol
        if not separated or cut["clusters"] != k:
            continue
        compared += 1
        part_ok &= canonical(cc["labels"]) == cut["partition"]
        if "ch" in cut and not ill:
            score_err = max(score_err,
                            abs(cut["ch"] - cc["calinski_harabasz"]) / max(1.0, abs(cut["ch"])),
                            abs(cut["db"] - cc["davies_bouldin"]) / max(1.0, abs(cut["db"])),
                            abs(cut["sil"] - cc["silhouette"]))
    res["cuts_compared"] = compared
    res["partitions_equal"] = part_ok
    res["score_maxerr"] = score_err
    res["structure_ok"] = part_ok and (merges_equal or ill)
    return res


def zstd_tdt_size(raw, width, grouping, block_bytes, level=3):
    """Payload size of same-component TDT packing + independent Zstandard streams."""
    try:
        import zstandard
    except ImportError:
        return None
    cctx = zstandard.ZstdCompressor(level=level)
    values = raw[: (raw.size // width) * width].reshape(-1, width)
    bv = block_bytes // width
    total = 0
    for s in range(0, values.shape[0], bv):
        blk = values[s:s + bv]
        for g in grouping:
            stream = np.ascontiguousarray(blk[:, list(g)].T).tobytes()  # same-component order
            total += min(len(cctx.compress(stream)), len(stream))       # stored-raw fallback
    return total


def synth(kind, n, dtype, seed):
    rng = np.random.default_rng(seed)
    if kind == "smooth":
        v = 100 + 50 * np.sin(np.arange(n) * 1e-3) + 0.05 * rng.standard_normal(n)
    elif kind == "walk":
        v = 1000 + np.cumsum(rng.standard_normal(n))
    elif kind == "decimal":
        v = np.floor(rng.random(n) * 100000) / 100
    elif kind == "sparse":
        v = np.where(rng.random(n) < 0.05, rng.standard_normal(n) * 10, 0.0)
    elif kind == "lognormal":
        v = np.exp(rng.standard_normal(n) * 3)
    elif kind == "counts":
        v = rng.poisson(40, n).astype(float)
    elif kind == "noise":
        return rng.integers(0, 256, n * WIDTH[dtype], dtype=np.uint8)
    else:
        raise ValueError(kind)
    np_t = {"f16": np.float16, "f32": np.float32, "f64": np.float64}[dtype]
    return np.frombuffer(v.astype(np_t).tobytes(), dtype=np.uint8)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tdt", required=True, help="path to the tdt command-line tool")
    ap.add_argument("--data", nargs="*", default=[], help="FILE:dtype pairs (dtype f16|f32|f64)")
    ap.add_argument("--block-kb", type=int, default=256)
    ap.add_argument("--values", type=int, default=3_000_000, help="values per synthetic dataset")
    ap.add_argument("--out", default="python_validation.csv")
    ap.add_argument("--original-script", default="", help="path to the original modeling/clustering-p.py")
    ap.add_argument("--skip-legacy", action="store_true", help="skip the (slow) original-feature comparison")
    args = ap.parse_args()

    work = tempfile.mkdtemp(prefix="tdt_validate_")
    datasets = []
    for spec in args.data:
        path, dtype = spec.rsplit(":", 1)
        datasets.append((os.path.basename(path), path, dtype))
    if not datasets:
        seed = 0
        for dtype in ("f32", "f64", "f16"):
            for kind in ("smooth", "walk", "decimal", "sparse", "lognormal", "counts", "noise"):
                seed += 1
                path = os.path.join(work, f"{kind}_{dtype}.bin")
                synth(kind, args.values, dtype, seed).tofile(path)
                datasets.append((f"synthetic_{kind}_{dtype}", path, dtype))

    rows, all_ok = [], True
    for name, path, dtype in datasets:
        width = WIDTH[dtype]
        raw = np.fromfile(path, dtype=np.uint8)
        block_bytes = args.block_kb * 1024
        bv = block_bytes // width

        # ---- A. paper methodology ----
        t0 = time.perf_counter()
        feats, blocks = paper_features(raw, width, bv, 0.01)
        x = StandardScaler().fit_transform(feats)
        ref = paper_select(x)
        py_seconds = time.perf_counter() - t0
        rep = run_cpp(args.tdt, path, dtype, args.block_kb, [])
        cpp_seconds = sum(rep["seconds"].values())
        row = {"dataset": name, "dtype": dtype, "bytes": raw.size, "config": "paper260"}
        row["sampled_blocks_equal"] = blocks == rep["sampled_blocks"]
        row["raw_feature_maxabs"] = float(np.max(np.abs(feats - np.array(rep["raw_features"]))))
        row["std_feature_maxabs"] = float(np.max(np.abs(x - np.array(rep["features"]))))
        row.update(compare_selection(ref, rep, width))
        cpp_grouping = tuple(sorted(tuple(g) for g in rep["grouping"]))
        row["python_grouping"] = str(ref["grouping"])
        row["cpp_grouping"] = str(cpp_grouping)
        row["grouping_equal"] = cpp_grouping == tuple(sorted(ref["grouping"]))
        row["python_seconds"] = py_seconds
        row["cpp_seconds"] = cpp_seconds
        row["speedup"] = py_seconds / cpp_seconds if cpp_seconds > 0 else float("nan")

        # ---- compression ratio with the selected grouping ----
        py_payload = zstd_tdt_size(raw, width, ref["grouping"], block_bytes)
        with tempfile.NamedTemporaryFile(suffix=".tdt", delete=False) as tmp:
            out = tmp.name
        subprocess.run([args.tdt, "compress", "-f", "-i", path, "-o", out, "-t", dtype, "-c", "zstd", "-l", "3",
                        "-b", str(args.block_kb)], check=True)
        cpp_total = os.path.getsize(out)
        os.unlink(out)
        row["cpp_ratio_with_metadata"] = raw.size / cpp_total
        if py_payload:
            row["python_ratio_payload_only"] = raw.size / py_payload
            row["ratio_rel_diff"] = abs(raw.size / py_payload - raw.size / cpp_total) / (raw.size / py_payload)
        ok = (row["sampled_blocks_equal"] and row["raw_feature_maxabs"] < 1e-9 and row["std_feature_maxabs"] < 1e-6
              and row["dist_maxabs"] < 1e-6 and row["linkage_height_maxabs"] < 1e-6 and row["structure_ok"]
              and row["score_maxerr"] < 1e-6 and (row["grouping_equal"] or row["ill_conditioned"]))
        row["ok"] = ok
        all_ok &= ok
        rows.append(row)
        print(f"[{'ok' if ok else 'FAIL'}] {name:28s} paper260{'*' if row['ill_conditioned'] else ' '} grouping {row['cpp_grouping']}  "
              f"feat {row['raw_feature_maxabs']:.1e}  dist {row['dist_maxabs']:.1e}  "
              f"python {py_seconds*1e3:8.1f} ms  c++ {cpp_seconds*1e3:7.3f} ms")

        # ---- B. original script features ----
        if not args.skip_legacy and width in (4, 8):
            t0 = time.perf_counter()
            lf = orig_all_features(raw, width)
            lref = paper_select(lf)  # same linkage/cut/metric functions as the original loop
            lpy = time.perf_counter() - t0
            lrep = run_cpp(args.tdt, path, dtype, args.block_kb, ["--preset", "legacy-python"])
            lrow = {"dataset": name, "dtype": dtype, "bytes": raw.size, "config": "legacy5(original script)"}
            lrow["raw_feature_maxabs"] = float(np.max(np.abs(lf - np.array(lrep["raw_features"]))))
            lrow.update(compare_selection(lref, lrep, width))
            lrow["python_seconds"] = lpy
            lrow["cpp_seconds"] = sum(lrep["seconds"].values())
            lrow["speedup"] = lpy / lrow["cpp_seconds"]
            lok = (lrow["raw_feature_maxabs"] < 1e-9 and lrow["dist_maxabs"] < 1e-9
                   and lrow["linkage_height_maxabs"] < 1e-9 and lrow["structure_ok"]
                   # scikit-learn evaluates silhouette/Davies-Bouldin distances as
                   # |x|^2 + |y|^2 - 2x.y, which cancels catastrophically for the
                   # unstandardised legacy features (norms ~8, distances ~1e-4);
                   # the C++ code subtracts first. Hence the looser tolerance here.
                   and lrow["score_maxerr"] < 1e-3)
            lrow["ok"] = lok
            all_ok &= lok
            rows.append(lrow)
            print(f"[{'ok' if lok else 'FAIL'}] {name:28s} legacy5   cuts compared {lrow['cuts_compared']}, equal: {lrow['partitions_equal']}"
                  f"{' (ill-conditioned)' if lrow['ill_conditioned'] else ''}  "
                  f"feat {lrow['raw_feature_maxabs']:.1e}  python {lpy*1e3:8.1f} ms  c++ {lrow['cpp_seconds']*1e3:7.3f} ms")

    if args.original_script:
        # Load the feature functions from the original script and check the
        # transcription above against them on a small sample.
        import importlib.util
        import types
        for mod in ("pandas", "matplotlib", "matplotlib.pyplot", "seaborn", "sklearn.cluster", "modeling",
                    "modeling.utils", "modeling.compression_tools1"):
            if mod not in sys.modules:
                try:
                    __import__(mod)
                except Exception:
                    sys.modules[mod] = types.ModuleType(mod)
        sys.modules["modeling.utils"].compute_entropy = orig_compute_entropy
        sys.modules["modeling.utils"].find_max_consecutive_similar_values = lambda x: 0
        for fn in ("zstd_comp", "zlib_comp", "bz2_comp"):
            setattr(sys.modules["modeling.compression_tools1"], fn, None)
        if not hasattr(sys.modules["sklearn.cluster"], "KMeans"):
            sys.modules["sklearn.cluster"].KMeans = None
        spec = importlib.util.spec_from_file_location("clustering_p", args.original_script)
        orig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(orig)
        sample = synth("walk", 300000, "f32", 99)[0::4]
        mine = np.concatenate([orig_extract_entropy_features(sample), orig_extract_frequency(sample)])
        theirs = orig.extract_all_features(sample)
        same = bool(np.allclose(mine, theirs, rtol=0, atol=1e-12))
        print(f"[{'ok' if same else 'FAIL'}] transcription matches {args.original_script}")
        all_ok &= same

    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(args.out, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=keys)
        wr.writeheader()
        wr.writerows(rows)
    print(f"report written to {args.out}; overall: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
