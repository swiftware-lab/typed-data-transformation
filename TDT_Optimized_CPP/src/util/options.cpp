#include "tdt/options.hpp"

#include <cstdlib>
#include <limits>

namespace tdt {

namespace {

long long to_int(const std::string& name, const std::string& s) {
  char* end = nullptr;
  const long long v = std::strtoll(s.c_str(), &end, 10);
  if (end == s.c_str() || *end) throw Error("option '" + name + "': '" + s + "' is not an integer");
  return v;
}

double to_double(const std::string& name, const std::string& s) {
  char* end = nullptr;
  const double v = std::strtod(s.c_str(), &end);
  if (end == s.c_str() || *end) throw Error("option '" + name + "': '" + s + "' is not a number");
  return v;
}

bool to_bool(const std::string& name, const std::string& s) {
  if (s == "on" || s == "1" || s == "true" || s == "yes") return true;
  if (s == "off" || s == "0" || s == "false" || s == "no") return false;
  throw Error("option '" + name + "': expected on or off");
}

}  // namespace

Preset parse_preset(const std::string& s) {
  if (s == "default") return Preset::Default;
  if (s == "legacy-python") return Preset::LegacyPython;
  if (s == "legacy-cpp") return Preset::LegacyCpp;
  throw Error("unknown preset '" + s + "' (default, legacy-python, legacy-cpp)");
}

const char* to_string(Preset p) noexcept {
  switch (p) {
    case Preset::Default: return "default";
    case Preset::LegacyPython: return "legacy-python";
    case Preset::LegacyCpp: return "legacy-cpp";
  }
  return "?";
}

void apply_preset(Config& cfg, Preset preset) {
  const int threads = cfg.features.threads;
  switch (preset) {
    case Preset::Default:
      cfg.features = FeatureConfig{};
      cfg.selection = SelectionConfig{};
      cfg.packing = Packing::SameComponent;
      break;
    case Preset::LegacyPython: {
      const Metric keep = cfg.selection.metric;
      cfg.features = FeatureConfig{};
      cfg.features.feature_set = FeatureSet::Legacy5;
      cfg.features.standardize = false;
      cfg.features.sample_fraction = 1.0;
      cfg.features.block_values = 65536;
      cfg.selection = SelectionConfig{};
      cfg.selection.metric = keep;
      cfg.packing = Packing::SameValue;
      break;
    }
    case Preset::LegacyCpp:
      if (cfg.dtype == DataType::Float16)
        throw Error("preset legacy-cpp: the earlier C++ picker supports float32 and float64 only");
      cfg.features = FeatureConfig{};
      cfg.features.feature_set =
          cfg.dtype == DataType::Float32 ? FeatureSet::LegacyFrequency : FeatureSet::Legacy5;
      cfg.features.standardize = false;
      cfg.features.sample_fraction = 0.01;
      cfg.features.sampling = Sampling::RowChunks;
      cfg.features.chunk_values = 16384;
      cfg.features.block_values = 65536;
      cfg.selection = SelectionConfig{};
      cfg.selection.metric = cfg.dtype == DataType::Float32 ? Metric::DaviesBouldin : Metric::Gap;
      cfg.packing = Packing::SameValue;
      break;
  }
  cfg.features.threads = threads;
  cfg.mode = Mode::Tdt;
  cfg.grouping.reset();
}

const std::vector<OptionInfo>& option_table() {
  static const std::vector<OptionInfo> table = {
      {"type", "f16|f32|f64", "element type"},
      {"preset", "default|legacy-python|legacy-cpp", "named configuration; apply before other method options"},
      {"codec", "zstd|lz4|snappy|zlib|bzip2|fastlz|huffman|store", "backend compressor (default zstd)"},
      {"level", "N", "backend level (default: backend default; lz4: HC level 3)"},
      {"block-kb", "N", "block size in KiB (default 256)"},
      {"threads", "N", "worker threads (default: all)"},
      {"mode", "tdt|single|blocked", "independent group streams (default) | one stream per block | no transform"},
      {"packing", "component|value", "intra-group byte order (default component, as in the paper)"},
      {"grouping", "SPEC", "fixed grouping, e.g. \"(1,2)|(3)|(4)\" or \"[[0,1],[2],[3]]\"; skips inspection"},
      {"checksum", "on|off", "per-block checksums (default on)"},
      {"features", "paper|legacy5|frequency|entropy|entropy-mean|entropy-std|entropy-max|entropy-min",
       "feature set (default paper = the 260-d features of the paper)"},
      {"standardize", "on|off", "z-score the features (default on)"},
      {"sample-percent", "P", "percentage of the data inspected (default 1; 100 = full data)"},
      {"sample-fraction", "F", "same as a fraction (default 0.01)"},
      {"sampling", "blocks|row-chunks", "whole blocks (default, paper) | legacy chunks of values"},
      {"chunk-values", "N", "chunk length for row-chunks sampling (default 16384)"},
      {"entropy-window", "N", "values per entropy window (default 0 = the compression block)"},
      {"metric", "ch|db|silhouette|gap", "cut-selection metric (default ch)"},
      {"singleton", "none|absolute|rms-ratio|max-ratio",
       "stopping rule for the all-singleton grouping (default none; needs singleton-threshold)"},
      {"singleton-threshold", "X", "threshold of the singleton rule (no default)"},
      {"ch-zero", "sklearn|infinite", "Calinski-Harabasz value at zero dispersion (default sklearn = 1.0)"},
      {"gap-refs", "N", "reference sets of the Gap statistic (default 10)"},
      {"gap-seed", "N", "seed of the Gap statistic reference generator (default 42)"},
  };
  return table;
}

void set_option(Config& cfg, const std::string& name, const std::string& value) {
  const int width = width_of(cfg.dtype);
  if (name == "type") {
    cfg.dtype = parse_data_type(value);
  } else if (name == "preset") {
    apply_preset(cfg, parse_preset(value));
  } else if (name == "codec") {
    cfg.codec = get_codec(value).id();
  } else if (name == "level") {
    cfg.level = static_cast<int>(to_int(name, value));
  } else if (name == "block-kb") {
    const long long kb = to_int(name, value);
    if (kb <= 0 || kb > (1 << 20)) throw Error("option 'block-kb': must be between 1 and 1048576");
    cfg.block_bytes = static_cast<std::size_t>(kb) * 1024;
  } else if (name == "threads") {
    cfg.threads = static_cast<int>(to_int(name, value));
  } else if (name == "mode") {
    if (value == "tdt") cfg.mode = Mode::Tdt;
    else if (value == "single") cfg.mode = Mode::TdtSingleStream;
    else if (value == "blocked") cfg.mode = Mode::Blocked;
    else throw Error("option 'mode': expected tdt, single or blocked");
  } else if (name == "packing") {
    cfg.packing = parse_packing(value);
  } else if (name == "grouping") {
    cfg.grouping = Grouping::parse(value, width);
  } else if (name == "checksum") {
    cfg.checksum = to_bool(name, value);
  } else if (name == "features") {
    cfg.features.feature_set = parse_feature_set(value);
  } else if (name == "standardize") {
    cfg.features.standardize = to_bool(name, value);
  } else if (name == "sample-fraction" || name == "sample-percent") {
    const double v = to_double(name, value) / (name == "sample-percent" ? 100.0 : 1.0);
    if (!(v > 0.0)) throw Error("option '" + name + "': must be positive");
    cfg.features.sample_fraction = v;
  } else if (name == "sampling") {
    cfg.features.sampling = parse_sampling(value);
  } else if (name == "chunk-values") {
    const long long v = to_int(name, value);
    if (v <= 0) throw Error("option 'chunk-values': must be positive");
    cfg.features.chunk_values = static_cast<std::size_t>(v);
  } else if (name == "entropy-window") {
    const long long v = to_int(name, value);
    if (v < 0) throw Error("option 'entropy-window': must not be negative");
    cfg.features.block_values = static_cast<std::size_t>(v);
  } else if (name == "metric") {
    cfg.selection.metric = parse_metric(value);
  } else if (name == "singleton") {
    cfg.selection.singleton = parse_singleton_criterion(value);
  } else if (name == "singleton-threshold") {
    cfg.selection.singleton_threshold = to_double(name, value);
  } else if (name == "ch-zero") {
    if (value == "sklearn") cfg.selection.ch_zero_dispersion = ChZeroDispersion::Sklearn;
    else if (value == "infinite") cfg.selection.ch_zero_dispersion = ChZeroDispersion::Infinite;
    else throw Error("option 'ch-zero': expected sklearn or infinite");
  } else if (name == "gap-refs") {
    const long long v = to_int(name, value);
    if (v <= 0 || v > 100000) throw Error("option 'gap-refs': out of range");
    cfg.selection.gap_refs = static_cast<int>(v);
  } else if (name == "gap-seed") {
    cfg.selection.gap_seed = static_cast<std::uint64_t>(to_int(name, value));
  } else {
    throw Error("unknown option '" + name + "'");
  }
}

std::string describe(const Config& cfg) {
  std::string s = std::string("features=") + to_string(cfg.features.feature_set) +
                  " standardize=" + (cfg.features.standardize ? "on" : "off") +
                  " sample=" + std::to_string(cfg.features.sample_fraction * 100.0) + "%" +
                  " sampling=" + to_string(cfg.features.sampling) +
                  " entropy-window=" + (cfg.features.block_values ? std::to_string(cfg.features.block_values) : std::string("block")) +
                  " metric=" + to_string(cfg.selection.metric) +
                  " singleton=" + to_string(cfg.selection.singleton);
  if (cfg.selection.singleton != SingletonCriterion::Disabled)
    s += "(" + std::to_string(cfg.selection.singleton_threshold) + ")";
  s += std::string(" packing=") + to_string(cfg.packing) + " mode=" + to_string(cfg.mode);
  return s;
}

}  // namespace tdt
