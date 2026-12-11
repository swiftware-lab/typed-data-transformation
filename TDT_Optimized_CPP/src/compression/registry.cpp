// Backend registry. Each backend lives in its own translation unit and is
// compiled only when its library was found at configure time.
#include <algorithm>
#include <cctype>
#include <string>

#include "compression/backends.hpp"

namespace tdt {

const Codec* find_codec(CodecId id) noexcept {
  switch (id) {
    case CodecId::Store: return detail::store_codec();
    case CodecId::Huffman: return detail::huffman_codec();
    case CodecId::FastLz: return detail::fastlz_codec();
#ifdef TDT_HAVE_ZSTD
    case CodecId::Zstd: return detail::zstd_codec();
#endif
#ifdef TDT_HAVE_LZ4
    case CodecId::Lz4: return detail::lz4_codec();
#endif
#ifdef TDT_HAVE_SNAPPY
    case CodecId::Snappy: return detail::snappy_codec();
#endif
#ifdef TDT_HAVE_ZLIB
    case CodecId::Zlib: return detail::zlib_codec();
#endif
#ifdef TDT_HAVE_BZIP2
    case CodecId::Bzip2: return detail::bzip2_codec();
#endif
    default: return nullptr;
  }
}

const char* to_string(CodecId id) noexcept {
  switch (id) {
    case CodecId::Store: return "store";
    case CodecId::Zstd: return "zstd";
    case CodecId::Lz4: return "lz4";
    case CodecId::Snappy: return "snappy";
    case CodecId::Zlib: return "zlib";
    case CodecId::Bzip2: return "bzip2";
    case CodecId::FastLz: return "fastlz";
    case CodecId::Huffman: return "huffman";
  }
  return "unknown";
}

const Codec& get_codec(CodecId id) {
  if (const Codec* c = find_codec(id)) return *c;
  throw Error(std::string("codec '") + to_string(id) + "' is not available in this build");
}

const Codec& get_codec(const std::string& name) {
  std::string s = name;
  std::transform(s.begin(), s.end(), s.begin(),
                 [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  if (s == "bzip" || s == "bz2") s = "bzip2";
  if (s == "lz77") s = "fastlz";
  if (s == "none" || s == "raw") s = "store";
  for (int i = 0; i <= static_cast<int>(CodecId::Huffman); ++i) {
    const auto id = static_cast<CodecId>(i);
    if (s == to_string(id)) return get_codec(id);
  }
  throw Error("unknown codec '" + name + "'");
}

std::vector<const Codec*> available_codecs() {
  std::vector<const Codec*> out;
  for (int i = 0; i <= static_cast<int>(CodecId::Huffman); ++i)
    if (const Codec* c = find_codec(static_cast<CodecId>(i))) out.push_back(c);
  return out;
}

}  // namespace tdt
