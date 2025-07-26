import pandas as pd
import os

# Load the uploaded CSV file
file_path =  "/home/jamalids/Documents/dataalp/clustering_compression_results.csv"
df = pd.read_csv(file_path)

# Select the row with the highest DecomposedRatio_ColOrder for each Dataset
df_max_colorder = df.loc[df.groupby("Dataset")["DecomposedRatio_ColOrder"].idxmax()]

# Save the result to a new CSV file
output_path = "/home/jamalids/Documents/max_decomposed_ratio.csv"
df_max_colorder.to_csv(output_path, index=False)
#
# import pandas as pd
#
# # Path to your original CSV file
# file_path = "/home/jamalids/Documents/dataalp/clustering_compression_results.csv"
#
# # Load the CSV
# df = pd.read_csv(file_path)
#
# # Filter by FeatureScenario == 'All_Features'
# filtered_df = df[df["FeatureScenario"] == "All_Features"]
# # Step 2: Remove rows where DaviesBouldin == -1
# filtered_df = filtered_df[filtered_df["DaviesBouldin"] != -1]
# # For each dataset, get the row with the highest GapStatistic
# #best_rows = filtered_df.loc[filtered_df.groupby("Dataset")["GapStatistic"].idxmax()]
# best_rows = filtered_df.loc[filtered_df.groupby("Dataset")["DaviesBouldin"].idxmin()]
#
#
# # Output path
# output_path = "/home/jamalids/Documents/max_gapstat_all_features_Da.csv"
#
# # Save to CSV
# best_rows.to_csv(output_path, index=False)
#
# print(f"✅ Saved the best rows (All_Features & max GapStatistic) to: {output_path}")
#
