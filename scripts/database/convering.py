#
# import pandas as pd
# import numpy as np
# import os
# from pathlib import Path
#
# # Input/output directories
# input_dir = '/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/datasets_rowgroup'
# output_data_dir = '/home/jamalids/Documents/dataalp'
# config_records = []
#
# # Ensure output directory exists
# os.makedirs(output_data_dir, exist_ok=True)
#
# # Process all .tsv files
# for file in Path(input_dir).glob('*.csv'):
#     dataset_name = file.stem  # Extract filename without extension
#     print(f"Processing {dataset_name}...")
#
#     # Load TSV and select the second column as float64
#     ts_data = pd.read_csv(file, delimiter='\t', header=None)
#     column_data = ts_data.astype(np.float64)
#
#     # Save binary file as .bin.f64
#     bin_filename = f"{dataset_name}.bin.f64"
#     bin_file_path = os.path.join(output_data_dir, bin_filename)
#     column_data.to_numpy().astype(np.float64).tofile(bin_file_path)
#
#     # Add config entry
#     config_records.append({
#         'id': len(config_records),
#         'column_name': dataset_name,
#         'data_type': 'double',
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
# import pandas as pd
# import numpy as np
# import os
# from pathlib import Path
#
# input_dir = '/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/datasets_rowgroup'
# output_data_dir = '/home/jamalids/Documents/dataalp'
# config_records = []
#
# os.makedirs(output_data_dir, exist_ok=True)
#
# # Process all .csv files
# for file in Path(input_dir).glob('*.csv'):
#     dataset_name = file.stem
#     print(f"Processing {dataset_name}...")
#
#     # Read raw file
#     df = pd.read_csv(file, delimiter='\t', header=None, dtype=str)
#
#     # Extract valid floats from all cells
#     for col in df.columns:
#         df[col] = df[col].str.extract(r'([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)')[0]
#
#     # Convert to float64 and drop any rows with NaNs (optional: dropna())
#     clean_data = df.apply(pd.to_numeric, errors='coerce')
#     clean_data = clean_data.dropna().astype(np.float64)
#
#     # Save to binary file
#     bin_filename = f"{dataset_name}.bin.f64"
#     bin_file_path = os.path.join(output_data_dir, bin_filename)
#     clean_data.to_numpy().astype(np.float64).tofile(bin_file_path)
#
#     # Record config
#     config_records.append({
#         'id': len(config_records),
#         'column_name': dataset_name,
#         'data_type': 'double',
#         'path': os.path.abspath(bin_file_path),
#         'file_type': 'binary'
#     })
#
# # Save config.csv
# df_config = pd.DataFrame(config_records)
# config_path = os.path.join(output_data_dir, 'config.csv')
# df_config.to_csv(config_path, index=False)
# print(f"✅ Config saved to: {config_path}")
import os
import pandas as pd
from pathlib import Path

# Input: folder containing existing .bin files
input_bin_dir = '/home/jamalids/Documents/dataalp'  # Change if needed
config_records = []

# Scan for .bin or .bin.f64 files
for idx, bin_file in enumerate(Path(input_bin_dir).glob('*.bin*')):
    dataset_name = bin_file.stem.split('.')[0]  # Remove .bin or .bin.f64
    config_records.append({
        'id': idx,
        'column_name': dataset_name,
        'data_type': 'double',  # or 'float' if files are float32
        'path': str(bin_file.resolve()),
        'file_type': 'binary'
    })

# Save config.csv
config_path = os.path.join(input_bin_dir, 'config.csv')
pd.DataFrame(config_records).to_csv(config_path, index=False)

print(f"✅ Config file created at: {config_path}")
