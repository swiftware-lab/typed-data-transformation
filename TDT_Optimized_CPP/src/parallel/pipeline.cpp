// Parallel TDT-based compression and decompression (paper Section 4).
//
// Fusion (Section 4.3): a worker packs ONE block into a thread-local scratch
// buffer and immediately hands every component group of that block to the
// backend while the bytes are still in the worker's cache. The transformed
// dataset D' is never materialised: the only data that outlives a block is its
// compressed output. Decompression is the mirror image: groups are decoded
// into the scratch buffer and unpacked straight into the destination.
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <limits>
#include <mutex>
#include <new>
#include <string>
#include <thread>

#include "parallel/container.hpp"
#include "tdt/compressor.hpp"
#include "tdt/transform.hpp"
#include "util/internal.hpp"
#include "util/mapped_file.hpp"

#if defined(__unix__) || defined(__APPLE__)
#define TDT_POSIX_IO 1
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#else
#define TDT_POSIX_IO 0
#endif

namespace tdt {

const char* version() noexcept { return "1.0.0"; }

const char* to_string(Mode m) noexcept {
  switch (m) {
    case Mode::Tdt: return "tdt";
    case Mode::TdtSingleStream: return "tdt-single-stream";
    case Mode::Blocked: return "blocked";
  }
  return "?";
}

Bytes::Bytes(std::size_t n) : n_(n) {
  if (n) {
    p_.reset(static_cast<std::uint8_t*>(std::malloc(n)));
    if (!p_) throw std::bad_alloc();
  }
}

void Bytes::shrink(std::size_t n) noexcept {
  if (n >= n_) return;
  n_ = n;
  if (n == 0) {
    p_.reset();
    return;
  }
  // Returns the untouched tail to the allocator; large blocks shrink in place.
  if (auto* q = static_cast<std::uint8_t*>(std::realloc(p_.get(), n))) {
    (void)p_.release();
    p_.reset(q);
  }
}

namespace {

using namespace detail;

// --------------------------------------------------------------- workers ---

/// Growable uninitialised buffer (malloc/realloc: no zero-fill, cheap growth).
class RawBuffer {
 public:
  RawBuffer() = default;
  RawBuffer(const RawBuffer&) = delete;
  RawBuffer& operator=(const RawBuffer&) = delete;
  ~RawBuffer() { std::free(p_); }
  std::uint8_t* data() noexcept { return p_; }
  std::size_t capacity() const noexcept { return cap_; }
  /// Guarantees capacity >= n, preserving the first `keep` bytes.
  void reserve(std::size_t n, std::size_t keep) {
    if (n <= cap_) return;
    std::size_t want = cap_ + cap_ / 2;
    if (want < n) want = n;
    if (keep == 0) {  // nothing to preserve: skip realloc's copy
      std::free(p_);
      p_ = nullptr;
    }
    auto* q = static_cast<std::uint8_t*>(std::realloc(p_, want));
    if (!q) throw std::bad_alloc();
    p_ = q;
    cap_ = want;
  }
  void release() noexcept {
    std::free(p_);
    p_ = nullptr;
    cap_ = 0;
  }

 private:
  std::uint8_t* p_ = nullptr;
  std::size_t cap_ = 0;
};

/// Per-thread state. It is thread_local, so the backend context and the
/// buffers survive across calls: repeated compress()/decompress() calls on a
/// warm thread pool perform no allocation at all in the block loop.
struct Worker {
  std::unique_ptr<CodecContext> ctx;
  const Codec* codec = nullptr;
  int level = 0;
  RawBuffer scratch;  ///< one packed block
  RawBuffer out[2];   ///< compressed output units awaiting their ordered flush
  double pack_cpu = 0, codec_cpu = 0, sum_cpu = 0, flush_cpu = 0;
  std::uint64_t stored = 0;

  CodecContext& context(const Codec& c, int lvl) {
    if (!ctx || codec != &c || level != lvl) {
      ctx = c.make_context(lvl);
      codec = &c;
      level = lvl;
    }
    return *ctx;
  }
  void reset_counters() noexcept {
    pack_cpu = codec_cpu = sum_cpu = flush_cpu = 0;
    stored = 0;
  }
};

Worker& local_worker() {
  static thread_local Worker w;
  return w;
}

/// Carries the first exception out of an OpenMP region (exceptions must not
/// cross the region boundary).
class ErrorTrap {
 public:
  bool failed() const noexcept { return failed_.load(std::memory_order_relaxed); }
  void capture() noexcept {
    const std::lock_guard<std::mutex> lock(mu_);
    if (failed_.exchange(true)) return;
    try {
      throw;
    } catch (const FormatError& e) {
      kind_ = 1;
      msg_ = e.what();
    } catch (const std::bad_alloc&) {
      kind_ = 2;
    } catch (const std::exception& e) {
      kind_ = 0;
      msg_ = e.what();
    } catch (...) {
      kind_ = 0;
      msg_ = "unknown error";
    }
  }
  void rethrow() const {
    if (!failed()) return;
    if (kind_ == 1) throw FormatError(msg_);
    if (kind_ == 2) throw std::bad_alloc();
    throw Error(msg_);
  }

