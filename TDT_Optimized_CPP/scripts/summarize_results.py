#!/usr/bin/env python3
"""Summarises tdt_bench CSV files as Markdown (standard library only).

  python3 scripts/summarize_results.py results/benchmark_*.csv > summary.md

What is computed
  * Improvements of TDT over a baseline (Base, Block, or any optional method
    present) are geometric means of per-pair quotients, where a pair is one
    (dataset, compressor) measured for BOTH methods under the same
    configuration. Unmatched measurements are counted but never averaged in.
      CR improvement     = ratio(tdt) / ratio(baseline)
      CT / DT speedup    = throughput(tdt) / throughput(baseline)
  * Rows are grouped by run configuration (threads, block size, repetitions,
    warm-ups, SIMD level, checksums, TDT configuration). Different
    configurations are reported in separate sections and never mixed.
  * Rows that failed bit-exact verification are listed and excluded from all
    means; the exit status is then 1.
  * Repeated measurements of the same experiment are reported; the last one
    in input order is used.
"""
import csv
import math
import sys
from collections import OrderedDict, defaultdict

BASELINES = ["base", "block"]
PRECISIONS = ["f16", "f32", "f64"]
MALFORMED = []


def gmean(values):
    values = [v for v in values if v > 0]
    return math.exp(sum(math.log(v) for v in values) / len(values)) if values else float("nan")


def num(row, key):
    try:
        return float(row[key])
    except (KeyError, ValueError, TypeError):
        return float("nan")


def load(paths):
    rows = []
    for p in paths:
        with open(p, newline="") as f:
            file_rows = []
            for r in csv.DictReader(f):
                if None in r or None in r.values():  # wrong number of fields (e.g. an interrupted write)
                    MALFORMED.append(p)
                elif r.get("method"):
                    file_rows.append(r)
        if file_rows and "run_threads" not in file_rows[0]:
            # Files written before the run_threads/config columns existed.
            t = max(int(r["threads"]) for r in file_rows)
            for r in file_rows:
                r["run_threads"] = str(t)
                r["config"] = "(not recorded)" if r["method"] not in ("base", "block") else "-"
        for r in file_rows:
            r["_file"] = p
        rows += file_rows
    return rows


def run_key(r):
    return (r["run_threads"], r["block_bytes"], r["repeats"], r["warmups"], r["simd"])


def pair_key(r):
    return (r["dataset"], r["dtype"], r["original_bytes"], r["codec"], r["level"])


def fmt(x, digits=3):
    return "-" if x != x else f"{x:.{digits}f}"


def comparison(tdt, other, keys):
    """Statistics of tdt against `other` on the matched pair keys."""
    if not keys:
        return None
    cr_t = [num(tdt[k], "ratio") for k in keys]
    cr_o = [num(other[k], "ratio") for k in keys]
    ct_t = [num(tdt[k], "comp_gbps_median") for k in keys]
    ct_o = [num(other[k], "comp_gbps_median") for k in keys]
    dt_t = [num(tdt[k], "decomp_gbps_median") for k in keys]
    dt_o = [num(other[k], "decomp_gbps_median") for k in keys]
    return {
        "pairs": len(keys),
        "datasets": len({k[:3] for k in keys}),
        "cr_o": gmean(cr_o), "cr_t": gmean(cr_t), "cri": gmean([a / b for a, b in zip(cr_t, cr_o) if b > 0]),
        "ct_o": gmean(ct_o), "ct_t": gmean(ct_t), "cti": gmean([a / b for a, b in zip(ct_t, ct_o) if b > 0]),
        "dt_o": gmean(dt_o), "dt_t": gmean(dt_t), "dti": gmean([a / b for a, b in zip(dt_t, dt_o) if b > 0]),
    }


HEADER = ("| {first} | TDT vs | pairs | datasets | CR {b} | CR TDT | CR improvement | CT {b} | CT TDT | CT speedup "
          "| DT {b} | DT TDT | DT speedup |\n|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")


