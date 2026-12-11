// Named configurations (presets) and the single string-based option parser
// shared by the command-line tool, the benchmark driver and applications.
//
// Every tunable of the method is a field of tdt::Config; this header only
// adds convenient ways to set them. docs/CONFIGURATION.md lists every option,
// its default and how it relates to the paper.
#ifndef TDT_OPTIONS_HPP
#define TDT_OPTIONS_HPP

#include <string>
#include <vector>

#include "tdt/compressor.hpp"

namespace tdt {

enum class Preset : std::uint8_t {
  /// The standard TDT configuration: the methodology of the paper wherever
  /// the paper specifies it:
  /// 260-d features, standardised, 1% of the blocks, complete linkage,
  /// Calinski-Harabasz, same-component packing, independent group streams.
  /// The all-singleton stopping rule stays disabled because the paper does
  /// not specify it. A default-constructed Config contains exactly this.
  Default = 0,
  /// The original Python analysis (modeling/clustering-p.py, "All_Features"):
  /// 5 features, no standardisation, full data, 65536-value entropy windows;
  /// same-value packing (scripts/tdt_compression.py). That script scores every
  /// k but selects none, so the metric is left as it is in the Config.
  LegacyPython = 1,
  /// The earlier C++ picker (clustering_cpp/clustering_pick.cpp) with the
  /// new_tdt / tdt-taco pipelines: 1% of the values in 16384-value chunks,
  /// 65536-value windows, no standardisation; float32: frequency feature +
  /// Davies-Bouldin; float64: 5 features + Gap statistic; same-value packing.
  /// Only float32 and float64 (the legacy picker rejects float16).
  LegacyCpp = 2,
};
Preset parse_preset(const std::string& s);
const char* to_string(Preset p) noexcept;

/// Overwrites the methodology fields of `cfg` (features, selection, packing,
/// mode). Leaves dtype, codec, level, block size, threads, checksum untouched.
/// LegacyCpp depends on cfg.dtype: set the type first.
void apply_preset(Config& cfg, Preset preset);

/// Sets one option by name, e.g. set_option(cfg, "metric", "db").
/// Throws Error for unknown names or invalid values. Names are those of the
/// `tdt` command-line options without the leading dashes.
void set_option(Config& cfg, const std::string& name, const std::string& value);

struct OptionInfo {
  const char* name;
  const char* values;
  const char* help;
};
/// All options understood by set_option(), for help texts.
const std::vector<OptionInfo>& option_table();

/// One-line description of the methodology settings of a Config.
std::string describe(const Config& cfg);

}  // namespace tdt

#endif  // TDT_OPTIONS_HPP
