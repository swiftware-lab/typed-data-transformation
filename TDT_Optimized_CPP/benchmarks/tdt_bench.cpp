// tdt_bench: reproducible in-memory benchmark driver.
//
// For every (dataset, compressor) pair it measures, on identical bytes, block
// size, level and thread count:
//
//   default methods
//     base         the compressor applied once to the whole buffer on one thread   (paper "Base")
//     block        blocked parallel compression without TDT                        (paper "Block")
//     tdt          TDT: inspection, same-component packing, independent groups     (paper "TDT")
//   optional methods (--methods; see docs/ABLATION.md)
//     tdt-value    TDT with same-value packing
//     tdt-single   TDT packing, the packed block compressed as one stream
//     byteshuffle  one group per byte position, the packed block compressed as one stream
//     legacy-newtdt, legacy-taco, legacy-clustering   earlier implementations (only when configured)
//
// WHAT IS TIMED (wall clock, in memory; file I/O and the allocation of the
// destination buffers are never included):
//   * base   compression: the backend call(s) only. Decompression: the backend call(s) only.
//   * block, tdt and the optional pipeline methods
//            compression END TO END: inspection (sampling, features, clustering,
//            selection; tdt only), packing, backend compression, checksums if
//            enabled, and assembly of the self-describing container (header,
//            stream index). Decompression END TO END: container parsing and
//            validation, backend decompression, unpacking, checksum verification.
//   * Bit-exact verification runs after EVERY repetition, outside the timed
//     intervals. The destination buffer is cleared before each repetition.
//   * Stage columns: inspection stages are wall seconds; *_cpu_s columns are CPU
//     seconds summed over all threads, taken from one separate profiled run so
//     that the clock reads do not perturb the timed runs. The profiled run must
//     reproduce the compressed size of the timed runs, otherwise the row fails.
//   * legacy-* rows report the timers of the original code.
// Throughput is original bytes / wall seconds, in GB/s with 1 GB = 1e9 bytes.
#include <algorithm>
#include <chrono>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include <unistd.h>

#include "../tests/data_gen.hpp"
#include "legacy/legacy.hpp"
#include "tdt/tdt.hpp"

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

using Buf = std::vector<std::uint8_t>;

