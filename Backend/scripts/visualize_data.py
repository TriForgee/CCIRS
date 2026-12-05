
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt

# Load the cleaned complaint dataset
BACKEND_DIR = Path(__file__).resolve().parent.parent
df = pd.read_csv(BACKEND_DIR / "data" / "cleaned_complaints.csv")

# Count complaints in each category
category_counts = df["category"].value_counts()

# Create a bar chart
category_counts.plot(kind="bar")

# Add chart labels and title
plt.title("Complaint Distribution by Category")
plt.xlabel("Complaint Category")
plt.ylabel("Number of Complaints")

# Adjust layout and display chart
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()
