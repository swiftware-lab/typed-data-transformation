# Benchmark summary

Source: results/laptop_4cpu/bench.csv. These are the measurements in the listed files; they are results of this machine and build, not the numbers published in the paper.

Throughput is original bytes per wall-clock second in GB/s (1 GB = 1e9 bytes), median of the timed repetitions. `base` times the compressor call only; `block` and `tdt` are timed end to end in memory (see docs/BENCHMARKS.md).

Bit-exact reconstruction: all 456 measurements verified.

The input holds 3 different configurations. They are summarised separately and never combined.

## Configuration: 4 thread(s), 256 KiB blocks, 3 repetition(s) + 1 warm-up, SIMD avx2, checksums off

384 verified measurements: 12 dataset(s), 5 compressor(s) (zstd, lz4, snappy, fastlz, huffman), methods: base, block, tdt, tdt-value, tdt-single, byteshuffle, legacy-newtdt, legacy-taco.

Note: 48 `tdt` measurement(s) have no matching `legacy-newtdt` measurement and are not part of the comparison with `legacy-newtdt`.

Note: 48 `tdt` measurement(s) have no matching `legacy-taco` measurement and are not part of the comparison with `legacy-taco`.

### Overall (all compressors)

Geometric means over matched (dataset, compressor) pairs. CR = compression ratio; CT / DT = compression / decompression throughput in GB/s.

| precision | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | base | 60 | 12 | 1.683 | 1.778 | **1.056x** | 0.613 | 2.214 | **3.61x** | 1.891 | 8.404 | **4.44x** |
| all | block | 60 | 12 | 1.694 | 1.778 | **1.049x** | 2.234 | 2.214 | **0.99x** | 7.687 | 8.404 | **1.09x** |
| all | tdt-value | 60 | 12 | 1.895 | 1.778 | **0.938x** | 2.043 | 2.214 | **1.08x** | 7.005 | 8.404 | **1.20x** |
| all | tdt-single | 60 | 12 | 1.731 | 1.778 | **1.027x** | 2.246 | 2.214 | **0.99x** | 7.400 | 8.404 | **1.14x** |
| all | byteshuffle | 60 | 12 | 1.730 | 1.778 | **1.027x** | 2.269 | 2.214 | **0.98x** | 7.349 | 8.404 | **1.14x** |
| all | legacy-newtdt | 12 | 12 | 2.170 | 2.001 | **0.922x** | 2.186 | 3.790 | **1.73x** | 4.541 | 10.861 | **2.39x** |
| all | legacy-taco | 12 | 12 | 2.170 | 2.001 | **0.922x** | 1.856 | 3.790 | **2.04x** | 6.772 | 10.861 | **1.60x** |
| f32 | base | 30 | 6 | 1.591 | 1.835 | **1.153x** | 0.583 | 2.051 | **3.52x** | 1.894 | 7.233 | **3.82x** |
| f32 | block | 30 | 6 | 1.602 | 1.835 | **1.146x** | 2.146 | 2.051 | **0.96x** | 7.548 | 7.233 | **0.96x** |
| f32 | tdt-value | 30 | 6 | 1.872 | 1.835 | **0.980x** | 1.902 | 2.051 | **1.08x** | 6.201 | 7.233 | **1.17x** |
| f32 | tdt-single | 30 | 6 | 1.794 | 1.835 | **1.023x** | 2.019 | 2.051 | **1.02x** | 6.757 | 7.233 | **1.07x** |
| f32 | byteshuffle | 30 | 6 | 1.791 | 1.835 | **1.024x** | 2.071 | 2.051 | **0.99x** | 6.668 | 7.233 | **1.08x** |
| f32 | legacy-newtdt | 6 | 6 | 2.131 | 2.074 | **0.973x** | 1.889 | 3.215 | **1.70x** | 4.201 | 9.576 | **2.28x** |
| f32 | legacy-taco | 6 | 6 | 2.130 | 2.074 | **0.973x** | 1.556 | 3.215 | **2.07x** | 6.029 | 9.576 | **1.59x** |
| f64 | base | 30 | 6 | 1.781 | 1.722 | **0.967x** | 0.645 | 2.389 | **3.70x** | 1.888 | 9.764 | **5.17x** |
| f64 | block | 30 | 6 | 1.791 | 1.722 | **0.961x** | 2.326 | 2.389 | **1.03x** | 7.828 | 9.764 | **1.25x** |
| f64 | tdt-value | 30 | 6 | 1.918 | 1.722 | **0.898x** | 2.194 | 2.389 | **1.09x** | 7.913 | 9.764 | **1.23x** |
| f64 | tdt-single | 30 | 6 | 1.671 | 1.722 | **1.031x** | 2.498 | 2.389 | **0.96x** | 8.105 | 9.764 | **1.20x** |
| f64 | byteshuffle | 30 | 6 | 1.671 | 1.722 | **1.031x** | 2.484 | 2.389 | **0.96x** | 8.100 | 9.764 | **1.21x** |
| f64 | legacy-newtdt | 6 | 6 | 2.211 | 1.930 | **0.873x** | 2.530 | 4.467 | **1.77x** | 4.909 | 12.319 | **2.51x** |
| f64 | legacy-taco | 6 | 6 | 2.210 | 1.930 | **0.873x** | 2.214 | 4.467 | **2.02x** | 7.607 | 12.319 | **1.62x** |

