"""
Analyze URL validation results.
"""

import pandas as pd
import os

def analyze_results():
    # Use the current results files
    output_dir = "data/output"
    validated_file = "validated_urls.csv"
    failed_file = "failed_urls.csv"

    file_path = os.path.join(output_dir, validated_file)

    if not os.path.exists(file_path):
        print(f"Validated results file not found: {file_path}")
        return

    print(f"Analyzing results from: {file_path}")

    # Load results
    df = pd.read_csv(file_path)

    print(f"\nVALIDATION RESULTS SUMMARY")
    print("=" * 50)
    print(f"Total validated URLs: {len(df)}")
    print(f"Average confidence score: {df['confidence_score'].mean():.3f}")
    print(f"Median confidence score: {df['confidence_score'].median():.3f}")
    print(f"High confidence (>0.8): {len(df[df['confidence_score'] > 0.8])}/{len(df)} ({len(df[df['confidence_score'] > 0.8])/len(df)*100:.1f}%)")

    print(f"\nTop categories validated:")
    category_counts = df['category'].value_counts()
    for category, count in category_counts.head().items():
        avg_confidence = df[df['category'] == category]['confidence_score'].mean()
        print(f"  {category}: {count} URLs (avg confidence: {avg_confidence:.3f})")

    print(f"\nValidation methods used:")
    method_counts = df['validation_method'].value_counts()
    for method, count in method_counts.items():
        avg_confidence = df[df['validation_method'] == method]['confidence_score'].mean()
        print(f"  {method}: {count} URLs (avg confidence: {avg_confidence:.3f})")

    # Load failed results
    failed_path = os.path.join(output_dir, failed_file)
    if os.path.exists(failed_path):
        failed_df = pd.read_csv(failed_path)

        print(f"\nFAILED URLS SUMMARY")
        print("=" * 30)
        print(f"Total failed URLs: {len(failed_df)}")
        print(f"Most common failure reasons:")
        failure_counts = failed_df['failure_reason'].value_counts()
        for reason, count in failure_counts.head().items():
            print(f"  {reason}: {count} URLs")

if __name__ == "__main__":
    analyze_results()
