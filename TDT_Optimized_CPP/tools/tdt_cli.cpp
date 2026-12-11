// tdt: command-line front end for the TDT library.
//
//   tdt compress   -i data.f32 -o data.tdt [-t f32] [-c zstd] [-l 3] [-b 256] [-j 16]
//   tdt decompress -i data.tdt -o data.f32 [-j 16]
//   tdt inspect    -i data.f32 [-t f32] [--json report.json]
//   tdt info       -i data.tdt
//   tdt codecs
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>

#include <sys/stat.h>

#include "tdt/tdt.hpp"

#include "../tests/data_gen.hpp"  // deterministic sample-data generators (`tdt sample`)

namespace {

using tdt::Config;

struct Args {
  std::string command;
  std::map<std::string, std::string> opt;
  bool has(const std::string& k) const { return opt.count(k) != 0; }
  std::string get(const std::string& k, const std::string& def = "") const {
    const auto it = opt.find(k);
    return it == opt.end() ? def : it->second;
  }
};

const char* kUsage = R"USAGE(tdt - Typed Data Transformation for lossless floating-point compression

usage:
  tdt compress   -i <input> -o <output> [options]
  tdt decompress -i <input> -o <output> [-j threads] [-v]
  tdt inspect    -i <input> [options] [--json <file>]
  tdt info       -i <compressed file>
  tdt convert    -i <table.tsv> -o <output.f32|.f64> [-t f32|f64]
                 text table -> raw binary: the first column of every line is an
                 index and is skipped, all other tab-separated fields are values
  tdt sample     -o <output.f16|.f32|.f64> [--values N] [--kind walk|smooth|decimal|sparse|mixed|noise]
                 write a small synthetic example file (default: 4000000 values, walk)
  tdt codecs | options | version

Input files are raw little-endian arrays of IEEE 754 values without a header.
The precision is taken from the extension (.f16, .f32, .f64) or given with -t.

short forms: -i input, -o output, -t type, -c codec, -l level, -b block-kb, -j threads
flags:       -v  print sizes, ratio and timings      -f  overwrite an existing output file
             --no-standardize (= --standardize off), --no-checksum (= --checksum off)

Without further options the default TDT configuration is used. The options
below are optional (docs/CONFIGURATION.md); a --preset is applied first and
individual options then override it.

options (compress / inspect):
)USAGE";

void print_options() {
  for (const tdt::OptionInfo& o : tdt::option_table())
    std::printf("  --%-20s %s\n  %-22s %s\n", o.name, o.values, "", o.help);
}

[[noreturn]] void die(const std::string& msg) {
  std::fprintf(stderr, "tdt: %s\n", msg.c_str());
  std::exit(2);
}

Args parse_args(int argc, char** argv) {
  static const std::map<std::string, std::string> shorts = {
      {"-i", "input"}, {"-o", "output"}, {"-t", "type"}, {"-c", "codec"}, {"-l", "level"},
      {"-b", "block-kb"}, {"-j", "threads"}, {"-v", "verbose"}, {"-h", "help"}, {"-f", "force"}};
  static const char* flags[] = {"verbose", "help", "no-standardize", "no-checksum", "force"};
  Args a;
  if (argc < 2) return a;
  a.command = argv[1];
  for (int i = 2; i < argc; ++i) {
    std::string k = argv[i];
    if (shorts.count(k)) k = shorts.at(k);
    else if (k.rfind("--", 0) == 0) k = k.substr(2);
    else die("unexpected argument '" + k + "'");
    bool is_flag = false;
    for (const char* f : flags) is_flag |= k == f;
    if (is_flag) {
      a.opt[k] = "1";
    } else {
      if (i + 1 >= argc) die("option '" + std::string(argv[i]) + "' needs a value");
      a.opt[k] = argv[++i];
    }
  }
  return a;
}