### Per compressor

| compressor | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zstd | base | 12 | 12 | 1.947 | 2.001 | **1.028x** | 0.696 | 3.790 | **5.44x** | 1.797 | 10.861 | **6.04x** |
| zstd | block | 12 | 12 | 1.955 | 2.001 | **1.023x** | 2.565 | 3.790 | **1.48x** | 6.280 | 10.861 | **1.73x** |
| zstd | tdt-value | 12 | 12 | 2.170 | 2.001 | **0.922x** | 3.117 | 3.790 | **1.22x** | 8.789 | 10.861 | **1.24x** |
| zstd | tdt-single | 12 | 12 | 1.971 | 2.001 | **1.015x** | 3.378 | 3.790 | **1.12x** | 9.996 | 10.861 | **1.09x** |
| zstd | byteshuffle | 12 | 12 | 1.964 | 2.001 | **1.019x** | 3.463 | 3.790 | **1.09x** | 9.537 | 10.861 | **1.14x** |
| zstd | legacy-newtdt | 12 | 12 | 2.170 | 2.001 | **0.922x** | 2.186 | 3.790 | **1.73x** | 4.541 | 10.861 | **2.39x** |
| zstd | legacy-taco | 12 | 12 | 2.170 | 2.001 | **0.922x** | 1.856 | 3.790 | **2.04x** | 6.772 | 10.861 | **1.60x** |
| lz4 | base | 12 | 12 | 1.775 | 1.836 | **1.035x** | 0.076 | 0.332 | **4.37x** | 5.750 | 16.992 | **2.96x** |
| lz4 | block | 12 | 12 | 1.769 | 1.836 | **1.038x** | 0.316 | 0.332 | **1.05x** | 18.232 | 16.992 | **0.93x** |
| lz4 | tdt-value | 12 | 12 | 1.989 | 1.836 | **0.923x** | 0.368 | 0.332 | **0.90x** | 12.608 | 16.992 | **1.35x** |
| lz4 | tdt-single | 12 | 12 | 1.835 | 1.836 | **1.001x** | 0.293 | 0.332 | **1.13x** | 16.443 | 16.992 | **1.03x** |
| lz4 | byteshuffle | 12 | 12 | 1.835 | 1.836 | **1.001x** | 0.288 | 0.332 | **1.15x** | 16.690 | 16.992 | **1.02x** |
| lz4 | legacy-newtdt | 0 | 0 | - | - | - | - | - | - | - | - | - |
| lz4 | legacy-taco | 0 | 0 | - | - | - | - | - | - | - | - | - |
| snappy | base | 12 | 12 | 1.596 | 1.690 | **1.059x** | 3.822 | 8.274 | **2.17x** | 4.538 | 10.127 | **2.23x** |
| snappy | block | 12 | 12 | 1.596 | 1.690 | **1.059x** | 11.609 | 8.274 | **0.71x** | 13.744 | 10.127 | **0.74x** |
| snappy | tdt-value | 12 | 12 | 1.812 | 1.690 | **0.933x** | 5.962 | 8.274 | **1.39x** | 7.328 | 10.127 | **1.38x** |
| snappy | tdt-single | 12 | 12 | 1.687 | 1.690 | **1.002x** | 8.918 | 8.274 | **0.93x** | 10.495 | 10.127 | **0.96x** |
| snappy | byteshuffle | 12 | 12 | 1.687 | 1.690 | **1.002x** | 8.992 | 8.274 | **0.92x** | 10.412 | 10.127 | **0.97x** |
| snappy | legacy-newtdt | 0 | 0 | - | - | - | - | - | - | - | - | - |
| snappy | legacy-taco | 0 | 0 | - | - | - | - | - | - | - | - | - |
| fastlz | base | 12 | 12 | 1.676 | 1.721 | **1.027x** | 0.494 | 1.784 | **3.61x** | 1.461 | 6.180 | **4.23x** |
| fastlz | block | 12 | 12 | 1.687 | 1.721 | **1.020x** | 1.904 | 1.784 | **0.94x** | 7.535 | 6.180 | **0.82x** |
| fastlz | tdt-value | 12 | 12 | 1.882 | 1.721 | **0.915x** | 1.926 | 1.784 | **0.93x** | 6.037 | 6.180 | **1.02x** |
| fastlz | tdt-single | 12 | 12 | 1.703 | 1.721 | **1.011x** | 2.135 | 1.784 | **0.84x** | 5.691 | 6.180 | **1.09x** |
| fastlz | byteshuffle | 12 | 12 | 1.703 | 1.721 | **1.011x** | 2.169 | 1.784 | **0.82x** | 5.670 | 6.180 | **1.09x** |
| fastlz | legacy-newtdt | 0 | 0 | - | - | - | - | - | - | - | - | - |
| fastlz | legacy-taco | 0 | 0 | - | - | - | - | - | - | - | - | - |
| huffman | base | 12 | 12 | 1.461 | 1.660 | **1.137x** | 0.866 | 2.862 | **3.30x** | 0.353 | 3.629 | **10.28x** |
| huffman | block | 12 | 12 | 1.497 | 1.660 | **1.109x** | 3.106 | 2.862 | **0.92x** | 2.264 | 3.629 | **1.60x** |
| huffman | tdt-value | 12 | 12 | 1.660 | 1.660 | **1.000x** | 2.700 | 2.862 | **1.06x** | 3.440 | 3.629 | **1.06x** |
| huffman | tdt-single | 12 | 12 | 1.497 | 1.660 | **1.109x** | 3.034 | 2.862 | **0.94x** | 2.261 | 3.629 | **1.60x** |
| huffman | byteshuffle | 12 | 12 | 1.497 | 1.660 | **1.109x** | 3.088 | 2.862 | **0.93x** | 2.282 | 3.629 | **1.59x** |
| huffman | legacy-newtdt | 0 | 0 | - | - | - | - | - | - | - | - | - |
| huffman | legacy-taco | 0 | 0 | - | - | - | - | - | - | - | - | - |

