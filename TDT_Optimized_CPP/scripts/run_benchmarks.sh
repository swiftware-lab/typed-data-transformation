#!/usr/bin/env bash
# Benchmarks Base, Block and TDT on one file, on every dataset of a directory,
# or on the built-in synthetic suite. Writes one CSV, the run configuration,
# the machine description and a Markdown summary into the output directory.
#
# usage: scripts/run_benchmarks.sh [options]
#
# input (default: the built-in synthetic suite)
#   -i FILE      benchmark one raw binary file (may be given several times)
#   -d DIR       benchmark every *.f16, *.f32 and *.f64 file in DIR
#   -T TYPE      f16, f32 or f64. With -d: only files of this precision.
#                With -i: the precision of a file that has another extension
#   -s           also run the synthetic suite when -i/-d is given
#   -n VALUES    values per synthetic dataset (default 33554432)
#
# what to run
#   -c CODECS    comma-separated compressors (default: zstd,lz4,snappy,zlib,bzip2;
#                also fastlz, huffman; "all" = every compressor in the build)
#   -m METHODS   comma-separated methods (default: base,block,tdt;
#                optional: tdt-value,tdt-single,byteshuffle - see docs/ABLATION.md)
#   -t THREADS   threads for the parallel methods (default: all cores)
#   -k KIB       block size in KiB (default 256)
#   -l LEVEL     compression level (default: each compressor's default; needs one -c entry)
#   -r REPEAT    timed repetitions per measurement (default 5)
#   -w WARMUP    untimed warm-up runs per measurement (default 1)
#
# output
#   -o DIR       output directory (default: results)
#   -R           resume the most recent run in the output directory: measurements
#                already in its CSV are skipped. The options must be the same as
#                in the interrupted run, otherwise the script stops.
#   -b DIR       build directory (default: build)
#   -h           this help
#
# examples
#   scripts/run_benchmarks.sh -i my_data.f32
#   scripts/run_benchmarks.sh -d /path/to/datasets -o results/my_run -t 16
#   scripts/run_benchmarks.sh -d /path/to/datasets -o results/my_run -t 16 -R
set -uo pipefail

usage() { sed -n '2,37p' "$0" | sed 's/^# \{0,1\}//'; }
fail()  { echo "run_benchmarks.sh: $*" >&2; exit 2; }

BUILD=build; OUT=results; DATA=""; TYPE=""; THREADS=0; BLOCK=256; LEVEL=""; REPEAT=5; WARMUP=1
CODECS=""; METHODS=""; SYNTH=0; VALUES=33554432; RESUME=0
INPUTS=()
while getopts "b:i:d:T:o:t:k:l:r:w:c:m:sn:Rh" opt; do
  case "$opt" in
    b) BUILD=$OPTARG;; i) INPUTS+=("$OPTARG");; d) DATA=$OPTARG;; T) TYPE=$OPTARG;; o) OUT=$OPTARG;;
    t) THREADS=$OPTARG;; k) BLOCK=$OPTARG;; l) LEVEL=$OPTARG;; r) REPEAT=$OPTARG;; w) WARMUP=$OPTARG;;
    c) CODECS=$OPTARG;; m) METHODS=$OPTARG;; s) SYNTH=1;; n) VALUES=$OPTARG;; R) RESUME=1;;
    h) usage; exit 0;;
    *) echo "try: $0 -h" >&2; exit 2;;
  esac
