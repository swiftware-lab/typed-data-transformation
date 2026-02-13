import numpy as np
import zstandard as zstd
import zlib
import bz2

import lzma as lz2
import lz4.frame as fastlz

import numpy as np


# def zstd_comp(data_set):
#     return zstd.compress(data_set, 3)

# def zstd_comp(data_set, level=3):
#     cctx = zstd.ZstdCompressor(level=level)
#     return cctx.compress(data_set)


# def zstd_comp(byte_array: bytes, dtype_size: int = 8, level=3, block_size_bytes=1024*200):
#
#     """
#     Compress byte array in blocks and return the total compressed size in bytes.
#     Also prints the bits per value (bpv) for evaluation.
#     """
#     import zstandard as zstd
#
#     compressor = zstd.ZstdCompressor(level=level)
#     total_compressed_bytes = 0
#
#     for i in range(0, len(byte_array), block_size_bytes):
#         block = byte_array[i:i + block_size_bytes]
#         compressed = compressor.compress(block)
#         total_compressed_bytes += len(compressed)
#
#     total_values = len(byte_array) // dtype_size
#     total_bits = total_compressed_bytes * 8
#     bpv = total_bits / total_values if total_values else float('inf')
#
#     print(f"Zstd - Compressed size: {total_compressed_bytes} bytes, Bits per value (bpv): {round(bpv, 2)}")
#     return total_compressed_bytes
def zstd_comp(data_set):
    return zstd.compress(data_set, 3)

# def zstd_comp(byte_array: bytes, dtype_size: int = 8, level=3, rowgroup_size=131072):
#     import zstandard as zstd
#     import numpy as np
#
#     compressor = zstd.ZstdCompressor(level=level)
#
#     # Trim byte_array to make sure it's a multiple of dtype_size
#     valid_length = len(byte_array) - (len(byte_array) % dtype_size)
#     byte_array = byte_array[:valid_length]
#
#     # Convert to numpy array
#     dtype = np.dtype(f'float{dtype_size * 8}')
#     data = np.frombuffer(byte_array, dtype=dtype)
#     total_values = len(data)
#
#     total_compressed_bits = 0
#     for i in range(0, total_values, rowgroup_size):
#         block = data[i:i + rowgroup_size]
#         compressed = compressor.compress(block.tobytes())
#         total_compressed_bits += len(compressed) * 8
#
#     bpv = total_compressed_bits / total_values if total_values else float('inf')
#     compressed_size_bytes = total_compressed_bits // 8
#
#     print(f"Zstd-rowgroup: {compressed_size_bytes} bytes, BPV: {bpv:.2f}")
#     return compressed_size_bytes
#

def zlib_comp(data, level=9):
    return zlib.compress(data, level)

def bz2_comp(data, level=9):
    return bz2.compress(data, level)



# def lzma_comp(data, level=9):
#     return lz2.compress(data, level)

def fastlz_compress(data):
    return  fastlz.compress(data)


def rle_compress(data):

    if isinstance(data, np.ndarray):
        data = data.tobytes()
    if not data:
        return b'', 0
    compressed_data = []
    count = 1
    last = data[0]
    for current in data[1:]:
        if current == last and count < 255:
            count += 1
        else:
            compressed_data.extend([count, last])
            last = current
            count = 1
    compressed_data.extend([count, last])
    compressed_bytes = bytes(compressed_data)
    #compression_ratio = len(data) / len(compressed_bytes) if compressed_bytes else 1
    return compressed_bytes

