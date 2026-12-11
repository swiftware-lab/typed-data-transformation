# GPU (nvCOMP) benchmark

`nvcomp_benchmark/` contains the GPU benchmark of TDT with nvCOMP (LZ4,
Zstandard and GDeflate), used for the GPU experiments of the paper.

It is separate from the CPU library: the top-level project does not build it,
and nothing in the CPU library, the command-line tool, the tests or the CPU
benchmarks depends on CUDA.

Requirements: the CUDA toolkit, [nvCOMP](https://github.com/NVIDIA/nvcomp),
Zstandard and OpenMP.

```bash
cmake -S gpu/nvcomp_benchmark -B build-gpu -DCMAKE_BUILD_TYPE=Release
cmake --build build-gpu
./build-gpu/tdt_gpu_bench -h
```

Notes:

* The benchmark takes the byte grouping as an argument. Run
  `build/tdt inspect -i <file>` to obtain the grouping TDT selects for a file
  and pass it on.
* It packs groups in same-value order and has its own file handling; it does
  not use the container format of the CPU library.