long long to_int(const std::string& s, const char* what) {
  char* end = nullptr;
  const long long v = std::strtoll(s.c_str(), &end, 10);
  if (end == s.c_str() || *end) die(std::string("invalid ") + what + " '" + s + "'");
  return v;
}

std::string extension_of(const std::string& path) {
  const auto slash = path.find_last_of("/\\");
  const auto dot = path.find_last_of('.');
  if (dot == std::string::npos || (slash != std::string::npos && dot < slash)) return "";
  std::string ext = path.substr(dot + 1);
  for (char& ch : ext) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
  return ext;
}

/// Size of a regular file; dies with a clear message otherwise.
std::uint64_t input_size(const std::string& path) {
  struct stat sb {};
  if (::stat(path.c_str(), &sb) != 0) die("input file '" + path + "' does not exist");
  if (S_ISDIR(sb.st_mode)) die("'" + path + "' is a directory, not a file");
  if (!S_ISREG(sb.st_mode)) die("'" + path + "' is not a regular file");
  return static_cast<std::uint64_t>(sb.st_size);
}

/// Never overwrite the input, and overwrite an existing output only with -f.
void check_output(const Args& a, const std::string& in, const std::string& out) {
  struct stat si {}, so {};
  if (::stat(out.c_str(), &so) != 0) return;  // does not exist yet
  if (S_ISDIR(so.st_mode)) die("output '" + out + "' is a directory");
  if (::stat(in.c_str(), &si) == 0 && si.st_dev == so.st_dev && si.st_ino == so.st_ino)
    die("input and output are the same file");
  if (!a.has("force")) die("output file '" + out + "' already exists (use -f to overwrite)");
}

tdt::DataType type_from(const Args& a) {
  const std::string in = a.get("input");
  const std::string ext = extension_of(in);
  // TDT reads raw binary arrays. Refuse formats that are certainly something else.
  for (const char* e : {"tsv", "csv", "txt", "json", "npy", "npz", "h5", "hdf5", "nc", "parquet", "tdt"})
    if (ext == e)
      die("'" + in + "' is not a raw binary array (." + ext + "). Convert it first: `tdt convert` for "
          "tab-separated text, or see \"Using TDT on your own data\" in the README.");
  if (a.has("type")) return tdt::parse_data_type(a.get("type"));
  if (ext == "f16" || ext == "f32" || ext == "f64" || ext == "d64") return tdt::parse_data_type(ext);
  die("cannot tell the precision of '" + in + "' from its extension; pass -t f16, -t f32 or -t f64");
}

/// A size that is not a multiple of the element size usually means a wrong
/// precision or a file with a header. The data are still stored losslessly.
void warn_if_ragged(const std::string& in, std::uint64_t bytes, tdt::DataType t) {
  const auto w = static_cast<std::uint64_t>(tdt::width_of(t));
  if (bytes % w)
    std::fprintf(stderr, "tdt: warning: size of '%s' (%" PRIu64 " bytes) is not a multiple of %" PRIu64
                         " (%s); wrong precision or a file with a header?\n",
                 in.c_str(), bytes, w, tdt::to_string(t));
}

// All method options go through tdt::set_option(), the same parser the
// benchmark driver and library users have. Order: type, preset, the rest.
Config config_from(const Args& a) {
  Config c;
  c.dtype = type_from(a);
  if (a.has("preset")) tdt::set_option(c, "preset", a.get("preset"));
  for (const auto& kv : a.opt) {
    const std::string& k = kv.first;
    if (k == "input" || k == "output" || k == "json" || k == "verbose" || k == "help" || k == "type" || k == "preset" || k == "force")
      continue;
    if (k == "no-standardize") tdt::set_option(c, "standardize", "off");
    else if (k == "no-checksum") tdt::set_option(c, "checksum", "off");
    else tdt::set_option(c, k, kv.second);
  }
  c.profile = a.has("verbose");
  return c;
}