 private:
  std::atomic<bool> failed_{false};
  std::mutex mu_;
  int kind_ = 0;
  std::string msg_;
};

inline std::uint32_t block_sum(const std::uint8_t* p, std::size_t n) noexcept {
  return static_cast<std::uint32_t>(xxh64(p, n));
}

// ----------------------------------------------------------------- plan ---

struct Plan {
  Layout layout;
  const Codec* codec = nullptr;
  int level = 0;
  int threads = 1;
  bool group_tasks = false;
  bool profile = false;
};

Plan make_plan(const std::uint8_t* data, std::size_t bytes, const Config& cfg, Stats& st) {
  Plan plan;
  Layout& l = plan.layout;
  l.width = width_of(cfg.dtype);
  if (l.width != 2 && l.width != 4 && l.width != 8) throw Error("unsupported data type");
  plan.codec = &get_codec(cfg.codec);
  plan.level = cfg.level == kDefaultLevel ? plan.codec->default_level() : cfg.level;
  (void)plan.codec->make_context(plan.level);  // validates the level before any work
  l.codec = cfg.codec;
  l.level = plan.level;
  l.mode = cfg.mode;
  l.packing = cfg.packing;
  l.checksum = cfg.checksum;
  l.total_bytes = bytes;

  const auto w = static_cast<std::size_t>(l.width);
  std::size_t bb = cfg.block_bytes ? cfg.block_bytes : kDefaultBlockBytes;
  bb = std::min({bb, kMaxBlockBytes, plan.codec->max_input()});
  bb -= bb % w;
  if (bb == 0) bb = w;
  l.block_bytes = bb;
  const std::uint64_t nv = l.num_values(), bv = l.block_values();
  l.num_blocks = nv / bv + (nv % bv ? 1 : 0);
  l.tail_len = static_cast<int>(bytes % w);
  if (l.tail_len) std::memcpy(l.tail, data + bytes - static_cast<std::size_t>(l.tail_len), static_cast<std::size_t>(l.tail_len));

  // Inspection stage: decide the grouping once, apply it to every block.
  if (cfg.mode == Mode::Blocked) {
    l.grouping = Grouping::single(l.width);
    st.k = 1;
  } else if (cfg.grouping) {
    if (cfg.grouping->width != l.width) throw Error("grouping width does not match the data type");
    cfg.grouping->validate();
    l.grouping = *cfg.grouping;
    st.k = l.grouping.num_groups;
  } else if (nv == 0) {
    l.grouping = Grouping::single(l.width);
    st.k = 1;
  } else {
    FeatureMatrix fm;
    const Selection sel = inspect(data, bytes, cfg, l.width == 2 ? nullptr : &fm);
    l.grouping = sel.grouping;
    st.k = sel.k;
    st.score = sel.score;
    st.rule = sel.rule;
    st.singleton_statistic = sel.singleton_statistic;
    st.sampled_blocks = fm.sampled_blocks;
    st.sample_seconds = fm.sample_seconds;
    st.feature_seconds = fm.feature_seconds;
    st.linkage_seconds = sel.linkage_seconds;
    st.metric_seconds = sel.metric_seconds;
  }
  st.grouping = l.grouping;

  plan.threads = resolve_threads(cfg.threads);
  // Paper Section 3.4: component groups are independent workloads. With many
  // blocks, whole blocks are the scheduling unit (best locality, one packing
  // pass per block). With fewer blocks than can keep the threads busy, every
  // (block, group) pair becomes a task so the extra parallelism is used.
  plan.group_tasks = cfg.mode == Mode::Tdt && plan.threads > 1 && l.grouping.num_groups > 1 &&
                     l.num_blocks < 2 * static_cast<std::uint64_t>(plan.threads);
  plan.profile = cfg.profile;
  return plan;
}

// --------------------------------------------------------------- encode ---

/// Destination of the compressed payload. write() is called concurrently from
/// several workers with disjoint ranges.
class Sink {
 public:
  virtual ~Sink() = default;
  virtual void write(std::uint64_t payload_offset, const std::uint8_t* p, std::size_t n) = 0;
};

class MemorySink final : public Sink {
 public:
  MemorySink(std::uint8_t* base, std::uint64_t capacity, bool streaming)
      : base_(base), cap_(capacity), streaming_(streaming) {}
  void write(std::uint64_t off, const std::uint8_t* p, std::size_t n) override {
    if (off + n > cap_) throw Error("compress: output buffer too small");
    copy_bytes(base_ + off, p, n, streaming_);
  }

 private:
  std::uint8_t* base_;
  std::uint64_t cap_;
  bool streaming_;  ///< large outputs: bypass the cache on the way out
};

/// Ordered placement of independently produced output units.
///
/// Workers compress "units" (a run of consecutive blocks, or one
/// (block, group) stream) into small thread-local buffers. A unit's position
/// in the payload is the sum of the sizes of all earlier units, so it is known
/// as soon as every earlier unit has published its size - not when it has been
/// written. Each worker then copies its own unit to its final position while
/// the bytes are still in its cache. The result:
///   * the container layout is deterministic (independent of thread timing),
///   * compressed data crosses memory once (no arena + gather pass),
///   * intermediate memory is bounded by two units per thread.
class OrderedLayout {
 public:
  explicit OrderedLayout(std::size_t units)
      : n_(units), size_(units), offset_(units), state_(new std::atomic<std::uint8_t>[units ? units : 1]) {
    for (std::size_t i = 0; i < units; ++i) state_[i].store(0, std::memory_order_relaxed);
  }
  void publish(std::size_t u, std::uint64_t size) {
    const std::lock_guard<std::mutex> lock(mu_);
    size_[u] = size;
    state_[u].store(1, std::memory_order_relaxed);
    while (frontier_ < n_ && state_[frontier_].load(std::memory_order_relaxed) != 0) {
      offset_[frontier_] = cursor_;
      cursor_ += size_[frontier_];
      state_[frontier_].store(2, std::memory_order_release);
      ++frontier_;
    }
  }
  bool placed(std::size_t u) const noexcept { return state_[u].load(std::memory_order_acquire) == 2; }
  std::uint64_t offset(std::size_t u) const noexcept { return offset_[u]; }
  std::uint64_t total() const noexcept { return cursor_; }

