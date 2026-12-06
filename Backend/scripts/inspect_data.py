from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BACKEND_DIR / "data" / "complaints.csv"

df = pd.read_csv(DATA_FILE)

print(df.head())
print(df.shape)
print(df.info())
print(df["category"].value_counts())