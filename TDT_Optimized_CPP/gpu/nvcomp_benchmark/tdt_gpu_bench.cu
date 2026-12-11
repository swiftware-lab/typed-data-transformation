// tdt_gpu_bench.cu
// GPU benchmark: TDT byte-lane shuffling + nvcomp GPU compression.
// Requires: CUDA 11+, nvcomp 2.3+
//
// Usage: ./tdt_gpu_bench [options]
//   --input <path|RANDOM>        input SDRBench file path or RANDOM
//   --block-size-kb <int>        nvcomp chunk size in KB
//   --cuda-streams <int>         number of CUDA streams for TDT cluster parallelism
//   --csv-out <name>             output CSV basename
//   --clustering <json-like|ENUM> clustering config
//   --data-type <f16|f32|f64>    dataset type override
// Legacy positional mode is still accepted for compatibility.

#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
#include <fstream>
#include <iomanip>
#include <cstring>
#include <filesystem>
#include <chrono>
#include <numeric>
#include <algorithm>
#include <memory>
#include <cctype>
#include <cstdint>

#include <cuda_runtime.h>
#include <nvcomp/lz4.hpp>
#include <nvcomp/snappy.hpp>
#include <nvcomp/zstd.hpp>
#include <nvcomp/deflate.hpp>
#include <nvcomp/cascaded.hpp>
#include <nvcomp/bitcomp.hpp>
#include <zstd.h>

#include "tdt.h"
#include "io_utils.h"
#include "zstd_bench.h"  // MethodResult struct

static std::vector<Cluster> parse_clustering_json_like(const std::string& text) {
    // Expected style: [[0,1],[2],[3]]
    std::string s;
    s.reserve(text.size());
    for (char ch : text) {
        if (!std::isspace(static_cast<unsigned char>(ch))) s.push_back(ch);
    }
    if (s.size() < 4 || s.front() != '[' || s.back() != ']') {
        throw std::runtime_error("clustering must be JSON-like, e.g. [[0,1],[2],[3]]");
    }

    std::vector<Cluster> clustering;
    size_t i = 1;
    while (i + 1 < s.size()) {
        if (s[i] == ',') { ++i; continue; }
        if (s[i] != '[') {
            throw std::runtime_error("invalid clustering syntax near position " + std::to_string(i));
        }
        ++i;

        Cluster cl;
        while (i < s.size() && s[i] != ']') {
            size_t j = i;
            if (s[j] == '-' || s[j] == '+') ++j;
            while (j < s.size() && std::isdigit(static_cast<unsigned char>(s[j]))) ++j;
            if (j == i || (j == i + 1 && (s[i] == '-' || s[i] == '+'))) {
                throw std::runtime_error("invalid integer in clustering");
            }
            cl.push_back(std::stoi(s.substr(i, j - i)));
            i = j;
            if (s[i] == ',') ++i;
        }
        if (i >= s.size() || s[i] != ']') {
            throw std::runtime_error("unclosed cluster in clustering string");
        }
        ++i;
        if (cl.empty()) {
            throw std::runtime_error("empty clusters are not allowed");
        }
        clustering.push_back(std::move(cl));
    }

    if (clustering.empty()) {
        throw std::runtime_error("clustering must contain at least one cluster");
    }
    return clustering;
}

static std::string clustering_to_string(const std::vector<Cluster>& clustering) {
    std::string out = "[";
    for (size_t c = 0; c < clustering.size(); ++c) {
        if (c) out += ",";
        out += "[";
        for (size_t i = 0; i < clustering[c].size(); ++i) {
            if (i) out += ",";
            out += std::to_string(clustering[c][i]);
        }
        out += "]";
    }
    out += "]";
    return out;
}

static std::string upper_copy(std::string s) {
    for (char& ch : s) ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
    return s;
}

static std::vector<std::vector<Cluster>> enumerate_clusterings_for_width(size_t type_width) {
    if (type_width == 4) {
        // All 15 set partitions for lanes {0,1,2,3}
        return {
            {{0,1,2,3}},
            {{0},{1,2,3}}, {{1},{0,2,3}}, {{2},{0,1,3}}, {{3},{0,1,2}},
            {{0,1},{2,3}}, {{0,2},{1,3}}, {{0,3},{1,2}},
            {{0},{1},{2,3}}, {{0},{2},{1,3}}, {{0},{3},{1,2}},
            {{1},{2},{0,3}}, {{1},{3},{0,2}}, {{2},{3},{0,1}},
            {{0},{1},{2},{3}}
        };
    }
    if (type_width == 8) {
        // 16 representative valid clusterings over lanes {0..7}
        return {
            {{0,1,2,3,4,5,6,7}},
            {{0},{1,2,3,4,5,6,7}},
            {{0,1},{2,3,4,5,6,7}},
            {{0,1,2},{3,4,5,6,7}},
            {{0,1,2,3},{4,5,6,7}},
            {{0,1},{2,3},{4,5,6,7}},
            {{0,1,2},{3,4},{5,6,7}},
            {{0,1},{2,3},{4,5},{6,7}},
            {{0,1,2,3},{4},{5},{6,7}},
            {{0},{1},{2,3},{4,5},{6,7}},
            {{0},{1},{2},{3},{4,5},{6,7}},
            {{0},{1},{2},{3},{4},{5},{6,7}},
            {{0},{1},{2},{3},{4},{5},{6},{7}},
            {{0,2,4,6},{1,3,5,7}},
            {{0,4},{1,5},{2,6},{3,7}},
            {{0,1,2},{3},{4,5},{6},{7}}
        };
    }
    throw std::runtime_error("ENUM is supported only for type width 4 and 8");
}

static std::vector<std::vector<Cluster>> resolve_clusterings(const std::string& clustering_arg, size_t type_width) {
    if (upper_copy(clustering_arg) == "ENUM") {
        return enumerate_clusterings_for_width(type_width);
    }
    return {parse_clustering_json_like(clustering_arg)};
}

