import pandas as pd

# Load the Excel file
df = pd.read_excel('data/matrecomm_synthetic_alerts.xlsx')

# Display basic information about the dataset
print("=" * 80)
print("Dataset Shape:", df.shape)
print("=" * 80)
print("\nColumn Names:")
print(df.columns.tolist())
print("\n" + "=" * 80)
print("First 10 rows:")
print("=" * 80)
print(df.head(10).to_string())
print("\n" + "=" * 80)
print("Data Types:")
print("=" * 80)
print(df.dtypes)
print("\n" + "=" * 80)
print("Sample of data (first 5 rows with all columns):")
print("=" * 80)
pd.set_option('display.max_columns', None)
pd.set_option('display.width', None)
pd.set_option('display.max_colwidth', 50)
print(df.head(5))

