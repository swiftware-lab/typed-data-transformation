#ifndef TDT_F32_HALF_NIBBLES_H
#define TDT_F32_HALF_NIBBLES_H

#include <cstdint>
#include <vector>

#include "int8_half_nibbles.h"

constexpr size_t kF32HalfNibbleLanes = 16;

// Expand each little-endian f32 element into 16 half-nibble lanes (values 0..3).
inline std::vector<uint8_t> expand_f32_to_half_nibble_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF32HalfNibbleLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 4;
        for (int b = 0; b < 4; ++b) {
            const uint8_t byte = element[b];
            const size_t base = i * 16 + static_cast<size_t>(b) * 4;
            out[base + 0] = static_cast<uint8_t>(byte & 0x03);
            out[base + 1] = static_cast<uint8_t>((byte >> 2) & 0x03);
            out[base + 2] = static_cast<uint8_t>((byte >> 4) & 0x03);
            out[base + 3] = static_cast<uint8_t>((byte >> 6) & 0x03);
        }
    }
    return out;
}

#endif // TDT_F32_HALF_NIBBLES_H