struct GpuCliOptions {
    std::string filepath = "/home/kazem/Downloads/sdr-bench/SDRBENCH-CESM-ATM-1800x3600/1800x3600/CLDHGH_1_1800_3600.f32";
    size_t block_size_kb = 16;
    int n_streams = 4;
    std::string csv_out = "benchmark_gpu_results";
    std::string clustering_arg = "[[0,1],[2],[3]]";
    std::string data_type;
    bool show_help = false;
};

static bool starts_with_dash(const std::string& s) {
    return !s.empty() && s[0] == '-';
}

static size_t parse_size_t_arg(const std::string& value, const char* name) {
    try {
        return std::stoull(value);
    } catch (const std::exception&) {
        throw std::runtime_error(std::string("invalid value for ") + name + ": " + value);
    }
}

static int parse_int_arg_min1(const std::string& value, const char* name) {
    try {
        return std::max(1, std::stoi(value));
    } catch (const std::exception&) {
        throw std::runtime_error(std::string("invalid value for ") + name + ": " + value);
    }
}

static std::string normalize_data_type(std::string value) {
    for (char& ch : value) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    if (value.empty()) return value;
    if (value == "f16" || value == "f32" || value == "f64") return value;
    throw std::runtime_error("dataset type must be one of: f16, f32, f64");
}

static uint16_t float_to_f16_bits(float value) {
    uint32_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    const uint32_t sign = (bits >> 16) & 0x8000u;
    uint32_t exp = (bits >> 23) & 0xffu;
    uint32_t mantissa = bits & 0x7fffffu;

    if (exp == 0xffu) {
        if (mantissa == 0) return static_cast<uint16_t>(sign | 0x7c00u);
        return static_cast<uint16_t>(sign | 0x7e00u);
    }

    const int32_t new_exp = static_cast<int32_t>(exp) - 127 + 15;
    if (new_exp >= 31) return static_cast<uint16_t>(sign | 0x7c00u);
    if (new_exp <= 0) {
        if (new_exp < -10) return static_cast<uint16_t>(sign);
        mantissa |= 0x800000u;
        const uint32_t shift = static_cast<uint32_t>(14 - new_exp);
        uint32_t half_mantissa = mantissa >> shift;
        if ((mantissa >> (shift - 1)) & 1u) ++half_mantissa;
        return static_cast<uint16_t>(sign | half_mantissa);
    }

    uint32_t half_exp = static_cast<uint32_t>(new_exp) << 10;
    uint32_t half_mantissa = mantissa >> 13;
    if (mantissa & 0x1000u) {
        ++half_mantissa;
        if (half_mantissa == 0x400u) {
            half_mantissa = 0;
            half_exp += 0x400u;
            if (half_exp >= 0x7c00u) return static_cast<uint16_t>(sign | 0x7c00u);
        }
    }
    return static_cast<uint16_t>(sign | half_exp | half_mantissa);
}

static std::string pick_default_clustering_for_type(const std::string& requested, const std::string& data_type) {
    if (requested == "[[0,1],[2],[3]]" && data_type == "f16") {
        return "[[0],[1]]";
    }
    return requested;
}

static void print_gpu_usage(const char* prog) {
    std::cout
        << "Usage: " << prog << " [options]\n"
        << "Options:\n"
        << "  -i, --input <path|RANDOM>         Input SDRBench file path or RANDOM\n"
        << "  -b, --block-size-kb <int>         nvcomp chunk size in KB (default: 16)\n"
        << "      --chunk-size-kb <int>         Alias of --block-size-kb\n"
        << "  -s, --cuda-streams <int>          CUDA streams for TDT clusters (default: 4)\n"
        << "  -o, --csv-out <name>              CSV output basename (default: benchmark_gpu_results)\n"
        << "  -c, --clustering <json-like|ENUM> Clustering, e.g. [[0,1],[2],[3]] or ENUM\n"
        << "  -d, --data-type <f16|f32|f64>     Dataset type (optional; inferred from file by default)\n"
        << "  -h, --help                        Show this help\n"
        << "\nLegacy positional mode is still accepted:\n"
        << "  " << prog << " <filepath> <chunk_size_kb> <cuda_streams> <csv_out> <clustering_json>\n";
}

static GpuCliOptions parse_gpu_cli(int argc, char** argv) {
    GpuCliOptions opt;
    std::vector<std::string> positional;
    bool saw_flag = false;

    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];

        if (arg == "-h" || arg == "--help") {
            opt.show_help = true;
            return opt;
        }

        auto require_value = [&](const char* flag) -> std::string {
            if (i + 1 >= argc) {
                throw std::runtime_error(std::string("missing value for ") + flag);
            }
            return argv[++i];
        };

        if (arg == "-i" || arg == "--input") {
            saw_flag = true;
            opt.filepath = require_value(arg.c_str());
        } else if (arg == "-b" || arg == "--block-size-kb" || arg == "--chunk-size-kb") {
            saw_flag = true;
            opt.block_size_kb = parse_size_t_arg(require_value(arg.c_str()), "block-size-kb");
        } else if (arg == "-s" || arg == "--cuda-streams") {
            saw_flag = true;
            opt.n_streams = parse_int_arg_min1(require_value(arg.c_str()), "cuda-streams");
        } else if (arg == "-o" || arg == "--csv-out") {
            saw_flag = true;
            opt.csv_out = require_value(arg.c_str());
        } else if (arg == "-c" || arg == "--clustering") {
            saw_flag = true;
            opt.clustering_arg = require_value(arg.c_str());
        } else if (arg == "-d" || arg == "--data-type") {
            saw_flag = true;
            opt.data_type = normalize_data_type(require_value(arg.c_str()));
        } else if (starts_with_dash(arg)) {
            throw std::runtime_error("unknown option: " + arg);
        } else {
            positional.push_back(arg);
        }
    }

    if (!positional.empty()) {
        if (saw_flag) {
            throw std::runtime_error("do not mix positional arguments with --flags");
        }
        if (positional.size() > 5) {
            throw std::runtime_error("too many positional arguments");
        }

        std::cerr << "[WARNING] Positional CLI args are deprecated; use --help for flag-based usage.\n";
        if (positional.size() > 0) opt.filepath = positional[0];
        if (positional.size() > 1) opt.block_size_kb = parse_size_t_arg(positional[1], "chunk_size_kb");
        if (positional.size() > 2) opt.n_streams = parse_int_arg_min1(positional[2], "cuda_streams");
        if (positional.size() > 3) opt.csv_out = positional[3];
        if (positional.size() > 4) opt.clustering_arg = positional[4];
    }

    return opt;
}