def line(first, name, c):
    if c is None:
        return f"| {first} | {name} | 0 | 0 | - | - | - | - | - | - | - | - | - |"
    return (f"| {first} | {name} | {c['pairs']} | {c['datasets']} | {fmt(c['cr_o'])} | {fmt(c['cr_t'])} | "
            f"**{fmt(c['cri'])}x** | {fmt(c['ct_o'])} | {fmt(c['ct_t'])} | **{fmt(c['cti'], 2)}x** | "
            f"{fmt(c['dt_o'])} | {fmt(c['dt_t'])} | **{fmt(c['dti'], 2)}x** |")


def section(title, rows, out):
    """One run configuration + one TDT configuration."""
    methods = defaultdict(OrderedDict)  # method -> pair key -> row
    for r in rows:
        methods[r["method"]][pair_key(r)] = r
    tdt = methods.get("tdt", {})
    codecs = list(OrderedDict.fromkeys(r["codec"] for r in rows))
    datasets = OrderedDict.fromkeys((r["dataset"], r["dtype"], r["original_bytes"]) for r in rows)
    out(f"## {title}\n")
    out(f"{len(rows)} verified measurements: {len(datasets)} dataset(s), {len(codecs)} compressor(s) "
        f"({', '.join(codecs)}), methods: {', '.join(methods)}.\n")
    if not tdt:
        out("No `tdt` measurements in this configuration; nothing to compare.\n")
        return
    others = [m for m in BASELINES if m in methods] + [m for m in methods if m not in BASELINES and m != "tdt"]

    def matched(other, codec=None, dtype=None):
        return [k for k in tdt if k in methods[other] and (codec is None or k[3] == codec)
                and (dtype is None or k[1] == dtype)]

    for m in others:
        missing = len(tdt) - len(matched(m))
        if missing:
            out(f"Note: {missing} `tdt` measurement(s) have no matching `{m}` measurement and are not part of the "
                f"comparison with `{m}`.\n")

    out("### Overall (all compressors)\n")
    out("Geometric means over matched (dataset, compressor) pairs. CR = compression ratio; CT / DT = compression / "
        "decompression throughput in GB/s.\n")
    out(HEADER.format(first="precision", b="baseline"))
    present = [p for p in PRECISIONS if any(k[1] == p for k in tdt)]
    for label, dtype in [("all", None)] + [(p, p) for p in present]:
        for m in others:
            out(line(label, m, comparison(tdt, methods[m], matched(m, dtype=dtype))))
    out("")

    out("### Per compressor\n")
    out(HEADER.format(first="compressor", b="baseline"))
    for c in codecs:
        for m in others:
            out(line(c, m, comparison(tdt, methods[m], matched(m, codec=c))))
    out("")

    if len(present) > 1:
        out("### Per compressor and precision\n")
        out(HEADER.format(first="compressor / precision", b="baseline"))
        for c in codecs:
            for p in present:
                for m in others:
                    keys = matched(m, codec=c, dtype=p)
                    if keys:
                        out(line(f"{c} / {p}", m, comparison(tdt, methods[m], keys)))
        out("")

    insp = [num(r, "inspection_s") * 1e3 for r in tdt.values() if r.get("inspection_s")]
    pct = [num(r, "inspection_pct_of_comp") for r in tdt.values() if r.get("inspection_pct_of_comp")]
    meta = [num(r, "metadata_pct") for r in tdt.values()]
    if insp:
        out("### TDT overheads\n")
        out(f"* Inspection (sampling, features, clustering, selection; included in the TDT compression time): "
            f"mean {sum(insp) / len(insp):.3f} ms, max {max(insp):.3f} ms; "
            f"{sum(pct) / len(pct):.2f}% of the compression time on average, {max(pct):.2f}% at most.")
        out(f"* Metadata (header and stream index; included in the compressed size): "
            f"{min(meta):.4f}% to {max(meta):.4f}% of the compressed size.\n")

    out("### Selected groupings\n")
    out("| dataset | precision | bytes | grouping | groups | selected by |")
    out("|---|---|---:|---|---:|---|")
    seen = set()
    for k, r in tdt.items():
        if k[:3] not in seen:
            seen.add(k[:3])
            out(f"| {r['dataset']} | {r['dtype']} | {r['original_bytes']} | `{r['grouping']}` | {r['k']} | {r['selected_by']} |")
    out("")


