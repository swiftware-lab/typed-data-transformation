# import pandas as pd
# from io import StringIO
#
# # ---------- Define first ----------
# def standardize_name(name):
#     return str(name).lower().strip().replace("__f", "").replace("_f", "").replace("_", "-").replace("/", "-")
#
# # ---------- Then load and apply ----------
# uploaded_path = "/home/jamalids/Documents/max_gapstat_all_features.csv"
# uploaded_df = pd.read_csv(uploaded_path)
# uploaded_df['StandardName'] = uploaded_df['Dataset'].apply(standardize_name)
#
# fpzip_path = "/home/jamalids/Documents/fpzip_astro.csv"
# fpzip_df = pd.read_csv(fpzip_path)
# fpzip_df.rename(columns={"Dataset": "DatasetName", "FPZIP_Ratio": "FPZIP"}, inplace=True)
# fpzip_df['StandardName'] = fpzip_df['DatasetName'].apply(standardize_name)
#
#
# # Float compression table
# data = """
# Dataset,Gor,Ch,Ch128,Patas,PDE,Elf,Alp,LWC+Alp,Zstd
# Air-Pressure,24.48,22.95,19.24,27.87,30.2277,14.250052896863126,16.43,64.0,9.39
# Basel-Temp,60.47,54.12,31.14,36.41,39.3405,36.8469970703125,30.72,64.0,18.44
# Basel-Wind,62.2,54.73,38.35,48.86,35.0561,36.71810709635417,29.81,64.0,14.66
# Bird-Mig,47.82,42.06,26.43,36.08,35.2224,22.779698988970587,20.14,64.0,21.02
# Btc-Price,54.67,48.07,44.96,56.8,44.0952,36.4169921875,26.37,64.0,42.08
# City-Temp,58.82,46.25,22.96,24.16,31.4961,17.950003235702326,10.74,64.0,16.77
# Dew-Temp,54.86,51.81,32.63,39.01,29.5099,20.85453337786079,13.4,64.0,25.07
# Bio-Temp,50.69,46.34,18.86,22.88,23.3673,16.658233533273773,10.75,64.0,17.46
# PM10-dust,27.5,24.44,13.66,19.9,12.9093,10.38255027488426,8.56,64.0,7.78
# Stocks-DE,46.18,42.89,13.63,20.77,27.7995,14.411698357509284,11.01,64.0,10.54
# Stocks-UK,34.75,31.33,16.76,21.49,26.3537,12.048086146588751,12.59,64.0,10.28
# Stocks-USA,37.2,34.98,12.19,19.21,26.1213,12.196386975772784,7.9,64.0,8.56
# Wind-dir,58.14,53.89,27.8,28.14,31.5006,25.61865170272013,15.89,64.0,25.53
# Arade/4,58.0,55.56,48.95,59.1,33.6725,34.58406355574324,24.94,64.0,33.9
# Blockchain,62.89,58.29,53.19,62.58,39.1187,41.261119791666665,36.49,64.0,43.97
# CMS/1,37.23,34.77,28.14,36.78,40.717,27.711062611976292,35.65,64.0,26.56
# CMS/25,64.35,59.53,57.2,70.09,63.9107,51.33728778338617,41.11,64.0,58.27
# CMS/9,16.01,18.71,25.65,25.97,9.7,14.790311574042171,11.67,64.0,14.73
# Food-prices,38.31,27.98,24.64,28.29,25.4469,17.308489362200298,23.65,64.0,18.32
# Gov/10,57.45,45.75,34.15,35.84,35.5563,30.466164734024897,30.99,64.0,28.09
# Gov/26,2.37,2.34,9.26,16.21,0.864203,3.1587112541019366,0.41,64.0,0.23
# Gov/30,10.22,8.86,12.92,19.28,8.2306,7.167372230285761,7.48,64.0,4.48
# Gov/31,5.61,5.0,10.43,17.07,2.82752,4.502273050264937,3.05,64.0,1.63
# Gov/40,2.71,2.63,9.41,16.34,1.18695,3.342303183003062,0.83,64.0,0.46
# Medicare/1,45.49,42.72,32.32,39.91,42.7979,31.86617809829796,39.35,64.0,31.18
# Medicare/9,16.97,19.08,26.02,26.27,10.2,15.029428662486218,12.26,64.0,15.03
# NYC/29,30.56,29.57,28.71,38.78,64.0004,32.04320823336708,40.38,64.0,27.5
# POI-lat,65.95,57.7,57.49,71.72,69.2503,61.53370555932971,55.74,64.0,59.34
# POI-lon,66.1,63.36,63.19,75.88,69.2462,67.78486611186594,56.56,64.0,60.98
# SD-bench,50.7,45.29,18.78,22.8,30.6101,20.410400390625,16.21,64.0,11.34
# """
# float_df = pd.read_csv(StringIO(data))
#
# # Standardize function
#
# uploaded_df['StandardName'] = uploaded_df['Dataset'].apply(standardize_name)
# float_df['StandardName'] = float_df['Dataset'].apply(standardize_name)
# fpzip_df['StandardName'] = fpzip_df['DatasetName'].apply(standardize_name)
#
# # Manual mapping
# manual_map = {
#     "neon-air-pressure": "air-pressure",
#     "neon-dew-point-temp": "dew-temp",
#     "neon-pm10-dust": "pm10-dust",
#     "neon-wind-dir": "wind-dir",
#     "neon-bio-temp-c": "bio-temp",
#     "bitcoin": "btc-price",
#     "bitcoin-transactions": "blockchain",
#     "bird-migration": "bird-mig",
#     "city-temperature": "city-temp",
#     "stocks-usa-c": "stocks-usa",
#     "cms1": "cms-1",
#     "cms9": "cms-9",
#     "cms25": "cms-25",
#     "gov10": "gov-10",
#     "gov26": "gov-26",
#     "gov30": "gov-30",
#     "gov31": "gov-31",
#     "gov40": "gov-40",
#     "medicare1": "medicare-1",
#     "medicare9": "medicare-9",
#     "nyc29": "nyc-29",
#     "poi-lat": "poi-lat",
#     "poi-lon": "poi-lon",
#     "ssd-hdd-benchmarks": "sd-bench",
#     "food-prices": "food-prices",
#     "arade4": "arade-4"
# }
# uploaded_df['MappedName'] = uploaded_df['StandardName'].apply(lambda x: manual_map.get(x.replace('_tw', ''), x.replace('-tw', '')))
#
# # Merge all
# merged_df = pd.merge(uploaded_df, float_df.rename(columns={"StandardName": "FloatStandardName"}),
#                      left_on='MappedName', right_on='FloatStandardName', how='inner')
#
# merged_df = pd.merge(merged_df, fpzip_df[['StandardName', 'FPZIP']], on='StandardName', how='left')
#
# # Compute compression ratios
# compression_cols = ["Gor", "Ch", "Ch128", "Patas", "PDE", "Elf", "Alp", "LWC+Alp", "Zstd", "FPZIP"]
# for col in compression_cols:
#     merged_df[f"Ratio_{col}"] = 64.0 / merged_df[col]
#
# # Save result
# output_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip33.csv"
# merged_df.to_csv(output_path, index=False)
import pandas as pd
from io import StringIO

