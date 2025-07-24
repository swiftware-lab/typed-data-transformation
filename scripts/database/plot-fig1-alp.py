# import pandas as pd
# import matplotlib.pyplot as plt
# import numpy as np
# import os
# from scipy.stats import entropy
#
# # ---------- Step 1: Load compression ratios ----------
# file_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip.csv"
# df = pd.read_csv(file_path)
#
# # Rename columns for clarity
# rename_map = {
#     'StandardRatio': 'Zstd',
#     'DecomposedRatio_ColOrder': 'TDT-zstd',
#     'Ratio_Gor': 'Gorilla',
#     'Ratio_Ch': 'Chimp',
#     'Ratio_Ch128': 'Chimp128',
#     'Ratio_Patas': 'Patas',
#     'Ratio_PDE': 'PDE',
#     'Ratio_Elf': 'ELF',
#     'Ratio_Alp': 'ALP',
#     'Ratio_Zstd': 'Zstd_alp',
#     'FPZIP': 'FPZIP'
# }
# df = df.rename(columns=rename_map)
#
# # Use dataset name column
# dataset_col = 'Dataset_x' if 'Dataset_x' in df.columns else df.columns[0]
#
# # ---------- Step 2: Compute entropy for each file ----------
# entropy_list = []
# data_dir = "/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/datasets_rowgroup"
# for fname in os.listdir(data_dir):
#     if fname.endswith(".csv"):
#         full_path = os.path.join(data_dir, fname)
#         try:
#             data = pd.read_csv(full_path, header=None)
#             data = data.apply(lambda col: col.map(lambda x: str(x).replace('|', '').strip()))  # Clean pipe chars
#             float_values = data.astype(float).values.flatten()
#             hist, _ = np.histogram(float_values, bins=256, density=True)
#             hist = hist[hist > 0]
#             ent = entropy(hist, base=2)
#             entropy_list.append({"DatasetFile": fname, "Entropy": ent})
#         except Exception as e:
#             print(f"Error reading {fname}: {e}")
#
# # Create DataFrame and add StandardName (used for merging)
# entropy_df = pd.DataFrame(entropy_list)
# entropy_df['StandardName'] = (
#     entropy_df['DatasetFile']
#     .str.replace(".csv", "", regex=False)
#     .str.lower()
#     .str.strip()
#     .str.replace("_", "-", regex=False)
# )
# entropy_df.to_csv('/home/jamalids/Downloads/results/compression_vs_entropy_smoothed.csv')
# # ---------- Step 3: Merge entropy with compression ----------
# df['StandardName'] = df[dataset_col].str.lower().str.replace("_", "-").str.replace("__f", "").str.replace("-f", "").str.strip()
# merged = pd.merge(df, entropy_df[['StandardName', 'Entropy']], on='StandardName', how='left')
#
# # ---------- Step 4: Sort and apply 5-point moving average ----------
# merged = merged.sort_values(by='Entropy')
# for col in ['Zstd', 'TDT-zstd', 'ALP', 'Zstd_alp', 'FPZIP']:
#     merged[f"{col}_smooth"] = merged[col].rolling(window=5, min_periods=1, center=True).mean()
#
# # ---------- Step 5: Plot ----------
# plt.figure(figsize=(18, 9))
# for col in ['Zstd_smooth', 'TDT-zstd_smooth', 'ALP_smooth', 'Zstd_alp_smooth', 'FPZIP_smooth']:
#     if col in merged.columns:
#         plt.plot(merged['Entropy'], merged[col], marker='o', label=col.replace('_smooth', ''))
#
# plt.xlabel("Entropy")
# plt.ylabel("5-Point Moving Avg Compression Ratio")
# plt.title("Smoothed Compression Ratio vs Entropy")
# plt.legend()
# plt.grid(True)
# plt.tight_layout()
#
# # ---------- Step 6: Save plot ----------
# plt.savefig('/home/jamalids/Downloads/results/compression_vs_entropy_smoothed.png')
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os
from scipy.stats import entropy

