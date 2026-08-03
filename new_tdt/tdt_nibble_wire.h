// Shared optional sub-byte packing around TDT codec I/O.
// Shuffle still sees one value per byte; codecs see packed bytes when enabled.
// Nibbles: 2:1 (f16/f32n). HalfNibbles: 4:1 (int8/f16hn/f32hn). Bits: 8:1 (f16b/f32b).

#ifndef TDT_NIBBLE_WIRE_H
#define TDT_NIBBLE_WIRE_H

#include <cstdint>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

#include "f16_nibbles.h"
#include "f16_bits.h"
#include "int8_half_nibbles.h"
#include "tdt.h"

enum class TdtWirePack : uint8_t { None = 0, Nibbles = 1, HalfNibbles = 2, Bits = 3 };

inline size_t tdt_wire_bytes(TdtWirePack wire_pack, size_t shuffled_n) {
    switch (wire_pack) {
        case TdtWirePack::Nibbles:
            return packed_nibble_byte_count(shuffled_n);
        case TdtWirePack::HalfNibbles:
            return packed_half_nibble_byte_count(shuffled_n);
        case TdtWirePack::Bits:
            return packed_bit_byte_count(shuffled_n);
        case TdtWirePack::None:
        default:
            return shuffled_n;
    }
}

// After shuffle: optionally pack into pack_buf; returns ptr/size for the codec.
inline void tdt_prepare_wire(TdtWirePack wire_pack,
                             const uint8_t* shuffled,
                             size_t shuffled_n,
                             std::vector<uint8_t>& pack_buf,
                             const uint8_t*& out_ptr,
                             size_t& out_n) {
    if (wire_pack == TdtWirePack::None) {
        out_ptr = shuffled;
        out_n = shuffled_n;
        return;
    }
    out_n = tdt_wire_bytes(wire_pack, shuffled_n);
    pack_buf.resize(out_n);
    if (wire_pack == TdtWirePack::Nibbles) {
        pack_nibble_bytes(shuffled, shuffled_n, pack_buf.data());
    } else if (wire_pack == TdtWirePack::HalfNibbles) {
        pack_half_nibble_bytes(shuffled, shuffled_n, pack_buf.data());
    } else {
        pack_bit_bytes(shuffled, shuffled_n, pack_buf.data());
    }
    out_ptr = pack_buf.data();
}

// After codec decompress into `wire` (size == tdt_wire_bytes): recover shuffled bytes.
inline void tdt_from_wire(TdtWirePack wire_pack,
                          std::vector<uint8_t>&& wire,
                          size_t shuffled_n,
                          std::vector<uint8_t>& shuffled_out) {
    if (wire_pack == TdtWirePack::None) {
        shuffled_out = std::move(wire);
        return;
    }
    shuffled_out.resize(shuffled_n);
    if (wire_pack == TdtWirePack::Nibbles) {
        unpack_nibble_bytes(wire.data(), wire.size(), shuffled_out.data(), shuffled_n);
    } else if (wire_pack == TdtWirePack::HalfNibbles) {
        unpack_half_nibble_bytes(wire.data(), wire.size(), shuffled_out.data(), shuffled_n);
    } else {
        unpack_bit_bytes(wire.data(), wire.size(), shuffled_out.data(), shuffled_n);
    }
}

inline void tdt_from_wire(TdtWirePack wire_pack,
                          const uint8_t* wire,
                          size_t wire_n,
                          size_t shuffled_n,
                          std::vector<uint8_t>& shuffled_out) {
    shuffled_out.resize(shuffled_n);
    if (wire_pack == TdtWirePack::Nibbles) {
        unpack_nibble_bytes(wire, wire_n, shuffled_out.data(), shuffled_n);
    } else if (wire_pack == TdtWirePack::HalfNibbles) {
        unpack_half_nibble_bytes(wire, wire_n, shuffled_out.data(), shuffled_n);
    } else if (wire_pack == TdtWirePack::Bits) {
        unpack_bit_bytes(wire, wire_n, shuffled_out.data(), shuffled_n);
    } else {
        std::memcpy(shuffled_out.data(), wire, shuffled_n);
    }
}

inline std::string tdt_packed_name(const char* base, TdtWirePack /*wire_pack*/) {
    return std::string(base);
}