// ─── CUDA error checking ──────────────────────────────────────────────────────
#define CUDA_CHECK(call)                                                          \
    do {                                                                          \
        cudaError_t _e = (call);                                                  \
        if (_e != cudaSuccess) {                                                  \
            throw std::runtime_error(                                             \
                std::string("CUDA error at ") + __FILE__ + ":" +                 \
                std::to_string(__LINE__) + ": " + cudaGetErrorString(_e));        \
        }                                                                         \
    } while (0)

// ─── RAII device buffer ───────────────────────────────────────────────────────
struct DeviceBuffer {
    void*  ptr  = nullptr;
    size_t size = 0;

    explicit DeviceBuffer(size_t bytes) : size(bytes) {
        if (bytes > 0) CUDA_CHECK(cudaMalloc(&ptr, bytes));
    }
    // Move support (needed for vector<DeviceBuffer>)
    DeviceBuffer(DeviceBuffer&& o) noexcept : ptr(o.ptr), size(o.size) {
        o.ptr = nullptr; o.size = 0;
    }
    ~DeviceBuffer() { if (ptr) cudaFree(ptr); }

    DeviceBuffer(const DeviceBuffer&)            = delete;
    DeviceBuffer& operator=(const DeviceBuffer&) = delete;

    template<typename T = uint8_t> T*       as()       { return static_cast<T*>(ptr); }
    template<typename T = uint8_t> const T* as() const { return static_cast<const T*>(ptr); }
};

// ─── GPU event timer ─────────────────────────────────────────────────────────
struct GpuTimer {
    cudaEvent_t  start, stop;
    cudaStream_t stream;

    explicit GpuTimer(cudaStream_t s) : stream(s) {
        CUDA_CHECK(cudaEventCreate(&start));
        CUDA_CHECK(cudaEventCreate(&stop));
    }
    ~GpuTimer() { cudaEventDestroy(start); cudaEventDestroy(stop); }

    void record_start() { CUDA_CHECK(cudaEventRecord(start, stream)); }
    void record_stop()  { CUDA_CHECK(cudaEventRecord(stop,  stream)); }

    float elapsed_ms() {
        CUDA_CHECK(cudaEventSynchronize(stop));
        float ms = 0.f;
        CUDA_CHECK(cudaEventElapsedTime(&ms, start, stop));
        return ms;
    }
};

// ─── TDT GPU kernel support ───────────────────────────────────────────────────
// For each input byte position: which cluster it belongs to + position inside cluster.
struct ClusterMap  { int cluster_id; int in_cluster_idx; };
// Per-cluster descriptor: byte offset in the flat shuffled buffer + bytes-per-element.
struct ClusterInfo { size_t offset; int size; };

// Builds host-side byte_map[type_width] and cluster_info[cluster_count].
// cluster_info[c].offset = start of cluster c's data in the shuffled buffer
//                          (= sum of all earlier clusters' sizes × num_elems).
static void build_cluster_info(
        const std::vector<Cluster>& clustering,
        size_t                      type_width,
        size_t                      num_elems,
        std::vector<ClusterMap>&    h_byte_map,
        std::vector<ClusterInfo>&   h_cluster_info) {
    h_byte_map.resize(type_width);
    h_cluster_info.resize(clustering.size());
    size_t offset = 0;
    for (size_t c = 0; c < clustering.size(); ++c) {
        h_cluster_info[c].size   = static_cast<int>(clustering[c].size());
        h_cluster_info[c].offset = offset;
        offset += num_elems * clustering[c].size();
        for (int i = 0; i < static_cast<int>(clustering[c].size()); ++i) {
            int b = clustering[c][i];
            h_byte_map[b].cluster_id     = static_cast<int>(c);
            h_byte_map[b].in_cluster_idx = i;
        }
    }
}

// Shuffle: scatter input element bytes into cluster planes.
// Each thread handles one element; loops over type_width bytes.
// Output layout: [cluster0_plane | cluster1_plane | ... ] (sizes may differ).
__global__ void tdt_shuffle_kernel(
        const uint8_t*     __restrict__ in,
        uint8_t*           __restrict__ out,
        size_t                          num_elems,
        int                             type_width,
        const ClusterMap*  __restrict__ byte_map,
        const ClusterInfo* __restrict__ cluster_info,
        int                             /* num_clusters */) {
    const size_t e = blockIdx.x * static_cast<size_t>(blockDim.x) + threadIdx.x;
    if (e >= num_elems) return;
    for (int b = 0; b < type_width; ++b) {
        const int    cid  = byte_map[b].cluster_id;
        const int    ci   = byte_map[b].in_cluster_idx;
        const int    cs   = cluster_info[cid].size;
        const size_t opos = cluster_info[cid].offset
                          + e * static_cast<size_t>(cs) + ci;
        out[opos] = in[e * static_cast<size_t>(type_width) + b];
    }
}

// Unshuffle: restore original interleaved layout from cluster planes.
__global__ void tdt_unshuffle_kernel(
        const uint8_t*     __restrict__ in,
        uint8_t*           __restrict__ out,
        size_t                          num_elems,
        int                             type_width,
        const ClusterMap*  __restrict__ byte_map,
        const ClusterInfo* __restrict__ cluster_info,
        int                             /* num_clusters */) {
    const size_t e = blockIdx.x * static_cast<size_t>(blockDim.x) + threadIdx.x;
    if (e >= num_elems) return;
    for (int b = 0; b < type_width; ++b) {
        const int    cid  = byte_map[b].cluster_id;
        const int    ci   = byte_map[b].in_cluster_idx;
        const int    cs   = cluster_info[cid].size;
        const size_t ipos = cluster_info[cid].offset
                          + e * static_cast<size_t>(cs) + ci;
        out[e * static_cast<size_t>(type_width) + b] = in[ipos];
    }
}

