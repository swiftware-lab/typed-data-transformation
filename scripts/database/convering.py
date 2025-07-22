#
#
# import pandas as pd
# import numpy as np
# import os
# from pathlib import Path
#
# # Input/output directories
# input_dir = '/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/32'
# output_data_dir = '/home/jamalids/Documents/dataalp'
# config_records = []
#
# # Ensure output directory exists
# os.makedirs(output_data_dir, exist_ok=True)
#
# # Process all .tsv files
# for file in Path(input_dir).glob('*.tsv'):
#     dataset_name = file.stem  # Extract filename without extension
#     print(f"Processing {dataset_name}...")
#
#     # Load TSV and select the second column as float32
#     ts_data = pd.read_csv(file, delimiter='\t', header=None)
#     column_data = ts_data.iloc[:, 1].astype(np.float32)
#
#     # Save binary file
#     bin_filename = f"{dataset_name}.bin.f32"
#     bin_file_path = os.path.join(output_data_dir, bin_filename)
#     column_data.to_numpy().astype(np.float32).tofile(bin_file_path)
#
#     # Add config entry
#     config_records.append({
#         'id': len(config_records),
#         'column_name': dataset_name,
#         'data_type': 'float',
#         'path': os.path.abspath(bin_file_path),
#         'file_type': 'binary'
#     })
#
# # Create config DataFrame
# df_config = pd.DataFrame(config_records)
#
# # Save config CSV
# config_path = os.path.join(output_data_dir, 'config.csv')
# df_config.to_csv(config_path, index=False)
#
# print(f"Config file saved at: {config_path}")
import pandas as pd
import numpy as np
import os
from pathlib import Path

# Input/output directories
input_dir = '/home/jamalids/Documents/2D/data1/Fcbench/Fcbench-dataset/64/fpzip'
output_data_dir = '/home/jamalids/Documents/dataalp'
config_records = []

# Ensure output directory exists
os.makedirs(output_data_dir, exist_ok=True)

# Process all .tsv files
for file in Path(input_dir).glob('*.tsv'):
    dataset_name = file.stem  # Extract filename without extension
    print(f"Processing {dataset_name}...")

    # Load TSV and select the second column as float64
    ts_data = pd.read_csv(file, delimiter='\t', header=None)
    column_data = ts_data.iloc[:, 1].astype(np.float64)

    # Save binary file as .bin.f64
    bin_filename = f"{dataset_name}.bin.f64"
    bin_file_path = os.path.join(output_data_dir, bin_filename)
    column_data.to_numpy().astype(np.float64).tofile(bin_file_path)

    # Add config entry
    config_records.append({
        'id': len(config_records),
        'column_name': dataset_name,
        'data_type': 'double',
        'path': os.path.abspath(bin_file_path),
        'file_type': 'binary'
    })

# Create config DataFrame
df_config = pd.DataFrame(config_records)

# Save config CSV
config_path = os.path.join(output_data_dir, 'config.csv')
df_config.to_csv(config_path, index=False)

print(f"Config file saved at: {config_path}")