### Per compressor and precision

| compressor / precision | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zstd / f32 | base | 6 | 6 | 1.828 | 2.074 | **1.134x** | 0.605 | 3.215 | **5.32x** | 1.751 | 9.576 | **5.47x** |
| zstd / f32 | block | 6 | 6 | 1.832 | 2.074 | **1.132x** | 2.382 | 3.215 | **1.35x** | 5.971 | 9.576 | **1.60x** |
| zstd / f32 | tdt-value | 6 | 6 | 2.130 | 2.074 | **0.973x** | 2.591 | 3.215 | **1.24x** | 7.861 | 9.576 | **1.22x** |
| zstd / f32 | tdt-single | 6 | 6 | 2.064 | 2.074 | **1.005x** | 2.841 | 3.215 | **1.13x** | 9.251 | 9.576 | **1.04x** |
| zstd / f32 | byteshuffle | 6 | 6 | 2.049 | 2.074 | **1.012x** | 2.963 | 3.215 | **1.09x** | 8.408 | 9.576 | **1.14x** |
| zstd / f32 | legacy-newtdt | 6 | 6 | 2.131 | 2.074 | **0.973x** | 1.889 | 3.215 | **1.70x** | 4.201 | 9.576 | **2.28x** |
| zstd / f32 | legacy-taco | 6 | 6 | 2.130 | 2.074 | **0.973x** | 1.556 | 3.215 | **2.07x** | 6.029 | 9.576 | **1.59x** |
| zstd / f64 | base | 6 | 6 | 2.074 | 1.930 | **0.931x** | 0.801 | 4.467 | **5.57x** | 1.845 | 12.319 | **6.68x** |
| zstd / f64 | block | 6 | 6 | 2.087 | 1.930 | **0.925x** | 2.761 | 4.467 | **1.62x** | 6.604 | 12.319 | **1.87x** |
| zstd / f64 | tdt-value | 6 | 6 | 2.211 | 1.930 | **0.873x** | 3.751 | 4.467 | **1.19x** | 9.828 | 12.319 | **1.25x** |
| zstd / f64 | tdt-single | 6 | 6 | 1.882 | 1.930 | **1.026x** | 4.016 | 4.467 | **1.11x** | 10.800 | 12.319 | **1.14x** |
| zstd / f64 | byteshuffle | 6 | 6 | 1.882 | 1.930 | **1.026x** | 4.047 | 4.467 | **1.10x** | 10.817 | 12.319 | **1.14x** |
| zstd / f64 | legacy-newtdt | 6 | 6 | 2.211 | 1.930 | **0.873x** | 2.530 | 4.467 | **1.77x** | 4.909 | 12.319 | **2.51x** |
| zstd / f64 | legacy-taco | 6 | 6 | 2.210 | 1.930 | **0.873x** | 2.214 | 4.467 | **2.02x** | 7.607 | 12.319 | **1.62x** |
| lz4 / f32 | base | 6 | 6 | 1.635 | 1.921 | **1.175x** | 0.069 | 0.311 | **4.52x** | 5.655 | 15.667 | **2.77x** |
| lz4 / f32 | block | 6 | 6 | 1.631 | 1.921 | **1.178x** | 0.286 | 0.311 | **1.09x** | 17.529 | 15.667 | **0.89x** |
| lz4 / f32 | tdt-value | 6 | 6 | 1.967 | 1.921 | **0.977x** | 0.330 | 0.311 | **0.94x** | 11.916 | 15.667 | **1.31x** |
| lz4 / f32 | tdt-single | 6 | 6 | 1.918 | 1.921 | **1.001x** | 0.293 | 0.311 | **1.06x** | 15.235 | 15.667 | **1.03x** |
| lz4 / f32 | byteshuffle | 6 | 6 | 1.918 | 1.921 | **1.001x** | 0.292 | 0.311 | **1.06x** | 15.389 | 15.667 | **1.02x** |
| lz4 / f64 | base | 6 | 6 | 1.927 | 1.756 | **0.911x** | 0.084 | 0.355 | **4.23x** | 5.847 | 18.429 | **3.15x** |
| lz4 / f64 | block | 6 | 6 | 1.919 | 1.756 | **0.915x** | 0.350 | 0.355 | **1.01x** | 18.963 | 18.429 | **0.97x** |
| lz4 / f64 | tdt-value | 6 | 6 | 2.011 | 1.756 | **0.873x** | 0.411 | 0.355 | **0.86x** | 13.341 | 18.429 | **1.38x** |
| lz4 / f64 | tdt-single | 6 | 6 | 1.756 | 1.756 | **1.000x** | 0.294 | 0.355 | **1.21x** | 17.748 | 18.429 | **1.04x** |
| lz4 / f64 | byteshuffle | 6 | 6 | 1.756 | 1.756 | **1.000x** | 0.284 | 0.355 | **1.25x** | 18.101 | 18.429 | **1.02x** |
| snappy / f32 | base | 6 | 6 | 1.496 | 1.768 | **1.181x** | 4.434 | 6.006 | **1.35x** | 5.370 | 8.035 | **1.50x** |
| snappy / f32 | block | 6 | 6 | 1.496 | 1.768 | **1.181x** | 13.316 | 6.006 | **0.45x** | 16.121 | 8.035 | **0.50x** |
| snappy / f32 | tdt-value | 6 | 6 | 1.789 | 1.768 | **0.988x** | 4.713 | 6.006 | **1.27x** | 6.198 | 8.035 | **1.30x** |
| snappy / f32 | tdt-single | 6 | 6 | 1.768 | 1.768 | **1.000x** | 6.192 | 6.006 | **0.97x** | 8.191 | 8.035 | **0.98x** |
| snappy / f32 | byteshuffle | 6 | 6 | 1.768 | 1.768 | **1.000x** | 6.361 | 6.006 | **0.94x** | 8.186 | 8.035 | **0.98x** |
| snappy / f64 | base | 6 | 6 | 1.703 | 1.616 | **0.949x** | 3.294 | 11.401 | **3.46x** | 3.834 | 12.763 | **3.33x** |
| snappy / f64 | block | 6 | 6 | 1.703 | 1.616 | **0.949x** | 10.121 | 11.401 | **1.13x** | 11.718 | 12.763 | **1.09x** |
| snappy / f64 | tdt-value | 6 | 6 | 1.836 | 1.616 | **0.880x** | 7.541 | 11.401 | **1.51x** | 8.664 | 12.763 | **1.47x** |
| snappy / f64 | tdt-single | 6 | 6 | 1.610 | 1.616 | **1.004x** | 12.844 | 11.401 | **0.89x** | 13.447 | 12.763 | **0.95x** |
| snappy / f64 | byteshuffle | 6 | 6 | 1.610 | 1.616 | **1.004x** | 12.710 | 11.401 | **0.90x** | 13.244 | 12.763 | **0.96x** |
| fastlz / f32 | base | 6 | 6 | 1.558 | 1.787 | **1.147x** | 0.434 | 2.086 | **4.81x** | 1.300 | 5.524 | **4.25x** |
| fastlz / f32 | block | 6 | 6 | 1.569 | 1.787 | **1.139x** | 1.676 | 2.086 | **1.24x** | 6.407 | 5.524 | **0.86x** |
| fastlz / f32 | tdt-value | 6 | 6 | 1.857 | 1.787 | **0.962x** | 2.192 | 2.086 | **0.95x** | 5.422 | 5.524 | **1.02x** |
| fastlz / f32 | tdt-single | 6 | 6 | 1.767 | 1.787 | **1.012x** | 2.137 | 2.086 | **0.98x** | 5.347 | 5.524 | **1.03x** |
| fastlz / f32 | byteshuffle | 6 | 6 | 1.767 | 1.787 | **1.012x** | 2.202 | 2.086 | **0.95x** | 5.358 | 5.524 | **1.03x** |
| fastlz / f64 | base | 6 | 6 | 1.803 | 1.658 | **0.920x** | 0.563 | 1.525 | **2.71x** | 1.641 | 6.914 | **4.21x** |
| fastlz / f64 | block | 6 | 6 | 1.815 | 1.658 | **0.914x** | 2.163 | 1.525 | **0.71x** | 8.862 | 6.914 | **0.78x** |
| fastlz / f64 | tdt-value | 6 | 6 | 1.908 | 1.658 | **0.869x** | 1.692 | 1.525 | **0.90x** | 6.721 | 6.914 | **1.03x** |
| fastlz / f64 | tdt-single | 6 | 6 | 1.642 | 1.658 | **1.010x** | 2.132 | 1.525 | **0.72x** | 6.057 | 6.914 | **1.14x** |
| fastlz / f64 | byteshuffle | 6 | 6 | 1.642 | 1.658 | **1.010x** | 2.138 | 1.525 | **0.71x** | 5.999 | 6.914 | **1.15x** |
| huffman / f32 | base | 6 | 6 | 1.462 | 1.654 | **1.131x** | 0.838 | 2.901 | **3.46x** | 0.352 | 2.972 | **8.44x** |
| huffman / f32 | block | 6 | 6 | 1.503 | 1.654 | **1.100x** | 2.996 | 2.901 | **0.97x** | 2.267 | 2.972 | **1.31x** |
| huffman / f32 | tdt-value | 6 | 6 | 1.654 | 1.654 | **1.000x** | 2.818 | 2.901 | **1.03x** | 2.912 | 2.972 | **1.02x** |
| huffman / f32 | tdt-single | 6 | 6 | 1.503 | 1.654 | **1.100x** | 3.052 | 2.901 | **0.95x** | 2.282 | 2.972 | **1.30x** |
| huffman / f32 | byteshuffle | 6 | 6 | 1.503 | 1.654 | **1.100x** | 3.142 | 2.901 | **0.92x** | 2.323 | 2.972 | **1.28x** |
| huffman / f64 | base | 6 | 6 | 1.460 | 1.667 | **1.142x** | 0.895 | 2.823 | **3.15x** | 0.354 | 4.431 | **12.53x** |
| huffman / f64 | block | 6 | 6 | 1.490 | 1.667 | **1.119x** | 3.220 | 2.823 | **0.88x** | 2.261 | 4.431 | **1.96x** |
| huffman / f64 | tdt-value | 6 | 6 | 1.667 | 1.667 | **1.000x** | 2.587 | 2.823 | **1.09x** | 4.063 | 4.431 | **1.09x** |
| huffman / f64 | tdt-single | 6 | 6 | 1.490 | 1.667 | **1.119x** | 3.015 | 2.823 | **0.94x** | 2.240 | 4.431 | **1.98x** |
| huffman / f64 | byteshuffle | 6 | 6 | 1.490 | 1.667 | **1.119x** | 3.035 | 2.823 | **0.93x** | 2.242 | 4.431 | **1.98x** |

