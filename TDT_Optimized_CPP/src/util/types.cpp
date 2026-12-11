#include "tdt/types.hpp"

#include <algorithm>
#include <cctype>

namespace tdt {

namespace {
std::string lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}
bool valid_width(int w) { return w == 2 || w == 4 || w == 8; }
}  // namespace

DataType parse_data_type(const std::string& text) {
  const std::string s = lower(text);
  if (s == "f16" || s == "float16" || s == "half" || s == "2" || s == "16") return DataType::Float16;
  if (s == "f32" || s == "float32" || s == "float" || s == "single" || s == "4" || s == "32")
    return DataType::Float32;
  if (s == "f64" || s == "d64" || s == "float64" || s == "double" || s == "8" || s == "64")
    return DataType::Float64;
  throw Error("unknown data type '" + text + "' (expected f16, f32 or f64)");
}

const char* to_string(DataType t) noexcept {
  switch (t) {
    case DataType::Float16: return "f16";
    case DataType::Float32: return "f32";
    case DataType::Float64: return "f64";
  }
  return "?";
}

Packing parse_packing(const std::string& text) {
  const std::string s = lower(text);
  if (s == "component" || s == "same-component" || s == "same_component") return Packing::SameComponent;
  if (s == "value" || s == "same-value" || s == "same_value") return Packing::SameValue;
  throw Error("unknown packing '" + text + "' (expected component or value)");
}

const char* to_string(Packing p) noexcept {
  return p == Packing::SameComponent ? "component" : "value";
}

Grouping Grouping::single(int width) {
  if (!valid_width(width)) throw Error("unsupported element width");
  Grouping g;
  g.width = static_cast<std::uint8_t>(width);
  g.num_groups = 1;
  for (int i = 0; i < width; ++i) g.order[static_cast<std::size_t>(i)] = static_cast<std::uint8_t>(i);
  g.group_size[0] = static_cast<std::uint8_t>(width);
  return g;
}

Grouping Grouping::singletons(int width) {
  if (!valid_width(width)) throw Error("unsupported element width");
  Grouping g;
  g.width = static_cast<std::uint8_t>(width);
  g.num_groups = static_cast<std::uint8_t>(width);
  for (int i = 0; i < width; ++i) {
    g.order[static_cast<std::size_t>(i)] = static_cast<std::uint8_t>(i);
    g.group_size[static_cast<std::size_t>(i)] = 1;
  }
  return g;
}

Grouping Grouping::from_labels(const std::uint8_t* labels, int width) {
  if (!valid_width(width)) throw Error("unsupported element width");
  Grouping g;
  g.width = static_cast<std::uint8_t>(width);
  bool done[kMaxWidth] = {};
  int pos = 0;
  // Visiting components in ascending order yields groups ordered by their
  // smallest member with ascending members: the canonical form.
  for (int i = 0; i < width; ++i) {
    if (done[i]) continue;
    std::uint8_t count = 0;
    for (int j = i; j < width; ++j) {
      if (labels[j] == labels[i]) {
        done[j] = true;
        g.order[static_cast<std::size_t>(pos++)] = static_cast<std::uint8_t>(j);
        ++count;
      }
    }
    g.group_size[g.num_groups++] = count;
  }
  return g;
}

Grouping Grouping::from_groups(const std::vector<std::vector<int>>& groups, int width) {
  if (!valid_width(width)) throw Error("unsupported element width");
  if (groups.empty() || groups.size() > static_cast<std::size_t>(width))
    throw Error("grouping must have between 1 and width groups");
  Grouping g;
  g.width = static_cast<std::uint8_t>(width);
  int pos = 0;
  for (const auto& grp : groups) {
    if (grp.empty()) throw Error("grouping contains an empty group");
    for (int c : grp) {
      if (c < 0 || c >= width) throw Error("component index out of range in grouping");
      if (pos >= width) throw Error("grouping lists more components than the element width");
      g.order[static_cast<std::size_t>(pos++)] = static_cast<std::uint8_t>(c);
    }
    g.group_size[g.num_groups++] = static_cast<std::uint8_t>(grp.size());
  }
  g.validate();
  return g;
}

