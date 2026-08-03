#ifndef TDT_F16_BITS_H
#define TDT_F16_BITS_H

#include <cstdint>
#include <cstring>
#include <vector>

constexpr size_t kF16BitLanes = 16;

// Expand each little-endian f16 element into 16 bit lanes (values 0/1):
// lanes 0..7 from byte0 bits 0..7, lanes 8..15 from byte1 bits 0..7.
inline std::vector<uint8_t> expand_f16_to_bit_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF16BitLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 2;
        const uint8_t b0 = element[0];
        const uint8_t b1 = element[1];
        for (int b = 0; b < 8; ++b) {
            out[i * 16 + b] = static_cast<uint8_t>((b0 >> b) & 0x01);
            out[i * 16 + 8 + b] = static_cast<uint8_t>((b1 >> b) & 0x01);
        }
    }
    return out;
}

inline size_t packed_bit_byte_count(size_t bit_count) {
    return (bit_count + 7) / 8;
}

inline void pack_bit_bytes(const uint8_t* in, size_t bit_count, uint8_t* out) {
    size_t o = 0;
    size_t i = 0;
    for (; i + 7 < bit_count; i += 8) {
        out[o++] = static_cast<uint8_t>(
            (in[i] & 0x01) |
            ((in[i + 1] & 0x01) << 1) |
            ((in[i + 2] & 0x01) << 2) |
            ((in[i + 3] & 0x01) << 3) |
            ((in[i + 4] & 0x01) << 4) |
            ((in[i + 5] & 0x01) << 5) |
            ((in[i + 6] & 0x01) << 6) |
            ((in[i + 7] & 0x01) << 7));
    }
    if (i < bit_count) {
        uint8_t packed = 0;
        for (size_t s = 0; i + s < bit_count; ++s) {
            packed = static_cast<uint8_t>(packed | ((in[i + s] & 0x01) << s));
        }
        out[o++] = packed;
    }
}

inline void unpack_bit_bytes(const uint8_t* in, size_t packed_count, uint8_t* out, size_t bit_count) {
    size_t o = 0;
    for (size_t i = 0; i < packed_count && o < bit_count; ++i) {
        for (int b = 0; b < 8 && o < bit_count; ++b) {
            out[o++] = static_cast<uint8_t>((in[i] >> b) & 0x01);
        }
    }
    if (o < bit_count) {
        std::memset(out + o, 0, bit_count - o);
    }
}

#endif // TDT_F16_BITS_H
