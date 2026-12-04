import pandas as pd

df = pd.read_csv("data/complaints.csv")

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
df.to_csv("data/cleaned_complaints.csv", index=False)

print("Data cleaning completed!")
print("Cleaned dataset shape:", df.shape)
print(df["category"].value_counts())