const char* rule_name(tdt::SelectionRule r) {
  switch (r) {
    case tdt::SelectionRule::Metric: return "validation metric";
    case tdt::SelectionRule::Singleton: return "singleton stopping rule";
    case tdt::SelectionRule::Degenerate: return "degenerate (identical components)";
    case tdt::SelectionRule::TooFewComponents: return "two components (no candidate cut)";
  }
  return "?";
}

void print_stats(const tdt::Stats& s, bool compressing) {
  std::fprintf(stderr, "  original      %" PRIu64 " bytes\n", s.original_bytes);
  std::fprintf(stderr, "  compressed    %" PRIu64 " bytes (ratio %.4f)\n", s.compressed_bytes, s.ratio());
  std::fprintf(stderr, "  metadata      %" PRIu64 " bytes (%.5f%% of output)\n", s.metadata_bytes,
               s.compressed_bytes ? 100.0 * static_cast<double>(s.metadata_bytes) / static_cast<double>(s.compressed_bytes) : 0.0);
  std::fprintf(stderr, "  blocks        %" PRIu64 ", grouping %s  %s\n", s.num_blocks,
               s.grouping.to_string().c_str(), s.grouping.to_paper_string().c_str());
  std::fprintf(stderr, "  threads       %d%s\n", s.threads, s.group_tasks ? " (block x group tasks)" : "");
  const double gb = static_cast<double>(s.original_bytes) / 1e9;
  std::fprintf(stderr, "  total         %.4f s  (%.3f GB/s end to end, file I/O included)\n", s.total_seconds,
               s.total_seconds > 0 ? gb / s.total_seconds : 0.0);
  if (compressing) {
    std::fprintf(stderr, "  inspection    %.6f s (sampling %.6f, features %.6f, linkage %.6f, selection %.6f)\n",
                 s.inspection_seconds(), s.sample_seconds, s.feature_seconds, s.linkage_seconds, s.metric_seconds);
    std::fprintf(stderr, "  selected by   %s, k=%d, score=%g, %" PRIu64 " entropy windows sampled\n",
                 rule_name(s.rule), s.k, s.score, s.sampled_blocks);
    std::fprintf(stderr, "  pack+codec    %.4f s wall; cpu: pack %.4f s, codec %.4f s, checksum %.4f s\n",
                 s.codec_loop_seconds, s.pack_cpu_seconds, s.codec_cpu_seconds, s.checksum_cpu_seconds);
    std::fprintf(stderr, "  output write  %.4f s; %" PRIu64 " streams stored raw\n", s.assemble_seconds, s.stored_streams);
  }
}

int cmd_compress(const Args& a) {
  if (!a.has("input") || !a.has("output")) die("compress needs -i <input> and -o <output>");
  const std::uint64_t bytes = input_size(a.get("input"));
  const Config c = config_from(a);
  check_output(a, a.get("input"), a.get("output"));
  warn_if_ragged(a.get("input"), bytes, c.dtype);
  tdt::Stats st;
  tdt::compress_file(a.get("input"), a.get("output"), c, &st);
  if (a.has("verbose")) {
    std::fprintf(stderr, "  configuration %s\n", tdt::describe(c).c_str());
    print_stats(st, true);
  }
  return 0;
}

int cmd_decompress(const Args& a) {
  if (!a.has("input") || !a.has("output")) die("decompress needs -i <input> and -o <output>");
  input_size(a.get("input"));
  check_output(a, a.get("input"), a.get("output"));
  const int threads = a.has("threads") ? static_cast<int>(to_int(a.get("threads"), "thread count")) : 0;
  tdt::Stats st;
  tdt::decompress_file(a.get("input"), a.get("output"), threads, &st);
  if (a.has("verbose")) print_stats(st, false);
  return 0;
}

std::vector<std::uint8_t> read_file(const std::string& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) die("cannot open '" + path + "'");
  const auto n = static_cast<std::size_t>(in.tellg());
  std::vector<std::uint8_t> buf(n);
  in.seekg(0);
  if (n && !in.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(n)))
    die("cannot read '" + path + "'");
  return buf;
}

