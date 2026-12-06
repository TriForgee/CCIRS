
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

# Load cleaned dataset
BACKEND_DIR = Path(__file__).resolve().parent.parent
df = pd.read_csv(BACKEND_DIR / "data" / "cleaned_complaints.csv")

# Separate input features and target labels
X = df["complaint_text"]
y = df["category"]

# Split data into training and testing sets
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

# Display dataset sizes
print("Total samples:", len(df))
print("Training samples:", len(X_train))
print("Testing samples:", len(X_test))

# Check category distribution
print("\nTraining category distribution:")
print(y_train.value_counts())

print("\nTesting category distribution:")
print(y_test.value_counts())
