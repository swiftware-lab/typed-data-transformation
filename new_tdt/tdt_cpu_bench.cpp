#include <iostream>
#include <vector>
#include <cmath>
#include <chrono>
#include <algorithm>
#include <omp.h>
#include <zstd.h>
#include <iomanip>
#include <stdexcept>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <cctype>
#include <cstdint>

#include "io_utils.h"
#include "f16_nibbles.h"
#include "f16_half_nibbles.h"
#include "f16_bits.h"
#include "f32_nibbles.h"
#include "f32_half_nibbles.h"
#include "f32_bits.h"
#include "int8_half_nibbles.h"
#include "tdt_nibble_wire.h"
#include "tdt_zstd_bench.h"
#include "zstd_bench.h"
#include "bzip_bench.h"
#include "lz4_bench.h"
#include "snappy_bench.h"
#include "zlib_bench.h"
#include "blosc_bench.h"
#include "fpzip_bench.h"
#include "zfp_bench.h"
#include "tdt_bzip_bench.h"
#include "tdt_lz4_bench.h"
#include "tdt_snappy_bench.h"
#include "tdt_zlib_bench.h"
#include "../clustering_cpp/clustering_pick.hpp"
#include "f32_auto_pick.h"

enum class LaneExpandMode {
    None,
    F16Nibbles,
    Int8HalfNibbles,
    F16HalfNibbles,
    F16Bits,
    F32Nibbles,
    F32HalfNibbles,
    F32Bits
};

static LaneExpandMode lane_expand_mode_for(const std::string& data_type) {
    if (data_type == "f16b") return LaneExpandMode::F16Bits;
    if (data_type == "f16hn") return LaneExpandMode::F16HalfNibbles;
    if (data_type == "f16") return LaneExpandMode::F16Nibbles;
    if (data_type == "f32b") return LaneExpandMode::F32Bits;
    if (data_type == "f32hn") return LaneExpandMode::F32HalfNibbles;
    if (data_type == "f32n") return LaneExpandMode::F32Nibbles;
    if (data_type == "int8") return LaneExpandMode::Int8HalfNibbles;
    // f16byte / f32byte / f64: raw byte lanes, no expand
    return LaneExpandMode::None;
}

// Width passed to ENUM / validate path (logical lanes), not necessarily element bytes.
static size_t cluster_type_width(const std::string& data_type, size_t element_width) {
    if (data_type == "f32b") return 32;
    if (data_type == "f16b" || data_type == "f32hn") return 16;
    if (data_type == "f16hn" || data_type == "f32n") return 8;
    if (data_type == "f16") return 2; // ENUM list is 4-lane (nibbles); width 2 selects that list
    return element_width;
}

static bool is_f16_family(const std::string& data_type) {
    return data_type == "f16" || data_type == "f16hn" || data_type == "f16b" || data_type == "f16byte";
}

static bool is_f32_family(const std::string& data_type) {
    return data_type == "f32byte" || data_type == "f32auto" || data_type == "f32n" || data_type == "f32hn" || data_type == "f32b";
}

static bool is_f32_subbyte(const std::string& data_type) {
    return data_type == "f32n" || data_type == "f32hn" || data_type == "f32b";
}

struct CpuCliOptions {
    std::string filepath = "/home/kazem/Downloads/sdr-bench/SDRBENCH-CESM-ATM-1800x3600/1800x3600/CLDHGH_1_1800_3600.f32";
    size_t block_size_kb = 256;
    size_t random_size_mib = 512;
    int num_threads = omp_get_max_threads();
    std::string csv_out = "benchmark_results";
    std::string clustering_arg = "[[0,1],[2],[3]]";
    std::string cluster_mode = "static";
    std::string data_type;
    bool show_help = false;
};