// ─── Generic nvcomp helper ────────────────────────────────────────────────────
// Takes an already-constructed manager by reference.
// Times only GPU-side compress and decompress; H2D/D2H are not timed.
template<typename Manager>
MethodResult run_nvcomp_with_manager(
        const std::string& method_name,
        Manager&           manager,
        const uint8_t*     h_input,
        size_t             total_bytes,
        cudaStream_t       stream) {
    // H2D
    DeviceBuffer d_input(total_bytes);
    CUDA_CHECK(cudaMemcpyAsync(d_input.as(), h_input, total_bytes,
                               cudaMemcpyHostToDevice, stream));
    CUDA_CHECK(cudaStreamSynchronize(stream));

    // Compress
    auto comp_cfg = manager.configure_compression(total_bytes);
    DeviceBuffer d_comp(comp_cfg.max_compressed_buffer_size);

    GpuTimer comp_timer(stream);
    comp_timer.record_start();
    manager.compress(d_input.as(), d_comp.as(), comp_cfg);
    comp_timer.record_stop();
    CUDA_CHECK(cudaStreamSynchronize(stream));
    const float  comp_ms    = comp_timer.elapsed_ms();
    const size_t comp_bytes = manager.get_compressed_output_size(d_comp.as());

    // Decompress
    auto decomp_cfg = manager.configure_decompression(d_comp.as());
    DeviceBuffer d_decomp(decomp_cfg.decomp_data_size);

    GpuTimer decomp_timer(stream);
    decomp_timer.record_start();
    manager.decompress(d_decomp.as(), d_comp.as(), decomp_cfg);
    decomp_timer.record_stop();
    CUDA_CHECK(cudaStreamSynchronize(stream));
    const float decomp_ms = decomp_timer.elapsed_ms();

    // D2H + verify
    std::vector<uint8_t> h_restored(total_bytes);
    CUDA_CHECK(cudaMemcpy(h_restored.data(), d_decomp.as(), total_bytes,
                          cudaMemcpyDeviceToHost));
    const bool ok = verify_equal_bytes(h_restored.data(), h_input, total_bytes);

    return MethodResult{method_name, comp_bytes,
                        comp_ms / 1000.0, decomp_ms / 1000.0, ok};
}

// ─── Standalone GPU baselines ────────────────────────────────────────────────
static constexpr size_t kDefaultChunkBytes = 1u << 16;  // 64 KB
static constexpr size_t kRepeatThresholdBytes = 50u * 1024u * 1024u;  // 50 MB

inline nvcomp::LZ4Manager make_lz4_manager(size_t chunk_bytes, cudaStream_t stream) {
    return nvcomp::LZ4Manager(
        chunk_bytes,
        nvcompBatchedLZ4CompressDefaultOpts,
        nvcompBatchedLZ4DecompressDefaultOpts,
        stream);
}

inline nvcomp::SnappyManager make_snappy_manager(size_t chunk_bytes, cudaStream_t stream) {
    return nvcomp::SnappyManager(
        chunk_bytes,
        nvcompBatchedSnappyCompressDefaultOpts,
        nvcompBatchedSnappyDecompressDefaultOpts,
        stream);
}

inline nvcomp::ZstdManager make_zstd_manager(size_t chunk_bytes, cudaStream_t stream) {
    return nvcomp::ZstdManager(
        chunk_bytes,
        nvcompBatchedZstdCompressDefaultOpts,
        nvcompBatchedZstdDecompressDefaultOpts,
        stream);
}

inline nvcomp::DeflateManager make_deflate_manager(size_t chunk_bytes, cudaStream_t stream) {
    return nvcomp::DeflateManager(
        chunk_bytes,
        nvcompBatchedDeflateCompressDefaultOpts,
        nvcompBatchedDeflateDecompressDefaultOpts,
        stream);
}

inline nvcomp::CascadedManager make_cascaded_manager(size_t chunk_bytes, cudaStream_t stream) {
    auto opts = nvcompBatchedCascadedCompressDefaultOpts;
    opts.type       = NVCOMP_TYPE_UCHAR;
    opts.num_RLEs   = 2;
    opts.num_deltas = 1;
    opts.use_bp     = 1;
    return nvcomp::CascadedManager(
        chunk_bytes,
        opts,
        nvcompBatchedCascadedDecompressDefaultOpts,
        stream);
}

inline nvcomp::BitcompManager make_bitcomp_manager(size_t chunk_bytes, cudaStream_t stream) {
    auto opts = nvcompBatchedBitcompCompressDefaultOpts;
    opts.algorithm = 1; // sparse
    opts.data_type = NVCOMP_TYPE_UCHAR;
    return nvcomp::BitcompManager(
        chunk_bytes,
        opts,
        nvcompBatchedBitcompDecompressDefaultOpts,
        stream);
}

inline MethodResult run_nvcomp_lz4(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_lz4_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp LZ4", m, h, n, s);
}

inline MethodResult run_nvcomp_snappy(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_snappy_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp Snappy", m, h, n, s);
}

inline MethodResult run_nvcomp_zstd(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_zstd_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp Zstd", m, h, n, s);
}

inline MethodResult run_nvcomp_deflate(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_deflate_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp Deflate", m, h, n, s);
}

inline MethodResult run_nvcomp_cascaded(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_cascaded_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp Cascaded", m, h, n, s);
}

inline MethodResult run_nvcomp_bitcomp(const uint8_t* h, size_t n, size_t chunk_bytes, cudaStream_t s) {
    auto m = make_bitcomp_manager(chunk_bytes, s);
    return run_nvcomp_with_manager("nvcomp Bitcomp", m, h, n, s);
}

