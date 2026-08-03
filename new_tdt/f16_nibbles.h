#ifndef TDT_F16_NIBBLES_H
#define TDT_F16_NIBBLES_H

#include <cstdint>
#include <cstring>
#include <vector>

constexpr size_t kF16NibbleLanes = 4;

inline std::vector<uint8_t> expand_f16_to_nibble_bytes(const uint8_t* raw, size_t num_elements) {
    std::vector<uint8_t> out(num_elements * kF16NibbleLanes);
    for (size_t i = 0; i < num_elements; ++i) {
        const uint8_t* element = raw + i * 2;
        out[i * 4 + 0] = static_cast<uint8_t>(element[0] & 0x0F);
        out[i * 4 + 1] = static_cast<uint8_t>((element[0] >> 4) & 0x0F);
        out[i * 4 + 2] = static_cast<uint8_t>(element[1] & 0x0F);
        out[i * 4 + 3] = static_cast<uint8_t>((element[1] >> 4) & 0x0F);
    }
    return out;
}

inline size_t packed_nibble_byte_count(size_t nibble_count) {
    return (nibble_count + 1) / 2;
}

inline void pack_nibble_bytes(const uint8_t* in, size_t nibble_count, uint8_t* out) {
    size_t o = 0;
    size_t i = 0;
    for (; i + 1 < nibble_count; i += 2) {
        out[o++] = static_cast<uint8_t>((in[i] & 0x0F) | ((in[i + 1] & 0x0F) << 4));
    }
    if (i < nibble_count) {
        out[o++] = static_cast<uint8_t>(in[i] & 0x0F);
    }
}

inline void unpack_nibble_bytes(const uint8_t* in, size_t packed_count, uint8_t* out, size_t nibble_count) {
    size_t o = 0;
    for (size_t i = 0; i < packed_count && o < nibble_count; ++i) {
        out[o++] = static_cast<uint8_t>(in[i] & 0x0F);
        if (o < nibble_count) {
            out[o++] = static_cast<uint8_t>((in[i] >> 4) & 0x0F);
        }
    }
    if (o < nibble_count) {
        std::memset(out + o, 0, nibble_count - o);
    }
}

#endif // TDT_F16_NIBBLES_H
