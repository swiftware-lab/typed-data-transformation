// Internal: read-only / read-write file mappings with a portable fallback.
#ifndef TDT_SRC_UTIL_MAPPED_FILE_HPP
#define TDT_SRC_UTIL_MAPPED_FILE_HPP

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace tdt::detail {

/// Maps a whole file. On POSIX systems this is mmap, so only the pages that are
/// touched are read and the kernel may evict them again: memory use stays
/// bounded for inputs larger than RAM. Elsewhere the file is read into memory.
class MappedFile {
 public:
  enum class Access { Read, CreateWrite };
  /// For CreateWrite the file is created/truncated to `size` bytes.
  MappedFile(const std::string& path, Access access, std::uint64_t size = 0);
  ~MappedFile();
  MappedFile(const MappedFile&) = delete;
  MappedFile& operator=(const MappedFile&) = delete;

  std::uint8_t* data() noexcept { return data_; }
  const std::uint8_t* data() const noexcept { return data_; }
  std::size_t size() const noexcept { return size_; }
  /// Flushes a CreateWrite mapping to disk and reports I/O errors.
  void commit();

 private:
  std::string path_;
  Access access_;
  std::uint8_t* data_ = nullptr;
  std::size_t size_ = 0;
  int fd_ = -1;
  bool mapped_ = false;
  std::vector<std::uint8_t> fallback_;
};

}  // namespace tdt::detail

#endif  // TDT_SRC_UTIL_MAPPED_FILE_HPP