Grouping Grouping::parse(const std::string& text, int width) {
  // Two notations: JSON-like 0-based "[[0,1],[2],[3]]" and the paper's
  // 1-based "(1,2)|(3)|(4)". The opening bracket decides which one applies.
  const bool paper = text.find('(') != std::string::npos;
  const char open = paper ? '(' : '[';
  const char close = paper ? ')' : ']';
  std::vector<std::vector<int>> groups;
  int depth = 0;
  const int group_depth = paper ? 1 : 2;
  bool in_number = false;
  int value = 0;
  for (char ch : text) {
    if (ch == open) {
      ++depth;
      if (depth == group_depth) groups.emplace_back();
      if (depth > group_depth) throw Error("malformed grouping '" + text + "'");
    } else if (std::isdigit(static_cast<unsigned char>(ch))) {
      if (depth != group_depth) throw Error("malformed grouping '" + text + "'");
      value = in_number ? value * 10 + (ch - '0') : (ch - '0');
      in_number = true;
      if (value > 255) throw Error("component index out of range in grouping");
    } else {
      if (in_number) {
        groups.back().push_back(paper ? value - 1 : value);
        in_number = false;
      }
      if (ch == close) {
        --depth;
        if (depth < 0) throw Error("malformed grouping '" + text + "'");
      } else if (ch != ',' && ch != '|' && !std::isspace(static_cast<unsigned char>(ch))) {
        throw Error("unexpected character in grouping '" + text + "'");
      }
    }
  }
  if (depth != 0 || in_number) throw Error("malformed grouping '" + text + "'");
  return from_groups(groups, width);
}

void Grouping::validate() const {
  if (!valid_width(width)) throw Error("grouping: unsupported element width");
  if (num_groups == 0 || num_groups > width) throw Error("grouping: invalid number of groups");
  int total = 0;
  for (int g = 0; g < num_groups; ++g) {
    if (group_size[static_cast<std::size_t>(g)] == 0) throw Error("grouping: empty group");
    total += group_size[static_cast<std::size_t>(g)];
  }
  if (total != width) throw Error("grouping: group sizes do not add up to the element width");
  bool seen[kMaxWidth] = {};
  for (int i = 0; i < width; ++i) {
    const int c = order[static_cast<std::size_t>(i)];
    if (c >= width || seen[c]) throw Error("grouping: not a permutation of the components");
    seen[c] = true;
  }
}

std::vector<std::vector<int>> Grouping::groups() const {
  std::vector<std::vector<int>> out(num_groups);
  int pos = 0;
  for (int g = 0; g < num_groups; ++g)
    for (int i = 0; i < group_size[static_cast<std::size_t>(g)]; ++i)
      out[static_cast<std::size_t>(g)].push_back(order[static_cast<std::size_t>(pos++)]);
  return out;
}

std::string Grouping::to_string() const {
  std::string s = "[";
  int pos = 0;
  for (int g = 0; g < num_groups; ++g) {
    s += g ? ",[" : "[";
    for (int i = 0; i < group_size[static_cast<std::size_t>(g)]; ++i) {
      if (i) s += ",";
      s += std::to_string(order[static_cast<std::size_t>(pos++)]);
    }
    s += "]";
  }
  return s + "]";
}

std::string Grouping::to_paper_string() const {
  std::string s;
  int pos = 0;
  for (int g = 0; g < num_groups; ++g) {
    s += g ? "|(" : "(";
    for (int i = 0; i < group_size[static_cast<std::size_t>(g)]; ++i) {
      if (i) s += ",";
      s += std::to_string(order[static_cast<std::size_t>(pos++)] + 1);
    }
    s += ")";
  }
  return s;
}

bool Grouping::operator==(const Grouping& o) const noexcept {
  if (width != o.width || num_groups != o.num_groups) return false;
  for (int i = 0; i < width; ++i)
    if (order[static_cast<std::size_t>(i)] != o.order[static_cast<std::size_t>(i)]) return false;
  for (int g = 0; g < num_groups; ++g)
    if (group_size[static_cast<std::size_t>(g)] != o.group_size[static_cast<std::size_t>(g)]) return false;
  return true;
}

bool Grouping::same_partition(const Grouping& o) const noexcept {
  if (width != o.width || num_groups != o.num_groups) return false;
  auto label_of = [](const Grouping& g, std::uint8_t* lab) {
    // Label every component with the smallest member of its group.
    int pos = 0;
    for (int k = 0; k < g.num_groups; ++k) {
      std::uint8_t mn = 255;
      for (int i = 0; i < g.group_size[static_cast<std::size_t>(k)]; ++i)
        mn = std::min(mn, g.order[static_cast<std::size_t>(pos + i)]);
      for (int i = 0; i < g.group_size[static_cast<std::size_t>(k)]; ++i)
        lab[g.order[static_cast<std::size_t>(pos + i)]] = mn;
      pos += g.group_size[static_cast<std::size_t>(k)];
    }
  };
  std::uint8_t a[kMaxWidth] = {}, b[kMaxWidth] = {};
  label_of(*this, a);
  label_of(o, b);
  return std::equal(a, a + width, b);
}

}  // namespace tdt