# ---------- Step 1: Load and Standardize ----------
def standardize_name(name):
    return str(name).lower().strip().replace("__f", "").replace("_f", "").replace("_", "-").replace("/", "-")

# Load main dataset (max_gapstat_all_features.csv)
#uploaded_path = "/home/jamalids/Documents/max_gapstat_all_features.csv"
uploaded_path = "/home/jamalids/Documents/max_decomposed_ratio.csv"

uploaded_df = pd.read_csv(uploaded_path)
uploaded_df['StandardName'] = uploaded_df['Dataset'].apply(standardize_name)

# Load FPZIP results
fpzip_path = "/home/jamalids/Documents/fpzip_astro.csv"
fpzip_df = pd.read_csv(fpzip_path)
fpzip_df.rename(columns={"Dataset": "DatasetName", "FPZIP_Ratio": "FPZIP"}, inplace=True)

fpzip_df['StandardName'] = fpzip_df['DatasetName'].apply(standardize_name)


# ---------- Step 2: Float compression benchmark table ----------
data = """Dataset,Gor,Ch,Ch128,Patas,PDE,Elf,Alp,LWC+Alp,Zstd
Air-Pressure,24.48,22.95,19.24,27.87,30.2277,14.250052896863126,16.43,64.0,9.39
Basel-Temp,60.47,54.12,31.14,36.41,39.3405,36.8469970703125,30.72,64.0,18.44
Basel-Wind,62.2,54.73,38.35,48.86,35.0561,36.71810709635417,29.81,64.0,14.66
Bird-Mig,47.82,42.06,26.43,36.08,35.2224,22.779698988970587,20.14,64.0,21.02
Btc-Price,54.67,48.07,44.96,56.8,44.0952,36.4169921875,26.37,64.0,42.08
City-Temp,58.82,46.25,22.96,24.16,31.4961,17.950003235702326,10.74,64.0,16.77
Dew-Temp,54.86,51.81,32.63,39.01,29.5099,20.85453337786079,13.4,64.0,25.07
Bio-Temp,50.69,46.34,18.86,22.88,23.3673,16.658233533273773,10.75,64.0,17.46
PM10-dust,27.5,24.44,13.66,19.9,12.9093,10.38255027488426,8.56,64.0,7.78
Stocks-DE,46.18,42.89,13.63,20.77,27.7995,14.411698357509284,11.01,64.0,10.54
Stocks-UK,34.75,31.33,16.76,21.49,26.3537,12.048086146588751,12.59,64.0,10.28
Stocks-USA,37.2,34.98,12.19,19.21,26.1213,12.196386975772784,7.9,64.0,8.56
Wind-dir,58.14,53.89,27.8,28.14,31.5006,25.61865170272013,15.89,64.0,25.53
Arade/4,58.0,55.56,48.95,59.1,33.6725,34.58406355574324,24.94,64.0,33.9
Blockchain,62.89,58.29,53.19,62.58,39.1187,41.261119791666665,36.49,64.0,43.97
CMS/1,37.23,34.77,28.14,36.78,40.717,27.711062611976292,35.65,64.0,26.56
CMS/25,64.35,59.53,57.2,70.09,63.9107,51.33728778338617,41.11,64.0,58.27
CMS/9,16.01,18.71,25.65,25.97,9.7,14.790311574042171,11.67,64.0,14.73
Food-prices,38.31,27.98,24.64,28.29,25.4469,17.308489362200298,23.65,64.0,18.32
Gov/10,57.45,45.75,34.15,35.84,35.5563,30.466164734024897,30.99,64.0,28.09
Gov/26,2.37,2.34,9.26,16.21,0.864203,3.1587112541019366,0.41,64.0,0.23
Gov/30,10.22,8.86,12.92,19.28,8.2306,7.167372230285761,7.48,64.0,4.48
Gov/31,5.61,5.0,10.43,17.07,2.82752,4.502273050264937,3.05,64.0,1.63
Gov/40,2.71,2.63,9.41,16.34,1.18695,3.342303183003062,0.83,64.0,0.46
Medicare/1,45.49,42.72,32.32,39.91,42.7979,31.86617809829796,39.35,64.0,31.18
Medicare/9,16.97,19.08,26.02,26.27,10.2,15.029428662486218,12.26,64.0,15.03
NYC/29,30.56,29.57,28.71,38.78,64.0004,32.04320823336708,40.38,64.0,27.5
POI-lat,65.95,57.7,57.49,71.72,69.2503,61.53370555932971,55.74,64.0,59.34
POI-lon,66.1,63.36,63.19,75.88,69.2462,67.78486611186594,56.56,64.0,60.98
SD-bench,50.7,45.29,18.78,22.8,30.6101,20.410400390625,16.21,64.0,11.34
"""
float_df = pd.read_csv(StringIO(data))
float_df['StandardName'] = float_df['Dataset'].apply(standardize_name)

