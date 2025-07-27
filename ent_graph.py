import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import entropy

# 1) Load matrix and cast to float16
c = 'mmm/layers.3.feed_forward.w2.weight.tsv'
df = pd.read_csv(c, sep='\t', header=None)
M = (df.values[:2048, :2048].astype(int) / 10000.0).astype(np.float16)

# 2) Block sizes to evaluate
block_sizes = [512, 256, 128, 64, 32, 16]
ranges = []

for block in block_sizes:
    n = M.shape[0] // block
    subs = [
        M[i*block:(i+1)*block, j*block:(j+1)*block]
        for i in range(n) for j in range(n)
    ]

    entropies = []
    for sub in subs:
        flat = sub.flatten()
        # symbol-based probabilities
        symbols, counts = np.unique(flat, return_counts=True)
        p = counts / counts.sum()
        entropies.append(entropy(p, base=2))

    ranges.append(max(entropies) - min(entropies))

# 3) Plot
plt.figure(figsize=(8, 5))
plt.plot(block_sizes, ranges, marker='o', linestyle='-')
plt.xlabel('Block Size')
plt.ylabel('Entropy Range (max − min)')
plt.title(f'Symbol-Based Entropy Range vs Block Size for {c}')
plt.xticks(block_sizes)
plt.grid(True)
plt.tight_layout()
plt.savefig('symbol_entropy_range.png', dpi=300)
plt.show()

print("Saved plot → symbol_entropy_range.png")