void json_matrix(std::FILE* f, const char* name, const std::array<std::array<double, tdt::kFeatureDim>, tdt::kMaxWidth>& m,
                 int n, int dim) {
  std::fprintf(f, "  \"%s\": [", name);
  for (int i = 0; i < n; ++i) {
    std::fprintf(f, "%s\n    [", i ? "," : "");
    for (int d = 0; d < dim; ++d)
      std::fprintf(f, "%s%.17g", d ? "," : "", m[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)]);
    std::fprintf(f, "]");
  }
  std::fprintf(f, "\n  ],\n");
}

int cmd_inspect(const Args& a) {
  if (!a.has("input")) die("inspect needs -i <input>");
  input_size(a.get("input"));
  const Config c = config_from(a);
  const std::vector<std::uint8_t> data = read_file(a.get("input"));
  tdt::FeatureMatrix fm;
  const tdt::Selection sel = tdt::inspect(data.data(), data.size(), c, &fm);
  const int n = fm.n;
  std::printf("file            %s (%zu bytes, %s)\n", a.get("input").c_str(), data.size(), tdt::to_string(c.dtype));
  std::printf("sampled blocks  %" PRIu64 " of %" PRIu64 " (%" PRIu64 " values)\n", fm.sampled_blocks, fm.total_blocks, fm.sampled_values);
  std::printf("features        %d dims, %d informative\n", fm.dim, fm.informative_dims);
  std::printf("component  H_mean    H_std     H_max     H_min\n");
  for (int i = 0; i < n; ++i) {
    const auto& r = fm.raw[static_cast<std::size_t>(i)];
    std::printf("  %d        %.6f  %.6f  %.6f  %.6f\n", i + 1, r[0], r[1], r[2], r[3]);
  }
  std::printf("linkage (complete, Euclidean):\n");
  for (int s = 0; s < n - 1; ++s) {
    const tdt::Merge& m = sel.linkage.merges[static_cast<std::size_t>(s)];
    std::printf("  merge %d: %d + %d  height %.6f  size %d\n", s, m.a, m.b, m.height, m.size);
  }
  for (int k = 2; k < n; ++k) {
    const tdt::Labels lab = tdt::cut_linkage(sel.linkage, k);
    std::printf("  k=%d  %-28s  CH=%-12.6g DB=%-10.6g SIL=%-10.6g\n", k,
                tdt::Grouping::from_labels(lab.data(), n).to_paper_string().c_str(),
                tdt::calinski_harabasz_score(fm, lab, k), tdt::davies_bouldin_score(fm, lab, k),
                tdt::silhouette_score(sel.distances, lab, k));
  }
  std::printf("configuration   %s\n", tdt::describe(c).c_str());
  if (c.selection.singleton != tdt::SingletonCriterion::Disabled)
    std::printf("singleton rule  %s: statistic %.6f, threshold %.6f\n", tdt::to_string(c.selection.singleton),
                sel.singleton_statistic, c.selection.singleton_threshold);
  std::printf("selected        %s  %s  (k=%d, by %s)\n", sel.grouping.to_paper_string().c_str(),
              sel.grouping.to_string().c_str(), sel.k, rule_name(sel.rule));
  std::printf("timing          sampling %.6f s, features %.6f s, linkage %.9f s, selection %.9f s\n",
              fm.sample_seconds, fm.feature_seconds, sel.linkage_seconds, sel.metric_seconds);

  if (a.has("json")) {
    std::FILE* f = std::fopen(a.get("json").c_str(), "w");
    if (!f) die("cannot create '" + a.get("json") + "'");
    std::fprintf(f, "{\n  \"width\": %d,\n  \"dim\": %d,\n", n, fm.dim);
    const std::size_t bv = c.features.block_values
                               ? c.features.block_values
                               : (c.block_bytes ? c.block_bytes : tdt::kDefaultBlockBytes) / static_cast<std::size_t>(n);
    std::fprintf(f, "  \"block_values\": %zu,\n  \"sample_fraction\": %.17g,\n", bv, c.features.sample_fraction);
    std::fprintf(f, "  \"sampled_blocks\": [");
    if (c.features.sampling == tdt::Sampling::Blocks) {
      const auto blocks = tdt::select_sample_blocks(data.size() / static_cast<std::size_t>(n), bv, c.features.sample_fraction);
      for (std::size_t i = 0; i < blocks.size(); ++i) std::fprintf(f, "%s%" PRIu64, i ? "," : "", blocks[i]);
    }
    std::fprintf(f, "],\n");
    json_matrix(f, "raw_features", fm.raw, n, fm.dim);
    json_matrix(f, "features", fm.x, n, fm.dim);
    std::fprintf(f, "  \"distances\": [");
    for (int i = 0; i < n; ++i) {
      std::fprintf(f, "%s[", i ? "," : "");
      for (int j = 0; j < n; ++j)
        std::fprintf(f, "%s%.17g", j ? "," : "", sel.distances.d[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)]);
      std::fprintf(f, "]");
    }
    std::fprintf(f, "],\n  \"linkage\": [");
    for (int s = 0; s < n - 1; ++s) {
      const tdt::Merge& m = sel.linkage.merges[static_cast<std::size_t>(s)];
      std::fprintf(f, "%s[%d,%d,%.17g,%d]", s ? "," : "", m.a, m.b, m.height, m.size);
    }
    std::fprintf(f, "],\n  \"cuts\": {");
    bool first = true;
    for (int k = 2; k < n; ++k) {
      const tdt::Labels lab = tdt::cut_linkage(sel.linkage, k);
      std::fprintf(f, "%s\n    \"%d\": {\"labels\": [", first ? "" : ",", k);
      first = false;
      for (int i = 0; i < n; ++i) std::fprintf(f, "%s%d", i ? "," : "", lab[static_cast<std::size_t>(i)]);
      std::fprintf(f, "], \"calinski_harabasz\": %.17g, \"davies_bouldin\": %.17g, \"silhouette\": %.17g, \"gap\": %.17g}",
                   tdt::calinski_harabasz_score(fm, lab, k), tdt::davies_bouldin_score(fm, lab, k),
                   tdt::silhouette_score(sel.distances, lab, k),
                   tdt::gap_statistic(fm, lab, k, c.selection.gap_refs, c.selection.gap_seed));
    }
    std::fprintf(f, "\n  },\n  \"singleton_criterion\": \"%s\",\n  \"singleton_statistic\": %.17g,\n",
                 tdt::to_string(c.selection.singleton), sel.singleton_statistic);
    std::fprintf(f, "  \"rule\": \"%s\",\n  \"k\": %d,\n  \"grouping\": %s,\n", rule_name(sel.rule), sel.k,
                 sel.grouping.to_string().c_str());
    std::fprintf(f, "  \"seconds\": {\"sampling\": %.9g, \"features\": %.9g, \"linkage\": %.9g, \"selection\": %.9g}\n}\n",
                 fm.sample_seconds, fm.feature_seconds, sel.linkage_seconds, sel.metric_seconds);
    std::fclose(f);
  }
  return 0;
}