### TDT overheads

* Inspection (sampling, features, clustering, selection; included in the TDT compression time): mean 0.281 ms, max 0.860 ms; 0.99% of the compression time on average, 3.51% at most.
* Metadata (header and stream index; included in the compressed size): 0.0036% to 0.0377% of the compressed size.

### Selected groupings

| dataset | precision | bytes | grouping | groups | selected by |
|---|---|---:|---|---:|---|
| synthetic_smooth_f32 | f32 | 67108864 | `(1,2)|(3)|(4)` | 3 | metric |
| synthetic_walk_f32 | f32 | 67108864 | `(1,2)|(3)|(4)` | 3 | metric |
| synthetic_decimal_f32 | f32 | 67108864 | `(1,4)|(2,3)` | 2 | metric |
| synthetic_sparse_f32 | f32 | 67108864 | `(1,2,3)|(4)` | 2 | metric |
| synthetic_mixed_f32 | f32 | 67108864 | `(1,2,3)|(4)` | 2 | metric |
| synthetic_noise_f32 | f32 | 67108864 | `(1)|(2)|(3)|(4)` | 4 | singleton-rule |
| synthetic_smooth_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_walk_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_decimal_f64 | f64 | 134217728 | `(1)|(2,3,4,5)|(6)|(7)|(8)` | 5 | metric |
| synthetic_sparse_f64 | f64 | 134217728 | `(1,2,3,4,5,6)|(7)|(8)` | 3 | metric |
| synthetic_mixed_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_noise_f64 | f64 | 134217728 | `(1)|(2)|(3)|(4)|(5)|(6)|(7)|(8)` | 8 | singleton-rule |