done
shift $((OPTIND - 1))
[ $# -eq 0 ] || fail "unexpected argument '$1' (try -h)"

# ---- validate everything before starting ----
BENCH="$BUILD/benchmarks/tdt_bench"
TDT="$BUILD/tdt"
[ -x "$BENCH" ] || fail "'$BENCH' not found. Build first: cmake -S . -B $BUILD -DCMAKE_BUILD_TYPE=Release -DTDT_FETCH_MISSING=ON && cmake --build $BUILD -j"
is_uint() { [[ "$1" =~ ^[0-9]+$ ]]; }
is_uint "$THREADS" || fail "-t expects a non-negative integer, got '$THREADS'"
{ is_uint "$BLOCK" && [ "$BLOCK" -ge 1 ]; }   || fail "-k expects a block size in KiB (>= 1), got '$BLOCK'"
{ is_uint "$REPEAT" && [ "$REPEAT" -ge 1 ]; } || fail "-r expects an integer >= 1, got '$REPEAT'"
is_uint "$WARMUP" || fail "-w expects a non-negative integer, got '$WARMUP'"
{ is_uint "$VALUES" && [ "$VALUES" -ge 1 ]; } || fail "-n expects an integer >= 1, got '$VALUES'"
[ -z "$LEVEL" ] || [[ "$LEVEL" =~ ^-?[0-9]+$ ]] || fail "-l expects an integer, got '$LEVEL'"
case "$TYPE" in ""|f16|f32|f64) ;; *) fail "-T expects f16, f32 or f64, got '$TYPE'";; esac

AVAILABLE=$("$TDT" codecs 2>/dev/null | awk '{print $1}' | tr '\n' ' ')
if [ -n "$CODECS" ] && [ "$CODECS" != all ]; then
  IFS=',' read -r -a _c <<< "$CODECS"
  for c in "${_c[@]}"; do
    case " $AVAILABLE " in *" $c "*) ;; *) fail "compressor '$c' is not available in this build (available: $AVAILABLE)";; esac
  done
  [ -z "$LEVEL" ] || [ "${#_c[@]}" -eq 1 ] || fail "-l needs exactly one compressor in -c"
elif [ -n "$LEVEL" ]; then
  fail "-l needs exactly one compressor in -c"
fi
if [ -n "$METHODS" ] && [ "$METHODS" != all ]; then
  IFS=',' read -r -a _m <<< "$METHODS"
  for m in "${_m[@]}"; do
    case "$m" in base|block|tdt|tdt-value|tdt-single|byteshuffle|legacy-newtdt|legacy-taco|legacy-clustering) ;;
      *) fail "unknown method '$m' (base, block, tdt, tdt-value, tdt-single, byteshuffle)";; esac
  done
fi

