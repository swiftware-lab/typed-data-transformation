import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ---------- Step 1: Load Dataset ----------
dataset_path = r"C:\Users\jamalids\Downloads\dataset\HPC-64\num_control_f64.tsv"

df = pd.read_csv(dataset_path, delimiter='\t', header=None)
float_data = df.iloc[:, 1:].to_numpy().flatten().astype(np.float32)

print(f"Total float values: {len(float_data)}")


# ---------- Step 2: Extract Mantissa ----------
def extract_mantissa(float_array):
    int_repr = float_array.view(np.uint32)
    mantissa = int_repr & 0x007FFFFF  # Mask last 23 bits
    return mantissa

mantissas = extract_mantissa(float_data)

# ---------- Step 3: Extract Exponent ----------
def extract_exponent(float_array):
    int_repr = float_array.view(np.uint32)
    exponent = (int_repr & 0x7F800000) >> 23  # Extract bits 23-30
    return exponent

exponents = extract_exponent(float_data)


# ---------- Step 4: Mantissa Statistics ----------
print("\nMantissa Statistics:")
print(f"  Min: {mantissas.min()}")
print(f"  Max: {mantissas.max()}")
print(f"  Mean: {mantissas.mean():.2f}")
print(f"  Std Dev: {mantissas.std():.2f}")
print(f"  Unique Values: {len(np.unique(mantissas))}")


# ---------- Step 5: Exponent Statistics ----------
print("\nExponent Statistics:")
print(f"  Min: {exponents.min()}")
print(f"  Max: {exponents.max()}")
print(f"  Mean: {exponents.mean():.2f}")
print(f"  Std Dev: {exponents.std():.2f}")
print(f"  Unique Values: {len(np.unique(exponents))}")


# ---------- Step 6: Plot Mantissa Distribution ----------
plt.figure(figsize=(10,6))
plt.hist(mantissas, bins=100, color='skyblue', edgecolor='black')
plt.title('Mantissa Distribution (Integer Form)')
plt.xlabel('Mantissa (Integer)')
plt.ylabel('Frequency')
plt.grid(True)
plt.tight_layout()
plt.show()


# ---------- Step 7: Plot Exponent Distribution ----------
plt.figure(figsize=(10,6))
plt.hist(exponents, bins=50, color='orange', edgecolor='black')
plt.title('Exponent Distribution')
plt.xlabel('Exponent Value')
plt.ylabel('Frequency')
plt.grid(True)
plt.tight_layout()
plt.show()


# ---------- Step 8: Recommend ALP Path ----------
mantissa_unique_ratio = len(np.unique(mantissas)) / len(mantissas)
exponent_unique_ratio = len(np.unique(exponents)) / len(exponents)

print("\n--- ALP Compression Path Recommendation ---")
if mantissa_unique_ratio < 0.1 and exponents.std() < 5:
    print("Recommendation: Decimal Encoding Path (data resembles fixed-point numbers).")
else:
    print("Recommendation: Front-Bit Encoding Path (data has high variability in mantissa and/or exponent).")
