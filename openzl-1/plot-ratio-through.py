
import re
import pandas as pd
import matplotlib.pyplot as plt

# If you want the uploaded file in this environment:
CSV_PATH = "/home/jamalids/Documents/6/6/hdr_night_f32_decomposition_stats.csv"
# Or your local path:
# CSV_PATH = "/home/jamalids/Documents/6/citytemp_f32_decomposition_stats.csv"

DATASET_FILTER = None          # e.g., "citytemp_f32"
ORDER_PREF = "col"             # "col", "row", or None
EXCLUDE_PREFIXES = {
    # examples:
    # "standard.float_deconstruct_m4",
    # "decomp.serial.row",
}

OUT_PNG = "/home/jamalids/Documents/6/hdr_night_f32_atio-through2.png"


def _legend_name(prefix: str) -> str:
    """
    Convert internal prefix to a clean legend name.
      standard.serial        -> standard.serial
      decomp.sddl.col        -> TDT.sddl.col
    """
    name = prefix.strip()
    if name.startswith("decomp."):
        name = "TDT + " + name[len("decomp."):]
    name = re.sub(r"\s+", " ", name).strip()
    return name


def find_ratio_throughput_pairs(columns):
    """
    Finds pairs like:
      "<prefix>.ratio"  and  "<prefix>.MBps"
    Returns: list of tuples (ratio_col, thr_col, prefix)
    """
    cols = list(columns)
    colset = set(cols)
    pairs = []
    for c in cols:
        if not c.endswith(".ratio"):
            continue
        prefix = c[:-len(".ratio")]
        thr = f"{prefix}.MBps"
        if thr in colset:
            pairs.append((c, thr, prefix))
    return pairs


def main():
    df = pd.read_csv(CSV_PATH)

    if "dataset" not in df.columns:
        raise KeyError("Expected a 'dataset' column in the CSV.")

    dataset = df["dataset"].iloc[0] if DATASET_FILTER is None else DATASET_FILTER
    sub = df[df["dataset"] == dataset].copy()
    if sub.empty:
        raise ValueError(f"No rows found for dataset={dataset!r}")

    pairs = find_ratio_throughput_pairs(sub.columns)

    # keep only one order for decomposed if requested
    if ORDER_PREF in ("col", "row"):
        kept = []
        for rcol, tcol, prefix in pairs:
            is_decomp = prefix.startswith("decomp")
            if is_decomp:
                # require ".col." or ".row." segment
                parts = prefix.split(".")
                if len(parts) >= 3 and parts[-1] == ORDER_PREF:
                    kept.append((rcol, tcol, prefix))
            else:
                kept.append((rcol, tcol, prefix))
        pairs = kept

    # exclude specific prefixes
    pairs = [(r, t, p) for (r, t, p) in pairs if p not in EXCLUDE_PREFIXES]

    plt.figure()
    ax = plt.gca()

    for ratio_col, thr_col, prefix in pairs:
        x = pd.to_numeric(sub[ratio_col], errors="coerce")
        y = pd.to_numeric(sub[thr_col], errors="coerce")
        mask = x.notna() & y.notna()
        if not mask.any():
            continue

        ax.scatter(x[mask].values, y[mask].values, label=_legend_name(prefix))

    ax.set_xlabel("Compression ratio")
    ax.set_ylabel("Throughput (MBps)")
    ax.set_title(f"Compression ratio vs throughput ({dataset})")

    ax.legend(
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        borderaxespad=0.0,
        frameon=True,
    )

    plt.savefig(OUT_PNG, dpi=200, bbox_inches="tight")
    print(f"[OK] Wrote: {OUT_PNG}")


if __name__ == "__main__":
    main()