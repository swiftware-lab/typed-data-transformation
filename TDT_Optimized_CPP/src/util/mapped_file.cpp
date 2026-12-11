#include "util/mapped_file.hpp"

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <limits>

#include "tdt/types.hpp"

#if defined(__unix__) || defined(__APPLE__)
#define TDT_POSIX_MMAP 1
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#else
#define TDT_POSIX_MMAP 0
#include <fstream>
#endif

namespace tdt::detail {

namespace {
[[noreturn]] void fail(const std::string& what, const std::string& path) {
  throw Error(what + " '" + path + "': " + std::strerror(errno));
}
}  // namespace

#if TDT_POSIX_MMAP

MappedFile::MappedFile(const std::string& path, Access access, std::uint64_t size)
    : path_(path), access_(access) {
  if (access == Access::Read) {
    fd_ = ::open(path.c_str(), O_RDONLY);
    if (fd_ < 0) fail("cannot open", path);
    struct stat st {};
    if (::fstat(fd_, &st) != 0) fail("cannot stat", path);
    if (!S_ISREG(st.st_mode)) throw Error("'" + path + "' is not a regular file");
    size = static_cast<std::uint64_t>(st.st_size);
  } else {
    fd_ = ::open(path.c_str(), O_RDWR | O_CREAT | O_TRUNC, 0644);
    if (fd_ < 0) fail("cannot create", path);
    if (::ftruncate(fd_, static_cast<off_t>(size)) != 0) fail("cannot resize", path);
  }
  if (size > std::numeric_limits<std::size_t>::max()) throw Error("file too large for this platform");
  size_ = static_cast<std::size_t>(size);
  if (size_ == 0) return;  // mmap rejects empty mappings
  void* p = ::mmap(nullptr, size_, access == Access::Read ? PROT_READ : (PROT_READ | PROT_WRITE),
                   MAP_SHARED, fd_, 0);
  if (p == MAP_FAILED) fail("cannot map", path);
  data_ = static_cast<std::uint8_t*>(p);
  mapped_ = true;
}

MappedFile::~MappedFile() {
  if (mapped_) ::munmap(data_, size_);
  if (fd_ >= 0) ::close(fd_);
}

void MappedFile::commit() {
  if (access_ != Access::CreateWrite) return;
  if (mapped_ && ::msync(data_, size_, MS_SYNC) != 0) fail("cannot write", path_);
}

#else  // portable fallback: whole-file buffers

MappedFile::MappedFile(const std::string& path, Access access, std::uint64_t size)
    : path_(path), access_(access) {
  if (access == Access::Read) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) fail("cannot open", path);
    const auto len = static_cast<std::uint64_t>(in.tellg());
    fallback_.resize(static_cast<std::size_t>(len));
    in.seekg(0);
    if (len && !in.read(reinterpret_cast<char*>(fallback_.data()), static_cast<std::streamsize>(len)))
      fail("cannot read", path);
  } else {
    fallback_.resize(static_cast<std::size_t>(size));
  }
  data_ = fallback_.data();
  size_ = fallback_.size();
}

MappedFile::~MappedFile() = default;

void MappedFile::commit() {
  if (access_ != Access::CreateWrite) return;
  std::ofstream out(path_, std::ios::binary | std::ios::trunc);
  if (!out || (size_ && !out.write(reinterpret_cast<const char*>(data_), static_cast<std::streamsize>(size_))))
    fail("cannot write", path_);
}

#endif

}  // namespace tdt::detail