struct ClusteringRunInfo {
    std::string mode = "static";
    double pick_seconds = 0.0;
    double cluster_seconds = 0.0;
    std::string metric;
    int k = 0;
    double score = -1.0;
    double sample_seconds = 0.0;
    double feature_seconds = 0.0;
    double hierarchical_seconds = 0.0;
    double metric_seconds = 0.0;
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
    // .f32 file extension / legacy CLI name → raw byte-lane pathway
    if (value == "f32") value = "f32byte";
    if (value == "f16" || value == "f16hn" || value == "f16b" || value == "f16byte" ||
        value == "f32byte" || value == "f32auto" || value == "f32n" || value == "f32hn" || value == "f32b" ||
        value == "f64" || value == "int8") {
        return value;
    }
    throw std::runtime_error(
        "dataset type must be one of: f16, f16hn, f16b, f16byte, f32auto, f32byte, f32n, f32hn, f32b, f64, int8");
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

static std::string upper_copy(std::string s) {
    for (char& ch : s) ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
    return s;
}

static void print_cpu_usage(const char* prog) {
    std::cout
        << "Usage: " << prog << " [options]\n"
        << "Options:\n"
        << "  -i, --input <path|RANDOM>         Input SDRBench file path or RANDOM\n"
        << "  -b, --block-size-kb <int>         Block size in KB (default: 256)\n"
        << "  -r, --random-size-mib <int>       RANDOM mode size in MiB (default: 512)\n"
        << "  -t, --threads <int>               OpenMP threads (default: max threads)\n"
        << "  -o, --csv-out <name>              CSV output basename (default: benchmark_results)\n"
        << "  -c, --clustering <json-like|ENUM> Clustering config\n"
        << "  -m, --cluster-mode <static|dynamic> Clustering type (default: static; dynamic = DB/gap pick)\n"
        << "  -d, --data-type <f16|f16hn|f16b|f16byte|f32auto|f32byte|f32n|f32hn|f32b|f64|int8> Dataset type (optional; inferred from file by default)\n"
        << "  -h, --help                        Show this help\n"
        << "\nLegacy positional mode is still accepted:\n"
        << "  " << prog << " <filepath> <block_size_kb> <threads> <csv_out> <clustering_json>\n";
}

static CpuCliOptions parse_cpu_cli(int argc, char** argv) {
    CpuCliOptions opt;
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
        } else if (arg == "-b" || arg == "--block-size-kb") {
            saw_flag = true;
            opt.block_size_kb = parse_size_t_arg(require_value(arg.c_str()), "block-size-kb");
        } else if (arg == "-r" || arg == "--random-size-mib") {
            saw_flag = true;
            opt.random_size_mib = parse_size_t_arg(require_value(arg.c_str()), "random-size-mib");
        } else if (arg == "-t" || arg == "--threads") {
            saw_flag = true;
            opt.num_threads = parse_int_arg_min1(require_value(arg.c_str()), "threads");
        } else if (arg == "-o" || arg == "--csv-out") {
            saw_flag = true;
            opt.csv_out = require_value(arg.c_str());
        } else if (arg == "-c" || arg == "--clustering") {
            saw_flag = true;
            opt.clustering_arg = require_value(arg.c_str());
        } else if (arg == "-m" || arg == "--cluster-mode") {
            saw_flag = true;
            const std::string mode = require_value(arg.c_str());
            if (mode != "static" && mode != "dynamic") {
                throw std::runtime_error("cluster mode (-m) must be 'static' or 'dynamic'");
            }
            opt.cluster_mode = mode;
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
        if (positional.size() > 1) opt.block_size_kb = parse_size_t_arg(positional[1], "block_size_kb");
        if (positional.size() > 2) opt.num_threads = parse_int_arg_min1(positional[2], "threads");
        if (positional.size() > 3) opt.csv_out = positional[3];
        if (positional.size() > 4) opt.clustering_arg = positional[4];
    }

    return opt;
}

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

static std::vector<std::vector<Cluster>> enumerate_clusterings_for_width(size_t type_width) {
    // int8 expands to 4 half-nibble lanes; f16 expands to 4 nibble lanes; both share f32's 4-lane ENUM
    if (type_width == 1 || type_width == 2 || type_width == 4) {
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
    // f32hn / f16b: half-nibble / bit lanes — layouts natural to this width only.
    if (type_width == 16) {
        return {
            {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15}},                 // all together
            {{0,1},{2,3},{4,5},{6,7},{8,9},{10,11},{12,13},{14,15}}, // parent nibbles
            {{0,1,2,3},{4,5,6,7},{8,9,10,11},{12,13,14,15}},         // bytes
            {{0,1,2,3,4,5,6,7},{8,9,10,11,12,13,14,15}},             // low/high half
            {{0,2,4,6,8,10,12,14},{1,3,5,7,9,11,13,15}},             // even/odd lanes
            {{0,1},{2,3,4,5,6,7},{8,9},{10,11},{12,13},{14,15}},     // keep LSBs, merge mid
            {{0,1,2,3},{4,5,6,7,8,9,10,11},{12,13,14,15}},           // head/mid/tail
            {{0},{1},{2},{3},{4},{5},{6},{7},{8},{9},{10},{11},{12},{13},{14},{15}},
        };
    }
    // f32b: bit lanes — byte/nibble groups, even/odd, IEEE-ish splits.
    if (type_width == 32) {
        return {
            {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31}},
            {{0,1,2,3},{4,5,6,7},{8,9,10,11},{12,13,14,15},{16,17,18,19},{20,21,22,23},{24,25,26,27},{28,29,30,31}}, // nibbles
            {{0,1,2,3,4,5,6,7},{8,9,10,11,12,13,14,15},{16,17,18,19,20,21,22,23},{24,25,26,27,28,29,30,31}}, // bytes
            {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15},{16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31}}, // low/high 16
            {{0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,30},{1,3,5,7,9,11,13,15,17,19,21,23,25,27,29,31}}, // even/odd
            {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22},{23,24,25,26,27,28,29,30},{31}}, // mant / exp / sign
            {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22},{23,24,25,26,27,28,29,30,31}}, // mant / (exp+sign)
            {{0,1,2,3},{4,5,6,7,8,9,10,11,12,13,14,15},{16,17,18,19},{20,21,22,23},{24,25,26,27},{28,29,30,31}},
        };
    }
    throw std::runtime_error("ENUM is supported only for type width 1, 2, 4, 8, 16, and 32");
}

static std::vector<std::vector<Cluster>> resolve_clusterings(const std::string& clustering_arg, size_t type_width) {
    const std::string upper = upper_copy(clustering_arg);
    if (upper == "ENUM") {
        return enumerate_clusterings_for_width(type_width);
    }
    if (upper == "DYNAMIC" || upper == "AUTO") {
        throw std::runtime_error("use -m dynamic instead of -c DYNAMIC");
    }
    return {parse_clustering_json_like(clustering_arg)};
}

static std::vector<Cluster> to_tdt_clusters(const std::vector<std::vector<int>>& clusters) {
    std::vector<Cluster> out;
    out.reserve(clusters.size());
    for (const auto& cluster : clusters) {
        out.push_back(cluster);
    }
    return out;
}