double now() {
  return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

[[noreturn]] void die(const std::string& m) {
  std::fprintf(stderr, "tdt_bench: %s\n", m.c_str());
  std::exit(2);
}

// ---- peak memory (Linux): reset the high-water mark, then read it back ----
void reset_peak_rss() {
  if (std::FILE* f = std::fopen("/proc/self/clear_refs", "w")) {
    std::fputs("5", f);
    std::fclose(f);
  }
}
double status_mib(const char* key) {
  std::ifstream f("/proc/self/status");
  std::string line;
  while (std::getline(f, line))
    if (line.rfind(key, 0) == 0) return std::strtod(line.c_str() + std::strlen(key) + 1, nullptr) / 1024.0;
  return -1.0;
}

double median(std::vector<double> v) {
  if (v.empty()) return 0;
  std::sort(v.begin(), v.end());
  return v.size() % 2 ? v[v.size() / 2] : 0.5 * (v[v.size() / 2 - 1] + v[v.size() / 2]);
}
double best(const std::vector<double>& v) { return v.empty() ? 0 : *std::min_element(v.begin(), v.end()); }

struct Options {
  std::string input, name, type, synthetic, csv = "benchmark_results.csv", write_input;
  std::size_t values = 16u << 20;
  std::vector<std::string> codecs, methods;
  std::size_t block_kb = 256;
  int threads = 0, warmup = 1, repeat = 5, level = tdt::kDefaultLevel;
  bool checksum = false, append = false, resume = false;
  std::string grouping;
  std::vector<std::pair<std::string, std::string>> sets;  // method options, in order
  std::uint64_t seed = 1;
};

std::vector<std::string> split(const std::string& s) {
  std::vector<std::string> out;
  std::stringstream ss(s);
  for (std::string item; std::getline(ss, item, ',');)
    if (!item.empty()) out.push_back(item);
  return out;
}

const char* const kDefaultCodecs[] = {"zstd", "lz4", "snappy", "zlib", "bzip2"};
const char* const kDefaultMethods[] = {"base", "block", "tdt"};
const char* const kOptionalMethods[] = {"tdt-value", "tdt-single", "byteshuffle",
                                        "legacy-newtdt", "legacy-taco", "legacy-clustering"};

const char* kHelp = R"HELP(tdt_bench - in-memory benchmark of TDT against the plain and the blocked compressor

usage:
  tdt_bench --input FILE [--type f16|f32|f64] [options]
  tdt_bench --synthetic KIND [--type f32] [--values N] [options]

input
  --input FILE        raw little-endian binary file of floating-point values (no header)
  --type T            f16, f32 or f64. Default: from the extension .f16/.f32/.f64;
                      required for any other file name
  --synthetic KIND    generate data instead: smooth walk decimal sparse mixed noise constant
  --values N          number of synthetic values (default 16777216)
  --name NAME         dataset name written to the CSV (default: file name / synthetic kind)

what to run
  --codecs a,b,...    compressors. Default: zstd,lz4,snappy,zlib,bzip2 (those in this build).
                      Also available: fastlz, huffman, store. "all" = every compressor in the build
  --methods a,b,...   Default: base,block,tdt
                      Optional: tdt-value, tdt-single, byteshuffle (docs/ABLATION.md);
                      legacy-newtdt, legacy-taco, legacy-clustering (only if configured at build time).
                      "all" = default + optional methods available in this build
  --level N           compression level (default: each compressor's default; needs one --codecs entry)
  --block-kb N        block size in KiB (default 256)
  --threads N         threads for the parallel methods (default: all)
  --warmup N          untimed warm-up runs per method (default 1)
  --repeat N          timed runs per method (default 5); the median is reported
  --checksum          store and verify per-block checksums inside the timed runs

output
  --csv FILE          result file (default benchmark_results.csv); overwritten unless --append/--resume
  --append            append rows to an existing CSV
  --resume            like --append, and skip every measurement the CSV already holds with the
                      same dataset, size, compressor, level, method, threads, block size,
                      repetitions and configuration

advanced
  --preset NAME       default | legacy-python | legacy-cpp, applied to the TDT rows
  --set name=value    any option of `tdt options` (repeatable), e.g. --set metric=db
  --grouping SPEC     use a fixed grouping instead of inspection
  --write-input FILE  write the input (e.g. the synthetic data) to FILE and exit
  --no-streaming      ablation: never use non-temporal stores
  --scalar            ablation: disable the SIMD kernels

Every repetition is verified bit for bit outside the timed interval. Exit status:
0 = success, 1 = a reconstruction mismatch was recorded, 2 = invalid arguments.
)HELP";

long long number(const std::string& opt, const std::string& v, long long lo, long long hi) {
  char* end = nullptr;
  const long long x = std::strtoll(v.c_str(), &end, 10);
  if (end == v.c_str() || *end) die("option " + opt + ": '" + v + "' is not an integer");
  if (x < lo || x > hi)
    die("option " + opt + ": " + v + " is out of range (" + std::to_string(lo) + " .. " + std::to_string(hi) + ")");
  return x;
}

Options parse(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    const std::string k = argv[i];
    auto val = [&]() -> std::string {
      if (i + 1 >= argc) die("option " + k + " needs a value");
      return argv[++i];
    };
    if (k == "--input") o.input = val();
    else if (k == "--synthetic") o.synthetic = val();
    else if (k == "--write-input") o.write_input = val();
    else if (k == "--values") o.values = static_cast<std::size_t>(number(k, val(), 1, 1LL << 34));
    else if (k == "--type") o.type = val();
    else if (k == "--name") o.name = val();
    else if (k == "--codecs") o.codecs = split(val());
    else if (k == "--methods") o.methods = split(val());
    else if (k == "--block-kb") o.block_kb = static_cast<std::size_t>(number(k, val(), 1, 1 << 20));
    else if (k == "--threads") o.threads = static_cast<int>(number(k, val(), 0, 4096));
    else if (k == "--level") o.level = static_cast<int>(number(k, val(), -1000, 1000));
    else if (k == "--grouping") o.grouping = val();
    else if (k == "--preset") o.sets.insert(o.sets.begin(), {"preset", val()});
    else if (k == "--set") {
      const std::string kv = val();
      const auto eq = kv.find('=');
      if (eq == std::string::npos) die("--set expects name=value");
      o.sets.emplace_back(kv.substr(0, eq), kv.substr(eq + 1));
    }
    else if (k == "--checksum") o.checksum = true;
    else if (k == "--warmup") o.warmup = static_cast<int>(number(k, val(), 0, 1000));
    else if (k == "--repeat") o.repeat = static_cast<int>(number(k, val(), 1, 100000));
    else if (k == "--csv") o.csv = val();
    else if (k == "--append") o.append = true;
    else if (k == "--resume") o.resume = o.append = true;
    else if (k == "--seed") o.seed = static_cast<std::uint64_t>(number(k, val(), 0, 1LL << 62));
    else if (k == "--no-streaming") tdt::set_streaming_store_threshold(static_cast<std::size_t>(-1));
    else if (k == "--scalar") tdt::set_simd_level(tdt::SimdLevel::Scalar);
    else if (k == "-h" || k == "--help") {
      std::fputs(kHelp, stdout);
      std::exit(0);
    } else die("unknown option " + k + " (see --help)");
  }
  if (o.input.empty() == o.synthetic.empty()) die("give exactly one of --input or --synthetic (see --help)");
  return o;
}

