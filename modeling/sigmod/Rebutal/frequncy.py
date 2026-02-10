# import pandas as pd
# import matplotlib.pyplot as plt
#
# # Load the CSV again
# df = pd.read_csv('/home/jamalids/Downloads/all1.csv')
#
# # Count frequency of each configuration
# freq = df['ConvertedClusterConfig'].value_counts()
#
# # Plot bar chart (top 15 to keep it readable)
# top_k = 15
# freq_top = freq.head(top_k)
#
# plt.figure(figsize=(10, 6))
# plt.barh(freq_top.index, freq_top.values)
# plt.xlabel("Frequency")
# plt.title(f"Top {top_k} Most Frequent Cluster Configurations")
# plt.gca().invert_yaxis()  # Highest at top
# plt.tight_layout()
# plt.savefig('/home/jamalids/Downloads/frequncy1.jpg')
# # Count frequency of each configuration
#
#
# # Create a tall figure to display all frequencies
# plt.figure(figsize=(12, len(freq) * 0.35))  # auto-scale height
# plt.barh(freq.index, freq.values)
# plt.xlabel("Frequency")
# plt.title("Frequency of ALL Cluster Configurations")
# plt.gca().invert_yaxis()
# plt.tight_layout()
# plt.savefig('/home/jamalids/Downloads/all1.jpg')

import pandas as pd
import matplotlib.pyplot as plt

# Load the CSV
df = pd.read_csv('//home/jamalids/Documents/Sep 6/all1.csv')

# --- Split into float32 and float64 datasets ---------------------------
# Here I just check if the dataset name contains 'f32' or 'f64'
df_f32 = df[df['Dataset'].str.contains('f32', na=False)]
df_f64 = df[df['Dataset'].str.contains('f64', na=False)]

# Count frequency of each configuration
freq_f32 = df_f32['ConvertedClusterConfig'].value_counts()
freq_f64 = df_f64['ConvertedClusterConfig'].value_counts()

# --- Plot: two subplots side-by-side ----------------------------------
# height proportional to max number of configs so labels are readable
height = max(len(freq_f32), len(freq_f64)) * 0.35
fig, axes = plt.subplots(1, 2, figsize=(16, height), sharex=False)

# Float32 subplot
axes[0].barh(freq_f32.index, freq_f32.values)
axes[0].set_title('Float32 configurations')
axes[0].set_xlabel('Frequency')
axes[0].invert_yaxis()  # highest at top

# Float64 subplot
axes[1].barh(freq_f64.index, freq_f64.values)
axes[1].set_title('Float64 configurations')
axes[1].set_xlabel('Frequency')
axes[1].invert_yaxis()

plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/all_freq_f32_f64.png', dpi=300)
###################################################################################
import pandas as pd
import matplotlib.pyplot as plt

# Load CSV
df = pd.read_csv('/home/jamalids/Documents/Sep 6/all1.csv')

# Split into f32 and f64 based on Dataset name
df_f32 = df[df['Dataset'].str.contains('f32', na=False)]
df_f64 = df[df['Dataset'].str.contains('f64', na=False)]

# Frequency of each configuration
freq_f32 = df_f32['ConvertedClusterConfig'].value_counts()
freq_f64 = df_f64['ConvertedClusterConfig'].value_counts()

# --- One figure, two subplots: top=f32, bottom=f64 -----------------
# Height scales with number of configs to keep labels readable
height = (len(freq_f32) + len(freq_f64)) * 0.25
fig, axes = plt.subplots(2, 1, figsize=(12, max(height, 6)), sharex=False)

# 1) Float32 (first / top)
axes[0].barh(freq_f32.index, freq_f32.values)
axes[0].set_title('Float32 configurations')
axes[0].set_xlabel('Frequency')
axes[0].invert_yaxis()      # highest at top

# 2) Float64 (second / bottom)
axes[1].barh(freq_f64.index, freq_f64.values)
axes[1].set_title('Float64 configurations')
axes[1].set_xlabel('Frequency')
axes[1].invert_yaxis()

plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/freq_f32_f64_stacked.png', dpi=300)
# plt.show()   # use this instead of savefig if you just want to see it
import pandas as pd
import matplotlib.pyplot as plt

# Load your data (all datasets mixed: f32 + f64)
df = pd.read_csv('/home/jamalids/Documents/Sep 6/all1.csv')

# Count frequency of each configuration over ALL datasets
freq = df['ConvertedClusterConfig'].value_counts()

# ---- ONE PIE CHART FOR ALL CONFIGURATIONS -----------------------
plt.figure(figsize=(8, 8))
plt.pie(
    freq.values,
    labels=freq.index,
    autopct='%1.1f%%',
    startangle=90
)
plt.title('Cluster Configuration Frequencies (all datasets, f32 + f64)')
plt.axis('equal')   # make it a circle
plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/freq_all_pie.png', dpi=300)
# plt.show()  # use this instead of savefig if you just want to view it
##########################################
import pandas as pd
import matplotlib.pyplot as plt

# Load your data
df = pd.read_csv('/home/jamalids/Documents/Sep 6/all1.csv')

# Frequency of each configuration over ALL datasets
freq = df['ConvertedClusterConfig'].value_counts()

# Short labels: Config 1, Config 2, ...
short_labels = [f"Cluster {i+1}" for i in range(len(freq))]
full_configs = list(freq.index)
sizes = freq.values

plt.figure(figsize=(10, 8))

# Pie chart with short labels on slices
wedges, texts, autotexts = plt.pie(
    sizes,
    labels=short_labels,
    autopct='%1.1f%%',
    startangle=90
)
plt.title('Cluster Configuration Frequencies (all datasets, f32 + f64)')
plt.axis('equal')

# Legend: map Config i -> actual configuration string
legend_labels = [f"{short_labels[i]}: {full_configs[i]}" for i in range(len(freq))]
plt.legend(
    wedges,
    legend_labels,
    title="Configurations",
    loc="center left",
    bbox_to_anchor=(1.05, 0.5),
    fontsize=8
)

plt.tight_layout()
plt.savefig('/home/jamalids/Downloads/freq_all_pie_with_configs.png', dpi=300)
# plt.show()