 private:
  std::size_t n_;
  std::vector<std::uint64_t> size_, offset_;
  std::unique_ptr<std::atomic<std::uint8_t>[]> state_;
  std::mutex mu_;
  std::size_t frontier_ = 0;
  std::uint64_t cursor_ = 0;
};

/// Bounded spin, then yield: waiting workers must not starve the thread they
/// wait for when the machine is oversubscribed.
struct Backoff {
  unsigned spins = 0;
  void pause() noexcept {
    if (++spins < 64) {
#if defined(__x86_64__) || defined(__i386__)
      __builtin_ia32_pause();
#endif
    } else {
      std::this_thread::yield();
    }
  }
};

/// Units larger than this keep a single buffer per worker (memory bound).
constexpr std::size_t kTwoSlotUnitBytes = std::size_t{8} << 20;
/// Target uncompressed size of a unit in block mode.
constexpr std::size_t kUnitTargetBytes = std::size_t{1} << 20;

/// Runs the fused pack + compress loop over all blocks and returns the payload
/// size. `index` receives the stream size fields, `sums` the block checksums.
std::uint64_t encode_all(const Plan& plan, const std::uint8_t* data, std::uint32_t* index,
                         std::uint32_t* sums, Sink& sink, Stats& st) {
  const Layout& l = plan.layout;
  if (l.num_blocks == 0) return 0;
  const int streams = l.streams();
  const auto w = static_cast<std::size_t>(l.width);
  const Codec& codec = *plan.codec;
  const bool profile = plan.profile;

  // Unit geometry.
  std::uint64_t blocks_per_unit = 1, nunits;
  if (plan.group_tasks) {
    nunits = l.num_blocks * static_cast<std::uint64_t>(streams);
  } else {
    blocks_per_unit = std::max<std::uint64_t>(1, kUnitTargetBytes / l.block_bytes);
    // Keep enough units for load balancing across threads.
    blocks_per_unit = std::min(blocks_per_unit,
                               std::max<std::uint64_t>(1, l.num_blocks / (8 * static_cast<std::uint64_t>(plan.threads))));
    nunits = (l.num_blocks + blocks_per_unit - 1) / blocks_per_unit;
  }
  // Worst-case compressed size of one unit (streams that do not shrink are stored raw).
  const std::size_t bv = static_cast<std::size_t>(l.block_values());
  std::size_t unit_bound = 0, max_stream_bound = 0;
  for (int s = 0; s < streams; ++s) {
    const std::size_t n = l.raw_stream_bytes(bv, s);
    const std::size_t sb = std::max(codec.bound(n), n);
    max_stream_bound = std::max(max_stream_bound, sb);
    unit_bound += sb;
  }
  unit_bound = plan.group_tasks ? max_stream_bound : unit_bound * static_cast<std::size_t>(blocks_per_unit);
  const int slots = unit_bound <= kTwoSlotUnitBytes ? 2 : 1;
  const int threads = static_cast<int>(std::min<std::uint64_t>(static_cast<std::uint64_t>(plan.threads), nunits));
  (void)threads;

  OrderedLayout layout(static_cast<std::size_t>(nunits));
  std::atomic<std::uint64_t> next_unit{0};
  ErrorTrap trap;

#ifdef _OPENMP
#pragma omp parallel num_threads(threads) if (threads > 1)
#endif
  {
    Worker& wk = local_worker();
    wk.reset_counters();
    struct Pending {
      bool used = false;
      std::size_t unit = 0, size = 0;
    } pending[2];
    // Copies every placed pending unit to the sink; returns the index of a free slot or -1.
    auto flush_ready = [&]() {
      int free_slot = -1;
      for (int i = 0; i < slots; ++i) {
        if (pending[i].used && layout.placed(pending[i].unit)) {
          const double t0 = profile ? now_seconds() : 0.0;
          sink.write(layout.offset(pending[i].unit), wk.out[i].data(), pending[i].size);
          if (profile) wk.flush_cpu += now_seconds() - t0;
          pending[i].used = false;
        }
        if (!pending[i].used) free_slot = i;
      }
      return free_slot;
    };
    try {
      CodecContext& ctx = wk.context(codec, plan.level);
      if (l.mode != Mode::Blocked) wk.scratch.reserve(static_cast<std::size_t>(l.block_bytes), 0);
      for (int i = 0; i < slots; ++i) wk.out[i].reserve(unit_bound, 0);

      // Units are claimed in increasing order from a shared counter. That
      // order is what makes the wait below deadlock-free: the oldest unit
      // still being compressed never has to wait for a buffer, because all
      // units before it are published and therefore already placed.
      for (;;) {
        int slot = flush_ready();
        if (trap.failed()) break;
        const std::uint64_t u = next_unit.fetch_add(1, std::memory_order_relaxed);
        if (u >= nunits) break;
        for (Backoff wait; slot < 0 && !trap.failed(); slot = flush_ready()) wait.pause();
        if (slot < 0) break;

        std::uint8_t* out = wk.out[slot].data();
        std::size_t pos = 0;
        auto emit = [&](std::uint64_t b, int s, const std::uint8_t* in, std::size_t n) {
          const std::size_t bound = std::max(codec.bound(n), n);
          const double t0 = profile ? now_seconds() : 0.0;
          std::size_t r = ctx.compress(in, n, out + pos, bound);
          std::uint32_t field;
          if (r == 0 || r >= n) {  // did not shrink: keep the raw bytes
            std::memcpy(out + pos, in, n);
            r = n;
            field = static_cast<std::uint32_t>(n) | kStoredFlag;
            ++wk.stored;
          } else {
            field = static_cast<std::uint32_t>(r);
          }
          if (profile) wk.codec_cpu += now_seconds() - t0;
          index[b * static_cast<std::uint64_t>(streams) + static_cast<std::uint64_t>(s)] = field;
          pos += r;
        };
        auto checksum = [&](std::uint64_t b, const std::uint8_t* src, std::size_t nv) {
          if (!l.checksum) return;
          const double t0 = profile ? now_seconds() : 0.0;
          sums[b] = block_sum(src, nv * w);
          if (profile) wk.sum_cpu += now_seconds() - t0;
        };

        if (plan.group_tasks) {
          const std::uint64_t b = u / static_cast<std::uint64_t>(streams);
          const int g = static_cast<int>(u % static_cast<std::uint64_t>(streams));
          const std::size_t nv = l.values_in(b);
          const std::uint8_t* src = data + b * l.block_bytes;
          if (g == 0) checksum(b, src, nv);
          const double t0 = profile ? now_seconds() : 0.0;
          pack_group(src, nv, l.grouping, g, l.packing, wk.scratch.data());
          if (profile) wk.pack_cpu += now_seconds() - t0;
          emit(b, g, wk.scratch.data(), l.raw_stream_bytes(nv, g));
        } else {
          const std::uint64_t b_begin = u * blocks_per_unit;
          const std::uint64_t b_end = std::min(l.num_blocks, b_begin + blocks_per_unit);
          for (std::uint64_t b = b_begin; b < b_end; ++b) {
            const std::size_t nv = l.values_in(b);
            const std::uint8_t* src = data + b * l.block_bytes;
            checksum(b, src, nv);
            if (l.mode == Mode::Blocked) {
              emit(b, 0, src, nv * w);
              continue;
            }
            // Fusion: pack one block, then compress its groups while they are
            // still in this core's cache.
            const double t0 = profile ? now_seconds() : 0.0;
            pack_block(src, nv, l.grouping, l.packing, wk.scratch.data());
            if (profile) wk.pack_cpu += now_seconds() - t0;
            const std::uint8_t* in = wk.scratch.data();
            for (int s = 0; s < streams; ++s) {
              const std::size_t n = l.raw_stream_bytes(nv, s);
              emit(b, s, in, n);
              in += n;
            }
          }
        }
        pending[slot].used = true;
        pending[slot].unit = static_cast<std::size_t>(u);
        pending[slot].size = pos;
        layout.publish(static_cast<std::size_t>(u), pos);
      }
      // Drain: everything this worker produced must reach the sink.
      for (Backoff wait;; wait.pause()) {
        flush_ready();
        if ((!pending[0].used && !pending[1].used) || trap.failed()) break;
      }
    } catch (...) {
      trap.capture();
    }
#ifdef _OPENMP
#pragma omp critical(tdt_stats_merge)
#endif
    {
      st.pack_cpu_seconds += wk.pack_cpu;
      st.codec_cpu_seconds += wk.codec_cpu;
      st.checksum_cpu_seconds += wk.sum_cpu;
      st.flush_cpu_seconds += wk.flush_cpu;
      st.stored_streams += wk.stored;
    }
  }
  trap.rethrow();
  return layout.total();
}

void finish_stats(const Plan& plan, Stats& st, std::uint64_t payload, double t_start) {
  const Layout& l = plan.layout;
  st.original_bytes = l.total_bytes;
  st.payload_bytes = payload;
  st.compressed_bytes = kHeaderBytes + l.index_bytes() + payload;
  st.metadata_bytes = st.compressed_bytes - payload;
  st.num_blocks = l.num_blocks;
  st.threads = plan.threads;
  st.group_tasks = plan.group_tasks;
  st.total_seconds = now_seconds() - t_start;
}

// --------------------------------------------------------------- decode ---

void decode_all(const Parsed& pc, std::uint8_t* out, int threads_req, Stats* st, bool profile = false) {
  const Layout& l = pc.layout;
  const int streams = l.streams();
  const auto w = static_cast<std::size_t>(l.width);
  int threads = resolve_threads(threads_req);
  const bool group_tasks = l.mode == Mode::Tdt && threads > 1 && streams > 1 &&
                           l.num_blocks < 2 * static_cast<std::uint64_t>(threads);
  const std::int64_t nblocks = static_cast<std::int64_t>(l.num_blocks);
  const std::int64_t ntasks = group_tasks ? nblocks * streams : nblocks;
  threads = static_cast<int>(std::min<std::int64_t>(threads, std::max<std::int64_t>(ntasks, 1)));
  const int chunk = static_cast<int>(std::clamp<std::int64_t>(ntasks / (static_cast<std::int64_t>(threads) * 16), 1, 32));
  (void)chunk;
  // Non-temporal stores for the reconstructed data when the output is much
  // larger than the cache. Not with checksums: verification reads each block
  // back immediately, so it should stay cached.
  const bool streaming = !pc.sums && l.total_bytes >= streaming_store_threshold();
  (void)threads;
  ErrorTrap trap;

#ifdef _OPENMP
#pragma omp parallel num_threads(threads) if (threads > 1)
#endif
  {
    Worker& wk = local_worker();
    wk.reset_counters();
    try {
      CodecContext& ctx = wk.context(*pc.codec, l.level);
      if (l.mode != Mode::Blocked) wk.scratch.reserve(static_cast<std::size_t>(l.block_bytes), 0);
#ifdef _OPENMP
#pragma omp for schedule(dynamic, chunk)
#endif
      for (std::int64_t t = 0; t < ntasks; ++t) {
        if (trap.failed()) continue;
        try {
          const std::uint64_t b = static_cast<std::uint64_t>(group_tasks ? t / streams : t);
          const std::size_t nv = l.values_in(b);
          std::uint8_t* dst = out + b * l.block_bytes;
          const std::uint8_t* in = pc.payload + pc.block_offset[static_cast<std::size_t>(b)];
          auto decode = [&](int s, const std::uint8_t* from, std::uint8_t* to) {
            const std::uint32_t f = pc.size_field(b, s);
            const std::size_t size = f & ~kStoredFlag;
            const std::size_t raw = l.raw_stream_bytes(nv, s);
            const double c0 = profile ? now_seconds() : 0.0;
            if (f & kStoredFlag) std::memcpy(to, from, raw);
            else ctx.decompress(from, size, to, raw);
            if (profile) wk.codec_cpu += now_seconds() - c0;
            return size;
          };
          if (l.mode == Mode::Blocked) {
            decode(0, in, dst);
          } else if (!group_tasks) {
            std::uint8_t* sc = wk.scratch.data();
            for (int s = 0; s < streams; ++s) {
              in += decode(s, in, sc);
              sc += l.raw_stream_bytes(nv, s);
            }
            const double u0 = profile ? now_seconds() : 0.0;
            unpack_block(wk.scratch.data(), nv, l.grouping, l.packing, dst, streaming);
            if (profile) wk.pack_cpu += now_seconds() - u0;
          } else {
            const int g = static_cast<int>(t % streams);
            for (int s = 0; s < g; ++s) in += pc.size_field(b, s) & ~kStoredFlag;
            decode(g, in, wk.scratch.data());
            const double u0 = profile ? now_seconds() : 0.0;
            unpack_group(wk.scratch.data(), nv, l.grouping, g, l.packing, dst);
            if (profile) wk.pack_cpu += now_seconds() - u0;
          }
          if (pc.sums && !group_tasks) {
            const double s0 = profile ? now_seconds() : 0.0;
            const bool good = block_sum(dst, nv * w) == load_le<std::uint32_t>(pc.sums + b * 4);
            if (profile) wk.sum_cpu += now_seconds() - s0;
            if (!good) throw FormatError("block checksum mismatch: data is corrupted");
          }
        } catch (...) {
          trap.capture();
        }
      }
      if (pc.sums && group_tasks) {  // blocks are complete only after all group tasks ran
#ifdef _OPENMP
#pragma omp for schedule(static)
#endif
        for (std::int64_t b = 0; b < nblocks; ++b) {
          if (trap.failed()) continue;
          const auto ub = static_cast<std::uint64_t>(b);
          if (block_sum(out + ub * l.block_bytes, l.values_in(ub) * w) != load_le<std::uint32_t>(pc.sums + ub * 4)) {
            try {
              throw FormatError("block checksum mismatch: data is corrupted");
            } catch (...) {
              trap.capture();
            }
          }
        }
      }
    } catch (...) {
      trap.capture();
    }
    if (st && profile) {
#ifdef _OPENMP
#pragma omp critical(tdt_stats_merge)
#endif
      {
        st->pack_cpu_seconds += wk.pack_cpu;
        st->codec_cpu_seconds += wk.codec_cpu;
        st->checksum_cpu_seconds += wk.sum_cpu;
      }
    }
  }
  trap.rethrow();
  if (l.tail_len)
    std::memcpy(out + l.total_bytes - static_cast<std::uint64_t>(l.tail_len), l.tail, static_cast<std::size_t>(l.tail_len));
  if (st) {
    st->threads = threads;
    st->group_tasks = group_tasks;
  }
}

void fill_decode_stats(const Parsed& pc, std::size_t container_bytes, Stats* st, double t0) {
  if (!st) return;
  const Layout& l = pc.layout;
  st->original_bytes = l.total_bytes;
  st->compressed_bytes = container_bytes;
  st->payload_bytes = l.payload_bytes;
  st->metadata_bytes = container_bytes - l.payload_bytes;
  st->num_blocks = l.num_blocks;
  st->grouping = l.grouping;
  st->k = l.grouping.num_groups;
  st->total_seconds = now_seconds() - t0;
  st->codec_loop_seconds = st->total_seconds;
}

}  // namespace

// ------------------------------------------------------------ public API ---

Selection inspect(const void* data, std::size_t bytes, const Config& cfg, FeatureMatrix* features) {
  const int width = width_of(cfg.dtype);
  const auto w = static_cast<std::size_t>(width);
  if (width == 2 && !features) {
    // float16 has two byte components and therefore no candidate cut: the
    // grouping is fixed (one group per byte) and needs no sampling, feature
    // extraction or clustering. See select_grouping().
    Selection sel;
    sel.grouping = Grouping::singletons(2);
    sel.k = 2;
    sel.score = std::numeric_limits<double>::quiet_NaN();
    sel.rule = SelectionRule::TooFewComponents;
    return sel;
  }
  FeatureConfig fc = cfg.features;
  std::size_t bb = cfg.block_bytes ? cfg.block_bytes : kDefaultBlockBytes;
  bb = std::min(bb, kMaxBlockBytes);
  if (fc.block_values == 0) fc.block_values = std::max<std::size_t>(bb / w, 1);
  if (fc.threads == 0) fc.threads = cfg.threads;
  FeatureMatrix fm = extract_features(static_cast<const std::uint8_t*>(data), bytes / w, width, fc);
  if (fm.sampled_values == 0) throw Error("inspect: input holds no complete element");
  Selection sel = select_grouping(fm, cfg.selection);
  if (features) *features = fm;
  return sel;
}

namespace {

/// Shared body of compress() / compress_into(). `out` must have room for
/// `capacity` bytes; the container is written in place.
std::size_t compress_core(const void* data, std::size_t bytes, const Config& cfg, Stats* stats,
                          std::uint8_t* out, std::size_t capacity, Stats st, const Plan& plan,
                          double t_start) {
  const auto* p = static_cast<const std::uint8_t*>(data);
  Layout l = plan.layout;
  (void)cfg;
  (void)bytes;
  const std::size_t nstreams = static_cast<std::size_t>(l.num_blocks) * static_cast<std::size_t>(l.streams());
  const std::size_t head = kHeaderBytes + static_cast<std::size_t>(l.index_bytes());
  if (head > capacity) throw Error("compress: output buffer too small");
  std::vector<std::uint32_t> index(nstreams);
  std::vector<std::uint32_t> sums(l.checksum ? static_cast<std::size_t>(l.num_blocks) : 0);
  MemorySink sink(out + head, capacity - head, l.total_bytes >= streaming_store_threshold());
  const double t_loop = now_seconds();
  const std::uint64_t payload = encode_all(plan, p, index.data(), sums.data(), sink, st);
  const double t_asm = now_seconds();
  st.codec_loop_seconds = t_asm - t_loop;
  l.payload_bytes = payload;
  write_header(l, index.data(), sums.data(), out);
  st.assemble_seconds = now_seconds() - t_asm;
  finish_stats(plan, st, payload, t_start);
  if (stats) *stats = st;
  return head + static_cast<std::size_t>(payload);
}

}  // namespace

Bytes compress(const void* data, std::size_t bytes, const Config& cfg, Stats* stats) {
  const double t_start = now_seconds();
  if (data == nullptr && bytes != 0) throw Error("compress: null input");
  Stats st;
  const Plan plan = make_plan(static_cast<const std::uint8_t*>(data), bytes, cfg, st);
  // Streams that do not shrink are stored raw, so header + index + input size
  // is a hard upper bound. Only the pages actually written are ever touched.
  const std::size_t cap = kHeaderBytes + static_cast<std::size_t>(plan.layout.index_bytes()) + bytes;
  Bytes out(cap);
  const std::size_t n = compress_core(data, bytes, cfg, stats, out.data(), cap, st, plan, t_start);
  out.shrink(n);
  return out;
}

std::size_t compress_into(const void* data, std::size_t bytes, const Config& cfg, void* out,
                          std::size_t out_capacity, Stats* stats) {
  const double t_start = now_seconds();
  if (data == nullptr && bytes != 0) throw Error("compress: null input");
  if (out == nullptr) throw Error("compress_into: null output");
  Stats st;
  const Plan plan = make_plan(static_cast<const std::uint8_t*>(data), bytes, cfg, st);
  return compress_core(data, bytes, cfg, stats, static_cast<std::uint8_t*>(out), out_capacity, st, plan, t_start);
}

std::size_t max_compressed_size(std::size_t bytes, const Config& cfg) {
  const auto w = static_cast<std::size_t>(width_of(cfg.dtype));
  std::size_t bb = cfg.block_bytes ? cfg.block_bytes : kDefaultBlockBytes;
  bb = std::min(bb, kMaxBlockBytes);
  bb -= bb % w;
  if (bb == 0) bb = w;
  const std::size_t blocks = bytes / bb + 1;
  // Streams that do not shrink are stored raw, so the payload never exceeds the input.
  return kHeaderBytes + blocks * (static_cast<std::size_t>(kMaxWidth) * 4 + 4) + bytes;
}

std::uint64_t decompressed_size(const void* compressed, std::size_t bytes) {
  return parse_container(static_cast<const std::uint8_t*>(compressed), bytes).layout.total_bytes;
}

std::size_t decompress_into(const void* compressed, std::size_t bytes, void* out,
                            std::size_t out_capacity, int threads, Stats* stats, bool profile) {
  const double t0 = now_seconds();
  const Parsed pc = parse_container(static_cast<const std::uint8_t*>(compressed), bytes);
  if (pc.layout.total_bytes > out_capacity) throw Error("decompress_into: output buffer too small");
  if (stats) *stats = Stats{};
  decode_all(pc, static_cast<std::uint8_t*>(out), threads, stats, profile);
  fill_decode_stats(pc, bytes, stats, t0);
  return static_cast<std::size_t>(pc.layout.total_bytes);
}

Bytes decompress(const void* compressed, std::size_t bytes, int threads, Stats* stats) {
  const double t0 = now_seconds();
  const Parsed pc = parse_container(static_cast<const std::uint8_t*>(compressed), bytes);
  if (pc.layout.total_bytes > std::numeric_limits<std::size_t>::max())
    throw Error("decompress: data does not fit in memory on this platform");
  Bytes out(static_cast<std::size_t>(pc.layout.total_bytes));
  if (stats) *stats = Stats{};
  decode_all(pc, out.data(), threads, stats);
  fill_decode_stats(pc, bytes, stats, t0);
  return out;
}

namespace {

/// Payload sink backed by a file. Workers write their units at their final
/// offsets with positional writes, so no thread waits for another one's I/O
/// and nothing is buffered beyond the per-thread unit buffers.
class FileSink final : public Sink {
 public:
  FileSink(const std::string& path, std::uint64_t head) : path_(path), head_(head) {
#if TDT_POSIX_IO
    fd_ = ::open(path.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd_ < 0) throw Error("cannot create '" + path + "': " + std::strerror(errno));
#else
    f_ = std::fopen(path.c_str(), "wb");
    if (!f_) throw Error("cannot create '" + path + "'");
#endif
  }
  ~FileSink() override {
#if TDT_POSIX_IO
    if (fd_ >= 0) ::close(fd_);
#else
    if (f_) std::fclose(f_);
#endif
  }
  void write(std::uint64_t off, const std::uint8_t* p, std::size_t n) override { write_at(head_ + off, p, n); }
  void write_at(std::uint64_t pos, const std::uint8_t* p, std::size_t n) {
#if TDT_POSIX_IO
    while (n) {
      const ssize_t r = ::pwrite(fd_, p, n, static_cast<off_t>(pos));
      if (r < 0) {
        if (errno == EINTR) continue;
        throw Error("write error on '" + path_ + "': " + std::strerror(errno));
      }
      p += r;
      pos += static_cast<std::uint64_t>(r);
      n -= static_cast<std::size_t>(r);
    }
#else
    const std::lock_guard<std::mutex> lock(mu_);
    if (std::fseek(f_, static_cast<long>(pos), SEEK_SET) != 0 || std::fwrite(p, 1, n, f_) != n)
      throw Error("write error on '" + path_ + "'");
#endif
  }
  void close() {
#if TDT_POSIX_IO
    const int fd = fd_;
    fd_ = -1;
    if (::close(fd) != 0) throw Error("write error on '" + path_ + "': " + std::strerror(errno));
#else
    std::FILE* f = f_;
    f_ = nullptr;
    if (std::fclose(f) != 0) throw Error("write error on '" + path_ + "'");
#endif
  }