const tdt::Codec* codec_by_name(const std::string& n) {
  try {
    return &tdt::get_codec(n);
  } catch (const std::exception&) {
    return nullptr;
  }
}

std::string lower_extension(const std::string& path) {
  const auto slash = path.find_last_of("/\\");
  const auto dot = path.find_last_of('.');
  if (dot == std::string::npos || (slash != std::string::npos && dot < slash)) return "";
  std::string e = path.substr(dot + 1);
  for (char& ch : e) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
  return e;
}

// ---- CSV ----
const char* const kCsvHeader =
    "dataset,dtype,original_bytes,codec,level,method,threads,block_bytes,checksum,simd,grouping,k,selected_by,"
    "compressed_bytes,ratio,metadata_bytes,metadata_pct,"
    "comp_gbps_median,comp_gbps_best,decomp_gbps_median,decomp_gbps_best,comp_s_median,decomp_s_median,"
    "sample_s,feature_s,linkage_s,selection_s,inspection_s,inspection_pct_of_comp,"
    "comp_loop_wall_s,comp_finalize_s,comp_pack_cpu_s,comp_codec_cpu_s,comp_checksum_cpu_s,comp_flush_cpu_s,"
    "decomp_unpack_cpu_s,decomp_codec_cpu_s,decomp_checksum_cpu_s,peak_rss_delta_mib,bitwise_identical,"
    "repeats,warmups,run_threads,config,timing_scope,note";

std::vector<std::string> csv_fields(const std::string& line) {
  std::vector<std::string> out(1);
  bool quoted = false;
  for (char ch : line) {
    if (ch == '"') quoted = !quoted;
    else if (ch == ',' && !quoted) out.emplace_back();
    else if (ch != '\r') out.back().push_back(ch);
  }
  return out;
}

/// Identity of one measurement. Two rows with the same key are the same
/// experiment; --resume skips them.
std::string row_key(const std::string& dataset, const std::string& dtype, std::uint64_t bytes, const std::string& codec,
                    int level, const std::string& method, std::size_t block_bytes, int checksum, int repeats,
                    int warmups, int run_threads, const std::string& config) {
  std::ostringstream k;
  k << dataset << '|' << dtype << '|' << bytes << '|' << codec << '|' << level << '|' << method << '|' << block_bytes
    << '|' << checksum << '|' << repeats << '|' << warmups << '|' << run_threads << '|' << config;
  return k.str();
}

/// Reads the keys of the rows already in `path`. Dies if the file has another
/// column layout (results of different formats must not be mixed in one file).
std::set<std::string> existing_rows(const std::string& path) {
  std::set<std::string> keys;
  std::ifstream f(path);
  std::string line;
  if (!std::getline(f, line)) return keys;
  if (!line.empty() && line.back() == '\r') line.pop_back();
  if (line != kCsvHeader)
    die("'" + path + "' was written with a different column layout; choose another --csv file");
  const std::vector<std::string> h = csv_fields(line);
  auto col = [&](const char* name) { return static_cast<std::size_t>(std::find(h.begin(), h.end(), name) - h.begin()); };
  const std::size_t c_ds = col("dataset"), c_dt = col("dtype"), c_ob = col("original_bytes"), c_co = col("codec"),
                    c_lv = col("level"), c_me = col("method"), c_bb = col("block_bytes"), c_ck = col("checksum"),
                    c_rp = col("repeats"), c_wu = col("warmups"), c_rt = col("run_threads"), c_cf = col("config");
  while (std::getline(f, line)) {
    const std::vector<std::string> v = csv_fields(line);
    if (v.size() != h.size()) continue;  // incomplete last line of an interrupted run
    keys.insert(row_key(v[c_ds], v[c_dt], std::strtoull(v[c_ob].c_str(), nullptr, 10), v[c_co], std::atoi(v[c_lv].c_str()),
                        v[c_me], std::strtoull(v[c_bb].c_str(), nullptr, 10), std::atoi(v[c_ck].c_str()),
                        std::atoi(v[c_rp].c_str()), std::atoi(v[c_wu].c_str()), std::atoi(v[c_rt].c_str()), v[c_cf]));
  }
  return keys;
}

