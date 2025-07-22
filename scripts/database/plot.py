import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

# Datasets and ALP compression ratios (computed from your data)
datasets = [
    'hst_wfc3_ir_f32', 'ts_gas_f32', 'solar_wind_f32', 'acs_wht_f32', 'tpcds_store_f32',
    'hst_wfc3_uvis_f32', 'hdr_night_f32', 'wave_f32', 'tpcds_catalog_f32', 'tpcds_web_f32',
    'spitzer_irac_f32', 'turbulence_f32', 'g24_78_usb2_f32', 'jw_mirimage_f32', 'hdr_palermo_f32',
    'citytemp_f32', 'rsim_f32'
]

alp_size = [32.84, 21.55, 27.32, 41.13, 31.43, 40.33, 28.37, 28.48, 28.35, 28.24,
            28.14, 27.12, 27.62, 25.44, 33.93, 10.7, 25.44]
original_bits = 32
alp_ratios = [original_bits / s for s in alp_size]

methods = ['Zstd', 'Snappy', 'LZ4', 'Zlib', 'Bzip2', 'nvCOMP', 'ALP']

tdt_data = {
    'Zstd': [2.011, np.nan, 1.708, 1.580, 1.554, np.nan, 3.647, 1.794, 1.460, 1.461,
             1.174, 1.252, np.nan, 1.313, 4.329, 2.987, 1.805],
    'Snappy': [1.867, np.nan, 1.375, 1.437, 1.248, np.nan, 2.855, 1.453, 1.156, 1.156,
               1.104, 1.199, np.nan, 1.287, 3.304, 2.023, 1.638],
    'LZ4': [1.962, np.nan, 1.491, 1.478, 1.370, np.nan, 3.176, 1.358, 1.229, 1.230,
            1.110, 1.209, np.nan, 1.299, 4.000, 2.013, 1.745],
    'Zlib': [2.014, np.nan, 1.811, 1.586, 1.610, np.nan, 3.679, 1.676, 1.440, 1.441,
             1.178, 1.264, np.nan, 1.322, 4.437, 3.117, 1.745],
    'Bzip2': [2.105, np.nan, 1.998, 1.612, 1.800, np.nan, 3.822, 1.421, 1.474, 1.475,
              1.180, 1.285, np.nan, 1.318, 5.647, 3.589, 1.782],
    'nvCOMP': [np.nan, np.nan, 1.290, 1.410, 1.130, np.nan, 2.700, 1.280, 1.110, 1.110,
               1.050, 1.130, np.nan, 1.270, 3.250, 1.600, 1.580]
}

standard_data = {
    'Zstd': [1.773, np.nan, 1.440, 1.369, 1.353, np.nan, 2.842, 1.253, 1.238, 1.238,
             1.076, 1.093, np.nan, 1.148, 3.451, 2.665, 1.483],
    'Snappy': [1.478, np.nan, 1.111, 1.142, 1.155, np.nan, 1.832, 1.000, 1.057, 1.057,
               1.000, 1.000, np.nan, 1.000, 1.947, 1.617, 1.297],
    'LZ4': [1.526, np.nan, 1.343, 1.166, 1.253, np.nan, 2.178, 1.077, 1.113, 1.113,
            0.996, 0.996, np.nan, 0.999, 2.391, 1.974, 1.358],
    'Zlib': [1.761, np.nan, 1.582, 1.362, 1.450, np.nan, 2.716, 1.154, 1.301, 1.301,
             1.074, 1.074, np.nan, 1.145, 3.196, 2.530, 1.451],
    'Bzip2': [1.743, np.nan, 2.021, 1.429, 1.713, np.nan, 3.977, 1.164, 1.520, 1.520,
              1.044, 1.044, np.nan, 1.150, 5.598, 3.882, 1.440],
    'nvCOMP': [np.nan, np.nan, 1.170, 1.160, 1.110, np.nan, 1.400, 1.030, 1.060, 1.060,
               1.000, 1.000, np.nan, 1.000, 1.420, 1.370, 1.310],
    'ALP': alp_ratios
}

# Plotting
x = np.arange(len(datasets))
width = 0.05
offsets = np.linspace(-3*width, 3*width, len(methods))

# Plotting where ALP only appears once (Standard only), while other methods show both TDT and Standard
for method in methods[:-1]:  # Exclude ALP itself for iteration
    plt.figure(figsize=(14,6))

    tdt = tdt_data.get(method, [np.nan]*len(datasets))
    std = standard_data.get(method, [np.nan]*len(datasets))
    alp_std = standard_data['ALP']

    x = np.arange(len(datasets))
    bar_width = 0.25

    plt.bar(x - bar_width, tdt, width=bar_width, label=f'{method} TDT')
    plt.bar(x, std, width=bar_width, label=f'{method} Standard')
    plt.bar(x + bar_width, alp_std, width=bar_width, label='ALP Standard', color='red')

    plt.xticks(x, datasets, rotation=45, ha='right')
    plt.ylabel('Compression Ratio')
    plt.title(f'Compression Ratios: {method} TDT vs Standard vs ALP')
    plt.legend()
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.tight_layout()

    plt.savefig(f"/home/jamalids/Documents/{method}_vs_ALP.png")
    plt.close()
