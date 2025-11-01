"""
Convert CSV files from URLs folder to the expected format for URL validation.
"""

import pandas as pd
import os
from pathlib import Path

def convert_csv_for_validation(input_file: str, output_file: str):
    """
    Convert CSV file to expected format for URL validation.

    Args:
        input_file: Path to input CSV file
        output_file: Path to output CSV file
    """
    # Read the CSV
    df = pd.read_csv(input_file)

    # Check the format
    columns = df.columns.tolist()
    print(f"Input CSV columns: {columns}")
    print(f"Input CSV shape: {df.shape}")

    if 'Category' in columns and 'Domain' in columns:
        # Convert from: Category, Domain, Description
        # To: url, business_name, category
        converted_df = pd.DataFrame({
            'url': df['Domain'],
            'business_name': df['Domain'].str.replace('.', ' ').str.title(),  # Simple conversion
            'category': df['Category']
        })
    elif 'url' in columns and 'business_name' in columns and 'category' in columns:
        # Already in correct format
        converted_df = df
        print("CSV already in correct format")
    else:
        raise ValueError(f"Unexpected CSV format. Columns: {columns}")

    # Save the converted CSV
    converted_df.to_csv(output_file, index=False)
    print(f"Converted CSV saved to: {output_file}")
    print(f"Output CSV shape: {converted_df.shape}")

    # Show sample
    print("\nSample of converted data:")
    print(converted_df.head())

    return converted_df

if __name__ == "__main__":
    # Convert the first CSV file
    input_file = "URLs/1000_scrapeable_domains_by_category.csv"
    output_file = "data/input/converted_1000_domains.csv"

    # Create output directory if it doesn't exist
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    print(f"Converting {input_file}...")
    convert_csv_for_validation(input_file, output_file)