/// An interrupted run can leave an unterminated last line. It is removed so
/// that the next row does not get glued to it.
void drop_partial_last_line(const std::string& path) {
  std::ifstream f(path, std::ios::binary | std::ios::ate);
  const std::streamoff size = f.tellg();
  if (size <= 0) return;
  f.seekg(size - 1);
  if (f.get() == '\n') return;
  std::streamoff keep = size - 1;
  while (keep > 0) {
    f.seekg(keep - 1);
    if (f.get() == '\n') break;
    --keep;
  }
  f.close();
  if (::truncate(path.c_str(), static_cast<off_t>(keep)) != 0) die("cannot repair the incomplete last line of '" + path + "'");
  std::fprintf(stderr, "tdt_bench: note: removed an incomplete last line from %s\n", path.c_str());
}

struct Row {
  std::string method, grouping = "-", rule = "-", scope, note, config = "-";
  int threads = 1, k = 0;
  std::uint64_t compressed = 0, metadata = 0, processed = 0;
  std::vector<double> ct, dt;
  tdt::Stats cstats, dstats;  // from the profiled run
  bool has_stats = false, verified = false, checksum = false;
  double peak_mib = -1;
};

const char* rule_name(tdt::SelectionRule r) {
  switch (r) {
    case tdt::SelectionRule::Metric: return "metric";
    case tdt::SelectionRule::Singleton: return "singleton-rule";
    case tdt::SelectionRule::Degenerate: return "degenerate";
    case tdt::SelectionRule::TooFewComponents: return "two-components";
  }
  return "?";
}

/// The standard compressor applied once to the whole buffer on one thread.
/// Inputs beyond the backend's single-call limit are split into the largest
/// pieces it accepts (noted in the CSV). Timed: the backend calls only.
Row run_base(const tdt::Codec& codec, int level, const Buf& data, const Options& o, Buf& scratch, Buf& restored) {
  Row r;
  r.method = "base";
  r.scope = "backend call(s) only; 1 thread; no blocking, no container";
  const std::size_t piece = std::min(data.size(), codec.max_input());
  const std::size_t pieces = data.empty() ? 0 : (data.size() + piece - 1) / piece;
  if (pieces > 1) r.note = "input split into " + std::to_string(pieces) + " calls (backend size limit)";
  auto ctx = codec.make_context(level);
  std::vector<std::size_t> sizes(pieces);
  std::vector<char> raw(pieces);  // explicit flag: this piece is kept uncompressed
  const std::size_t cap = codec.bound(piece);
  if (scratch.size() < pieces * cap) scratch.resize(pieces * cap);
  r.verified = true;
  for (int it = -o.warmup; it < o.repeat; ++it) {
    std::memset(restored.data(), 0, restored.size());
    const double t0 = now();
    std::size_t total = 0;
    for (std::size_t p = 0; p < pieces; ++p) {
      const std::size_t n = std::min(piece, data.size() - p * piece);
      sizes[p] = ctx->compress(data.data() + p * piece, n, scratch.data() + p * cap, cap);
      raw[p] = sizes[p] == 0;  // the backend cannot represent this input (e.g. FastLZ below 16 bytes)
      if (raw[p]) {
        std::memcpy(scratch.data() + p * cap, data.data() + p * piece, n);
        sizes[p] = n;
      }
      total += sizes[p];
    }
    const double t1 = now();
    for (std::size_t p = 0; p < pieces; ++p) {
      const std::size_t n = std::min(piece, data.size() - p * piece);
      if (raw[p]) std::memcpy(restored.data() + p * piece, scratch.data() + p * cap, n);
      else ctx->decompress(scratch.data() + p * cap, sizes[p], restored.data() + p * piece, n);
    }
    const double t2 = now();
    // Verification of this repetition, outside the timed interval.
    if (std::memcmp(restored.data(), data.data(), data.size()) != 0) r.verified = false;
    if (it >= 0) {
      r.ct.push_back(t1 - t0);
      r.dt.push_back(t2 - t1);
      if (r.compressed && r.compressed != total) {
        r.verified = false;
        r.note += " compressed size differs between repetitions;";
      }
      r.compressed = total;
    }
  }
  r.processed = data.size();
  return r;
}

std::string config_string(const tdt::Config& cfg) {
  if (cfg.mode == tdt::Mode::Blocked) return "blocked";
  std::string s = tdt::describe(cfg);
  if (cfg.grouping) s += " grouping=" + cfg.grouping->to_string();
  return s;
}

