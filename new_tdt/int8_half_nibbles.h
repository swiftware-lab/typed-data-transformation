#ifndef TDT_INT8_HALF_NIBBLES_H
#define TDT_INT8_HALF_NIBBLES_H

#include <cstdint>
#include <cstring>
#include <vector>

constexpr size_t kInt8HalfNibbleLanes = 4;

inline std::vector<uint8_t> expand_int8_to_half_nibble_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kInt8HalfNibbleLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t byte = raw[i];
        out[i * 4 + 0] = static_cast<uint8_t>(byte & 0x03);
        out[i * 4 + 1] = static_cast<uint8_t>((byte >> 2) & 0x03);
        out[i * 4 + 2] = static_cast<uint8_t>((byte >> 4) & 0x03);
        out[i * 4 + 3] = static_cast<uint8_t>((byte >> 6) & 0x03);
    }
    return out;
}

inline size_t packed_half_nibble_byte_count(size_t half_nibble_count) {
    return (half_nibble_count + 3) / 4;
}

inline void pack_half_nibble_bytes(const uint8_t* in, size_t half_nibble_count, uint8_t* out) {
    size_t o = 0;
    size_t i = 0;
    for (; i + 3 < half_nibble_count; i += 4) {
        out[o++] = static_cast<uint8_t>(
            (in[i] & 0x03) |
            ((in[i + 1] & 0x03) << 2) |
            ((in[i + 2] & 0x03) << 4) |
            ((in[i + 3] & 0x03) << 6));
    }
    if (i < half_nibble_count) {
        uint8_t packed = static_cast<uint8_t>(in[i] & 0x03);
        if (i + 1 < half_nibble_count) {
            packed = static_cast<uint8_t>(packed | ((in[i + 1] & 0x03) << 2));
        }
        if (i + 2 < half_nibble_count) {
            packed = static_cast<uint8_t>(packed | ((in[i + 2] & 0x03) << 4));
        }
        out[o++] = packed;
    }
}

inline void unpack_half_nibble_bytes(const uint8_t* in, size_t packed_count, uint8_t* out, size_t half_nibble_count) {
    size_t o = 0;
    for (size_t i = 0; i < packed_count && o < half_nibble_count; ++i) {
        out[o++] = static_cast<uint8_t>(in[i] & 0x03);
        if (o < half_nibble_count) {
            out[o++] = static_cast<uint8_t>((in[i] >> 2) & 0x03);
        }
        if (o < half_nibble_count) {
            out[o++] = static_cast<uint8_t>((in[i] >> 4) & 0x03);
        }
        if (o < half_nibble_count) {
            out[o++] = static_cast<uint8_t>((in[i] >> 6) & 0x03);
        }
    }
    if (o < half_nibble_count) {
        std::memset(out + o, 0, half_nibble_count - o);
    }
}

#endif // TDT_INT8_HALF_NIBBLES_H
