// tdt_gpu_bench.cu
// GPU benchmark: TDT byte-lane shuffling + nvcomp GPU compression.
// Requires: CUDA 11+, nvcomp 2.3+
//
// Usage: ./tdt_gpu_bench [filepath] [block_size_kb] [cuda_streams] [csv_out]
//   filepath     : absolute path to SDRBench .f32/.f64 file, or "RANDOM"
//   block_size_kb: block size in KB (used for info output only in GPU mode)
//   cuda_streams : number of CUDA streams for TDT cluster parallelism (default: 4)
//   csv_out      : output CSV filename without extension (default: benchmark_gpu_results)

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

#include <cuda_runtime.h>
#include <nvcomp/lz4.hpp>
#include <nvcomp/snappy.hpp>
#include <nvcomp/zstd.hpp>
#include <nvcomp/deflate.hpp>
#include <nvcomp/cascaded.hpp>
#include <nvcomp/bitcomp.hpp>

#include "tdt.h"
#include "io_utils.h"
#include "zstd_bench.h"  // MethodResult struct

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
    manager.compress(d_input.as(), total_bytes, comp_cfg, d_comp.as());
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
static constexpr size_t kChunk = 1u << 16;  // 64 KB nvcomp chunk size

inline MethodResult run_nvcomp_lz4(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcomp::LZ4Manager m(kChunk, nvcomp::NVCOMP_TYPE_CHAR, s);
    return run_nvcomp_with_manager("nvcomp LZ4", m, h, n, s);
}

inline MethodResult run_nvcomp_snappy(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcomp::SnappyManager m(kChunk, s);
    return run_nvcomp_with_manager("nvcomp Snappy", m, h, n, s);
}

inline MethodResult run_nvcomp_zstd(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcomp::ZstdManager m(kChunk, s);
    return run_nvcomp_with_manager("nvcomp Zstd", m, h, n, s);
}

inline MethodResult run_nvcomp_deflate(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcomp::DeflateManager m(kChunk, NVCOMP_DEFLATE_ALGO_GZIP, s);
    return run_nvcomp_with_manager("nvcomp Deflate", m, h, n, s);
}

inline MethodResult run_nvcomp_cascaded(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcompCascadedFormatOpts opts{};
    opts.num_RLEs  = 2;
    opts.num_deltas = 1;
    opts.use_bp    = 1;
    nvcomp::CascadedManager m(kChunk, opts, s);
    return run_nvcomp_with_manager("nvcomp Cascaded", m, h, n, s);
}

inline MethodResult run_nvcomp_bitcomp(const uint8_t* h, size_t n, cudaStream_t s) {
    nvcomp::BitcompManager m(kChunk, NVCOMP_BITCOMP_SPARSE, s);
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

    // ── Compress: shuffle → per-cluster nvcomp ────────────────────────────────
    auto comp_wall_s = std::chrono::high_resolution_clock::now();

    tdt_shuffle_kernel<<<grd, blk, 0, streams[0]>>>(
        d_input.as(), d_shuffled.as(),
        data_elements, static_cast<int>(type_width),
        d_byte_map_gpu.as<ClusterMap>(),
        d_cluster_info_gpu.as<ClusterInfo>(),
        static_cast<int>(cluster_count));
    CUDA_CHECK(cudaStreamSynchronize(streams[0]));

    std::vector<size_t>       comp_sizes(cluster_count);
    std::vector<DeviceBuffer> d_comps;
    d_comps.reserve(cluster_count);

    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st         = streams[c % static_cast<size_t>(n_streams)];
        const size_t clus_bytes = data_elements * clustering[c].size();
        uint8_t*     clus_ptr   = d_shuffled.as() + h_cluster_info[c].offset;

        auto manager  = make_manager(st);
        auto comp_cfg = manager.configure_compression(clus_bytes);
        d_comps.emplace_back(comp_cfg.max_compressed_buffer_size);
        manager.compress(clus_ptr, clus_bytes, comp_cfg, d_comps.back().as());
        CUDA_CHECK(cudaStreamSynchronize(st));
        comp_sizes[c] = manager.get_compressed_output_size(d_comps.back().as());
    }

    auto comp_wall_e = std::chrono::high_resolution_clock::now();

    // ── Decompress: per-cluster nvcomp → unshuffle ────────────────────────────
    DeviceBuffer d_unshuffled(total_bytes);
    auto decomp_wall_s = std::chrono::high_resolution_clock::now();

    for (size_t c = 0; c < cluster_count; ++c) {
        cudaStream_t st         = streams[c % static_cast<size_t>(n_streams)];
        const size_t clus_bytes = data_elements * clustering[c].size();

        auto manager    = make_manager(st);
        auto decomp_cfg = manager.configure_decompression(d_comps[c].as());
        DeviceBuffer d_dec_tmp(decomp_cfg.decomp_data_size);
        manager.decompress(d_dec_tmp.as(), d_comps[c].as(), decomp_cfg);
        CUDA_CHECK(cudaStreamSynchronize(st));
        // Place decoded bytes at the correct cluster offset in d_unshuffled
        CUDA_CHECK(cudaMemcpyAsync(
            d_unshuffled.as() + h_cluster_info[c].offset,
            d_dec_tmp.as(), clus_bytes,
            cudaMemcpyDeviceToDevice, st));
        CUDA_CHECK(cudaStreamSynchronize(st));
    }

    DeviceBuffer d_restored(total_bytes);
    tdt_unshuffle_kernel<<<grd, blk, 0, streams[0]>>>(
        d_unshuffled.as(), d_restored.as(),
        data_elements, static_cast<int>(type_width),
        d_byte_map_gpu.as<ClusterMap>(),
        d_cluster_info_gpu.as<ClusterInfo>(),
        static_cast<int>(cluster_count));
    CUDA_CHECK(cudaStreamSynchronize(streams[0]));

    auto decomp_wall_e = std::chrono::high_resolution_clock::now();

    for (auto& s : streams) cudaStreamDestroy(s);

    // ── D2H + verify ─────────────────────────────────────────────────────────
    std::vector<uint8_t> h_restored(total_bytes);
    CUDA_CHECK(cudaMemcpy(h_restored.data(), d_restored.as(), total_bytes,
                          cudaMemcpyDeviceToHost));
    const bool ok = verify_equal_bytes(h_restored.data(), raw_ptr, total_bytes);

    const size_t total_comp  = std::accumulate(comp_sizes.begin(), comp_sizes.end(), size_t(0));
    const double comp_secs   = std::chrono::duration<double>(comp_wall_e   - comp_wall_s).count();
    const double decomp_secs = std::chrono::duration<double>(decomp_wall_e - decomp_wall_s).count();
    return MethodResult{method_name, total_comp, comp_secs, decomp_secs, ok};
}