FILES=(); FTYPES=()
add_file() {  # path, explicit type or ""
  local f=$1 t=$2 ext
  [ -f "$f" ] || fail "input file '$f' does not exist"
  [ -r "$f" ] || fail "input file '$f' is not readable"
  [ -s "$f" ] || fail "input file '$f' is empty"
  ext=$(printf '%s' "${f##*.}" | tr '[:upper:]' '[:lower:]')
  if [ -z "$t" ]; then
    case "$ext" in f16|f32|f64) t=$ext;;
      *) fail "cannot tell the precision of '$f' from its extension; pass -T f16, -T f32 or -T f64";; esac
  fi
  FILES+=("$f"); FTYPES+=("$t")
}
for f in ${INPUTS[@]+"${INPUTS[@]}"}; do add_file "$f" "$TYPE"; done
if [ -n "$DATA" ]; then
  [ -d "$DATA" ] || fail "dataset directory '$DATA' does not exist"
  shopt -s nullglob
  found=0
  for ext in f16 f32 f64; do
    [ -z "$TYPE" ] || [ "$TYPE" = "$ext" ] || continue
    for f in "$DATA"/*."$ext"; do add_file "$f" "$ext"; found=1; done
  done
  shopt -u nullglob
  [ "$found" = 1 ] || fail "no ${TYPE:+.$TYPE }dataset found in '$DATA' (expected raw binary files named *.f16, *.f32 or *.f64; see the README)"
fi
[ "${#FILES[@]}" -gt 0 ] || SYNTH=1

# ---- output files and recorded configuration ----
mkdir -p "$OUT" || fail "cannot create output directory '$OUT'"
CONFIG="threads=$THREADS block_kib=$BLOCK level=${LEVEL:-default} repeat=$REPEAT warmup=$WARMUP codecs=${CODECS:-default} methods=${METHODS:-default}"
if [ "$RESUME" = 1 ]; then
  CSV=$(ls -t "$OUT"/benchmark_*.csv 2>/dev/null | head -1)
  [ -n "$CSV" ] || fail "-R: no earlier run (benchmark_*.csv) found in '$OUT'"
  BASE=${CSV%.csv}
  if [ -f "$BASE.config.txt" ]; then
    OLD=$(sed -n '1p' "$BASE.config.txt")
    [ "$OLD" = "$CONFIG" ] || fail "-R: the options differ from the interrupted run and would mix configurations.
  interrupted run: $OLD
  this run:        $CONFIG
Use the same options, or start a new run without -R."
  fi
  echo "resuming $CSV"
else
  STAMP=$(date +%Y%m%d_%H%M%S)
  BASE="$OUT/benchmark_$STAMP"
  CSV="$BASE.csv"
  [ ! -e "$CSV" ] || fail "'$CSV' already exists; wait a second or use -R to resume it"
  echo "$CONFIG" > "$BASE.config.txt"
fi
{
  echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)$([ "$RESUME" = 1 ] && echo ' (resumed)')"
  echo "configuration: $CONFIG"
  echo "host: $(uname -srm)"
  echo "cpu: $(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2- | sed 's/^ //')"
  echo "logical cpus: $(nproc 2>/dev/null || echo '?')"
  echo "memory: $(awk '/MemTotal/ {printf "%.1f GiB", $2/1048576}' /proc/meminfo 2>/dev/null)"
  echo "compiler: $(${CXX:-c++} --version 2>/dev/null | head -1)"
  echo "tdt: $("$TDT" version 2>/dev/null || echo unknown)"
  echo "compressors in this build: $AVAILABLE"
  echo "datasets: ${#FILES[@]} file(s)$([ "$SYNTH" = 1 ] && echo ' + synthetic suite')"
  echo
} >> "$BASE.env.txt"
tail -n 11 "$BASE.env.txt"

args=(--block-kb "$BLOCK" --repeat "$REPEAT" --warmup "$WARMUP" --csv "$CSV" --resume)
[ "$THREADS" != 0 ] && args+=(--threads "$THREADS")
[ -n "$CODECS" ] && args+=(--codecs "$CODECS")
[ -n "$METHODS" ] && args+=(--methods "$METHODS")
[ -n "$LEVEL" ] && args+=(--level "$LEVEL")

FAILED=0
run() {  # label, tdt_bench arguments...
  local label=$1 rc; shift
  echo
  echo "=== $label"
  "$BENCH" "$@" "${args[@]}"; rc=$?
  if [ "$rc" = 1 ]; then FAILED=$((FAILED + 1));
  elif [ "$rc" != 0 ]; then echo "run_benchmarks.sh: tdt_bench stopped with status $rc; results so far are in $CSV (continue with -R)" >&2; exit "$rc"; fi
}
total=${#FILES[@]}
for ((n = 0; n < total; n++)); do
  f=${FILES[$n]}
  name=$(basename "$f"); name=${name%.*}; name=${name//[,\"]/_}
  run "[$((n + 1))/$total] $f" --input "$f" --type "${FTYPES[$n]}" --name "$name"
done
if [ "$SYNTH" = 1 ]; then
  for type in f32 f64; do
    [ -z "$TYPE" ] || [ "$TYPE" = "$type" ] || continue
    for kind in smooth walk decimal sparse mixed noise; do
      run "synthetic $kind $type" --synthetic "$kind" --type "$type" --values "$VALUES"
    done
  done
  if [ -z "$TYPE" ] || [ "$TYPE" = f16 ]; then
    run "synthetic smooth f16" --synthetic smooth --type f16 --values "$VALUES"
  fi
fi

echo
if command -v python3 >/dev/null; then
  if python3 "$(dirname "$0")/summarize_results.py" "$CSV" > "$BASE.summary.md"; then
    echo "summary: $BASE.summary.md"
  else
    echo "run_benchmarks.sh: the summary could not be produced (see above)" >&2
  fi
fi
echo "results: $CSV"
echo "configuration and machine: $BASE.config.txt, $BASE.env.txt"
if [ "$FAILED" != 0 ]; then
  echo "run_benchmarks.sh: $FAILED dataset(s) had bit-exact verification failures (marked NO in the CSV)" >&2
  exit 1
fi