TDT configuration of this section: `(not recorded)`

## Configuration: 4 thread(s), 256 KiB blocks, 2 repetition(s) + 0 warm-up, SIMD avx2, checksums off

36 verified measurements: 6 dataset(s), 2 compressor(s) (zlib, bzip2), methods: base, block, tdt.

### Overall (all compressors)

Geometric means over matched (dataset, compressor) pairs. CR = compression ratio; CT / DT = compression / decompression throughput in GB/s.

| precision | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | base | 12 | 6 | 1.984 | 2.148 | **1.083x** | 0.020 | 0.101 | **5.07x** | 0.103 | 1.459 | **14.21x** |
| all | block | 12 | 6 | 1.975 | 2.148 | **1.088x** | 0.084 | 0.101 | **1.20x** | 0.737 | 1.459 | **1.98x** |
| f32 | base | 12 | 6 | 1.984 | 2.148 | **1.083x** | 0.020 | 0.101 | **5.07x** | 0.103 | 1.459 | **14.21x** |
| f32 | block | 12 | 6 | 1.975 | 2.148 | **1.088x** | 0.084 | 0.101 | **1.20x** | 0.737 | 1.459 | **1.98x** |

### Per compressor

| compressor | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zlib | base | 6 | 6 | 1.895 | 2.087 | **1.101x** | 0.028 | 0.154 | **5.50x** | 0.333 | 3.060 | **9.18x** |
| zlib | block | 6 | 6 | 1.892 | 2.087 | **1.103x** | 0.116 | 0.154 | **1.33x** | 1.510 | 3.060 | **2.03x** |
| bzip2 | base | 6 | 6 | 2.077 | 2.211 | **1.065x** | 0.014 | 0.067 | **4.68x** | 0.032 | 0.695 | **21.99x** |
| bzip2 | block | 6 | 6 | 2.061 | 2.211 | **1.073x** | 0.061 | 0.067 | **1.09x** | 0.360 | 0.695 | **1.93x** |