// ─── TDT + nvcomp per-algorithm wrappers ─────────────────────────────────────
inline MethodResult run_tdt_nvcomp_lz4(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp LZ4", h, n, tw, cl,
        [](cudaStream_t s){ return nvcomp::LZ4Manager(kChunk, nvcomp::NVCOMP_TYPE_CHAR, s); },
        streams);
}

inline MethodResult run_tdt_nvcomp_snappy(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Snappy", h, n, tw, cl,
        [](cudaStream_t s){ return nvcomp::SnappyManager(kChunk, s); },
        streams);
}

inline MethodResult run_tdt_nvcomp_zstd(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Zstd", h, n, tw, cl,
        [](cudaStream_t s){ return nvcomp::ZstdManager(kChunk, s); },
        streams);
}

inline MethodResult run_tdt_nvcomp_deflate(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Deflate", h, n, tw, cl,
        [](cudaStream_t s){ return nvcomp::DeflateManager(kChunk, NVCOMP_DEFLATE_ALGO_GZIP, s); },
        streams);
}

inline MethodResult run_tdt_nvcomp_cascaded(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Cascaded", h, n, tw, cl,
        [](cudaStream_t s){
            nvcompCascadedFormatOpts opts{};
            opts.num_RLEs   = 2;
            opts.num_deltas = 1;
            opts.use_bp     = 1;
            return nvcomp::CascadedManager(kChunk, opts, s);
        },
        streams);
}