/// Any method that runs through the TDT pipeline (block, tdt, tdt-value,
/// tdt-single, byteshuffle). Timed end to end in memory.
Row run_tdt(const char* method, tdt::Config cfg, const Buf& data, const Options& o, Buf& out, Buf& restored) {
  Row r;
  r.method = method;
  r.threads = cfg.threads;
  cfg.checksum = o.checksum;
  r.checksum = o.checksum;
  r.config = config_string(cfg);
  out.resize(std::max(out.size(), tdt::max_compressed_size(data.size(), cfg)));
  std::size_t n = 0;
  tdt::Stats st;
  r.verified = true;
  for (int it = -o.warmup; it < o.repeat; ++it) {
    std::memset(restored.data(), 0, restored.size());
    const double t0 = now();
    const std::size_t size = tdt::compress_into(data.data(), data.size(), cfg, out.data(), out.size(), &st);
    const double t1 = now();
    tdt::decompress_into(out.data(), size, restored.data(), restored.size(), cfg.threads);
    const double t2 = now();
    // Verification of this repetition, outside the timed interval.
    if (std::memcmp(restored.data(), data.data(), data.size()) != 0) r.verified = false;
    if (it >= 0) {
      r.ct.push_back(t1 - t0);
      r.dt.push_back(t2 - t1);
      if (n && n != size) {
        r.verified = false;
        r.note += " compressed size differs between repetitions;";
      }
      n = size;
    }
  }
  // Separate profiled pass for the per-stage CPU breakdown. Sizes, ratio and
  // metadata are reported from the timed runs; the profiled pass must
  // reproduce them and is decoded with its own size.
  cfg.profile = true;
  std::memset(restored.data(), 0, restored.size());
  const std::size_t np = tdt::compress_into(data.data(), data.size(), cfg, out.data(), out.size(), &r.cstats);
  tdt::decompress_into(out.data(), np, restored.data(), restored.size(), cfg.threads, &r.dstats, true);
  if (np != n || std::memcmp(restored.data(), data.data(), data.size()) != 0) {
    r.verified = false;
    r.note += " profiled run did not reproduce the timed runs;";
  }
  r.has_stats = true;
  r.compressed = n;
  r.metadata = st.metadata_bytes;
  r.processed = data.size();
  r.threads = st.threads;
  r.grouping = cfg.mode == tdt::Mode::Blocked ? "-" : st.grouping.to_paper_string();
  r.k = st.k;
  r.rule = cfg.mode == tdt::Mode::Blocked ? "-" : (cfg.grouping ? "fixed" : rule_name(st.rule));
  r.scope = "end to end in memory: inspection+packing+backend+container (no file I/O, no output allocation)";
  return r;
}

}  // namespace

