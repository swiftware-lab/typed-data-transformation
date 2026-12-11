// String-based option parser shared by the command-line tool, the benchmark
// driver and applications.
//
// Every tunable of the method is a field of tdt::Config; this header only
// adds a convenient way to set them by name. docs/CONFIGURATION.md lists
// every option and its default.
#ifndef TDT_OPTIONS_HPP
#define TDT_OPTIONS_HPP

#include <string>
#include <vector>

#include "tdt/compressor.hpp"

namespace tdt {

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
