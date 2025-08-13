import os
import numpy as np
import pandas as pd
from pathlib import Path
from math import log2

# ======= CONFIG =======
folder = Path("/home/jamalids/Documents/dataalp")   # <-- change this
out_csv = folder / "dataset_entropies.csv"

out_csv = folder / "dataset_entropies_float64.csv"

def entropy_from_counts(counts: np.ndarray) -> float:
    """Shannon entropy in bits given an array of counts."""
    total = counts.sum()
    if total == 0:
        return 0.0
    p = counts / total
    return float(-(p * np.log2(p)).sum())

def entropy_float64_symbols(arr: np.ndarray) -> float:
    """
    Entropy where each distinct float64 value is a symbol.
    - All NaNs are treated as ONE symbol (not many).
    - +inf and -inf are treated as separate symbols.
    """
    if arr.size == 0:
        return 0.0

    # Count NaNs, +inf, -inf
    isnan = np.isnan(arr)
    n_nan = int(isnan.sum())

    isposinf = np.isposinf(arr)
    n_posinf = int(isposinf.sum())

    isneginf = np.isneginf(arr)
    n_neginf = int(isneginf.sum())

    # Finite values
    finite_mask = np.isfinite(arr)
    finite_vals = arr[finite_mask]

    # Unique finite values and their counts
    if finite_vals.size:
        uniq, counts = np.unique(finite_vals, return_counts=True)
        count_list = [counts]
    else:
        count_list = []

    # Append special categories if present
    if n_nan > 0:
        count_list.append(np.array([n_nan], dtype=np.int64))
    if n_posinf > 0:
        count_list.append(np.array([n_posinf], dtype=np.int64))
    if n_neginf > 0:
        count_list.append(np.array([n_neginf], dtype=np.int64))

    if not count_list:
        return 0.0

    all_counts = np.concatenate(count_list)
    return entropy_from_counts(all_counts)

results = []

for bin_path in sorted(folder.glob("*.bin")):
    # Read file as raw float64 values
    data = np.fromfile(bin_path, dtype=np.float64)

    H_bits_per_float = entropy_float64_symbols(data)

    results.append({
        "Dataset": bin_path.stem,        # filename without .bin
        "NumValues": int(data.size),
        "Entropy_bits_per_float": H_bits_per_float
    })

df = pd.DataFrame(results).sort_values("Dataset")
df.to_csv(out_csv, index=False)

print(f"Saved: {out_csv}")
print(df)