inline uint8_t tdt_extract_lane(const uint8_t* element, int lane, TdtWirePack wire_pack) {
    switch (wire_pack) {
        case TdtWirePack::Bits:
            return static_cast<uint8_t>((element[lane / 8] >> (lane % 8)) & 0x01);
        case TdtWirePack::HalfNibbles:
            return static_cast<uint8_t>((element[lane / 4] >> ((lane % 4) * 2)) & 0x03);
        case TdtWirePack::Nibbles:
            return static_cast<uint8_t>((element[lane / 2] >> ((lane % 2) * 4)) & 0x0F);
        case TdtWirePack::None:
        default:
            return element[lane];
    }
}

inline void tdt_insert_lane(uint8_t* element, int lane, uint8_t value, TdtWirePack wire_pack) {
    switch (wire_pack) {
        case TdtWirePack::Bits: {
            const int byte_i = lane / 8;
            const int bit = lane % 8;
            element[byte_i] = static_cast<uint8_t>(
                (element[byte_i] & static_cast<uint8_t>(~(1u << bit))) |
                ((value & 0x01u) << bit));
            break;
        }
        case TdtWirePack::HalfNibbles: {
            const int byte_i = lane / 4;
            const int shift = (lane % 4) * 2;
            element[byte_i] = static_cast<uint8_t>(
                (element[byte_i] & static_cast<uint8_t>(~(0x3u << shift))) |
                ((value & 0x03u) << shift));
            break;
        }
        case TdtWirePack::Nibbles: {
            const int byte_i = lane / 2;
            const int shift = (lane % 2) * 4;
            element[byte_i] = static_cast<uint8_t>(
                (element[byte_i] & static_cast<uint8_t>(~(0xFu << shift))) |
                ((value & 0x0Fu) << shift));
            break;
        }
        case TdtWirePack::None:
        default:
            element[lane] = value;
            break;
    }
}

inline void shuffle_block_cluster_packed(const uint8_t* block_raw,
                                         const Cluster& cluster,
                                         size_t block_size,
                                         size_t packed_element_bytes,
                                         TdtWirePack wire_pack,
                                         uint8_t* out_buffer) {
    const size_t group_size = cluster.size();
    for (size_t i = 0; i < group_size; ++i) {
        const int lane = cluster[i];
        for (size_t j = 0; j < block_size; ++j) {
            out_buffer[j * group_size + i] =
                tdt_extract_lane(block_raw + j * packed_element_bytes, lane, wire_pack);
        }
    }
}

inline void unshuffle_block_cluster_packed(const uint8_t* cluster_stream,
                                           const Cluster& cluster,
                                           size_t block_size,
                                           size_t packed_element_bytes,
                                           TdtWirePack wire_pack,
                                           uint8_t* out_block_raw) {
    const size_t group_size = cluster.size();
    for (size_t i = 0; i < group_size; ++i) {
        const int lane = cluster[i];
        for (size_t j = 0; j < block_size; ++j) {
            tdt_insert_lane(
                out_block_raw + j * packed_element_bytes,
                lane,
                cluster_stream[j * group_size + i],
                wire_pack);
        }
    }
}

// packed_element_bytes > 0 means raw is packed; type_width is the logical lane count.
inline size_t tdt_src_stride(size_t type_width, size_t packed_element_bytes) {
    return packed_element_bytes > 0 ? packed_element_bytes : type_width;
}

inline void tdt_shuffle(const uint8_t* block_raw,
                        const Cluster& cluster,
                        size_t block_size,
                        size_t type_width,
                        size_t packed_element_bytes,
                        TdtWirePack wire_pack,
                        uint8_t* out_buffer) {
    if (packed_element_bytes > 0 && wire_pack != TdtWirePack::None) {
        shuffle_block_cluster_packed(
            block_raw, cluster, block_size, packed_element_bytes, wire_pack, out_buffer);
    } else {
        shuffle_block_cluster(block_raw, cluster, block_size, type_width, out_buffer);
    }
}

inline void tdt_unshuffle(const uint8_t* cluster_stream,
                          const Cluster& cluster,
                          size_t block_size,
                          size_t type_width,
                          size_t packed_element_bytes,
                          TdtWirePack wire_pack,
                          uint8_t* out_block_raw) {
    if (packed_element_bytes > 0 && wire_pack != TdtWirePack::None) {
        unshuffle_block_cluster_packed(
            cluster_stream, cluster, block_size, packed_element_bytes, wire_pack, out_block_raw);
    } else {
        unshuffle_block_cluster(cluster_stream, cluster, block_size, type_width, out_block_raw);
    }
}

#endif // TDT_NIBBLE_WIRE_H
