
import pandas as pd
import matplotlib.pyplot as plt

# Load the cleaned complaint dataset
df = pd.read_csv("data/cleaned_complaints.csv")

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
