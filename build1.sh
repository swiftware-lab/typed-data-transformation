#!/bin/bash

#SBATCH --cpus-per-task=24
#SBATCH --export=ALL
#SBATCH --job-name="fusion"
#SBATCH --mail-type=begin  # Email when the job starts
#SBATCH --mail-type=end    # Email when the job finishes
#SBATCH --mail-user=jamalids@mcmaster.ca
#SBATCH --nodes=1
#SBATCH --output="fusion.%j.%N.out"
#SBATCH --constraint=rome
#SBATCH --mem=254000M
#SBATCH -t 47:59:00

module load StdEnv/2023
module load gcc/13.3
module load cmake/3.27.7

# Define directories





#DATASET_DIR="/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/64/r1"
#DATASET_DIR="/home/jamalids/Downloads/llama7b-l5"
#DATASET_DIR="/home/jamalids/Downloads/llama7b-l6-l9"
#DATASET_DIR="/home/jamalids/Downloads/llama7b-l2-l4"
#DATASET_DIR="/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32"
DATASET_DIR="/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/final"
#DATASET_DIR="/home/jamalids/Documents/2D/data1/Fcbench/strbrench/dataset"
#DATASET_DIR="home/jamalids/Documents/2D/data1/Fcbench/strbrench/EXASKY-HACC-data-medium-size/1/2"
#DATASET_DIR="/home/jamalids/Downloads/poi/tsv"
#DATASET_DIR="/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/dataset/tsv"
#DATASET_DIR="/home/jamalids/Downloads/hur/1"
RESULTS_DIR="/home/jamalids/Documents/all-dataset-config-newC6"
EXECUTABLE="./build/external_tools/parallel-test"
# CONFIG_FILE — CSV table that defines the clustering.
CONFIG_FILE="/home/jamalids/Documents/corrected_cluster_configs_FINAL1_nwrge_configs_FIXED.csv"

mkdir -p "$RESULTS_DIR"

# Build the program
mkdir -p build
cd build
#/home/jamalids/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake -DCMAKE_BUILD_TYPE=Release   -DCMAKE_CXX_FLAGS="-mavx2 -mfma -O3" -DCMAKE_C_FLAGS="-mavx2 -mfma -O3"  ..
#~/home/jamalids/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake -DCMAKE_BUILD_TYPE=Release ..
#make -j24  # Compile using 24 cores
#/home/jamalids/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake -DCMAKE_BUILD_TYPE=Release   -DCMAKE_CXX_FLAGS="-O3 -march=native -mavx2 -mbmi -mbmi2" -DCMAKE_C_FLAGS="-O3 -march=native -mavx2 -mbmi -mbmi2"  ..
#~/home/jamalids/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake -DCMAKE_BUILD_TYPE=Release ..

/home/jamalids/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS_RELEASE="-O3 -march=native -mavx2 -mbmi -mbmi2 -DNDEBUG" \
  -DCMAKE_C_FLAGS_RELEASE="-O3 -march=native -mavx2 -mbmi -mbmi2 -DNDEBUG" \
  ..
make -j24  # Compile using 24 cores

cd ..
#mkdir -p build
#cd build
## Use a newer standalone CMake binary (adjust path if different)
#~/programs/cmake-3.31.0-rc3-linux-x86_64/bin/cmake -DCMAKE_BUILD_TYPE=Release ..
#make -j24                                    # Compile with 24 threads
#cd ..

# Check if executable was built
if [ ! -f "$EXECUTABLE" ]; then
    echo "Error: Executable not found: $EXECUTABLE"

    exit 1
fi

echo "=====> Starting Dataset Processing <====="

# Process ALL dataset files
for dataset in "$DATASET_DIR"/*; do
    if [ -f "$dataset" ]; then
        dataset_name=$(basename "$dataset")  # Extract dataset filename
        dataset_name="${dataset_name%.*}"  # Remove file extension
        result_file="$RESULTS_DIR/${dataset_name}.csv"  # Save results in CSV format

        echo "Processing dataset: $dataset"
        start_time=$(date +%s.%N)

        "$EXECUTABLE" --dataset "$dataset" --outcsv "$result_file" --threads 16 --bits 64 --method=zlib --config  "$CONFIG_FILE"

        end_time=$(date +%s.%N)
        elapsed_time=$(echo "$end_time - $start_time" | bc)


        echo "Dataset: $dataset" >> "$result_file"
        echo "Processing Time: $elapsed_time sec" >> "$result_file"

        echo "Results saved in: $result_file"

    fi
done

echo "=====> All Datasets Processed Successfully <====="
