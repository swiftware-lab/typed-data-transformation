# #!/usr/bin/env python3
# import argparse, bz2, csv, hashlib, math, struct
# from pathlib import Path
# from typing import List, Optional
#
# SEP = '|'
# EXPECTED = 141_123_827                 # reference count (will warn if different)
# BUF_MAX_VALS = 1_000_000               # flush threshold for BIN buffer
#
# def open_text(path: Path):
#     if str(path).endswith('.bz2'):
#         return bz2.open(path, mode='rt', encoding='utf-8', errors='replace')
#     return open(path, mode='rt', encoding='utf-8', errors='replace')
#
# def first_line_nf(path: Path) -> int:
#     with open_text(path) as f:
#         line = f.readline()
#     if not line:
#         raise ValueError(f"Empty/unreadable file: {path}")
#     return len(line.rstrip('\n').split(SEP))
#
# def split_pipe_csv(line: str) -> Optional[List[str]]:
#     # Try Python CSV first (tolerant-ish)
#     try:
#         reader = csv.reader([line], delimiter=SEP, quotechar='"',
#                             escapechar='\\', doublequote=True, strict=False)
#         return next(reader)
#     except Exception:
#         pass
#     # Fallback: tolerant state machine that ignores unbalanced quotes
#     out, buf, in_quote = [], [], False
#     i, L = 0, len(line)
#     while i < L:
#         ch = line[i]
#         if ch == '"':
#             if in_quote and i + 1 < L and line[i+1] == '"':  # "" -> "
#                 buf.append('"'); i += 2; continue
#             in_quote = not in_quote; i += 1; continue
#         if ch == SEP and not in_quote:
#             out.append(''.join(buf)); buf.clear(); i += 1; continue
#         if ch not in ('\r','\n'):
#             buf.append(ch)
#         i += 1
#     out.append(''.join(buf))
#     return out
#
# def write_sha256(bin_path: Path):
#     h = hashlib.sha256()
#     with open(bin_path, 'rb') as f:
#         for b in iter(lambda: f.read(8 * 1024 * 1024), b''):
#             h.update(b)
#     (bin_path.parent / (bin_path.stem + '.sha256')).write_text(h.hexdigest() + '\n', encoding='utf-8')
#
# def export_one_column(src: Path, col_1based: int, out_dir: Path,
#                       write_tsv: bool = True, tsv_header: bool = True) -> int:
#     """
#     Extract 1-based positional column from pipe CSV and write:
#       - ALP-style BIN (float64 LE, values only, no header)
#       - One-column TSV (optional), column name 'value' (unless tsv_header=False)
#     Returns: count of numeric values written (non-null).
#     """
#     col0 = col_1based - 1
#     out_dir.mkdir(parents=True, exist_ok=True)
#
#     bin_path = out_dir / f"Gov_{col_1based}.bin"
#     tsv_path = out_dir / f"Gov_{col_1based}.tsv" if write_tsv else None
#
#     total_vals = 0
#     bin_buf = bytearray()
#
#     with open(bin_path, 'wb') as bout, open_text(src) as fin:
#         # TSV writer
#         tsv_file = open(tsv_path, 'w', encoding='utf-8', newline='') if write_tsv else None
#         if tsv_file:
#             if tsv_header:
#                 tsv_file.write("value\n")
#
#         for line in fin:
#             if not line or line == '\n' or line == '\r\n':
#                 continue
#             fields = split_pipe_csv(line)
#             if not fields or len(fields) <= col0:
#                 continue
#             v = fields[col0].strip()
#             if not v or v.lower() == 'null':
#                 continue
#             try:
#                 vv = v.replace(',', '')  # drop thousands separators just in case
#                 x = float(vv)
#                 if math.isnan(x) or math.isinf(x):
#                     continue
#             except Exception:
#                 continue
#
#             # BIN: pack as IEEE-754 float64 LE
#             bin_buf.extend(struct.pack('<d', x))
#             total_vals += 1
#             if write_tsv:
#                 # TSV: print with enough precision to round-trip a double (~17 sig figs)
#                 tsv_file.write(f"{x:.17g}\n")
#
#             if total_vals % BUF_MAX_VALS == 0:
#                 bout.write(bin_buf); bin_buf.clear()
#
#         if bin_buf:
#             bout.write(bin_buf)
#         if tsv_file:
#             tsv_file.close()
#
#     # Sidecars
#     (out_dir / f"Gov_{col_1based}.count.txt").write_text(str(total_vals) + '\n', encoding='utf-8')
#     write_sha256(bin_path)
#
#     print(f"[ok] Gov/{col_1based} from {src.name}: wrote {total_vals:,} values -> {bin_path.name}"
#           + (f", {tsv_path.name}" if write_tsv else ""))
#     if total_vals != EXPECTED:
#         print(f"      [warn] count {total_vals:,} != expected {EXPECTED:,}. "
#               "Confirm you have the exact wide CSV used by the benchmark.")
#     return total_vals
#
# def main():
#     ap = argparse.ArgumentParser(description="Export Gov/30 and Gov/40 to ALP .bin + TSV (tolerant parser).")
#     ap.add_argument("--dir", required=True, help="Folder with CommonGovernment *.csv(.bz2)")
#     ap.add_argument("--out-dir", required=True, help="Output folder")
#     ap.add_argument("--all", action="store_true",
#                     help="Export from all files (otherwise stop after first file producing both).")
#     ap.add_argument("--no-tsv", action="store_true", help="Do not write TSV sidecar files.")
#     ap.add_argument("--no-tsv-header", action="store_true", help="TSV has no header row.")
#     args = ap.parse_args()
#
#     src_dir = Path(args.dir)
#     out_dir = Path(args.out_dir)
#     files = sorted(list(src_dir.glob("*.csv.bz2")) + list(src_dir.glob("*.csv")))
#     if not files:
#         raise SystemExit(f"No .csv(.bz2) files found in: {src_dir}")
#
#     print(f"[info] scanning {len(files)} files in {src_dir}")
#     got30 = got40 = False
#
#     for f in files:
#         try:
#             nf = first_line_nf(f)
#         except Exception as e:
#             print(f"[skip] {f.name}: {e}")
#             continue
#
#         print(f"[probe] {f.name}: NF(first line)={nf}")
#         did_any = False
#
#         if nf >= 30 and not got30:
#             try:
#                 export_one_column(f, 30, out_dir, write_tsv=not args.no_tsv, tsv_header=not args.no_tsv_header)
#                 got30 = True; did_any = True
#             except Exception as e:
#                 print(f"[error] Gov/30 from {f.name}: {e}")
#
#         if nf >= 40 and not got40:
#             try:
#                 export_one_column(f, 40, out_dir, write_tsv=not args.no_tsv, tsv_header=not args.no_tsv_header)
#                 got40 = True; did_any = True
#             except Exception as e:
#                 print(f"[error] Gov/40 from {f.name}: {e}")
#
#         if got30 and got40 and not args.all:
#             print("[info] exported both Gov/30 and Gov/40; stopping (use --all to continue).")
#             break
#
#         if not did_any:
#             print(f"[info] {f.name}: not wide enough or no numeric values in requested columns.")
#
# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
import argparse, bz2, csv, hashlib, math, struct
from pathlib import Path
from typing import List, Optional

