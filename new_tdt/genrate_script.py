import os
import subprocess
import glob
import math
import stat


def generate_bench_scripts(cpu_bin_path, gpu_bin_path, sdr_root, block_sizes,
                           report_path="reports", tmp_root="tmp_sdr_bench",
                           perform_split=True):
    """
    Generates bash scripts for CPU and GPU benchmarking with a "Round-Robin" execution order.

    - Prioritizes dataset diversity: Compresses the 1st file of every dataset, then the 2nd, etc.
    - Runs both CPU and GPU benchmarks on split files.
    - Separates results into {report_path}_cpu and {report_path}_gpu.
    """

    cpu_bin = os.path.join(os.path.abspath(cpu_bin_path), "tdt_bench")
    gpu_bin = os.path.join(os.path.abspath(gpu_bin_path), "tdt_gpu_bench")
    sdr_root = os.path.abspath(sdr_root)
    tmp_root = os.path.abspath(tmp_root)

    cpu_report_dir = os.path.abspath(f"{report_path}_cpu")
    gpu_report_dir = os.path.abspath(f"{report_path}_gpu")

    os.makedirs(cpu_report_dir, exist_ok=True)
    os.makedirs(gpu_report_dir, exist_ok=True)

    valid_extensions = ('.f32', '.d64', '.u16', '.dat2')
    all_files = [f for f in
                 glob.glob(os.path.join(sdr_root, "**/*"), recursive=True)
                 if os.path.isfile(f) and f.lower().endswith(valid_extensions)]

    # Group files by their parent dataset/directory to enable round-robin
    dataset_groups = {}
    for f in all_files:
        ds_name = os.path.relpath(os.path.dirname(f), sdr_root)
        if ds_name not in dataset_groups:
            dataset_groups[ds_name] = []
        dataset_groups[ds_name].append(f)

    # Sort files within each dataset to ensure consistent ordering
    for ds in dataset_groups:
        dataset_groups[ds].sort()

    cpu_script_lines = ["#!/bin/bash\n", f"mkdir -p {cpu_report_dir}\n"]
    gpu_script_lines = ["#!/bin/bash\n", f"mkdir -p {gpu_report_dir}\n"]

    # Round-Robin Logic: Find the max number of files in any single dataset
    max_files = max(len(files) for files in
                    dataset_groups.values()) if dataset_groups else 0

    for i in range(max_files):
        for ds_name in sorted(dataset_groups.keys()):
            if i >= len(dataset_groups[ds_name]):
                continue

            file_path = dataset_groups[ds_name][i]
            file_name = os.path.basename(file_path)
            name_part, extension = os.path.splitext(file_name)

            # Data Type Logic
            if file_name.endswith(('.f32', '.u16', '.dat2')):
                data_type, streams = "f32", 4
            else:
                data_type, streams = "f64", 8

            file_size_bytes = os.path.getsize(file_path)
            limit_100mb = 100 * 1024 * 1024
            target_inputs = []

            # Splitting Logic
            if file_size_bytes > limit_100mb:
                target_dir = os.path.join(tmp_root, ds_name)
                num_splits = math.ceil(file_size_bytes / limit_100mb)

                for j in range(num_splits):
                    split_name = f"{name_part}_split_{j:02d}{extension}"
                    split_path = os.path.join(target_dir, split_name)

                    if perform_split:
                        os.makedirs(target_dir, exist_ok=True)
                        if not os.path.exists(split_path):
                            print(f"Creating split: {split_name}")
                            subprocess.run([
                                "dd", f"if={file_path}", f"of={split_path}",
                                "bs=100M", "count=1", f"skip={j}"
                            ], check=True, capture_output=True)

                    target_inputs.append((split_path, split_name))
            else:
                target_inputs = [(file_path, file_name)]

            # Command Generation
            for b_size in block_sizes:
                for inp_path, inp_name in target_inputs:
                    inp_name_no_ext = os.path.splitext(inp_name)[0]

                    # CPU Entry
                    cpu_report_file = os.path.join(cpu_report_dir,
                                                   f"{inp_name_no_ext}.csv")
                    cpu_script_lines.append(
                        f"{cpu_bin} -i {inp_path} -b {b_size} -o {cpu_report_file} -c ENUM --data-type {data_type}\n")

                    # GPU Entry
                    gpu_report_file = os.path.join(gpu_report_dir,
                                                   f"{inp_name_no_ext}.csv")
                    gpu_script_lines.append(
                        f"{gpu_bin} -i {inp_path} -b {b_size} -s {streams} -o {gpu_report_file} -c ENUM --data-type {data_type}\n")

    # Finalize Shell Scripts
    for script_name, lines in [("run_cpu_bench.sh", cpu_script_lines),
                               ("run_gpu_bench.sh", gpu_script_lines)]:
        with open(script_name, "w") as f:
            f.writelines(lines)
        st = os.stat(script_name)
        os.chmod(script_name, st.st_mode | stat.S_IEXEC)
        print(f"Generated {script_name} with Round-Robin scheduling.")


if __name__ == "__main__":
    generate_bench_scripts(
        cpu_bin_path="/home/kazem/development/big-data-compression/new_tdt/cmake-build-release/",
        gpu_bin_path="/home/kazem/development/big-data-compression/new_tdt/cmake-build-release/",
        sdr_root="/home/kazem/Downloads/sdr-bench/",
        block_sizes=[64],
        report_path="/home/kazem/development/big-data-compression/new_tdt/bench_results",
        tmp_root="./tmp_sdr_bench",
        perform_split=False  # Set to False once tmp_sdr_bench is populated
    )