def main(paths):
    rows = load(paths)
    out = print
    if not rows:
        print("no measurements found", file=sys.stderr)
        return 2
    out("# Benchmark summary\n")
    out(f"Source: {', '.join(paths)}. These are the measurements in the listed files; they are results of "
        "this machine and build, not the numbers published in the paper.\n")
    out("Throughput is original bytes per wall-clock second in GB/s (1 GB = 1e9 bytes), median of the timed "
        "repetitions. `base` times the compressor call only; `block` and `tdt` are timed end to end in memory "
        "(see docs/BENCHMARKS.md).\n")

    if MALFORMED:
        out(f"Warning: {len(MALFORMED)} malformed line(s) were ignored (in: {', '.join(sorted(set(MALFORMED)))}).\n")
    failed = [r for r in rows if r.get("bitwise_identical") != "yes"]
    good = [r for r in rows if r.get("bitwise_identical") == "yes"]
    if failed:
        out(f"## FAILED bit-exact verification: {len(failed)} measurement(s)\n")
        out("These rows are excluded from every mean below.\n")
        out("| dataset | precision | compressor | method | threads | block bytes | file |")
        out("|---|---|---|---|---:|---:|---|")
        for r in failed:
            out(f"| {r['dataset']} | {r['dtype']} | {r['codec']} | {r['method']} | {r['run_threads']} | "
                f"{r['block_bytes']} | {r['_file']} |")
        out("")
    else:
        out(f"Bit-exact reconstruction: all {len(rows)} measurements verified.\n")

    # Group by run configuration, then by the configuration of the pipeline rows.
    runs = defaultdict(list)
    for r in good:
        runs[run_key(r)].append(r)
    sections = []
    duplicates = 0
    for rk, rr in runs.items():
        subs = list(OrderedDict.fromkeys((r["checksum"], r["config"]) for r in rr if r["method"] == "tdt")) or [None]
        for sub in subs:
            sel = OrderedDict()
            for r in rr:
                if r["method"] == "base" or sub is None:
                    ok = True
                elif r["method"] == "block":
                    ok = r["checksum"] == sub[0]
                elif r["method"] == "tdt":
                    ok = (r["checksum"], r["config"]) == sub
                elif r["method"].startswith("legacy"):
                    ok = True
                else:  # optional pipeline methods: same checksum setting as the tdt rows
                    ok = r["checksum"] == sub[0]
                if not ok:
                    continue
                key = (r["method"], r.get("config", "")) + pair_key(r)
                if key in sel:
                    duplicates += 1
                sel[key] = r
            # An optional method measured with several configurations on the same
            # pair (e.g. two --set variants) is kept apart by name.
            variants = defaultdict(set)
            for (m, cfg, *pk), r in sel.items():
                variants[(m, tuple(pk))].add(cfg)
            split = {m for (m, _), cfgs in variants.items() if len(cfgs) > 1 and m not in ("tdt", "base", "block")}
            final = []
            for (m, cfg, *_), r in sel.items():
                if m in split:
                    r = dict(r, method=f"{m} [{cfg}]")
                final.append(r)
            title = (f"Configuration: {rk[0]} thread(s), {int(rk[1]) // 1024} KiB blocks, {rk[2]} repetition(s) "
                     f"+ {rk[3]} warm-up, SIMD {rk[4]}")
            if sub is not None:
                title += f", checksums {'on' if sub[0] == '1' else 'off'}"
            sections.append((title, sub[1] if sub else None, final))
    if len(sections) > 1:
        out(f"The input holds {len(sections)} different configurations. They are summarised separately and never "
            "combined.\n")
    if duplicates:
        out(f"Warning: {duplicates} experiment(s) were measured more than once; the last measurement in input order "
            "is used.\n")
    for title, cfg, final in sections:
        section(title, final, out)
        if cfg:
            out(f"TDT configuration of this section: `{cfg}`\n")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if len(sys.argv) > 1 else 2)
    for path in sys.argv[1:]:
        try:
            open(path).close()
        except OSError as e:
            print(f"summarize_results.py: cannot read '{path}': {e.strerror}", file=sys.stderr)
            sys.exit(2)
    sys.exit(main(sys.argv[1:]))
