// Internal: accessors for the individual backend singletons.
#ifndef TDT_SRC_COMPRESSION_BACKENDS_HPP
#define TDT_SRC_COMPRESSION_BACKENDS_HPP

#include "tdt/codec.hpp"

namespace tdt::detail {

const Codec* store_codec() noexcept;
const Codec* huffman_codec() noexcept;
const Codec* fastlz_codec() noexcept;
const Codec* zstd_codec() noexcept;
const Codec* lz4_codec() noexcept;
const Codec* snappy_codec() noexcept;
const Codec* zlib_codec() noexcept;
const Codec* bzip2_codec() noexcept;

}  // namespace tdt::detail

#endif  // TDT_SRC_COMPRESSION_BACKENDS_HPP