### TDT overheads

* Inspection (sampling, features, clustering, selection; included in the TDT compression time): mean 0.146 ms, max 0.162 ms; 0.03% of the compression time on average, 0.04% at most.
* Metadata (header and stream index; included in the compressed size): 0.0044% to 0.0354% of the compressed size.

### Selected groupings

| dataset | precision | bytes | grouping | groups | selected by |
|---|---|---:|---|---:|---|
| synthetic_smooth_f32 | f32 | 67108864 | `(1,2)|(3)|(4)` | 3 | metric |
| synthetic_walk_f32 | f32 | 67108864 | `(1,2)|(3)|(4)` | 3 | metric |
| synthetic_decimal_f32 | f32 | 67108864 | `(1,4)|(2,3)` | 2 | metric |
| synthetic_sparse_f32 | f32 | 67108864 | `(1,2,3)|(4)` | 2 | metric |
| synthetic_mixed_f32 | f32 | 67108864 | `(1,2,3)|(4)` | 2 | metric |
| synthetic_noise_f32 | f32 | 67108864 | `(1)|(2)|(3)|(4)` | 4 | singleton-rule |

TDT configuration of this section: `(not recorded)`

## Configuration: 4 thread(s), 256 KiB blocks, 1 repetition(s) + 0 warm-up, SIMD avx2, checksums off