SEP = '|'
EXPECTED = 141_123_827                 # reference count (warn if different)
BUF_MAX_VALS = 1_000_000               # flush threshold for BIN buffer

def open_text(path: Path):
    if str(path).endswith('.bz2'):
        return bz2.open(path, mode='rt', encoding='utf-8', errors='replace')
    return open(path, mode='rt', encoding='utf-8', errors='replace')

def first_line_nf(path: Path) -> int:
    with open_text(path) as f:
        line = f.readline()
    if not line:
        raise ValueError(f"Empty/unreadable file: {path}")
    return len(line.rstrip('\n').split(SEP))

def split_pipe_csv(line: str) -> Optional[List[str]]:
    try:
        reader = csv.reader([line], delimiter=SEP, quotechar='"',
                            escapechar='\\', doublequote=True, strict=False)
        return next(reader)
    except Exception:
        pass
    # tolerant fallback
    out, buf, in_quote = [], [], False
    i, L = 0, len(line)
    while i < L:
        ch = line[i]
        if ch == '"':
            if in_quote and i + 1 < L and line[i+1] == '"':
                buf.append('"'); i += 2; continue
            in_quote = not in_quote; i += 1; continue
        if ch == SEP and not in_quote:
            out.append(''.join(buf)); buf.clear(); i += 1; continue
        if ch not in ('\r','\n'):
            buf.append(ch)
        i += 1
    out.append(''.join(buf))
    return out

def write_sha256(bin_path: Path):
    h = hashlib.sha256()
    with open(bin_path, 'rb') as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(b)
    (bin_path.parent / (bin_path.stem + '.sha256')).write_text(h.hexdigest() + '\n', encoding='utf-8')