// ─── Generic TDT + nvcomp helper (fully GPU) ─────────────────────────────────
// 1. Upload raw data + cluster metadata to GPU (once).
// 2. tdt_shuffle_kernel reorganises bytes into cluster planes on GPU.
// 3. Each cluster plane is compressed independently with its own CUDA stream.
// 4. Each compressed cluster is decompressed back on GPU.
// 5. tdt_unshuffle_kernel restores the original layout on GPU.
// 6. Single D2H download + host verification.
//
// comp_seconds   = wall-clock: shuffle kernel + all nvcomp compressions.
// decomp_seconds = wall-clock: all nvcomp decompressions + unshuffle kernel.
template<typename ManagerFactory>
MethodResult run_tdt_nvcomp_noblock(
        const std::string&          method_name,
        const uint8_t*              raw_ptr,
        size_t                      data_elements,
        size_t                      type_width,
        const std::vector<Cluster>& clustering,
        size_t                      chunk_bytes,
        ManagerFactory              make_manager,
        int                         n_cuda_streams) {

    const size_t cluster_count = clustering.size();
    const size_t total_bytes   = data_elements * type_width;

    // ── Build byte-to-cluster map on host ─────────────────────────────────────
    std::vector<ClusterMap>  h_byte_map;
    std::vector<ClusterInfo> h_cluster_info;
    build_cluster_info(clustering, type_width, data_elements, h_byte_map, h_cluster_info);

    // ── Upload: raw data + kernel metadata ────────────────────────────────────
    DeviceBuffer d_input          (total_bytes);
    DeviceBuffer d_shuffled       (total_bytes);
    DeviceBuffer d_byte_map_gpu   (type_width        * sizeof(ClusterMap));
    DeviceBuffer d_cluster_info_gpu(cluster_count    * sizeof(ClusterInfo));

    CUDA_CHECK(cudaMemcpy(d_input.as(),            raw_ptr,
                          total_bytes,                                cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_byte_map_gpu.as(),     h_byte_map.data(),
                          type_width     * sizeof(ClusterMap),        cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_cluster_info_gpu.as(), h_cluster_info.data(),
                          cluster_count  * sizeof(ClusterInfo),       cudaMemcpyHostToDevice));

    const int n_streams = std::max(1, std::min(static_cast<int>(cluster_count), n_cuda_streams));
    std::vector<cudaStream_t> streams(static_cast<size_t>(n_streams));
    for (auto& s : streams) CUDA_CHECK(cudaStreamCreate(&s));

    const unsigned blk = 256;
    const unsigned grd = static_cast<unsigned>((data_elements + blk - 1) / blk);
    std::vector<size_t>       comp_sizes(cluster_count);
    std::vector<DeviceBuffer> d_comps;
    d_comps.reserve(cluster_count);

    std::vector<size_t> cluster_bytes(cluster_count);
    for (size_t c = 0; c < cluster_count; ++c) {
        cluster_bytes[c] = data_elements * clustering[c].size();
    }

    double setup_comp_secs    = 0.0;
    double shuffle_secs       = 0.0;
    double cluster_comp_secs  = 0.0;
    double setup_decomp_secs  = 0.0;
    double cluster_decomp_secs = 0.0;
    double unshuffle_secs     = 0.0;

    using ManagerPtrType = decltype(make_manager(chunk_bytes, streams[0]));
    std::vector<ManagerPtrType> comp_managers;
    comp_managers.reserve(cluster_count);
    std::vector<nvcomp::CompressionConfig> comp_cfgs;
    comp_cfgs.reserve(cluster_count);
    auto setup_comp_s = std::chrono::high_resolution_clock::now();
    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st = streams[c % static_cast<size_t>(n_streams)];
        comp_managers.emplace_back(make_manager(chunk_bytes, st));
        comp_cfgs.emplace_back(comp_managers.back()->configure_compression(cluster_bytes[c]));
        d_comps.emplace_back(comp_cfgs.back().max_compressed_buffer_size);
    }
    auto setup_comp_e = std::chrono::high_resolution_clock::now();
    setup_comp_secs = std::chrono::duration<double>(setup_comp_e - setup_comp_s).count();

    // ── Compress: shuffle → per-cluster nvcomp ────────────────────────────────
    auto comp_wall_s = std::chrono::high_resolution_clock::now();

    auto shuffle_s = std::chrono::high_resolution_clock::now();
    tdt_shuffle_kernel<<<grd, blk, 0, streams[0]>>>(
        d_input.as(), d_shuffled.as(),
        data_elements, static_cast<int>(type_width),
        d_byte_map_gpu.as<ClusterMap>(),
        d_cluster_info_gpu.as<ClusterInfo>(),
        static_cast<int>(cluster_count));
    CUDA_CHECK(cudaStreamSynchronize(streams[0]));
    auto shuffle_e = std::chrono::high_resolution_clock::now();
    shuffle_secs = std::chrono::duration<double>(shuffle_e - shuffle_s).count();

    auto cluster_comp_s = std::chrono::high_resolution_clock::now();
    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st       = streams[c % static_cast<size_t>(n_streams)];
        uint8_t*     clus_ptr = d_shuffled.as() + h_cluster_info[c].offset;

        comp_managers[c]->compress(clus_ptr, d_comps[c].as(), comp_cfgs[c]);
        CUDA_CHECK(cudaStreamSynchronize(st));
        comp_sizes[c] = comp_managers[c]->get_compressed_output_size(d_comps[c].as());
    }
    auto cluster_comp_e = std::chrono::high_resolution_clock::now();
    cluster_comp_secs = std::chrono::duration<double>(cluster_comp_e - cluster_comp_s).count();

    auto comp_wall_e = std::chrono::high_resolution_clock::now();

    // ── Decompress: per-cluster nvcomp → unshuffle ────────────────────────────
    DeviceBuffer d_unshuffled(total_bytes);
    DeviceBuffer d_restored(total_bytes);

    std::vector<ManagerPtrType> decomp_managers;
    decomp_managers.reserve(cluster_count);
    std::vector<nvcomp::DecompressionConfig> decomp_cfgs;
    decomp_cfgs.reserve(cluster_count);
    auto setup_decomp_s = std::chrono::high_resolution_clock::now();
    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st = streams[c % static_cast<size_t>(n_streams)];
        decomp_managers.emplace_back(make_manager(chunk_bytes, st));
        decomp_cfgs.emplace_back(decomp_managers.back()->configure_decompression(d_comps[c].as()));
    }
    auto setup_decomp_e = std::chrono::high_resolution_clock::now();
    setup_decomp_secs = std::chrono::duration<double>(setup_decomp_e - setup_decomp_s).count();

    auto decomp_wall_s = std::chrono::high_resolution_clock::now();

    auto cluster_decomp_s = std::chrono::high_resolution_clock::now();
    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st         = streams[c % static_cast<size_t>(n_streams)];
        if (decomp_cfgs[c].decomp_data_size != cluster_bytes[c]) {
            throw std::runtime_error(
                "nvcomp decompression size mismatch for cluster " + std::to_string(c));
        }
        decomp_managers[c]->decompress(
            d_unshuffled.as() + h_cluster_info[c].offset,
            d_comps[c].as(),
            decomp_cfgs[c]);
        //CUDA_CHECK(cudaStreamSynchronize(st));
    }
    for (auto& s : streams) CUDA_CHECK(cudaStreamSynchronize(s));
    auto cluster_decomp_e = std::chrono::high_resolution_clock::now();
    cluster_decomp_secs = std::chrono::duration<double>(cluster_decomp_e - cluster_decomp_s).count();

    // auto decomp_wall_e = std::chrono::high_resolution_clock::now();
    auto unshuffle_s = std::chrono::high_resolution_clock::now();
    tdt_unshuffle_kernel<<<grd, blk, 0, streams[0]>>>(
        d_unshuffled.as(), d_restored.as(),
        data_elements, static_cast<int>(type_width),
        d_byte_map_gpu.as<ClusterMap>(),
        d_cluster_info_gpu.as<ClusterInfo>(),
        static_cast<int>(cluster_count));
    //CUDA_CHECK(cudaStreamSynchronize(streams[0]));
    auto unshuffle_e = std::chrono::high_resolution_clock::now();
    unshuffle_secs = std::chrono::duration<double>(unshuffle_e - unshuffle_s).count();

    auto decomp_wall_e = std::chrono::high_resolution_clock::now();

    // nvcomp managers reference user streams; destroy managers first.
    decomp_managers.clear();
    comp_managers.clear();

    for (auto& s : streams) cudaStreamDestroy(s);

    // ── D2H + verify ─────────────────────────────────────────────────────────
    std::vector<uint8_t> h_restored(total_bytes);
    CUDA_CHECK(cudaMemcpy(h_restored.data(), d_restored.as(), total_bytes,
                          cudaMemcpyDeviceToHost));
    const bool ok = verify_equal_bytes(h_restored.data(), raw_ptr, total_bytes);

    const size_t total_comp  = std::accumulate(comp_sizes.begin(), comp_sizes.end(), size_t(0));
    const double comp_secs   = std::chrono::duration<double>(comp_wall_e   - comp_wall_s).count();
    const double decomp_secs = std::chrono::duration<double>(decomp_wall_e - decomp_wall_s).count();

    std::cout << "[TIMER] " << method_name
              << " | setupC=" << setup_comp_secs
              << " s, shuffle=" << shuffle_secs
              << " s, compClusters=" << cluster_comp_secs
              << " s, setupD=" << setup_decomp_secs
              << " s, decompClusters=" << cluster_decomp_secs
              << " s, unshuffle=" << unshuffle_secs
              << " s\n";

    return MethodResult{method_name, total_comp, comp_secs, decomp_secs, ok};
}

