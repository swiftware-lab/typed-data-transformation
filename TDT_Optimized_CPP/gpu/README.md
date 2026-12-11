# GPU (nvCOMP) benchmark

`nvcomp_benchmark/` preserves the original GPU benchmark
(`new_tdt/tdt_gpu_bench.cu` and the three headers it
includes) **unmodified**. It evaluates TDT with nvCOMP LZ4, Zstandard and
GDeflate as in Section 5 of the paper (Figures 5c and 10).

Status in this repository:

* It is **not** built by the top-level `CMakeLists.txt`. The CPU library, the
  command-line tool, the tests and the CPU benchmarks have no CUDA dependency.
* It was **not compiled or run** for this repository: no CUDA
  toolkit, nvCOMP installation or GPU was available. No GPU numbers are
  reported anywhere in this repository.
* It uses the same-value packing of the original implementation and takes the
  component grouping as an argument. To evaluate it with the paper-faithful
  grouping, run `tdt inspect -i <file> -t <type>` and pass the reported
  grouping to the GPU benchmark.

Build (on a machine with CUDA and nvCOMP):

```bash
cmake -S gpu/nvcomp_benchmark -B build-gpu -DCMAKE_BUILD_TYPE=Release
cmake --build build-gpu
./build-gpu/tdt_gpu_bench -h
```

Porting the GPU path to the new library (same-component packing kernels on the
device, shared container format) is listed as future work in
`docs/LIMITATIONS.md`.