int cmd_info(const Args& a) {
  if (!a.has("input")) die("info needs -i");
  const std::vector<std::uint8_t> data = read_file(a.get("input"));
  const tdt::Reader r(data.data(), data.size());
  std::printf("type        %s\n", tdt::to_string(r.dtype()));
  std::printf("codec       %s\n", tdt::to_string(r.codec()));
  std::printf("mode        %s\n", tdt::to_string(r.mode()));
  std::printf("packing     %s\n", tdt::to_string(r.packing()));
  std::printf("grouping    %s  %s\n", r.grouping().to_string().c_str(), r.grouping().to_paper_string().c_str());
  std::printf("original    %" PRIu64 " bytes\n", r.original_bytes());
  std::printf("compressed  %zu bytes (ratio %.4f)\n", data.size(),
              data.empty() ? 0.0 : static_cast<double>(r.original_bytes()) / static_cast<double>(data.size()));
  std::printf("blocks      %" PRIu64 " x %zu bytes, %d stream(s) per block\n", r.num_blocks(), r.block_bytes(), r.streams_per_block());
  return 0;
}

// Text table -> raw little-endian binary, with the semantics of the loader of
// the earlier benchmark code: per line, skip the first tab-separated field and
// convert every other field with strtod, then cast to the element type.
int cmd_convert(const Args& a) {
  const std::string in = a.get("input"), out = a.get("output");
  tdt::DataType type;
  if (a.has("type")) {
    type = tdt::parse_data_type(a.get("type"));
  } else {
    const auto dot = out.find_last_of('.');
    if (dot == std::string::npos) die("convert: give -t f32|f64 or an output name ending in .f32/.f64");
    type = tdt::parse_data_type(out.substr(dot + 1));
  }
  if (type == tdt::DataType::Float16) die("convert: only f32 and f64 are supported");
  input_size(in);
  check_output(a, in, out);
  std::FILE* fi = std::fopen(in.c_str(), "rb");
  if (!fi) die("cannot open " + in);
  std::FILE* fo = std::fopen(out.c_str(), "wb");
  if (!fo) {
    std::fclose(fi);
    die("cannot create " + out);
  }
  const std::size_t kChunk = std::size_t{16} << 20;
  std::vector<char> buf(kChunk + 1);
  std::vector<unsigned char> obuf;
  obuf.reserve(kChunk);
  std::size_t carry = 0;
  std::uint64_t line_no = 0, values = 0;
  bool ok = true;
  std::string err;
  auto emit = [&](double v) {
    unsigned char tmp[8];
    std::size_t n;
    if (type == tdt::DataType::Float32) {
      const float f = static_cast<float>(v);
      std::memcpy(tmp, &f, n = 4);
    } else {
      std::memcpy(tmp, &v, n = 8);
    }
    obuf.insert(obuf.end(), tmp, tmp + n);
    ++values;
  };
  auto do_line = [&](char* b, char* e) {  // [b, e) without the newline; *e is writable
    ++line_no;
    if (e > b && e[-1] == '\r') --e;
    char* p = static_cast<char*>(std::memchr(b, '\t', static_cast<std::size_t>(e - b)));
    if (!p) return;  // index only, or empty line: no values (as in the original loader)
    ++p;
    while (p < e) {  // an empty field at the end of a line yields no value (as in the original loader)
      char* q = static_cast<char*>(std::memchr(p, '\t', static_cast<std::size_t>(e - p)));
      if (!q) q = e;
      const char saved = *q;
      *q = '\0';
      char* end = nullptr;
      const double v = std::strtod(p, &end);
      if (end == p) {
        ok = false;
        err = "line " + std::to_string(line_no) + ": '" + std::string(p) + "' is not a number";
        return;
      }
      *q = saved;
      emit(v);
      p = q + 1;
    }
  };
  while (ok) {
    if (carry == buf.size() - 1) buf.resize(buf.size() * 2 - 1);  // a line longer than the buffer
    const std::size_t got = std::fread(buf.data() + carry, 1, buf.size() - 1 - carry, fi);
    const std::size_t len = carry + got;
    if (len == 0) break;
    char* b = buf.data();
    char* const end = b + len;
    while (ok) {
      char* nl = static_cast<char*>(std::memchr(b, '\n', static_cast<std::size_t>(end - b)));
      if (!nl) break;
      do_line(b, nl);
      b = nl + 1;
    }
    carry = static_cast<std::size_t>(end - b);
    if (got == 0) {  // last line without a newline
      if (carry) do_line(b, end);
      carry = 0;
    } else if (carry) {
      std::memmove(buf.data(), b, carry);
    }
    if (!obuf.empty() && std::fwrite(obuf.data(), 1, obuf.size(), fo) != obuf.size()) {
      ok = false;
      err = "write error on " + out;
    }
    obuf.clear();
    if (got == 0) break;
  }
  if (ok && std::ferror(fi)) {
    ok = false;
    err = "read error on " + in;
  }
  std::fclose(fi);
  if (std::fclose(fo) != 0 && ok) {
    ok = false;
    err = "write error on " + out;
  }
  if (ok && values == 0) {
    ok = false;
    err = "no values found in " + in;
  }
  if (!ok) {
    std::remove(out.c_str());
    die("convert: " + err);
  }
  std::printf("%s: %" PRIu64 " values, %" PRIu64 " bytes (%s)\n", out.c_str(), values,
              values * static_cast<std::uint64_t>(tdt::width_of(type)), tdt::to_string(type));
  return 0;
}

