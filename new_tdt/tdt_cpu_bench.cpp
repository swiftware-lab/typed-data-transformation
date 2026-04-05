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

#include "io_utils.h"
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



template <typename T>
void run_benchmark(const std::string& name, const std::vector<T>& data, size_t block_size, int thread_count,
                   const std::vector<Cluster>& clustering, std::ofstream& csv_file) {
    // 1. Generate Synthetic Data (Sine + Noise)
    auto data_elements = data.size();


    const auto type_width = sizeof(data[0]);
    const uint8_t* raw_ptr = reinterpret_cast<const uint8_t*>(data.data());
    size_t total_bytes = data_elements * type_width;
    size_t block_bytes = block_size * type_width;
    size_t num_blocks = data_elements / block_size;
    double original_mb = static_cast<double>(total_bytes) / (1024 * 1024);

    std::cout << std::fixed << std::setprecision(2);
    std::cout << "\n========================================================\n";
    std::cout << "Benchmark: " << name << "\n";
    std::cout << "Data: " << original_mb << " MB (" << total_bytes << " bytes)"
              << " | Block Size: " << block_size * type_width / 1024 << " KB"
              << " | Type Width: " << type_width << " bytes\n";
    std::cout << "Threads: " << thread_count << "\n";
    std::cout << "========================================================\n";

    // Run Zstd baselines from zstd.h
    const MethodResult zstd_standalone = run_zstd_standalone(raw_ptr, total_bytes);
    const MethodResult zstd_native_mt = run_zstd_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult zstd_blocked = run_zstd_blocked(raw_ptr, num_blocks, block_bytes);

    // Run TDT configs from tdt.h
    const std::string clustering_text = clustering_to_string(clustering);
    validate_clustering(clustering, type_width);
    const MethodResult tdt_blocked = run_tdt_blocked(raw_ptr, num_blocks, block_size, type_width, clustering);
    const MethodResult tdt_noblock = run_tdt_noblock(raw_ptr, data_elements, type_width, clustering);
    const MethodResult tdt_noblock_mt = run_tdt_noblock_mt(raw_ptr, data_elements, type_width, clustering, thread_count);

#ifdef HAVE_BZIP2
    const MethodResult bzip2_result = run_bzip2_standalone(raw_ptr, total_bytes);
    const MethodResult bzip2_result_mt = run_bzip2_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_bzip2_blocked = run_tdt_bzip_blocked(raw_ptr, num_blocks, block_size, type_width, clustering);
    const MethodResult tdt_bzip2_noblock = run_tdt_bzip_noblock(raw_ptr, data_elements, type_width, clustering);
    const MethodResult tdt_bzip2_noblock_mt = run_tdt_bzip_noblock_mt(raw_ptr, data_elements, type_width, clustering, thread_count);
#endif
#ifdef HAVE_LZ4
    const MethodResult lz4_result = run_lz4_standalone(raw_ptr, total_bytes);
    const MethodResult lz4_result_mt = run_lz4_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_lz4_blocked = run_tdt_lz4_blocked(raw_ptr, num_blocks, block_size, type_width, clustering);
    const MethodResult tdt_lz4_noblock = run_tdt_lz4_noblock(raw_ptr, data_elements, type_width, clustering);
    const MethodResult tdt_lz4_noblock_mt = run_tdt_lz4_noblock_mt(raw_ptr, data_elements, type_width, clustering, thread_count);
#endif
#ifdef HAVE_SNAPPY
    const MethodResult snappy_result = run_snappy_standalone(raw_ptr, total_bytes);
    const MethodResult snappy_result_mt = run_snappy_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_snappy_blocked = run_tdt_snappy_blocked(raw_ptr, num_blocks, block_size, type_width, clustering);
    const MethodResult tdt_snappy_noblock = run_tdt_snappy_noblock(raw_ptr, data_elements, type_width, clustering);
    const MethodResult tdt_snappy_noblock_mt = run_tdt_snappy_noblock_mt(raw_ptr, data_elements, type_width, clustering, thread_count);
#endif
#ifdef HAVE_ZLIB
    const MethodResult zlib_result = run_zlib_standalone(raw_ptr, total_bytes);
    const MethodResult zlib_result_mt = run_zlib_native_mt(raw_ptr, total_bytes, thread_count);
    const MethodResult tdt_zlib_blocked = run_tdt_zlib_blocked(raw_ptr, num_blocks, block_size, type_width, clustering);
    const MethodResult tdt_zlib_noblock = run_tdt_zlib_noblock(raw_ptr, data_elements, type_width, clustering);
    const MethodResult tdt_zlib_noblock_mt = run_tdt_zlib_noblock_mt(raw_ptr, data_elements, type_width, clustering, thread_count);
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

        csv_file << name << ","
                 << method_name << ","
                 << block_bytes << ","
                 << (block_size * type_width / 1024) << ","
                 << total_bytes << ","
                 << original_mb << ","
                 << type_width << ","
                 << thread_count << ","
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

    std::string filepath = "/home/kazem/Downloads/sdr-bench/SDRBENCH-CESM-ATM-1800x3600/1800x3600/CLDHGH_1_1800_3600.f32";
    size_t block_size_kb = 256;
    int num_threads = omp_get_max_threads();
    std::string csv_out = "benchmark_results";
    std::string clustering_arg = "[[0,1],[2],[3]]";

    // Inputs: <filepath> <block_size_kb> <threads> <csv_out> <clustering_json>
    if (argc > 1) filepath = argv[1];
    if (argc > 2) block_size_kb = std::stoull(argv[2]);
    if (argc > 3) num_threads = std::max(1, std::stoi(argv[3]));
    if (argc > 4) csv_out = argv[4];
    if (argc > 5) clustering_arg = argv[5];

    const bool IN_FILE = std::filesystem::exists(filepath);
    omp_set_num_threads(num_threads);

    std::ofstream csv_file(csv_out + ".csv");
    if (!csv_file.is_open()) {
        throw std::runtime_error("failed to open csv output file");
    }
    csv_file << "benchmark,method,block_bytes,block_kb,input_size_bytes,input_size_mb,type_width,threads,"
                "clustering,"
                "compressed_size_bytes,compressed_size_mb,ratio,comp_mb_s,decomp_mb_s,"
                "compress_seconds,decompress_seconds,verify\n";

    const auto clustering = parse_clustering_json_like(clustering_arg);

    if (IN_FILE) {
        auto sdr_info = parse_sdrbench_path(filepath);
        if (sdr_info.data_type == "f32"){
            std::vector<float> data;
            data = load_sdrbench_file<float>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(float);
            run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file);
        } else if (sdr_info.data_type == "f64") {
            std::vector<double> data;
            data = load_sdrbench_file<double>(filepath);
            size_t block_elements = (block_size_kb * KB) / sizeof(double);
            run_benchmark(sdr_info.rel_path, data, block_elements, num_threads, clustering, csv_file);
        }
    }else if (filepath == "RANDOM"){
        std::vector<float> data;
        size_t data_elements = 512 * MB;
        data.resize(data_elements);
        for (size_t i = 0; i < data_elements; ++i) {
            data[i] = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
        }
        size_t block_elements = (block_size_kb * KB) / sizeof(float);
        run_benchmark(filepath, data, block_elements, num_threads, clustering, csv_file);
    }
    return 0;
}