 private:
  std::string path_;
  std::uint64_t head_;
#if TDT_POSIX_IO
  int fd_ = -1;
#else
  std::FILE* f_ = nullptr;
  std::mutex mu_;
#endif
};

}  // namespace

void compress_file(const std::string& input_path, const std::string& output_path,
                   const Config& cfg, Stats* stats) {
  const double t_start = now_seconds();
  const MappedFile in(input_path, MappedFile::Access::Read);
  Stats st;
  Plan plan = make_plan(in.data(), in.size(), cfg, st);
  Layout& l = plan.layout;
  const std::size_t nstreams = static_cast<std::size_t>(l.num_blocks) * static_cast<std::size_t>(l.streams());
  std::vector<std::uint32_t> index(nstreams);
  std::vector<std::uint32_t> sums(l.checksum ? static_cast<std::size_t>(l.num_blocks) : 0);
  // The index size is known once the grouping is fixed, so the payload can be
  // written at its final position right away; header and index follow last.
  const std::size_t head = kHeaderBytes + static_cast<std::size_t>(l.index_bytes());
  FileSink sink(output_path, head);
  const double t_loop = now_seconds();
  const std::uint64_t payload = encode_all(plan, in.data(), index.data(), sums.data(), sink, st);
  const double t_asm = now_seconds();
  l.payload_bytes = payload;
  std::vector<std::uint8_t> head_buf(head);
  write_header(l, index.data(), sums.data(), head_buf.data());
  sink.write_at(0, head_buf.data(), head);
  sink.close();
  st.codec_loop_seconds = t_asm - t_loop;
  st.assemble_seconds = now_seconds() - t_asm;
  finish_stats(plan, st, payload, t_start);
  if (stats) *stats = st;
}

void decompress_file(const std::string& input_path, const std::string& output_path, int threads,
                     Stats* stats) {
  const double t0 = now_seconds();
  const MappedFile in(input_path, MappedFile::Access::Read);
  const Parsed pc = parse_container(in.data(), in.size());
  MappedFile out(output_path, MappedFile::Access::CreateWrite, pc.layout.total_bytes);
  if (stats) *stats = Stats{};
  decode_all(pc, out.data(), threads, stats);
  out.commit();
  fill_decode_stats(pc, in.size(), stats, t0);
}

// ---------------------------------------------------------------- Reader ---

struct Reader::Impl {
  Parsed pc;
};

Reader::Reader(const void* compressed, std::size_t bytes) : impl_(std::make_unique<Impl>()) {
  impl_->pc = parse_container(static_cast<const std::uint8_t*>(compressed), bytes);
}
Reader::~Reader() = default;
Reader::Reader(Reader&&) noexcept = default;
Reader& Reader::operator=(Reader&&) noexcept = default;

DataType Reader::dtype() const noexcept { return static_cast<DataType>(impl_->pc.layout.width); }
CodecId Reader::codec() const noexcept { return impl_->pc.layout.codec; }
Mode Reader::mode() const noexcept { return impl_->pc.layout.mode; }
Packing Reader::packing() const noexcept { return impl_->pc.layout.packing; }
const Grouping& Reader::grouping() const noexcept { return impl_->pc.layout.grouping; }
std::uint64_t Reader::original_bytes() const noexcept { return impl_->pc.layout.total_bytes; }
std::uint64_t Reader::num_blocks() const noexcept { return impl_->pc.layout.num_blocks; }
std::size_t Reader::block_bytes() const noexcept { return static_cast<std::size_t>(impl_->pc.layout.block_bytes); }
int Reader::streams_per_block() const noexcept { return impl_->pc.layout.streams(); }

std::size_t Reader::block_size(std::uint64_t b) const {
  const Layout& l = impl_->pc.layout;
  if (b >= l.num_blocks) throw Error("Reader: block index out of range");
  return l.values_in(b) * static_cast<std::size_t>(l.width);
}

std::size_t Reader::stream_size(std::uint64_t b, int s) const {
  const Layout& l = impl_->pc.layout;
  if (b >= l.num_blocks || s < 0 || s >= l.streams()) throw Error("Reader: stream index out of range");
  return impl_->pc.size_field(b, s) & ~kStoredFlag;
}

void Reader::read_block(std::uint64_t b, std::uint8_t* out) const {
  const Parsed& pc = impl_->pc;
  const Layout& l = pc.layout;
  if (b >= l.num_blocks) throw Error("Reader: block index out of range");
  Worker& wk = local_worker();
  CodecContext& ctx = wk.context(*pc.codec, l.level);
  const std::size_t nv = l.values_in(b);
  const std::uint8_t* in = pc.payload + pc.block_offset[static_cast<std::size_t>(b)];
  const bool direct = l.mode == Mode::Blocked;
  if (!direct) wk.scratch.reserve(static_cast<std::size_t>(l.block_bytes), 0);
  std::uint8_t* to = direct ? out : wk.scratch.data();
  for (int s = 0; s < l.streams(); ++s) {
    const std::uint32_t f = pc.size_field(b, s);
    const std::size_t size = f & ~kStoredFlag, raw = l.raw_stream_bytes(nv, s);
    if (f & kStoredFlag) std::memcpy(to, in, raw);
    else ctx.decompress(in, size, to, raw);
    in += size;
    to += raw;
  }
  if (!direct) unpack_block(wk.scratch.data(), nv, l.grouping, l.packing, out);
  if (pc.sums && block_sum(out, nv * static_cast<std::size_t>(l.width)) != load_le<std::uint32_t>(pc.sums + b * 4))
    throw FormatError("block checksum mismatch: data is corrupted");
}

std::size_t Reader::read_group(std::uint64_t b, int group, std::uint8_t* out) const {
  const Parsed& pc = impl_->pc;
  const Layout& l = pc.layout;
  if (b >= l.num_blocks || group < 0 || group >= l.grouping.num_groups)
    throw Error("Reader: group index out of range");
  const std::size_t nv = l.values_in(b);
  const std::size_t n = nv * l.grouping.group_size[static_cast<std::size_t>(group)];
  if (l.mode != Mode::Tdt) {
    // Groups are not stored independently in this mode: decode the block and
    // re-extract the requested group.
    std::vector<std::uint8_t> block(nv * static_cast<std::size_t>(l.width));
    read_block(b, block.data());
    pack_group(block.data(), nv, l.grouping, group, l.packing, out);
    return n;
  }
  Worker& wk = local_worker();
  CodecContext& ctx = wk.context(*pc.codec, l.level);
  const std::uint8_t* in = pc.payload + pc.block_offset[static_cast<std::size_t>(b)];
  for (int s = 0; s < group; ++s) in += pc.size_field(b, s) & ~kStoredFlag;
  const std::uint32_t f = pc.size_field(b, group);
  if (f & kStoredFlag) std::memcpy(out, in, n);
  else ctx.decompress(in, f & ~kStoredFlag, out, n);
  return n;
}

std::size_t Reader::read_component(std::uint64_t b, int component, std::uint8_t* out) const {
  const Layout& l = impl_->pc.layout;
  if (b >= l.num_blocks || component < 0 || component >= l.width)
    throw Error("Reader: component index out of range");
  int group = 0, slot = 0, pos = 0;
  for (int g = 0; g < l.grouping.num_groups; ++g)
    for (int i = 0; i < l.grouping.group_size[static_cast<std::size_t>(g)]; ++i, ++pos)
      if (l.grouping.order[static_cast<std::size_t>(pos)] == component) {
        group = g;
        slot = i;
      }
  const std::size_t nv = l.values_in(b);
  const std::size_t gs = l.grouping.group_size[static_cast<std::size_t>(group)];
  std::vector<std::uint8_t> tmp(nv * gs);
  read_group(b, group, tmp.data());
  if (l.packing == Packing::SameComponent) {
    std::memcpy(out, tmp.data() + static_cast<std::size_t>(slot) * nv, nv);
  } else {
    for (std::size_t j = 0; j < nv; ++j) out[j] = tmp[j * gs + static_cast<std::size_t>(slot)];
  }
  return nv;
}

}  // namespace tdt