int main(int argc, char** argv) {
  Options o = parse(argc, argv);

  // ---- validate everything before any expensive work ----
  if (o.type.empty()) {
    if (!o.input.empty()) {
      const std::string ext = lower_extension(o.input);
      if (ext == "f16" || ext == "f32" || ext == "f64") o.type = ext;
      else if (ext == "d64") o.type = "f64";
      else die("cannot tell the precision of '" + o.input + "' from its extension; pass --type f16, f32 or f64");
    } else {
      o.type = "f32";
    }
  }
  if (!o.input.empty())
    for (const char* e : {"tsv", "csv", "txt", "json", "npy", "npz", "h5", "hdf5", "nc", "parquet", "tdt"})
      if (lower_extension(o.input) == e)
        die("'" + o.input + "' is not a raw binary array (." + e + "); convert it first (see the README, \"Using TDT on your own data\")");
  tdt::DataType dtype;
  try {
    dtype = tdt::parse_data_type(o.type);
  } catch (const std::exception&) {
    die("--type must be f16, f32 or f64 (got '" + o.type + "')");
  }
  o.type = dtype == tdt::DataType::Float16 ? "f16" : dtype == tdt::DataType::Float32 ? "f32" : "f64";
  const int width = tdt::width_of(dtype);

  std::vector<const tdt::Codec*> codecs;
  if (o.codecs.empty()) {
    for (const char* n : kDefaultCodecs) {
      if (const tdt::Codec* c = codec_by_name(n)) codecs.push_back(c);
      else std::fprintf(stderr, "tdt_bench: note: compressor '%s' is not in this build and is skipped\n", n);
    }
  } else if (o.codecs.size() == 1 && o.codecs[0] == "all") {
    for (const tdt::Codec* c : tdt::available_codecs())
      if (c->id() != tdt::CodecId::Store) codecs.push_back(c);
  } else {
    for (const std::string& n : o.codecs) {
      const tdt::Codec* c = codec_by_name(n);
      if (!c) {
        std::string have;
        for (const tdt::Codec* a : tdt::available_codecs()) have += std::string(have.empty() ? "" : ", ") + a->name();
        die("compressor '" + n + "' is not available in this build (available: " + have + ")");
      }
      codecs.push_back(c);
    }
  }
  if (codecs.empty()) die("no compressor to run");
  if (o.level != tdt::kDefaultLevel && codecs.size() != 1) die("--level needs exactly one compressor in --codecs");

  std::vector<std::string> methods;
  if (o.methods.empty()) {
    methods.assign(std::begin(kDefaultMethods), std::end(kDefaultMethods));
  } else if (o.methods.size() == 1 && o.methods[0] == "all") {
    methods.assign(std::begin(kDefaultMethods), std::end(kDefaultMethods));
    methods.insert(methods.end(), {"tdt-value", "tdt-single", "byteshuffle"});
    if (legacy::newtdt_available()) methods.push_back("legacy-newtdt");
    if (legacy::taco_available()) methods.push_back("legacy-taco");
  } else {
    for (const std::string& m : o.methods) {
      const bool known = std::find_if(std::begin(kDefaultMethods), std::end(kDefaultMethods), [&](const char* x) { return m == x; }) != std::end(kDefaultMethods) ||
                         std::find_if(std::begin(kOptionalMethods), std::end(kOptionalMethods), [&](const char* x) { return m == x; }) != std::end(kOptionalMethods);
      if (!known) die("unknown method '" + m + "' (base, block, tdt, tdt-value, tdt-single, byteshuffle, legacy-newtdt, legacy-taco, legacy-clustering)");
      if ((m == "legacy-newtdt" && !legacy::newtdt_available()) || (m == "legacy-taco" && !legacy::taco_available()) ||
          (m == "legacy-clustering" && !legacy::clustering_available()))
        die("method '" + m + "' was not configured into this build (see docs/BENCHMARKS.md)");
      methods.push_back(m);
    }
  }
  auto want = [&](const char* m) { return std::find(methods.begin(), methods.end(), m) != methods.end(); };

  // Method options are validated once here, on a scratch configuration.
  tdt::Config proto;
  proto.dtype = dtype;
  try {
    for (const auto& kv : o.sets) tdt::set_option(proto, kv.first, kv.second);
    if (!o.grouping.empty()) proto.grouping = tdt::Grouping::parse(o.grouping, width);
  } catch (const std::exception& e) {
    die(e.what());
  }

  // ---- input ----
  Buf data;
  std::string name = o.name;
  if (!o.input.empty()) {
    std::ifstream in(o.input, std::ios::binary | std::ios::ate);
    if (!in) die("cannot open input file '" + o.input + "'");
    const auto end = in.tellg();
    if (end < 0) die("'" + o.input + "' is not a regular file");
    data.resize(static_cast<std::size_t>(end));
    in.seekg(0);
    if (!data.empty() && !in.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(data.size())))
      die("cannot read '" + o.input + "'");
    if (name.empty()) {
      const auto slash = o.input.find_last_of("/\\");
      name = slash == std::string::npos ? o.input : o.input.substr(slash + 1);
    }
    if (data.size() % static_cast<std::size_t>(width))
      std::fprintf(stderr, "tdt_bench: warning: size of '%s' (%zu bytes) is not a multiple of %d (%s); wrong precision or a file with a header?\n",
                   o.input.c_str(), data.size(), width, o.type.c_str());
  } else {
    data = gen::make(o.synthetic, o.values, width, o.seed);
    if (data.empty()) die("unknown synthetic kind '" + o.synthetic + "' (smooth, walk, decimal, sparse, mixed, noise, constant)");
    if (name.empty()) name = "synthetic_" + o.synthetic + "_" + o.type;
  }
  if (data.empty()) die("input is empty");
  if (name.find_first_of(",\"\n") != std::string::npos) die("dataset name must not contain commas, quotes or newlines (use --name)");
  if (!o.write_input.empty()) {
    std::FILE* f = std::fopen(o.write_input.c_str(), "wb");
    if (!f || std::fwrite(data.data(), 1, data.size(), f) != data.size() || std::fclose(f) != 0)
      die("cannot write " + o.write_input);
    std::printf("wrote %zu bytes to %s\n", data.size(), o.write_input.c_str());
    return 0;
  }

#ifdef _OPENMP
  const int threads = o.threads > 0 ? o.threads : omp_get_max_threads();
#else
  const int threads = 1;
  if (o.threads > 1) std::fprintf(stderr, "tdt_bench: note: built without OpenMP, running on 1 thread\n");
