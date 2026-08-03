#ifndef TDT_F32_NIBBLES_H
#define TDT_F32_NIBBLES_H

#include <cstdint>
#include <vector>

#include "f16_nibbles.h"  // pack_nibble_bytes / unpack (2:1)

constexpr size_t kF32NibbleLanes = 8;

inline std::vector<uint8_t> expand_f32_to_nibble_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF32NibbleLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 4;
        for (int b = 0; b < 4; ++b) {
            out[i * 8 + b * 2 + 0] = static_cast<uint8_t>(element[b] & 0x0F);
            out[i * 8 + b * 2 + 1] = static_cast<uint8_t>((element[b] >> 4) & 0x0F);
        }
    }
    return out;
}

#endif // TDT_F32_NIBBLES_H