static std::vector<uint8_t> expand_lanes_for_pick(
    LaneExpandMode expand_mode,
    const uint8_t* raw_ptr,
    size_t total_bytes,
    int& lane_width) {
    lane_width = 0;
    switch (expand_mode) {
        case LaneExpandMode::Int8HalfNibbles: {
            const size_t n = total_bytes;
            lane_width = static_cast<int>(kInt8HalfNibbleLanes);
            return expand_int8_to_half_nibble_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F16Nibbles: {
            const size_t n = total_bytes / 2;
            lane_width = static_cast<int>(kF16NibbleLanes);
            return expand_f16_to_nibble_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F16HalfNibbles: {
            const size_t n = total_bytes / 2;
            lane_width = static_cast<int>(kF16HalfNibbleLanes);
            return expand_f16_to_half_nibble_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F32Nibbles: {
            const size_t n = total_bytes / 4;
            lane_width = static_cast<int>(kF32NibbleLanes);
            return expand_f32_to_nibble_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F32HalfNibbles: {
            const size_t n = total_bytes / 4;
            lane_width = static_cast<int>(kF32HalfNibbleLanes);
            return expand_f32_to_half_nibble_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F32Bits: {
            const size_t n = total_bytes / 4;
            lane_width = static_cast<int>(kF32BitLanes);
            return expand_f32_to_bit_bytes(raw_ptr, n);
        }
        case LaneExpandMode::F16Bits: {
            const size_t n = total_bytes / 2;
            lane_width = static_cast<int>(kF16BitLanes);
            return expand_f16_to_bit_bytes(raw_ptr, n);
        }
        default:
            return {};
    }
}

static std::vector<std::vector<Cluster>> resolve_clusterings_for_run(
    const std::string& cluster_mode,
    const std::string& clustering_arg,
    size_t type_width,
    LaneExpandMode expand_mode,
    const uint8_t* raw_ptr,
    size_t total_bytes,
    ClusteringRunInfo& run_info,
    const std::string& data_type = "",
    LaneExpandMode* out_expand_mode = nullptr) {
    if (cluster_mode == "dynamic") {
        run_info.mode = "dynamic";

        if (data_type == "f32auto") {
            // Byte-level pick (lane_width=4)
            TdtClusterPickResult byte_picked = pick_clustering(raw_ptr, total_bytes, 4);

            // Nibble-level pick (lane_width=8, expanded)
            const size_t num_elements = total_bytes / 4;
            std::vector<uint8_t> nibble_expanded = expand_f32_to_nibble_bytes(raw_ptr, num_elements);
            TdtClusterPickResult nibble_picked = pick_clustering(
                nibble_expanded.data(), nibble_expanded.size(), static_cast<int>(kF32NibbleLanes));

            // Run the auto-pick comparison on a 1% sample
            F32AutoPickResult auto_result = f32_auto_pick(
                raw_ptr, total_bytes, byte_picked, nibble_picked);

            run_info.pick_seconds = auto_result.pick_seconds;

            // Use the winning pick's clustering info for run_info
            const TdtClusterPickResult& winner_pick =
                auto_result.use_nibble ? nibble_picked : byte_picked;
            run_info.cluster_seconds = winner_pick.cluster_seconds;
            run_info.sample_seconds = winner_pick.sample_seconds;
            run_info.feature_seconds = winner_pick.feature_seconds;
            run_info.hierarchical_seconds = winner_pick.hierarchical_seconds;
            run_info.metric_seconds = winner_pick.metric_seconds;
            run_info.metric = winner_pick.metric;
            run_info.k = winner_pick.k;
            run_info.score = winner_pick.score;

            if (out_expand_mode) {
                *out_expand_mode = auto_result.use_nibble
                    ? LaneExpandMode::F32Nibbles : LaneExpandMode::None;
            }

            std::cout << "f32auto pick: winner=" << auto_result.winner
                      << " (pick_seconds=" << auto_result.pick_seconds << "s)\n";
            std::cout << "Dynamic clustering: "
                      << (auto_result.use_nibble ? nibble_picked.clustering_json : byte_picked.clustering_json)
                      << "\n";
            return {auto_result.clustering};
        }

        TdtClusterPickResult picked;
        if (expand_mode != LaneExpandMode::None) {
            int lane_width = 0;
            const std::vector<uint8_t> expanded =
                expand_lanes_for_pick(expand_mode, raw_ptr, total_bytes, lane_width);
            picked = pick_clustering(expanded.data(), expanded.size(), lane_width);
        } else {
            picked = pick_clustering(raw_ptr, total_bytes, static_cast<int>(type_width));
        }
        run_info.cluster_seconds = picked.cluster_seconds;
        run_info.sample_seconds = picked.sample_seconds;
        run_info.feature_seconds = picked.feature_seconds;
        run_info.hierarchical_seconds = picked.hierarchical_seconds;
        run_info.metric_seconds = picked.metric_seconds;
        run_info.metric = picked.metric;
        run_info.k = picked.k;
        run_info.score = picked.score;
        std::cout << "Dynamic clustering: " << picked.clustering_json << "\n";
        return {to_tdt_clusters(picked.clusters)};
    }
    run_info.mode = "static";
    return resolve_clusterings(clustering_arg, type_width);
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



template <typename T>
void run_benchmark(const std::string& name, const std::vector<T>& data, size_t block_size, int thread_count,
                   const std::vector<Cluster>& clustering, std::ofstream& csv_file,
                   const ClusteringRunInfo& run_info,
                   LaneExpandMode expand_mode = LaneExpandMode::None) {
    // 1. Generate Synthetic Data (Sine + Noise)
    auto data_elements = data.size();


    const auto type_width = sizeof(data[0]);
    const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
    size_t total_bytes = data_elements * type_width;
    size_t block_bytes = block_size * type_width;
    size_t num_blocks = data_elements / block_size;
    double original_mb = static_cast<double>(total_bytes) / (1024 * 1024);

    // Sub-byte modes shuffle logical lanes from packed elements.
    const uint8_t* tdt_ptr = raw_ptr;
    size_t tdt_type_width = type_width;
    size_t packed_element_bytes = 0;
    TdtWirePack wire_pack = TdtWirePack::None;
    if (expand_mode == LaneExpandMode::Int8HalfNibbles) {
        tdt_type_width = kInt8HalfNibbleLanes;
        packed_element_bytes = 1;
        wire_pack = TdtWirePack::HalfNibbles;
    } else if (expand_mode == LaneExpandMode::F16HalfNibbles) {
        tdt_type_width = kF16HalfNibbleLanes;
        packed_element_bytes = 2;
        wire_pack = TdtWirePack::HalfNibbles;
    } else if (expand_mode == LaneExpandMode::F16Bits) {
        tdt_type_width = kF16BitLanes;
        packed_element_bytes = 2;
        wire_pack = TdtWirePack::Bits;
    } else if (expand_mode == LaneExpandMode::F32Nibbles) {
        tdt_type_width = kF32NibbleLanes;
        packed_element_bytes = 4;
        wire_pack = TdtWirePack::Nibbles;
    } else if (expand_mode == LaneExpandMode::F32HalfNibbles) {
        tdt_type_width = kF32HalfNibbleLanes;
        packed_element_bytes = 4;
        wire_pack = TdtWirePack::HalfNibbles;
    } else if (expand_mode == LaneExpandMode::F32Bits) {
        tdt_type_width = kF32BitLanes;
        packed_element_bytes = 4;
        wire_pack = TdtWirePack::Bits;
    } else if (expand_mode == LaneExpandMode::F16Nibbles) {
        tdt_type_width = kF16NibbleLanes;
        packed_element_bytes = 2;
        wire_pack = TdtWirePack::Nibbles;
    }

    std::cout << std::fixed << std::setprecision(6);
    std::cout << "\n========================================================\n";
    std::cout << "Benchmark: " << name << "\n";
    std::cout << "Data: " << original_mb << " MB (" << total_bytes << " bytes)"
              << " | Block Size: " << block_size * type_width / 1024 << " KB"
              << " | Type Width: " << type_width << " bytes";
    if (expand_mode == LaneExpandMode::Int8HalfNibbles) {
        std::cout << " (TDT on " << kInt8HalfNibbleLanes << " half-nibble lanes)";
    } else if (expand_mode == LaneExpandMode::F16HalfNibbles) {
        std::cout << " (TDT on " << kF16HalfNibbleLanes << " half-nibble lanes)";
    } else if (expand_mode == LaneExpandMode::F16Bits) {
        std::cout << " (TDT on " << kF16BitLanes << " bit lanes)";
    } else if (expand_mode == LaneExpandMode::F32Nibbles) {
        std::cout << " (TDT on " << kF32NibbleLanes << " nibble lanes)";
    } else if (expand_mode == LaneExpandMode::F32HalfNibbles) {
        std::cout << " (TDT on " << kF32HalfNibbleLanes << " half-nibble lanes)";
    } else if (expand_mode == LaneExpandMode::F32Bits) {
        std::cout << " (TDT on " << kF32BitLanes << " bit lanes)";
    } else if (expand_mode == LaneExpandMode::F16Nibbles) {
        std::cout << " (TDT on " << kF16NibbleLanes << " nibble lanes)";
    }
    std::cout << "\n";
    std::cout << "Threads: " << thread_count << "\n";
    if (run_info.mode == "dynamic") {
        if (run_info.pick_seconds > 0.0) {
            std::cout << "Pick time: " << run_info.pick_seconds << "s\n";
        }
        std::cout << "Clustering time: " << run_info.cluster_seconds << "s (sample: " << run_info.sample_seconds << "s, feature: " << run_info.feature_seconds << "s, hierarchical: " << run_info.hierarchical_seconds << "s, metric: " << run_info.metric_seconds << "s)\n";
    } else {
        std::cout << "Clustering: " << run_info.mode << clustering_to_string(clustering) << " (config from -c)\n";
    }
    std::cout << "========================================================\n";

    // Baselines always compress the original packed bytes.
    const MethodResult zstd_standalone = run_zstd_standalone(raw_ptr, total_bytes);
    const MethodResult zstd_native_mt = run_zstd_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult zstd_blocked = run_zstd_blocked(raw_ptr, num_blocks, block_bytes);
    const std::string clustering_text = clustering_to_string(clustering);
    validate_clustering(clustering, tdt_type_width);
    const MethodResult tdt_blocked = run_tdt_blocked(tdt_ptr, num_blocks, block_size, tdt_type_width, clustering, 3, wire_pack, packed_element_bytes);
    const MethodResult tdt_noblock = run_tdt_noblock(tdt_ptr, data_elements, tdt_type_width, clustering, 3, wire_pack, packed_element_bytes);
    const MethodResult tdt_noblock_mt = run_tdt_noblock_mt(tdt_ptr, data_elements, tdt_type_width, clustering, thread_count, 3, wire_pack, packed_element_bytes);

#ifdef HAVE_BZIP2
    const MethodResult bzip2_result = run_bzip2_standalone(raw_ptr, total_bytes);
    const MethodResult bzip2_result_mt = run_bzip2_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_bzip2_blocked = run_tdt_bzip_blocked(tdt_ptr, num_blocks, block_size, tdt_type_width, clustering, 9, wire_pack, packed_element_bytes);
    const MethodResult tdt_bzip2_noblock = run_tdt_bzip_noblock(tdt_ptr, data_elements, tdt_type_width, clustering, 9, wire_pack, packed_element_bytes);
    const MethodResult tdt_bzip2_noblock_mt = run_tdt_bzip_noblock_mt(tdt_ptr, data_elements, tdt_type_width, clustering, thread_count, 9, wire_pack, packed_element_bytes);
#endif
#ifdef HAVE_LZ4
    const MethodResult lz4_result = run_lz4_standalone(raw_ptr, total_bytes);
    const MethodResult lz4_result_mt = run_lz4_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_lz4_blocked = run_tdt_lz4_blocked(tdt_ptr, num_blocks, block_size, tdt_type_width, clustering, wire_pack, packed_element_bytes);
    const MethodResult tdt_lz4_noblock = run_tdt_lz4_noblock(tdt_ptr, data_elements, tdt_type_width, clustering, wire_pack, packed_element_bytes);
    const MethodResult tdt_lz4_noblock_mt = run_tdt_lz4_noblock_mt(tdt_ptr, data_elements, tdt_type_width, clustering, thread_count, wire_pack, packed_element_bytes);
#endif
#ifdef HAVE_SNAPPY
    const MethodResult snappy_result = run_snappy_standalone(raw_ptr, total_bytes);
    const MethodResult snappy_result_mt = run_snappy_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_snappy_blocked = run_tdt_snappy_blocked(tdt_ptr, num_blocks, block_size, tdt_type_width, clustering, wire_pack, packed_element_bytes);
    const MethodResult tdt_snappy_noblock = run_tdt_snappy_noblock(tdt_ptr, data_elements, tdt_type_width, clustering, wire_pack, packed_element_bytes);
    const MethodResult tdt_snappy_noblock_mt = run_tdt_snappy_noblock_mt(tdt_ptr, data_elements, tdt_type_width, clustering, thread_count, wire_pack, packed_element_bytes);
#endif
#ifdef HAVE_ZLIB
    const MethodResult zlib_result = run_zlib_standalone(raw_ptr, total_bytes);
    const MethodResult zlib_result_mt = run_zlib_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_zlib_blocked = run_tdt_zlib_blocked(tdt_ptr, num_blocks, block_size, tdt_type_width, clustering, 9, wire_pack, packed_element_bytes);
    const MethodResult tdt_zlib_noblock = run_tdt_zlib_noblock(tdt_ptr, data_elements, tdt_type_width, clustering, 9, wire_pack, packed_element_bytes);
    const MethodResult tdt_zlib_noblock_mt = run_tdt_zlib_noblock_mt(tdt_ptr, data_elements, tdt_type_width, clustering, thread_count, 9, wire_pack, packed_element_bytes);
#endif
#ifdef HAVE_BLOSC
    const MethodResult blosc_result = run_blosc_standalone(raw_ptr, total_bytes, type_width);
    const MethodResult blosc_result_mt = run_blosc_native_mt(raw_ptr, total_bytes, type_width, thread_count);
#endif
#ifdef HAVE_FPZIP
    const MethodResult fpzip_result = run_fpzip_standalone(raw_ptr, data_elements, type_width);
    const MethodResult fpzip_result_mt = run_fpzip_native_mt(raw_ptr, data_elements, type_width, thread_count);
#endif
#ifdef HAVE_ZFP
    const MethodResult zfp_result = run_zfp_standalone(raw_ptr, data_elements, type_width);
    const MethodResult zfp_result_mt = run_zfp_native_mt(raw_ptr, data_elements, type_width, thread_count);
#endif



    // --- Final Results Table ---
    auto print_row = [&](const std::string& method_name,
                         size_t compressed_bytes,
                         double comp_time,
                         double decomp_time,
                         bool verified) {
        const double compressed_mb = static_cast<double>(compressed_bytes) / (1024.0 * 1024.0);
        const double ratio = original_mb / compressed_mb;
        const double comp_tp = original_mb / comp_time;
        const double decomp_tp = original_mb / decomp_time;

        std::cout << std::left << std::setw(20) << method_name << " | "
                  << std::right << std::setw(8) << ratio << "x | "
                  << std::setw(10) << comp_tp << " MB/s | "
                  << std::setw(10) << decomp_tp << " MB/s | "
                  << std::setw(8) << compressed_mb << " MB | "
                  << std::setw(11) << compressed_bytes << " B | "
                  << std::setw(7) << comp_time << " s | "
                  << std::setw(7) << decomp_time << " s | "
                  << (verified ? "OK" : "FAIL") << "\n";

//        csv_file << name << ","
//                 << method_name << ","
//                 << block_bytes << ","
//                 << (block_size * type_width / 1024) << ","
//                 << total_bytes << ","
//                 << original_mb << ","
//                 << type_width << ","
//                 << thread_count << ","
//                 << run_info.mode << ","
//                 << run_info.cluster_seconds << ","
//                 << run_info.metric << ","
//                 << run_info.k << ","
//                 << run_info.score << ","
//                 << "\"" << clustering_text << "\"" << ","
//                 << compressed_bytes << ","
//                 << compressed_mb << ","
//                 << ratio << ","
//                 << comp_tp << ","
//                 << decomp_tp << ","
//                 << comp_time << ","
//                 << decomp_time << ","
//                 << (verified ? "OK" : "FAIL")
//                 << "\n";

        csv_file << name << ","
                 << method_name << ","
                 << block_bytes << ","
                 << (block_size * type_width / 1024) << ","
                 << total_bytes << ","
                 << original_mb << ","
                 << type_width << ","
                 << thread_count << ","
                 << run_info.mode << ","
                 << run_info.pick_seconds << ","
                 << run_info.cluster_seconds << ","
                 << run_info.sample_seconds << ","
                 << run_info.feature_seconds << ","
                 << run_info.hierarchical_seconds << ","
                 << run_info.metric_seconds << ","
                 << run_info.metric << ","
                 << run_info.k << ","
                 << run_info.score << ","
                 << "\"" << clustering_text << "\"" << ","
                 << compressed_bytes << ","
                 << compressed_mb << ","
                 << ratio << ","
                 << comp_tp << ","
                 << decomp_tp << ","
                 << comp_time << ","
                 << decomp_time << ","
                 << (verified ? "OK" : "FAIL")
                 << "\n";
    };

    std::cout << std::left << std::setw(20) << "Method" << " | " << "Ratio    | "
              << "Comp Throughput | " << "Decomp Thpt | " << "Size     | "
              << "Comp Bytes  | " << "Comp s  | " << "Decomp s | " << "Verify\n";
    std::cout << "----------------------------------------------------------------------------------------------------------------\n";
    print_row(zstd_standalone.method_name, zstd_standalone.compressed_bytes,
              zstd_standalone.compress_seconds, zstd_standalone.decompress_seconds, zstd_standalone.verified);
    print_row(zstd_native_mt.method_name, zstd_native_mt.compressed_bytes,
              zstd_native_mt.compress_seconds, zstd_native_mt.decompress_seconds, zstd_native_mt.verified);
    print_row(zstd_blocked.method_name, zstd_blocked.compressed_bytes,
              zstd_blocked.compress_seconds, zstd_blocked.decompress_seconds, zstd_blocked.verified);
    print_row(tdt_blocked.method_name, tdt_blocked.compressed_bytes,
              tdt_blocked.compress_seconds, tdt_blocked.decompress_seconds, tdt_blocked.verified);
    print_row(tdt_noblock.method_name, tdt_noblock.compressed_bytes,
              tdt_noblock.compress_seconds, tdt_noblock.decompress_seconds, tdt_noblock.verified);
    print_row(tdt_noblock_mt.method_name, tdt_noblock_mt.compressed_bytes,
              tdt_noblock_mt.compress_seconds, tdt_noblock_mt.decompress_seconds, tdt_noblock_mt.verified);
#ifdef HAVE_BZIP2
    print_row(bzip2_result.method_name, bzip2_result.compressed_bytes,
              bzip2_result.compress_seconds, bzip2_result.decompress_seconds, bzip2_result.verified);
    print_row(bzip2_result_mt.method_name, bzip2_result_mt.compressed_bytes,
              bzip2_result_mt.compress_seconds, bzip2_result_mt.decompress_seconds, bzip2_result_mt.verified);
    print_row(tdt_bzip2_blocked.method_name, tdt_bzip2_blocked.compressed_bytes,
              tdt_bzip2_blocked.compress_seconds, tdt_bzip2_blocked.decompress_seconds, tdt_bzip2_blocked.verified);
    print_row(tdt_bzip2_noblock.method_name, tdt_bzip2_noblock.compressed_bytes,
              tdt_bzip2_noblock.compress_seconds, tdt_bzip2_noblock.decompress_seconds, tdt_bzip2_noblock.verified);
    print_row(tdt_bzip2_noblock_mt.method_name, tdt_bzip2_noblock_mt.compressed_bytes,
              tdt_bzip2_noblock_mt.compress_seconds, tdt_bzip2_noblock_mt.decompress_seconds, tdt_bzip2_noblock_mt.verified);
#endif
#ifdef HAVE_LZ4
    print_row(lz4_result.method_name, lz4_result.compressed_bytes,
              lz4_result.compress_seconds, lz4_result.decompress_seconds, lz4_result.verified);
    print_row(lz4_result_mt.method_name, lz4_result_mt.compressed_bytes,
              lz4_result_mt.compress_seconds, lz4_result_mt.decompress_seconds, lz4_result_mt.verified);
    print_row(tdt_lz4_blocked.method_name, tdt_lz4_blocked.compressed_bytes,
              tdt_lz4_blocked.compress_seconds, tdt_lz4_blocked.decompress_seconds, tdt_lz4_blocked.verified);
    print_row(tdt_lz4_noblock.method_name, tdt_lz4_noblock.compressed_bytes,
              tdt_lz4_noblock.compress_seconds, tdt_lz4_noblock.decompress_seconds, tdt_lz4_noblock.verified);
    print_row(tdt_lz4_noblock_mt.method_name, tdt_lz4_noblock_mt.compressed_bytes,
              tdt_lz4_noblock_mt.compress_seconds, tdt_lz4_noblock_mt.decompress_seconds, tdt_lz4_noblock_mt.verified);
#endif
#ifdef HAVE_SNAPPY
    print_row(snappy_result.method_name, snappy_result.compressed_bytes,
              snappy_result.compress_seconds, snappy_result.decompress_seconds, snappy_result.verified);
    print_row(snappy_result_mt.method_name, snappy_result_mt.compressed_bytes,
              snappy_result_mt.compress_seconds, snappy_result_mt.decompress_seconds, snappy_result_mt.verified);
    print_row(tdt_snappy_blocked.method_name, tdt_snappy_blocked.compressed_bytes,
              tdt_snappy_blocked.compress_seconds, tdt_snappy_blocked.decompress_seconds, tdt_snappy_blocked.verified);
    print_row(tdt_snappy_noblock.method_name, tdt_snappy_noblock.compressed_bytes,
              tdt_snappy_noblock.compress_seconds, tdt_snappy_noblock.decompress_seconds, tdt_snappy_noblock.verified);
    print_row(tdt_snappy_noblock_mt.method_name, tdt_snappy_noblock_mt.compressed_bytes,
              tdt_snappy_noblock_mt.compress_seconds, tdt_snappy_noblock_mt.decompress_seconds, tdt_snappy_noblock_mt.verified);
#endif
#ifdef HAVE_ZLIB
    print_row(zlib_result.method_name, zlib_result.compressed_bytes,
              zlib_result.compress_seconds, zlib_result.decompress_seconds, zlib_result.verified);
    print_row(zlib_result_mt.method_name, zlib_result_mt.compressed_bytes,
              zlib_result_mt.compress_seconds, zlib_result_mt.decompress_seconds, zlib_result_mt.verified);
    print_row(tdt_zlib_blocked.method_name, tdt_zlib_blocked.compressed_bytes,
              tdt_zlib_blocked.compress_seconds, tdt_zlib_blocked.decompress_seconds, tdt_zlib_blocked.verified);
    print_row(tdt_zlib_noblock.method_name, tdt_zlib_noblock.compressed_bytes,
              tdt_zlib_noblock.compress_seconds, tdt_zlib_noblock.decompress_seconds, tdt_zlib_noblock.verified);
    print_row(tdt_zlib_noblock_mt.method_name, tdt_zlib_noblock_mt.compressed_bytes,
              tdt_zlib_noblock_mt.compress_seconds, tdt_zlib_noblock_mt.decompress_seconds, tdt_zlib_noblock_mt.verified);
#endif
#ifdef HAVE_BLOSC
    print_row(blosc_result.method_name, blosc_result.compressed_bytes,
              blosc_result.compress_seconds, blosc_result.decompress_seconds, blosc_result.verified);
    print_row(blosc_result_mt.method_name, blosc_result_mt.compressed_bytes,
              blosc_result_mt.compress_seconds, blosc_result_mt.decompress_seconds, blosc_result_mt.verified);
#endif
#ifdef HAVE_FPZIP
    print_row(fpzip_result.method_name, fpzip_result.compressed_bytes,
              fpzip_result.compress_seconds, fpzip_result.decompress_seconds, fpzip_result.verified);
    print_row(fpzip_result_mt.method_name, fpzip_result_mt.compressed_bytes,
              fpzip_result_mt.compress_seconds, fpzip_result_mt.decompress_seconds, fpzip_result_mt.verified);
#endif
#ifdef HAVE_ZFP
    print_row(zfp_result.method_name, zfp_result.compressed_bytes,
              zfp_result.compress_seconds, zfp_result.decompress_seconds, zfp_result.verified);
    print_row(zfp_result_mt.method_name, zfp_result_mt.compressed_bytes,
              zfp_result_mt.compress_seconds, zfp_result_mt.decompress_seconds, zfp_result_mt.verified);
#endif
}

int main(int argc, char** argv) {
    size_t MB = 1024 * 1024, KB = 1024;

    CpuCliOptions args;
    try {
        args = parse_cpu_cli(argc, argv);
    } catch (const std::exception& ex) {
        std::cerr << "Argument error: " << ex.what() << "\n\n";
        print_cpu_usage(argv[0]);
        return 1;
    }
    if (args.show_help) {
        print_cpu_usage(argv[0]);
        return 0;
    }

    const std::string& filepath = args.filepath;
    const size_t block_size_kb = args.block_size_kb;
    const size_t random_size_mib = args.random_size_mib;
    const int num_threads = args.num_threads;
    const std::string& csv_out = args.csv_out;
    const std::string data_type_override = normalize_data_type(args.data_type);

    const bool IN_FILE = std::filesystem::exists(filepath);
    omp_set_num_threads(num_threads);

    std::ofstream csv_file(csv_out + ".csv");
    if (!csv_file.is_open()) {
        throw std::runtime_error("failed to open csv output file");
    }
//    csv_file << "benchmark,method,block_bytes,block_kb,input_size_bytes,input_size_mb,type_width,threads,"
//                "cluster_mode,cluster_seconds,cluster_metric,cluster_k,cluster_score,"
//                "clustering,"
//                "compressed_size_bytes,compressed_size_mb,ratio,comp_mb_s,decomp_mb_s,"
//                "compress_seconds,decompress_seconds,verify\n";

    csv_file << "benchmark,method,block_bytes,block_kb,input_size_bytes,input_size_mb,type_width,threads,"
                "cluster_mode,pick_seconds,cluster_seconds,sample_seconds,feature_seconds,"
                "hierarchical_seconds,metric_seconds,"
                "cluster_metric,cluster_k,cluster_score,"
                "clustering,"
                "compressed_size_bytes,compressed_size_mb,ratio,comp_mb_s,decomp_mb_s,"
                "compress_seconds,decompress_seconds,verify\n";
    const std::string cluster_mode = [&]() {
        if (args.cluster_mode == "dynamic") {
            return "dynamic";
        }
        if (upper_copy(args.clustering_arg) == "DYNAMIC" || upper_copy(args.clustering_arg) == "AUTO") {
            return "dynamic";
        }
        return "static";
    }();

    if (IN_FILE) {
        auto inferred = parse_sdrbench_path(filepath);
        const std::string data_type = data_type_override.empty()
                                      ? normalize_data_type(inferred.data_type)
                                      : data_type_override;
        auto sdr_info = parse_sdrbench_path(filepath,
            is_f16_family(data_type) ? "f16" : (is_f32_subbyte(data_type) ? "f32" : data_type));
        const std::string clustering_arg = args.clustering_arg;
        const LaneExpandMode expand_mode = lane_expand_mode_for(data_type);
        const size_t element_width = (data_type == "int8") ? sizeof(int8_t)
                                   : is_f16_family(data_type) ? sizeof(uint16_t)
                                   : is_f32_family(data_type) ? sizeof(float)
                                                          : sizeof(double);
        const size_t type_width = cluster_type_width(data_type, element_width);

        const std::string ext = std::filesystem::path(filepath).extension().string();
        bool is_tsv = ext == ".tsv" || ext == ".TSV";

        if (data_type == "int8") {
            std::vector<int8_t> data;
            data = is_tsv ? loadTSVDataset<int8_t>(filepath) : load_sdrbench_file<int8_t>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(int8_t);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(int8_t);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else if (is_f16_family(data_type)) {
            std::vector<uint16_t> data;
            data = is_tsv ? loadTSVDataset<uint16_t>(filepath) : load_sdrbench_file<uint16_t>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(uint16_t);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(uint16_t);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else if (is_f32_family(data_type)) {
            std::vector<float> data;
            data = is_tsv ? loadTSVDataset<float>(filepath) : load_sdrbench_file<float>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(float);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(float);
            ClusteringRunInfo run_info;
            LaneExpandMode effective_expand = expand_mode;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info, data_type, &effective_expand);
            for (const auto& clustering : clusterings) {
                run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file, run_info, effective_expand);
            }
        } else if (data_type == "f64") {
            std::vector<double> data;
            data = is_tsv ? loadTSVDataset<double>(filepath) : load_sdrbench_file<double>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(double);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(double);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else {
            throw std::runtime_error("Unsupported dataset type: " + data_type);
        }
    } else if (filepath == "RANDOM"){
        const std::string data_type = data_type_override.empty() ? "f32byte" : data_type_override;
        const std::string clustering_arg = args.clustering_arg;
        const LaneExpandMode expand_mode = lane_expand_mode_for(data_type);
        const size_t element_width = (data_type == "int8") ? sizeof(int8_t)
                                   : is_f16_family(data_type) ? sizeof(uint16_t)
                                   : is_f32_family(data_type) ? sizeof(float)
                                                          : sizeof(double);
        const size_t type_width = cluster_type_width(data_type, element_width);
        const size_t random_bytes = random_size_mib * MB * sizeof(float);

        if (data_type == "int8") {
            size_t data_elements = random_bytes / sizeof(int8_t);
            std::vector<int8_t> data(data_elements);
            for (size_t i = 0; i < data_elements; ++i) {
                data[i] = static_cast<int8_t>(
                    static_cast<int>(std::sin(i * 0.01) * 100.0) + (rand() % 21) - 10);
            }
            size_t block_elements = (block_size_kb * KB) / sizeof(int8_t);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(int8_t);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(filepath, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else if (is_f16_family(data_type)) {
            size_t data_elements = random_bytes / sizeof(uint16_t);
            std::vector<uint16_t> data(data_elements);
            for (size_t i = 0; i < data_elements; ++i) {
                const float sample = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
                data[i] = float_to_f16_bits(sample);
            }
            size_t block_elements = (block_size_kb * KB) / sizeof(uint16_t);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(uint16_t);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(filepath, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else if (is_f32_family(data_type)) {
            size_t data_elements = random_bytes / sizeof(float);
            std::vector<float> data(data_elements);
            for (size_t i = 0; i < data_elements; ++i) {
                data[i] = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
            }
            size_t block_elements = (block_size_kb * KB) / sizeof(float);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(float);
            ClusteringRunInfo run_info;
            LaneExpandMode effective_expand = expand_mode;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info, data_type, &effective_expand);
            for (const auto& clustering : clusterings) {
                run_benchmark(filepath, data, block_elements, num_threads, clustering, csv_file, run_info, effective_expand);
            }
        } else if (data_type == "f64") {
            size_t data_elements = random_bytes / sizeof(double);
            std::vector<double> data(data_elements);
            for (size_t i = 0; i < data_elements; ++i) {
                data[i] = std::sin(i * 0.01) + static_cast<double>(rand()) / RAND_MAX * 0.1;
            }
            size_t block_elements = (block_size_kb * KB) / sizeof(double);
            const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
            const size_t total_bytes = data.size() * sizeof(double);
            ClusteringRunInfo run_info;
            const auto clusterings = resolve_clusterings_for_run(
                cluster_mode, clustering_arg, type_width, expand_mode, raw_ptr, total_bytes, run_info);
            for (const auto& clustering : clusterings) {
                run_benchmark(filepath, data, block_elements, num_threads, clustering, csv_file, run_info, expand_mode);
            }
        } else {
            throw std::runtime_error("Unsupported dataset type: " + data_type);
        }
    } else {
        std::cerr << "File not found: " << filepath << "\n";
        return 1;
    }
    return 0;
}


