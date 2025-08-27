#pragma once                              // <— add this at the very top

#include <vector>
#include <cstdint>
#include <cstddef>                         // size_t

// Only DECLARE here. Define in the .cpp
size_t blosc2Compress(const uint8_t* src, size_t n,
                      std::vector<uint8_t>& out, int clevel = 5);

void   blosc2Decompress(const std::vector<uint8_t>& in,
                        uint8_t* dst, size_t n);

size_t tdtDecompose(const uint8_t* src, size_t n,
                    const std::vector<std::vector<size_t>>& config,
                    std::vector<std::vector<uint8_t>>& comps);

void   tdtRecompose(const std::vector<std::vector<uint8_t>>& comps,
                    uint8_t* out, size_t n);
