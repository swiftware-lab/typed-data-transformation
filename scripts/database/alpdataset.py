import pandas as pd


# --- Step 1: Standardize Dataset names ---
# Load the two CSV files
df1_new = pd.read_csv('/home/jamalids/Downloads/compression_ratios.csv')  # First file
df2_max_cleaned = pd.read_csv('/home/jamalids/Documents/clustering_compression_results.csv')  # Second file

def standardize_name(name):
    return name.upper().replace('-', '_').replace('/', '_')

df1_new['Dataset_Std'] = df1_new['Dataset'].apply(standardize_name)
df2_max_cleaned['Dataset_Std'] = df2_max_cleaned['Dataset'].apply(standardize_name)

# --- Step 2: Perform the inner join on standardized dataset names ---
joined_df = pd.merge(df1_new, df2_max_cleaned, on='Dataset_Std', suffixes=('_df1', '_df2'), how='inner')

# --- Step 3: Save the joined dataframe ---
joined_output_path = '/home/jamalids/Downloads/joined_dataset_standardized.csv'
joined_df.to_csv(joined_output_path, index=False)

# --- Step 4: Report unmatched datasets ---

# Datasets in each dataframe after standardization
df1_datasets = set(df1_new['Dataset_Std'])
df2_datasets = set(df2_max_cleaned['Dataset_Std'])

unmatched_in_df1 = df1_datasets - df2_datasets
unmatched_in_df2 = df2_datasets - df1_datasets

print("Unmatched datasets in df1:", unmatched_in_df1)
print("Unmatched datasets in df2:", unmatched_in_df2)

print(f"Joined dataset saved to: {joined_output_path}")