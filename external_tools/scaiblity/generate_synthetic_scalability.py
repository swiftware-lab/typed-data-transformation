import numpy as np
from pathlib import Path

# Folder where the generated synthetic datasets will be stored.
# This path is relative to where you run this script.
OUT_DIR = Path("synthetic_scalability_f64")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Dataset sizes in MiB.
SIZES_MIB = [
    64,
    128,
    256,
    512,
    1024,
    2048,
]

SEED = 42

for size_mib in SIZES_MIB:
    output_file = OUT_DIR / f"synthetic_{size_mib}MiB_f64.bin"

    target_bytes = size_mib * 1024 * 1024
    num_values = target_bytes // 8  # float64 = 8 bytes

    print(f"Generating: {output_file}")
    print(f"Target size: {size_mib} MiB")

    # Write directly to disk so large datasets do not need to fit in RAM.
    data = np.memmap(
        output_file,
        dtype=np.float64,
        mode="w+",
        shape=(num_values,)
    )

    rng = np.random.default_rng(SEED)
    chunk_size = 2_000_000

    for start in range(0, num_values, chunk_size):
        end = min(start + chunk_size, num_values)

        idx = np.arange(start, end, dtype=np.float64)

        # Structured floating-point data with smooth local behavior.
        values = (
            100.0 * np.sin(idx * 0.0001)
            + 10.0 * np.cos(idx * 0.00003)
            + 0.001 * (idx % 10000)
            + rng.normal(0.0, 0.01, end - start)
        )

        data[start:end] = values

    data.flush()
    del data

    actual_mib = output_file.stat().st_size / (1024 * 1024)

    print(f"Created: {actual_mib:.2f} MiB")
    print()

print("All synthetic datasets created.")
