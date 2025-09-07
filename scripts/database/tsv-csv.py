import pandas as pd

import os
import pandas as pd


def tsv_to_csv(input_tsv, output_csv):
    # Read TSV
    df = pd.read_csv(input_tsv, sep='\t')

    # Drop first column
    df = df.drop(df.columns[0], axis=1)

    # Drop header row (treat first row as data, so reset index after slicing)
    df = df.iloc[1:].reset_index(drop=True)

    # Write to CSV
    df.to_csv(output_csv, index=False)


def batch_tsv_to_csv(input_folder, output_folder):
    # Make sure output folder exists
    os.makedirs(output_folder, exist_ok=True)

    for file in os.listdir(input_folder):
        if file.endswith(".tsv"):
            input_tsv = os.path.join(input_folder, file)
            output_csv = os.path.join(output_folder, file.replace(".tsv", ".csv"))

            print(f"Converting {file} -> {os.path.basename(output_csv)}")
            tsv_to_csv(input_tsv, output_csv)


# Example usage
input_dir = "//home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/dataset/tsv"
output_dir = "/home/jamalids/Documents/convertedalp_csv"

batch_tsv_to_csv(input_dir, output_dir)

