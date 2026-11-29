import pandas as pd

df = pd.read_csv("data/complaints.csv")

print(df.head())
print(df.shape)
print(df.info())
print(df["category"].value_counts())