def export_one_column(src: Path, col_1based: int, out_dir: Path,
                      write_tsv: bool = True, tsv_header: bool = True) -> int:
    """
    Extract 1-based positional column from pipe CSV and write:
      - ALP-style BIN (float64 LE, values only, no header)
      - One-column TSV (optional), header 'value'
    Returns: count of numeric values written (non-null).
    """
    col0 = col_1based - 1
    out_dir.mkdir(parents=True, exist_ok=True)

    bin_path = out_dir / f"Gov_{col_1based}.bin"
    tsv_path = out_dir / f"Gov_{col_1based}.tsv" if write_tsv else None

    total_vals = 0
    bin_buf = bytearray()

    with open(bin_path, 'wb') as bout, open_text(src) as fin:
        tsv_file = open(tsv_path, 'w', encoding='utf-8', newline='') if write_tsv else None
        if tsv_file and tsv_header:
            tsv_file.write("value\n")

        for line in fin:
            if not line or line == '\n' or line == '\r\n':
                continue
            fields = split_pipe_csv(line)
            if not fields or len(fields) <= col0:
                continue
            v = fields[col0].strip()
            if not v or v.lower() == 'null':
                continue
            try:
                vv = v.replace(',', '')  # remove thousands separators
                x = float(vv)
                if math.isnan(x) or math.isinf(x):
                    continue
            except Exception:
                continue

            bin_buf.extend(struct.pack('<d', x))
            total_vals += 1
            if tsv_file:
                tsv_file.write(f"{x:.17g}\n")

            if total_vals % BUF_MAX_VALS == 0:
                bout.write(bin_buf); bin_buf.clear()

        if bin_buf:
            bout.write(bin_buf)
        if tsv_file:
            tsv_file.close()

    (out_dir / f"Gov_{col_1based}.count.txt").write_text(str(total_vals) + '\n', encoding='utf-8')
    write_sha256(bin_path)

    print(f"[ok] Gov/{col_1based} from {src.name}: wrote {total_vals:,} values -> {bin_path.name}"
          + (f", {tsv_path.name}" if write_tsv else ""))
    if total_vals != EXPECTED:
        print(f"      [warn] count {total_vals:,} != expected {EXPECTED:,}. "
              "Confirm you have the exact wide CSV used by the benchmark.")
    return total_vals

def parse_cols(arg: str) -> List[int]:
    cols = []
    for part in arg.split(','):
        part = part.strip()
        if not part: continue
        cols.append(int(part))
    return cols

def main():
    ap = argparse.ArgumentParser(description="Export Gov/<cols> to ALP .bin + TSV (tolerant parser).")
    ap.add_argument("--dir", required=True, help="Folder with CommonGovernment *.csv(.bz2)")
    ap.add_argument("--out-dir", required=True, help="Output folder")
    ap.add_argument("--cols", default="26,30,31,40",
                    help="Comma-separated 1-based column indices to export (default: 26,30,31,40)")
    ap.add_argument("--all", action="store_true",
                    help="Export from all files (otherwise stop after first file that provides all requested columns).")
    ap.add_argument("--no-tsv", action="store_true", help="Do not write TSV sidecar files.")
    ap.add_argument("--no-tsv-header", action="store_true", help="TSV has no header row.")
    args = ap.parse_args()

    targets = parse_cols(args.cols)
    need_max = max(targets)

    src_dir = Path(args.dir)
    out_dir = Path(args.out_dir)
    files = sorted(list(src_dir.glob("*.csv.bz2")) + list(src_dir.glob("*.csv")))
    if not files:
        raise SystemExit(f"No .csv(.bz2) files found in: {src_dir}")

    print(f"[info] scanning {len(files)} files in {src_dir}")
    done = {c: False for c in targets}

    for f in files:
        # quick width check
        try:
            nf = first_line_nf(f)
        except Exception as e:
            print(f"[skip] {f.name}: {e}")
            continue
        print(f"[probe] {f.name}: NF(first line)={nf}")

        did_any = False
        for col in targets:
            if done[col]:
                continue
            if nf >= col:
                try:
                    export_one_column(f, col, out_dir, write_tsv=not args.no_tsv, tsv_header=not args.no_tsv_header)
                    done[col] = True
                    did_any = True
                except Exception as e:
                    print(f"[error] Gov/{col} from {f.name}: {e}")
            else:
                print(f"[info] {f.name}: not wide enough for column {col} (NF={nf})")

        # stop early if all targets done and not --all
        if all(done.values()) and not args.all:
            print("[info] exported all requested columns; stopping (use --all to continue).")
            break

        if not did_any:
            print(f"[info] {f.name}: no requested columns available or no numeric values found.")

if __name__ == "__main__":
    main()
