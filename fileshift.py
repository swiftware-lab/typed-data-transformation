import numpy as np
import pandas as pd
import os



def fileshift(folder_path):
    with os.scandir(folder_path) as it:
        for entry in it:
            if entry.is_file() and entry.name.endswith(".tsv"):
                filepath = entry.path
                df = pd.read_csv(filepath, sep='\t', header=None)
                dff = (df / 10000).astype('float32')
                df_floored = np.floor(dff)

                exists1 = np.any(df_floored == 1)
                exists2 = np.any(df_floored == 2)

                if exists1 and exists2:
                    print(f"{filepath} contains both 1 and 2")
                elif not exists1 and not exists2:
                    print(f"{filepath} contains neither 1 nor 2")
                else:
                    print(f"{filepath} contains only one of 1 or 2")


fileshift('weights')