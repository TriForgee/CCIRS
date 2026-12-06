from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"

df = pd.read_csv(DATA_DIR / "complaints.csv")

# Normalize text and whitespace for consistent model input
df["complaint_text"] = (
    df["complaint_text"]
    .str.lower()
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)
df["category"] = df["category"].str.replace(r"\s+", " ", regex=True).str.strip()

# Remove rows with missing values
df = df.dropna(subset=["complaint_text", "category"])

# Remove duplicate complaints
df = df.drop_duplicates()

# Save the cleaned dataset
df.to_csv(DATA_DIR / "cleaned_complaints.csv", index=False)

print("Data cleaning completed!")
print("Cleaned dataset shape:", df.shape)
print(df["category"].value_counts())