36 verified measurements: 6 dataset(s), 2 compressor(s) (zlib, bzip2), methods: base, block, tdt.

### Overall (all compressors)

Geometric means over matched (dataset, compressor) pairs. CR = compression ratio; CT / DT = compression / decompression throughput in GB/s.

| precision | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | base | 12 | 6 | 2.204 | 1.988 | **0.902x** | 0.023 | 0.115 | **5.03x** | 0.123 | 1.472 | **11.96x** |
| all | block | 12 | 6 | 2.183 | 1.988 | **0.911x** | 0.094 | 0.115 | **1.23x** | 0.831 | 1.472 | **1.77x** |
| f64 | base | 12 | 6 | 2.204 | 1.988 | **0.902x** | 0.023 | 0.115 | **5.03x** | 0.123 | 1.472 | **11.96x** |
| f64 | block | 12 | 6 | 2.183 | 1.988 | **0.911x** | 0.094 | 0.115 | **1.23x** | 0.831 | 1.472 | **1.77x** |

### Per compressor

| compressor | TDT vs | pairs | datasets | CR baseline | CR TDT | CR improvement | CT baseline | CT TDT | CT speedup | DT baseline | DT TDT | DT speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zlib | base | 6 | 6 | 2.133 | 1.923 | **0.902x** | 0.032 | 0.213 | **6.60x** | 0.426 | 3.131 | **7.35x** |
| zlib | block | 6 | 6 | 2.126 | 1.923 | **0.905x** | 0.136 | 0.213 | **1.56x** | 1.834 | 3.131 | **1.71x** |
| bzip2 | base | 6 | 6 | 2.277 | 2.056 | **0.903x** | 0.016 | 0.062 | **3.83x** | 0.036 | 0.692 | **19.47x** |
| bzip2 | block | 6 | 6 | 2.242 | 2.056 | **0.917x** | 0.064 | 0.062 | **0.97x** | 0.377 | 0.692 | **1.84x** |

### TDT overheads

* Inspection (sampling, features, clustering, selection; included in the TDT compression time): mean 0.301 ms, max 0.411 ms; 0.03% of the compression time on average, 0.05% at most.
* Metadata (header and stream index; included in the compressed size): 0.0082% to 0.0494% of the compressed size.

### Selected groupings

| dataset | precision | bytes | grouping | groups | selected by |
|---|---|---:|---|---:|---|
| synthetic_smooth_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_walk_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_decimal_f64 | f64 | 134217728 | `(1)|(2,3,4,5)|(6)|(7)|(8)` | 5 | metric |
| synthetic_sparse_f64 | f64 | 134217728 | `(1,2,3,4,5,6)|(7)|(8)` | 3 | metric |
| synthetic_mixed_f64 | f64 | 134217728 | `(1,2,3,4,5)|(6)|(7)|(8)` | 4 | metric |
| synthetic_noise_f64 | f64 | 134217728 | `(1)|(2)|(3)|(4)|(5)|(6)|(7)|(8)` | 8 | singleton-rule |

TDT configuration of this section: `(not recorded)`