int cmd_sample(const Args& a) {
  if (!a.has("output")) die("sample needs -o <output.f16|.f32|.f64>");
  const std::string out = a.get("output");
  const tdt::DataType type = a.has("type") ? tdt::parse_data_type(a.get("type")) : [&] {
    const std::string ext = extension_of(out);
    if (ext != "f16" && ext != "f32" && ext != "f64") die("sample: use an output name ending in .f16, .f32 or .f64, or pass -t");
    return tdt::parse_data_type(ext);
  }();
  const long long values = a.has("values") ? to_int(a.get("values"), "number of values") : 4000000;
  if (values <= 0 || values > (1LL << 32)) die("sample: --values must be between 1 and 4294967296");
  const std::string kind = a.has("kind") ? a.get("kind") : "walk";
  check_output(a, "", out);
  const std::vector<std::uint8_t> data = gen::make(kind, static_cast<std::size_t>(values), tdt::width_of(type));
  if (data.empty()) die("sample: unknown kind '" + kind + "'");
  std::FILE* f = std::fopen(out.c_str(), "wb");
  if (!f || std::fwrite(data.data(), 1, data.size(), f) != data.size() || std::fclose(f) != 0) die("cannot write '" + out + "'");
  std::printf("%s: %lld %s values, %zu bytes\n", out.c_str(), values, tdt::to_string(type), data.size());
  return 0;
}