# ---------- Step 3: Manual Mapping ----------
manual_map = {
    "neon-air-pressure": "air-pressure",
    "neon-dew-point-temp": "dew-temp",
    "neon-pm10-dust": "pm10-dust",
    "neon-wind-dir": "wind-dir",
    "neon-bio-temp-c": "bio-temp",
    "bitcoin": "btc-price",
    "bitcoin-transactions": "blockchain",
    "bird-migration": "bird-mig",
    "city-temperature": "city-temp",
    "stocks-usa-c": "stocks-usa",
    "cms1": "cms-1",
    "cms9": "cms-9",
    "cms25": "cms-25",
    "gov10": "gov-10",
    "gov26": "gov-26",
    "gov30": "gov-30",
    "gov31": "gov-31",
    "gov40": "gov-40",
    "medicare1": "medicare-1",
    "medicare9": "medicare-9",
    "nyc29": "nyc-29",
    "poi-lat": "poi-lat",
    "poi-lon": "poi-lon",
    "ssd-hdd-benchmarks": "sd-bench",
    "food-prices": "food-prices",
    "arade4": "arade-4"
}

uploaded_df['MappedName'] = uploaded_df['StandardName'].apply(lambda x: manual_map.get(x.replace('_tw', ''), x.replace('-tw', '')))
fpzip_df['StandardName'] = fpzip_df['StandardName'].apply(lambda x: manual_map.get(x.replace('_tw', ''), x.replace('-tw', '')))
fpzip_df.to_csv("/home/jamalids/Documents/fpzip1.csv")
# ---------- Step 4: Merge everything ----------
merged_df = pd.merge(uploaded_df, float_df, left_on='MappedName', right_on='StandardName', how='inner')
merged_df.to_csv("/home/jamalids/Downloads/results/merge1.csv")
# Recreate StandardName from uploaded_df if it's missing in merged_df

# Fix column names if needed
if 'Dataset_x' in merged_df.columns:
    merged_df.rename(columns={'Dataset_x': 'Dataset'}, inplace=True)
if 'StandardName' not in merged_df.columns:
    merged_df['StandardName'] = merged_df['Dataset'].apply(standardize_name)

# Now this will work
merged_df = pd.merge(merged_df, fpzip_df[['StandardName', 'FPZIP']], on='StandardName', how='inner')




# ---------- Step 5: Calculate Ratios ----------
compression_cols = ["Gor", "Ch", "Ch128", "Patas", "PDE", "Elf", "Alp", "LWC+Alp", "Zstd", "FPZIP"]
for col in compression_cols:
    merged_df[f"Ratio_{col}"] = 64.0 / merged_df[col]

# ---------- Step 6: Save ----------
output_path = "/home/jamalids/Downloads/results/fully_matched_compression_fpzip_final_entropy.csv"
merged_df.to_csv(output_path, index=False)

print("✅ Final result saved to:", output_path)