// ─── TDT + nvcomp per-algorithm wrappers ─────────────────────────────────────
inline MethodResult run_tdt_nvcomp_lz4(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp LZ4", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            return std::make_unique<nvcomp::LZ4Manager>(
                c,
                nvcompBatchedLZ4CompressDefaultOpts,
                nvcompBatchedLZ4DecompressDefaultOpts,
                s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_snappy(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Snappy", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            return std::make_unique<nvcomp::SnappyManager>(
                c,
                nvcompBatchedSnappyCompressDefaultOpts,
                nvcompBatchedSnappyDecompressDefaultOpts,
                s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_zstd(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Zstd", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            return std::make_unique<nvcomp::ZstdManager>(
                c,
                nvcompBatchedZstdCompressDefaultOpts,
                nvcompBatchedZstdDecompressDefaultOpts,
                s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_deflate(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Deflate", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            return std::make_unique<nvcomp::DeflateManager>(
                c,
                nvcompBatchedDeflateCompressDefaultOpts,
                nvcompBatchedDeflateDecompressDefaultOpts,
                s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_cascaded(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Cascaded", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            auto opts = nvcompBatchedCascadedCompressDefaultOpts;
            opts.type       = NVCOMP_TYPE_UCHAR;
            opts.num_RLEs   = 2;
            opts.num_deltas = 1;
            opts.use_bp     = 1;
            return std::make_unique<nvcomp::CascadedManager>(
                c,
                opts,
                nvcompBatchedCascadedDecompressDefaultOpts,
                s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_bitcomp(
        const uint8_t* h, size_t n, size_t tw, size_t chunk_bytes,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Bitcomp", h, n, tw, cl, chunk_bytes,
        [](size_t c, cudaStream_t s){
            auto opts = nvcompBatchedBitcompCompressDefaultOpts;
            opts.algorithm = 1;
            opts.data_type = NVCOMP_TYPE_UCHAR;
            return std::make_unique<nvcomp::BitcompManager>(
                c,
                opts,
                nvcompBatchedBitcompDecompressDefaultOpts,
                s);
        },
        streams);
}

// ─── Safe runner: returns FAIL result on exception ───────────────────────────
template<typename F>
MethodResult safe_run(const std::string& fallback_name, F&& fn) {
    try {
        return fn();
    } catch (const std::exception& ex) {
        std::cerr << "[WARNING] " << fallback_name << " failed: " << ex.what() << "\n";
        return MethodResult{fallback_name, 0, 0.0, 0.0, false};
    }
}

template<typename F>
MethodResult repeat_benchmark(
        const std::string& fallback_name,
        int                num_iter,
        F&&                fn) {
    if (num_iter <= 0) {
        throw std::runtime_error("num_iter must be positive");
    }

    MethodResult aggregate = safe_run(fallback_name, fn);
    double total_comp_secs = aggregate.compress_seconds;
    double total_decomp_secs = aggregate.decompress_seconds;
    size_t total_comp_bytes = aggregate.compressed_bytes;
    bool all_verified = aggregate.verified;

    for (int iter = 1; iter < num_iter; ++iter) {
        MethodResult current = safe_run(fallback_name, fn);
        if (current.method_name != aggregate.method_name) {
            std::cerr << "[WARNING] " << fallback_name
                      << " changed method name across iterations: '"
                      << aggregate.method_name << "' vs '" << current.method_name << "'\n";
        }
        total_comp_secs += current.compress_seconds;
        total_decomp_secs += current.decompress_seconds;
        total_comp_bytes += current.compressed_bytes;
        all_verified = all_verified && current.verified;
    }

    aggregate.compressed_bytes = total_comp_bytes / static_cast<size_t>(num_iter);
    aggregate.compress_seconds = total_comp_secs / static_cast<double>(num_iter);
    aggregate.decompress_seconds = total_decomp_secs / static_cast<double>(num_iter);
    aggregate.verified = all_verified;
    return aggregate;
}

// ─── Main benchmark function ──────────────────────────────────────────────────
template<typename T>
void run_gpu_benchmark(
        const std::string&   name,
        const std::vector<T>& data,
        size_t               block_size_kb,
        int                  n_cuda_streams,
        const std::vector<Cluster>& clustering,
        std::ofstream&       csv_file) {

    const size_t data_elements = data.size();
    const size_t type_width    = sizeof(T);
    const auto*  raw_ptr       = reinterpret_cast<const uint8_t*>(data.data());
    const size_t total_bytes   = data_elements * type_width;
    const double original_mb   = static_cast<double>(total_bytes) / (1024.0 * 1024.0);
    const size_t chunk_bytes   = (block_size_kb > 0)
                               ? (block_size_kb * 1024ULL)
                               : kDefaultChunkBytes;
    const int num_iter         = (total_bytes < kRepeatThresholdBytes) ? 5 : 1;

    std::cout << std::fixed << std::setprecision(4);
    std::cout << "\n================================================================\n";
    std::cout << "GPU Benchmark : " << name << "\n";
    std::cout << "Data          : " << original_mb << " MB"
              << "  |  Type width: " << type_width << " B"
              << "  |  nvcomp chunk size: " << (chunk_bytes / 1024ULL) << " KB\n";
    std::cout << "CUDA streams  : " << n_cuda_streams << "\n";
    std::cout << "Iterations    : " << num_iter
              << ((num_iter > 1) ? " (averaged)" : "") << "\n";
    std::cout << "================================================================\n";

    const std::string clustering_text = clustering_to_string(clustering);
    validate_clustering(clustering, type_width);

    // Primary stream for standalone runs
    cudaStream_t stream;
    CUDA_CHECK(cudaStreamCreate(&stream));

    // ── Standalone GPU baselines ──────────────────────────────────────────────
    const auto r_lz4      = repeat_benchmark("nvcomp LZ4",      num_iter, [&]{ return run_nvcomp_lz4(raw_ptr, total_bytes, chunk_bytes, stream); });
    const auto r_snappy   = repeat_benchmark("nvcomp Snappy",   num_iter, [&]{ return run_nvcomp_snappy(raw_ptr, total_bytes, chunk_bytes, stream); });
    const auto r_zstd     = repeat_benchmark("nvcomp Zstd",     num_iter, [&]{ return run_nvcomp_zstd(raw_ptr, total_bytes, chunk_bytes, stream); });
    const auto r_deflate  = repeat_benchmark("nvcomp Deflate",  num_iter, [&]{ return run_nvcomp_deflate(raw_ptr, total_bytes, chunk_bytes, stream); });
    const auto r_cascaded = repeat_benchmark("nvcomp Cascaded", num_iter, [&]{ return run_nvcomp_cascaded(raw_ptr, total_bytes, chunk_bytes, stream); });
    const auto r_bitcomp  = repeat_benchmark("nvcomp Bitcomp",  num_iter, [&]{ return run_nvcomp_bitcomp(raw_ptr, total_bytes, chunk_bytes, stream); });

    CUDA_CHECK(cudaStreamDestroy(stream));

    // ── TDT + nvcomp (no-block, clusters in parallel on separate streams) ─────
    const auto tdt_lz4      = repeat_benchmark("TDT+nvcomp LZ4",      num_iter, [&]{ return run_tdt_nvcomp_lz4(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });
    const auto tdt_snappy   = repeat_benchmark("TDT+nvcomp Snappy",   num_iter, [&]{ return run_tdt_nvcomp_snappy(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });
    const auto tdt_zstd     = repeat_benchmark("TDT+nvcomp Zstd",     num_iter, [&]{ return run_tdt_nvcomp_zstd(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });
    const auto tdt_deflate  = repeat_benchmark("TDT+nvcomp Deflate",  num_iter, [&]{ return run_tdt_nvcomp_deflate(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });
    const auto tdt_cascaded = repeat_benchmark("TDT+nvcomp Cascaded", num_iter, [&]{ return run_tdt_nvcomp_cascaded(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });
    const auto tdt_bitcomp  = repeat_benchmark("TDT+nvcomp Bitcomp",  num_iter, [&]{ return run_tdt_nvcomp_bitcomp(raw_ptr, data_elements, type_width, chunk_bytes, clustering, n_cuda_streams); });

    // ── Print + CSV ───────────────────────────────────────────────────────────
    auto print_row = [&](const MethodResult& r) {
        const double comp_mb   = static_cast<double>(r.compressed_bytes) / (1024.0 * 1024.0);
        const double ratio     = (r.compressed_bytes > 0) ? (original_mb / comp_mb)           : 0.0;
        const double comp_tp   = (r.compress_seconds   > 0) ? (original_mb / r.compress_seconds)   : 0.0;
        const double decomp_tp = (r.decompress_seconds > 0) ? (original_mb / r.decompress_seconds) : 0.0;

        std::cout << std::left  << std::setw(22) << r.method_name << " | "
                  << std::right << std::setw(8)  << ratio         << "x | "
                  << std::setw(10) << comp_tp    << " MB/s | "
                  << std::setw(10) << decomp_tp  << " MB/s | "
                  << std::setw(8)  << comp_mb    << " MB | "
                  << std::setw(12) << r.compressed_bytes << " B | "
                  << std::setw(8)  << r.compress_seconds   << " s | "
                  << std::setw(8)  << r.decompress_seconds << " s | "
                  << (r.verified ? "OK" : "FAIL") << "\n";

        csv_file << name                   << ","
                 << r.method_name          << ","
                 << total_bytes            << ","
                 << original_mb            << ","
                 << type_width             << ","
                 << "\"" << clustering_text << "\"" << ","
                 << num_iter               << ","
                 << n_cuda_streams         << ","
                 << r.compressed_bytes     << ","
                 << comp_mb                << ","
                 << ratio                  << ","
                 << comp_tp                << ","
                 << decomp_tp              << ","
                 << r.compress_seconds     << ","
                 << r.decompress_seconds   << ","
                 << (r.verified ? "OK" : "FAIL") << "\n";
    };

    std::cout << std::left << std::setw(22) << "Method" << " | "
              << "Ratio    | Comp Throughput | Decomp Thpt | "
              << "Size     | Comp Bytes  | Comp s   | Decomp s | Verify\n";
    std::cout << std::string(110, '-') << "\n";

    print_row(r_lz4);
    print_row(r_snappy);
    print_row(r_zstd);
    print_row(r_deflate);
    print_row(r_cascaded);
    print_row(r_bitcomp);
    std::cout << std::string(110, '-') << "\n";
    print_row(tdt_lz4);
    print_row(tdt_snappy);
    print_row(tdt_zstd);
    print_row(tdt_deflate);
    print_row(tdt_cascaded);
    print_row(tdt_bitcomp);
}

// ─── main ─────────────────────────────────────────────────────────────────────
int main(int argc, char** argv) {
    const size_t MB = 1024UL * 1024UL;

    GpuCliOptions args;
    try {
        args = parse_gpu_cli(argc, argv);
    } catch (const std::exception& ex) {
        std::cerr << "Argument error: " << ex.what() << "\n\n";
        print_gpu_usage(argv[0]);
        return 1;
    }
    if (args.show_help) {
        print_gpu_usage(argv[0]);
        return 0;
    }

    const std::string& filepath = args.filepath;
    const size_t block_size_kb = args.block_size_kb;
    const int n_streams = args.n_streams;
    const std::string& csv_out = args.csv_out;
    const std::string& clustering_arg = args.clustering_arg;

    const bool IN_FILE = std::filesystem::exists(filepath);

    std::ofstream csv_file(csv_out + ".csv");
    if (!csv_file.is_open()) {
        throw std::runtime_error("failed to open CSV output file: " + csv_out + ".csv");
    }
    csv_file << "benchmark,method,input_size_bytes,input_size_mb,type_width,"
                "clustering,"
                "num_iter,cuda_streams,compressed_size_bytes,compressed_size_mb,"
                "ratio,comp_mb_s,decomp_mb_s,compress_seconds,decompress_seconds,verify\n";

    // Print device info
    int dev = 0;
    cudaDeviceProp prop{};
    CUDA_CHECK(cudaGetDeviceProperties(&prop, dev));
    std::cout << "GPU: " << prop.name
              << "  |  Compute " << prop.major << "." << prop.minor
              << "  |  " << prop.totalGlobalMem / (1024 * 1024) << " MB VRAM\n";

    const std::string data_type_override = normalize_data_type(args.data_type);

    if (IN_FILE) {
        auto inferred = parse_sdrbench_path(filepath, data_type_override);
        const std::string data_type = data_type_override.empty()
                                  ? normalize_data_type(inferred.data_type)
                                  : data_type_override;
        auto sdr_info = parse_sdrbench_path(filepath, data_type);
        const std::string clustering_arg = pick_default_clustering_for_type(args.clustering_arg, data_type);

        if (data_type == "f16") {
            auto data = load_sdrbench_file<uint16_t>(filepath);
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(uint16_t));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark(sdr_info.rel_path, data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else if (data_type == "f32") {
            auto data = load_sdrbench_file<float>(filepath);
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(float));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark(sdr_info.rel_path, data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else if (data_type == "f64") {
            auto data = load_sdrbench_file<double>(filepath);
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(double));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark(sdr_info.rel_path, data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else {
            std::cerr << "Unsupported data type: " << data_type << "\n";
            return 1;
        }
    } else if (filepath == "RANDOM") {
        const std::string data_type = data_type_override.empty() ? "f32" : data_type_override;
        const std::string clustering_arg = pick_default_clustering_for_type(args.clustering_arg, data_type);
        const size_t random_bytes = 64 * MB * sizeof(float);

        if (data_type == "f16") {
            std::vector<uint16_t> data(random_bytes / sizeof(uint16_t));
            for (size_t i = 0; i < data.size(); ++i) {
                const float sample = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
                data[i] = float_to_f16_bits(sample);
            }
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(uint16_t));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark("RANDOM", data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else if (data_type == "f32") {
            std::vector<float> data(random_bytes / sizeof(float));
            for (size_t i = 0; i < data.size(); ++i) {
                data[i] = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
            }
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(float));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark("RANDOM", data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else if (data_type == "f64") {
            std::vector<double> data(random_bytes / sizeof(double));
            for (size_t i = 0; i < data.size(); ++i) {
                data[i] = std::sin(i * 0.01) + static_cast<double>(rand()) / RAND_MAX * 0.1;
            }
            auto clusterings = resolve_clusterings(clustering_arg, sizeof(double));
            for (const auto& clustering : clusterings) {
                run_gpu_benchmark("RANDOM", data, block_size_kb, n_streams, clustering, csv_file);
            }
        } else {
            std::cerr << "Unsupported data type: " << data_type << "\n";
            return 1;
        }
    } else {
        std::cerr << "File not found: " << filepath
                  << "  (pass RANDOM to use synthetic data)\n";
        return 1;
    }

    std::cout << "\nCSV saved to: " << csv_out << ".csv\n";
    return 0;
}

