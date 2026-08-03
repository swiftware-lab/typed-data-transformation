#ifndef TDT_F16_HALF_NIBBLES_H
#define TDT_F16_HALF_NIBBLES_H

#include <cstdint>
#include <vector>

#include "int8_half_nibbles.h"

constexpr size_t kF16HalfNibbleLanes = 8;

// Expand each little-endian f16 element into 8 half-nibble lanes (values 0..3):
// lanes 0..3 from byte0, lanes 4..7 from byte1 (same 2-bit order as int8 half-nibbles).
inline std::vector<uint8_t> expand_f16_to_half_nibble_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF16HalfNibbleLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 2;
        const uint8_t b0 = element[0];
        const uint8_t b1 = element[1];
        out[i * 8 + 0] = static_cast<uint8_t>(b0 & 0x03);
        out[i * 8 + 1] = static_cast<uint8_t>((b0 >> 2) & 0x03);
        out[i * 8 + 2] = static_cast<uint8_t>((b0 >> 4) & 0x03);
        out[i * 8 + 3] = static_cast<uint8_t>((b0 >> 6) & 0x03);
        out[i * 8 + 4] = static_cast<uint8_t>(b1 & 0x03);
        out[i * 8 + 5] = static_cast<uint8_t>((b1 >> 2) & 0x03);
        out[i * 8 + 6] = static_cast<uint8_t>((b1 >> 4) & 0x03);
        out[i * 8 + 7] = static_cast<uint8_t>((b1 >> 6) & 0x03);
    }
    return out;
}

#endif // TDT_F16_HALF_NIBBLES_H
