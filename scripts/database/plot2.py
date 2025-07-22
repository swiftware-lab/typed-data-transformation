import pandas as pd
import matplotlib.pyplot as plt
from io import StringIO

# Load datasets
df_fpzip = pd.read_csv("/home/jamalids/Documents/fpzip-zstd/fpzip_ratios.csv") \
    .rename(columns={'Dataset': 'DatasetName', 'FPZIP_Ratio': 'CompressionRatio'}) \
    .assign(tool='fpzip')

df_zstd = pd.read_csv("/home/jamalids/Documents/fpzip-zstd/zstd.csv")
df_zstd['RunType'] = df_zstd['RunType'].replace({
    "Chunked_Decompose_Parallel": "TDT",
    "Chunk-decompose_Parallel": "TDT",
    "Decompose_Chunk_Parallel": "TDT",
    "Component": "TDT",
    "Whole": "standard",
    "Full": "standard",
    "Chunked_parallel": "standard"
})
df_zstd = df_zstd[df_zstd['RunType'].isin(['standard', 'TDT'])].copy()
df_zstd['tool'] = df_zstd['RunType'].map({'standard': 'zstd', 'TDT': 'TDT+zstd'})
df_zstd = df_zstd[['DatasetName', 'CompressionRatio', 'tool']]

df_alp = pd.read_csv("/home/jamalids/Documents/fpzip-zstd/alp_ratios32.csv") \
    .rename(columns={'Dataset': 'DatasetName', 'ALP_Ratio': 'CompressionRatio'}) \
    .assign(tool='ALP')

meta_csv = """ID,Application,Type,Size,Entropy,Domain
D2,rsim,S,94M,18.50,HPC
D3,turbulence,S,67M,23.73,HPC
D4,wave,S,537M,25.27,HPC
D5,num-brain,D,142M,23.97,HPC
D6,num-control,D,160M,24.14,HPC
D7,astro-pt,D,671M,26.32,HPC
D8,msg-bt,D,266M,23.67,HPC
D9,citytemp,S,12M,9.43,TS
D10,wesad-chest,D,272M,13.85,TS
D11,solar-wind,S,424M,14.06,TS
D12,hdr-night,S,537M,9.03,OBS
D13,hdr-palermo,S,843M,9.34,OBS
D14,hst-wfc3-ir,S,24M,15.04,OBS
D15,hst-wfc3-uvis,S,109M,15.61,OBS
D16,acs-wht,S,225M,20.13,OBS
D17,spitzer-irac,S,165M,20.54,OBS
D18,g24-78-usb,S,1.3G,26.02,OBS
D19,jws-mirimage,S,169M,23.16,OBS
D20,tpcxBB-store,D,790M,16.73,DB
D21,tpcxBB-web,D,987M,17.64,DB
D22,tpcH-order,D,120M,23.40,DB
D23,tpcDS-catalog,S,173M,17.34,DB
D24,tpcDS-store,S,277M,15.17,DB
D25,tpcDS-web,S,86M,17.33,DB
D26,Llama [38],H,48G,4.88,ML
"""
meta = pd.read_csv(StringIO(meta_csv))
meta['suffix'] = meta['Type'].map({'S': 'f32', 'D': 'f64'})
meta = meta.dropna(subset=['suffix'])
meta['DatasetName'] = meta['Application'].str.replace('-', '_') + '_' + meta['suffix']
df_entropy = meta[['DatasetName', 'Entropy']]

# Merge all
df_all = pd.concat([df_fpzip, df_zstd, df_alp], ignore_index=True)
df_all = df_all.merge(df_entropy, on='DatasetName')

# Sort DatasetName by Entropy
entropy_order = df_all[['DatasetName', 'Entropy']].drop_duplicates().sort_values('Entropy')['DatasetName'].tolist()
df_all['DatasetName'] = pd.Categorical(df_all['DatasetName'], categories=entropy_order, ordered=True)
df_all = df_all.sort_values('DatasetName')

# Filter to keep only datasets that exist in df_alp
existing_alp_datasets = df_alp['DatasetName'].unique()
df_all_filtered = df_all[df_all['DatasetName'].isin(existing_alp_datasets)]

# Plot
plt.figure(figsize=(12, 5))
for tool, data in df_all_filtered.groupby('tool'):
    plt.plot(data['DatasetName'], data['CompressionRatio'], marker='o', label=tool)

plt.xticks(rotation=90)
plt.xlabel('DatasetName (existing in ALP)')
plt.ylabel('Compression Ratio')
plt.title('Compression Ratio per Dataset (Existing in ALP)')
plt.legend()
plt.tight_layout()
plt.savefig("/home/jamalids/Documents/32_filtered.png")