inline MethodResult run_tdt_nvcomp_bitcomp(
        const uint8_t* h, size_t n, size_t tw,
        const std::vector<Cluster>& cl, int streams) {
    return run_tdt_nvcomp_noblock("TDT+nvcomp Bitcomp", h, n, tw, cl,
        [](cudaStream_t s){ return nvcomp::BitcompManager(kChunk, NVCOMP_BITCOMP_SPARSE, s); },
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

// ─── Main benchmark function ──────────────────────────────────────────────────
template<typename T>
void run_gpu_benchmark(
        const std::string&   name,
        const std::vector<T>& data,
        size_t               block_size_kb,
        int                  n_cuda_streams,
        std::ofstream&       csv_file) {

    const size_t data_elements = data.size();
    const size_t type_width    = sizeof(T);
    const auto*  raw_ptr       = reinterpret_cast<const uint8_t*>(data.data());
    const size_t total_bytes   = data_elements * type_width;
    const double original_mb   = static_cast<double>(total_bytes) / (1024.0 * 1024.0);

    std::cout << std::fixed << std::setprecision(4);
    std::cout << "\n================================================================\n";
    std::cout << "GPU Benchmark : " << name << "\n";
    std::cout << "Data          : " << original_mb << " MB"
              << "  |  Type width: " << type_width << " B"
              << "  |  Block size hint: " << block_size_kb << " KB\n";
    std::cout << "CUDA streams  : " << n_cuda_streams << "\n";
    std::cout << "================================================================\n";

    // TDT clustering: byte lanes 0,1 together, 2 alone, 3 alone
    const std::vector<Cluster> clustering = {{0, 1}, {2}, {3}};
    validate_clustering(clustering, type_width);

    // Primary stream for standalone runs
    cudaStream_t stream;
    CUDA_CHECK(cudaStreamCreate(&stream));

    // ── Standalone GPU baselines ──────────────────────────────────────────────
    const auto r_lz4      = safe_run("nvcomp LZ4",      [&]{ return run_nvcomp_lz4(raw_ptr, total_bytes, stream); });
    const auto r_snappy   = safe_run("nvcomp Snappy",   [&]{ return run_nvcomp_snappy(raw_ptr, total_bytes, stream); });
    const auto r_zstd     = safe_run("nvcomp Zstd",     [&]{ return run_nvcomp_zstd(raw_ptr, total_bytes, stream); });
    const auto r_deflate  = safe_run("nvcomp Deflate",  [&]{ return run_nvcomp_deflate(raw_ptr, total_bytes, stream); });
    const auto r_cascaded = safe_run("nvcomp Cascaded", [&]{ return run_nvcomp_cascaded(raw_ptr, total_bytes, stream); });
    const auto r_bitcomp  = safe_run("nvcomp Bitcomp",  [&]{ return run_nvcomp_bitcomp(raw_ptr, total_bytes, stream); });

    CUDA_CHECK(cudaStreamDestroy(stream));

    // ── TDT + nvcomp (no-block, clusters in parallel on separate streams) ─────
    const auto tdt_lz4      = safe_run("TDT+nvcomp LZ4",      [&]{ return run_tdt_nvcomp_lz4(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });
    const auto tdt_snappy   = safe_run("TDT+nvcomp Snappy",   [&]{ return run_tdt_nvcomp_snappy(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });
    const auto tdt_zstd     = safe_run("TDT+nvcomp Zstd",     [&]{ return run_tdt_nvcomp_zstd(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });
    const auto tdt_deflate  = safe_run("TDT+nvcomp Deflate",  [&]{ return run_tdt_nvcomp_deflate(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });
    const auto tdt_cascaded = safe_run("TDT+nvcomp Cascaded", [&]{ return run_tdt_nvcomp_cascaded(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });
    const auto tdt_bitcomp  = safe_run("TDT+nvcomp Bitcomp",  [&]{ return run_tdt_nvcomp_bitcomp(raw_ptr, data_elements, type_width, clustering, n_cuda_streams); });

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
    const size_t KB = 1024UL;

    std::string filepath     = "/home/kazem/Downloads/sdr-bench/SDRBENCH-CESM-ATM-1800x3600/1800x3600/CLDHGH_1_1800_3600.f32";
    size_t      block_size_kb = 256;
    int         n_streams     = 4;
    std::string csv_out       = "benchmark_gpu_results";

    // Inputs: <filepath> <block_size_kb> <cuda_streams> <csv_out>
    if (argc > 1) filepath      = argv[1];
    if (argc > 2) block_size_kb = std::stoull(argv[2]);
    if (argc > 3) n_streams     = std::max(1, std::stoi(argv[3]));
    if (argc > 4) csv_out       = argv[4];

    const bool IN_FILE = std::filesystem::exists(filepath);

    std::ofstream csv_file(csv_out + ".csv");
    if (!csv_file.is_open()) {
        throw std::runtime_error("failed to open CSV output file: " + csv_out + ".csv");
    }
    csv_file << "benchmark,method,input_size_bytes,input_size_mb,type_width,"
                "cuda_streams,compressed_size_bytes,compressed_size_mb,"
                "ratio,comp_mb_s,decomp_mb_s,compress_seconds,decompress_seconds,verify\n";

    // Print device info
    int dev = 0;
    cudaDeviceProp prop{};
    CUDA_CHECK(cudaGetDeviceProperties(&prop, dev));
    std::cout << "GPU: " << prop.name
              << "  |  Compute " << prop.major << "." << prop.minor
              << "  |  " << prop.totalGlobalMem / (1024 * 1024) << " MB VRAM\n";

    if (IN_FILE) {
        auto sdr_info = parse_sdrbench_path(filepath);
        if (sdr_info.data_type == "f32") {
            auto data = load_sdrbench_file<float>(filepath);
            run_gpu_benchmark(sdr_info.rel_path, data, block_size_kb, n_streams, csv_file);
        } else if (sdr_info.data_type == "f64") {
            auto data = load_sdrbench_file<double>(filepath);
            run_gpu_benchmark(sdr_info.rel_path, data, block_size_kb, n_streams, csv_file);
        } else {
            std::cerr << "Unsupported data type: " << sdr_info.data_type << "\n";
            return 1;
        }
    } else if (filepath == "RANDOM") {
        std::vector<float> data(512 * MB);
        for (size_t i = 0; i < data.size(); ++i) {
            data[i] = std::sin(i * 0.01f) + static_cast<float>(rand()) / RAND_MAX * 0.1f;
        }
        run_gpu_benchmark("RANDOM", data, block_size_kb, n_streams, csv_file);
    } else {
        std::cerr << "File not found: " << filepath
                  << "  (pass RANDOM to use synthetic data)\n";
        return 1;
    }

    std::cout << "\nCSV saved to: " << csv_out << ".csv\n";
    return 0;
}