#endif

  // ---- output file ----
  std::set<std::string> done;
  bool fresh = true;
  if (o.append && std::ifstream(o.csv).good()) {
    drop_partial_last_line(o.csv);  // left behind by an interrupted run
    done = existing_rows(o.csv);    // also checks the column layout
    std::ifstream probe(o.csv);
    std::string first;
    fresh = !std::getline(probe, first);
    if (!o.resume) done.clear();
  }
  std::FILE* csv = std::fopen(o.csv.c_str(), o.append ? "a" : "w");
  if (!csv) die("cannot write '" + o.csv + "'");
  if (fresh) std::fprintf(csv, "%s\n", kCsvHeader);

  Buf out, restored(data.size());
  std::memset(restored.data(), 0, restored.size());  // touch the pages once, outside all timers
  std::printf("dataset %s  type %s  %zu bytes  threads %d  block %zu KiB  repeats %d (+%d warm-up)  simd %s\n", name.c_str(),
              o.type.c_str(), data.size(), threads, o.block_kb, o.repeat, o.warmup, tdt::to_string(tdt::active_simd_level()));
  std::printf("%-8s %-14s %9s %10s %10s %10s  %s\n", "codec", "method", "ratio", "CT GB/s", "DT GB/s", "insp ms", "grouping");

  // Inspection with the pre-existing C++ picker, for reference.
  if (want("legacy-clustering")) {
    const legacy::ClusterResult lc = legacy::pick_clustering(data.data(), data.size() - data.size() % static_cast<std::size_t>(width), width, threads);
    if (lc.available)
      std::printf("legacy pick_clustering: %s (%s) in %.3f ms (sample %.3f, features %.3f, linkage %.4f, metric %.3f)\n",
                  lc.grouping.c_str(), lc.metric.c_str(), lc.total_seconds * 1e3, lc.sample_seconds * 1e3,
                  lc.feature_seconds * 1e3, lc.linkage_seconds * 1e3, lc.metric_seconds * 1e3);
  }

  int failures = 0, skipped = 0;
  for (const tdt::Codec* codec : codecs) {
    const int level = o.level == tdt::kDefaultLevel ? codec->default_level() : o.level;
    tdt::Config base_cfg;
    base_cfg.dtype = dtype;
    base_cfg.codec = codec->id();
    base_cfg.level = level;
    base_cfg.block_bytes = o.block_kb * 1024;
    base_cfg.threads = threads;
    for (const auto& kv : o.sets) tdt::set_option(base_cfg, kv.first, kv.second);
    if (!o.grouping.empty()) base_cfg.grouping = tdt::Grouping::parse(o.grouping, width);
    auto key_of = [&](const std::string& method, const std::string& config, bool checksum) {
      return row_key(name, o.type, data.size(), codec->name(), level, method, base_cfg.block_bytes, checksum ? 1 : 0,
                     o.repeat, o.warmup, threads, config);
    };
    auto emit = [&](const Row& r) {
      const double bytes = static_cast<double>(r.processed);
      const double ctm = median(r.ct), dtm = median(r.dt), ctb = best(r.ct), dtb = best(r.dt);
      const double ratio = r.compressed ? bytes / static_cast<double>(r.compressed) : 0;
      const tdt::Stats& c = r.cstats;
      const double insp = r.has_stats ? c.inspection_seconds() : 0;
      std::printf("%-8s %-14s %9.4f %10.3f %10.3f %10.3f  %s%s\n", codec->name(), r.method.c_str(), ratio,
                  bytes / 1e9 / ctm, bytes / 1e9 / dtm, insp * 1e3, r.grouping.c_str(), r.verified ? "" : "  **MISMATCH**");
      std::fflush(stdout);
      std::fprintf(csv, "%s,%s,%" PRIu64 ",%s,%d,%s,%d,%zu,%d,%s,\"%s\",%d,%s,", name.c_str(), o.type.c_str(), r.processed,
                   codec->name(), level, r.method.c_str(), r.threads, static_cast<std::size_t>(base_cfg.block_bytes),
                   r.checksum ? 1 : 0, tdt::to_string(tdt::active_simd_level()), r.grouping.c_str(), r.k, r.rule.c_str());
      std::fprintf(csv, "%" PRIu64 ",%.6f,%" PRIu64 ",%.6f,", r.compressed, ratio, r.metadata,
                   r.compressed ? 100.0 * static_cast<double>(r.metadata) / static_cast<double>(r.compressed) : 0.0);
      std::fprintf(csv, "%.4f,%.4f,%.4f,%.4f,%.6f,%.6f,", bytes / 1e9 / ctm, bytes / 1e9 / ctb, bytes / 1e9 / dtm, bytes / 1e9 / dtb, ctm, dtm);
      if (r.has_stats)
        std::fprintf(csv, "%.9f,%.9f,%.9f,%.9f,%.9f,%.4f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,", c.sample_seconds, c.feature_seconds,
                     c.linkage_seconds, c.metric_seconds, insp, ctm > 0 ? 100.0 * insp / ctm : 0.0, c.codec_loop_seconds, c.assemble_seconds,
                     c.pack_cpu_seconds, c.codec_cpu_seconds, c.checksum_cpu_seconds, c.flush_cpu_seconds, r.dstats.pack_cpu_seconds,
                     r.dstats.codec_cpu_seconds, r.dstats.checksum_cpu_seconds);
      else
        std::fprintf(csv, ",,,,,,,,,,,,,,,");
      if (r.peak_mib >= 0) std::fprintf(csv, "%.1f", r.peak_mib);
      std::fprintf(csv, ",%s,%d,%d,%d,\"%s\",\"%s\",\"%s\"\n", r.verified ? "yes" : "NO", o.repeat, o.warmup, threads,
                   r.config.c_str(), r.scope.c_str(), r.note.c_str());
      std::fflush(csv);
      if (!r.verified) ++failures;
    };
    // Runs one method unless --resume finds it in the CSV already.
    auto measure = [&](const char* method, const std::string& config, bool checksum, auto&& fn) {
      if (done.count(key_of(method, config, checksum))) {
        std::printf("%-8s %-14s already in %s, skipped\n", codec->name(), method, o.csv.c_str());
        ++skipped;
        return;
      }
      reset_peak_rss();
      const double before = status_mib("VmRSS:");
      Row r = fn();
      const double peak = status_mib("VmHWM:");
      r.peak_mib = (before >= 0 && peak >= 0) ? peak - before : -1;
      emit(r);
    };
    auto pipeline = [&](const char* method, const tdt::Config& c) {
      tdt::Config keyed = c;
      keyed.checksum = o.checksum;
      measure(method, config_string(keyed), o.checksum, [&] { return run_tdt(method, c, data, o, out, restored); });
    };

    if (want("base")) measure("base", "-", false, [&] { return run_base(*codec, level, data, o, out, restored); });
    if (want("block")) {
      tdt::Config c = base_cfg;
      c.mode = tdt::Mode::Blocked;
      pipeline("block", c);
    }
    if (want("tdt")) pipeline("tdt", base_cfg);
    if (want("tdt-value")) {
      tdt::Config c = base_cfg;
      c.packing = tdt::Packing::SameValue;
      pipeline("tdt-value", c);
    }
    if (want("tdt-single")) {
      tdt::Config c = base_cfg;
      c.mode = tdt::Mode::TdtSingleStream;
      pipeline("tdt-single", c);
    }
    if (want("byteshuffle")) {
      tdt::Config c = base_cfg;
      c.mode = tdt::Mode::TdtSingleStream;
      c.grouping = tdt::Grouping::singletons(width);
      pipeline("byteshuffle", c);
    }
    if (codec->id() == tdt::CodecId::Zstd && (want("legacy-newtdt") || (want("legacy-taco") && level == 3))) {
      // The legacy implementations receive the grouping chosen by the new
      // inspection stage, so only the pack+codec pipelines are compared.
      const tdt::Grouping selected =
          base_cfg.grouping ? *base_cfg.grouping : tdt::inspect(data.data(), data.size(), base_cfg).grouping;
      const auto groups = selected.groups();
      const std::size_t bv = base_cfg.block_bytes / static_cast<std::size_t>(width);
      auto legacy_row = [&](const char* method, auto&& call) {
        measure(method, "-", false, [&] {
          Row r;
          r.method = method;
          r.threads = threads;
          r.grouping = selected.to_paper_string();
          r.k = selected.num_groups;
          r.rule = "from inspection";
          r.verified = true;
          legacy::Result last;
          for (int it = -o.warmup; it < o.repeat; ++it) {
            last = call();
            if (!last.ok) r.verified = false;  // the original code verifies every run itself
            if (it >= 0) {
              r.ct.push_back(last.compress_seconds);
              r.dt.push_back(last.decompress_seconds);
            }
          }
          r.compressed = last.compressed_bytes;
          r.processed = last.processed_bytes;
          r.note = last.note;
          r.scope = "timers of the original code (grouping given; no inspection; includes its allocations)";
          return r;
        });
      };
      if (want("legacy-newtdt"))
        legacy_row("legacy-newtdt", [&] {
          return legacy::newtdt_zstd(data.data(), data.size() / static_cast<std::size_t>(width), width, bv, groups, level, threads);
        });
      if (want("legacy-taco") && level == 3)
        legacy_row("legacy-taco", [&] {
          return legacy::taco_zstd(data.data(), data.size(), width, base_cfg.block_bytes, groups, threads);
        });
    }
  }
  std::fclose(csv);
  if (skipped) std::printf("%d measurement(s) were already present and skipped\n", skipped);
  std::printf("results written to %s\n", o.csv.c_str());
  if (failures) {
    std::fprintf(stderr, "tdt_bench: %d row(s) FAILED bit-exact verification; they are marked NO in the CSV\n", failures);
    return 1;
  }
  return 0;
}
