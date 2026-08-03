#ifndef TDT_F32_BITS_H
#define TDT_F32_BITS_H

#include <cstdint>
#include <vector>

#include "f16_bits.h"  // pack_bit_bytes / unpack (8:1)

constexpr size_t kF32BitLanes = 32;

// Expand each little-endian f32 element into 32 bit lanes (values 0/1).
inline std::vector<uint8_t> expand_f32_to_bit_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF32BitLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 4;
        for (int b = 0; b < 4; ++b) {
            const uint8_t byte = element[b];
            const size_t base = i * 32 + static_cast<size_t>(b) * 8;
            for (int bit = 0; bit < 8; ++bit) {
                out[base + static_cast<size_t>(bit)] =
                    static_cast<uint8_t>((byte >> bit) & 0x01);
            }
        }
    }
    return out;
}

#endif // TDT_F32_BITS_H