# ---------- Step 1: Load compression ratios ----------
file_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip.csv"
df = pd.read_csv(file_path)

# Rename columns for clarity
rename_map = {
    'StandardRatio': 'Zstd',
    'DecomposedRatio_ColOrder': 'TDT-zstd',
    'Ratio_Gor': 'Gorilla',
    'Ratio_Ch': 'Chimp',
    'Ratio_Ch128': 'Chimp128',
    'Ratio_Patas': 'Patas',
    'Ratio_PDE': 'PDE',
    'Ratio_Elf': 'ELF',
    'Ratio_Alp': 'ALP',
    'Ratio_Zstd': 'Zstd_alp',
    'FPZIP': 'FPZIP'
}
df = df.rename(columns=rename_map)

# Detect dataset name column
if 'Dataset_x' in df.columns:
    dataset_col = 'Dataset_x'
else:
    dataset_col = df.columns[0]  # fallback

# ---------- Step 2: Compute entropy ----------
data_dir = "/home/jamalids/Downloads/one_rowgroup-20250717T134723Z-1-001/one_rowgroup/datasets_rowgroup"
entropy_records = []

for filename in os.listdir(data_dir):
    if filename.endswith(".csv"):
        file_path = os.path.join(data_dir, filename)
        try:
            data = pd.read_csv(file_path, header=None)
            cleaned_data = data.astype(str).replace({'\|': ''}, regex=True).astype(float)
            float_values = cleaned_data.values.flatten().astype(np.float64)

            hist, _ = np.histogram(float_values, bins=256, density=True)
            hist = hist[hist > 0]
            ent = entropy(hist, base=2)

            standard_name = filename.replace(".csv", "").strip().lower().replace("_", "-")
            entropy_records.append({
                "DatasetFile": filename,
                "StandardName": standard_name,
                "Entropy": ent
            })

        except Exception as e:
            print(f"Error reading {filename}: {e}")

entropy_df = pd.DataFrame(entropy_records)
entropy_df = entropy_df.sort_values(by="Entropy")
entropy_df.to_csv("/home/jamalids/Downloads/results/entropy_float64.csv", index=False)

# ---------- Step 3: Merge ----------
df['StandardName'] = (
    df[dataset_col]
    .astype(str)
    .str.lower()
    .str.replace("_", "-", regex=False)
    .str.replace("__f", "", regex=False)
    .str.replace("-f", "", regex=False)
    .str.strip()
)

merged = pd.merge(df, entropy_df[['StandardName', 'Entropy']], on='StandardName', how='left')

# ---------- Step 4: Smoothing ----------
merged = merged.sort_values(by='Entropy')
for col in ['Zstd', 'TDT-zstd', 'ALP', 'Zstd_alp', 'FPZIP','ELF','Gorilla','Chimp128','Patas']:
    merged[f"{col}_smooth"] = merged[col].rolling(window=5, min_periods=1, center=True).mean()

# ---------- Step 5: Plot ----------
plt.figure(figsize=(18, 9))
#for col in ['Zstd_smooth', 'TDT-zstd_smooth', 'ALP_smooth', 'Zstd_alp_smooth', 'FPZIP_smooth']:
for col in ['Zstd_smooth', 'TDT-zstd_smooth', 'ALP_smooth', 'FPZIP_smooth','ELF_smooth','Gorilla_smooth','Chimp128_smooth','Patas_smooth']:
    if col in merged.columns:
        plt.plot(merged['Entropy'], merged[col], marker='o', label=col.replace('_smooth', ''))

plt.xlabel("Entropy")
plt.ylabel("5-Point Moving Avg Compression Ratio")
plt.title("Smoothed Compression Ratio vs Entropy")
plt.legend()
plt.grid(True)
plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/results/compression_vs_entropy_smoothed1.png')
