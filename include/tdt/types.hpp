// SPDX-License-Identifier: see LICENSE
//
// Core value types shared by every TDT module.
#ifndef TDT_TYPES_HPP
#define TDT_TYPES_HPP

#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace tdt {

/// Largest supported element width in bytes (float64).
inline constexpr int kMaxWidth = 8;

/// Floating-point element type. The enumerator value is the byte width, which
/// is also the number of byte components n used throughout the paper.
enum class DataType : std::uint8_t { Float16 = 2, Float32 = 4, Float64 = 8 };

inline constexpr int width_of(DataType t) noexcept { return static_cast<int>(t); }

/// Parses "f16"/"f32"/"f64" (also "float16", "half", "single", "double", "2", "4", "8").
DataType parse_data_type(const std::string& s);
const char* to_string(DataType t) noexcept;

/// Intra-group byte ordering (paper Section 3.4).
enum class Packing : std::uint8_t {
  /// All bytes of one component are contiguous inside its group. Paper default.
  SameComponent = 0,
  /// The bytes that one value contributes to a group stay together.
  /// This is what both pre-existing implementations produced.
  SameValue = 1,
};
Packing parse_packing(const std::string& s);
const char* to_string(Packing p) noexcept;

/// Every error raised by the library derives from this type.
class Error : public std::runtime_error {
 public:
  using std::runtime_error::runtime_error;
};
/// Malformed, truncated or corrupted compressed input.
class FormatError : public Error {
 public:
  using Error::Error;
};

/// A partition of the n byte components of an element into ordered groups
/// ("clusters" in the paper). Stored inline: n <= 8, so no heap allocation.
///
/// Canonical form: components ascending inside a group, groups ordered by their
/// smallest component. `order` lists components group after group.
struct Grouping {
  std::uint8_t width = 0;
  std::uint8_t num_groups = 0;
  std::array<std::uint8_t, kMaxWidth> order{};
  std::array<std::uint8_t, kMaxWidth> group_size{};

  /// One group holding every component in natural order (no reordering).
  static Grouping single(int width);
  /// One group per component (the ByteShuffle layout).
  static Grouping singletons(int width);
  /// Builds the canonical grouping from 0-based labels, one per component.
  static Grouping from_labels(const std::uint8_t* labels, int width);
  /// Builds from explicit 0-based groups; validates and keeps the given order.
  static Grouping from_groups(const std::vector<std::vector<int>>& groups, int width);
  /// Parses "[[0,1],[2],[3]]" (0-based) or the paper notation "(1,2)|(3)|(4)" (1-based).
  static Grouping parse(const std::string& text, int width);

  /// Throws Error unless this is a partition of {0..width-1}.
  void validate() const;
  /// "[[0,1],[2],[3]]"
  std::string to_string() const;
  /// Paper notation, 1-based: "(1,2)|(3)|(4)"
  std::string to_paper_string() const;
  std::vector<std::vector<int>> groups() const;
  /// Offset of group g inside `order`.
  int group_begin(int g) const noexcept {
    int o = 0;
    for (int i = 0; i < g; ++i) o += group_size[static_cast<std::size_t>(i)];
    return o;
  }
  bool operator==(const Grouping& o) const noexcept;
  bool operator!=(const Grouping& o) const noexcept { return !(*this == o); }
  /// True when both describe the same set partition, ignoring group order.
  bool same_partition(const Grouping& o) const noexcept;
};

}  // namespace tdt

#endif  // TDT_TYPES_HPP