int cmd_codecs() {
  for (const tdt::Codec* c : tdt::available_codecs())
    std::printf("%-8s default level %d\n", c->name(), c->default_level());
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  try {
    const Args a = parse_args(argc, argv);
    if (a.command.empty() || a.command == "help" || a.command == "-h" || a.command == "--help" || a.has("help")) {
      std::fputs(kUsage, stdout);
      print_options();
      return a.command.empty() ? 2 : 0;
    }
    if (a.command == "compress") return cmd_compress(a);
    if (a.command == "decompress") return cmd_decompress(a);
    if (a.command == "inspect") return cmd_inspect(a);
    if (a.command == "info") return cmd_info(a);
    if (a.command == "convert") return cmd_convert(a);
    if (a.command == "sample") return cmd_sample(a);
    if (a.command == "codecs") return cmd_codecs();
    if (a.command == "options") {
      print_options();
      return 0;
    }
    if (a.command == "version" || a.command == "--version") {
      std::printf("tdt %s (simd: %s)\n", tdt::version(), tdt::to_string(tdt::active_simd_level()));
      return 0;
    }
    die("unknown command '" + a.command + "' (try: tdt help)");
  } catch (const tdt::FormatError& e) {
    std::fprintf(stderr, "tdt: %s\n", e.what());
    return 3;
  } catch (const std::exception& e) {
    std::fprintf(stderr, "tdt: %s\n", e.what());
    return 1;
  }
}
