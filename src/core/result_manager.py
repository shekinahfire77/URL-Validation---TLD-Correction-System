"""
Results aggregation and export manager for URL validation system.
"""

import asyncio
import pandas as pd
import json
import os
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from datetime import datetime
import aiofiles
from ..config.settings import get_settings
from ..utils.url_parser import URLParser

settings = get_settings()


class ResultManager:
    """
    Manages result aggregation, validation, and export operations.
    """

    def __init__(self, output_dir: Optional[str] = None):
        """
        Initialize result manager.

        Args:
            output_dir: Output directory path
        """
        self.output_dir = Path(output_dir or settings.OUTPUT_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.url_parser = URLParser()

        # Result storage
        self.validated_results = []
        self.failed_results = []
        self.correction_results = []
        self.processing_stats = {}

        # File paths
        self.validated_file = self.output_dir / "validated_urls.csv"
        self.failed_file = self.output_dir / "failed_urls.csv"
        self.corrections_file = self.output_dir / "corrections.csv"
        self.stats_file = self.output_dir / "processing_stats.json"

    async def add_validation_result(self, result: Dict[str, Any]):
        """
        Add a validation result to the appropriate collection.

        Args:
            result: Validation result dictionary
        """
        if result.get('final_status') == 'valid':
            self.validated_results.append(result)
        elif result.get('final_status') == 'corrected':
            self.correction_results.append(result)
        else:
            self.failed_results.append(result)

    async def add_batch_results(self, results: List[Dict[str, Any]]):
        """
        Add multiple validation results.

        Args:
            results: List of validation result dictionaries
        """
        for result in results:
            await self.add_validation_result(result)

    def update_processing_stats(self, stats: Dict[str, Any]):
        """
        Update processing statistics.

        Args:
            stats: Processing statistics dictionary
        """
        self.processing_stats.update(stats)
        self.processing_stats['timestamp'] = datetime.now().isoformat()

    def get_summary_stats(self) -> Dict[str, Any]:
        """
        Generate summary statistics from results.

        Returns:
            Summary statistics dictionary
        """
        total_processed = len(self.validated_results) + len(self.failed_results) + len(self.correction_results)

        return {
            'total_processed': total_processed,
            'valid_urls': len(self.validated_results),
            'corrected_urls': len(self.correction_results),
            'failed_urls': len(self.failed_results),
            'success_rate': (len(self.validated_results) + len(self.correction_results)) / max(1, total_processed),
            'correction_rate': len(self.correction_results) / max(1, total_processed),
            'processing_timestamp': datetime.now().isoformat(),
            'output_files': {
                'validated': str(self.validated_file),
                'corrections': str(self.corrections_file),
                'failed': str(self.failed_file),
                'stats': str(self.stats_file)
            }
        }

    async def export_validated_urls(self) -> str:
        """
        Export validated URLs to CSV.

        Returns:
            Path to exported file
        """
        if not self.validated_results:
            # Create empty file with headers
            df = pd.DataFrame(columns=[
                'original_url', 'business_name', 'category', 'final_url',
                'validation_method', 'confidence_score', 'processed_at'
            ])
        else:
            # Prepare data for DataFrame
            data = []
            for result in self.validated_results:
                row = {
                    'original_url': result.get('original_url', ''),
                    'business_name': result.get('business_name', ''),
                    'category': result.get('category', ''),
                    'final_url': result.get('final_url', ''),
                    'validation_method': result.get('validation_method', ''),
                    'confidence_score': result.get('confidence_score', 1.0),
                    'processed_at': result.get('processed_at', datetime.now().isoformat())
                }
                data.append(row)

            df = pd.DataFrame(data)

        # Export to CSV
        df.to_csv(self.validated_file, index=False)
        return str(self.validated_file)

    async def export_corrections(self) -> str:
        """
        Export URL corrections to CSV.

        Returns:
            Path to exported file
        """
        if not self.correction_results:
            # Create empty file with headers
            df = pd.DataFrame(columns=[
                'original_url', 'business_name', 'category', 'corrected_url',
                'correction_method', 'original_domain', 'corrected_domain',
                'confidence_score', 'processed_at'
            ])
        else:
            # Prepare data for DataFrame
            data = []
            for result in self.correction_results:
                original_domain = self.url_parser.extract_domain(result.get('original_url', ''))
                corrected_domain = self.url_parser.extract_domain(result.get('final_url', ''))

                row = {
                    'original_url': result.get('original_url', ''),
                    'business_name': result.get('business_name', ''),
                    'category': result.get('category', ''),
                    'corrected_url': result.get('final_url', ''),
                    'correction_method': result.get('validation_method', ''),
                    'original_domain': original_domain,
                    'corrected_domain': corrected_domain,
                    'confidence_score': result.get('confidence_score', 0.8),
                    'processed_at': result.get('processed_at', datetime.now().isoformat())
                }
                data.append(row)

            df = pd.DataFrame(data)

        # Export to CSV
        df.to_csv(self.corrections_file, index=False)
        return str(self.corrections_file)

    async def export_failed_urls(self) -> str:
        """
        Export failed URLs to CSV.

        Returns:
            Path to exported file
        """
        if not self.failed_results:
            # Create empty file with headers
            df = pd.DataFrame(columns=[
                'original_url', 'business_name', 'category', 'failure_reason',
                'last_attempted_url', 'validation_stage', 'error_details', 'processed_at'
            ])
        else:
            # Prepare data for DataFrame
            data = []
            for result in self.failed_results:
                row = {
                    'original_url': result.get('original_url', ''),
                    'business_name': result.get('business_name', ''),
                    'category': result.get('category', ''),
                    'failure_reason': result.get('failure_reason', ''),
                    'last_attempted_url': result.get('last_attempted_url', ''),
                    'validation_stage': result.get('validation_stage', ''),
                    'error_details': str(result.get('error_details', '')),
                    'processed_at': result.get('processed_at', datetime.now().isoformat())
                }
                data.append(row)

            df = pd.DataFrame(data)

        # Export to CSV
        df.to_csv(self.failed_file, index=False)
        return str(self.failed_file)

    async def export_processing_stats(self) -> str:
        """
        Export processing statistics to JSON.

        Returns:
            Path to exported file
        """
        stats = {
            'summary': self.get_summary_stats(),
            'processing_details': self.processing_stats,
            'export_timestamp': datetime.now().isoformat()
        }

        async with aiofiles.open(self.stats_file, 'w') as f:
            await f.write(json.dumps(stats, indent=2, default=str))

        return str(self.stats_file)

    async def export_all_results(self) -> Dict[str, str]:
        """
        Export all results to their respective files.

        Returns:
            Dictionary mapping result types to file paths
        """
        tasks = [
            self.export_validated_urls(),
            self.export_corrections(),
            self.export_failed_urls(),
            self.export_processing_stats()
        ]

        results = await asyncio.gather(*tasks)

        return {
            'validated': results[0],
            'corrections': results[1],
            'failed': results[2],
            'stats': results[3]
        }

    def clear_results(self):
        """
        Clear all stored results.
        """
        self.validated_results.clear()
        self.failed_results.clear()
        self.correction_results.clear()
        self.processing_stats.clear()

    async def load_previous_results(self) -> bool:
        """
        Load previous results from output files if they exist.

        Returns:
            True if results were loaded, False otherwise
        """
        try:
            loaded_any = False

            # Load validated results
            if self.validated_file.exists():
                df = pd.read_csv(self.validated_file)
                # Convert back to result format
                for _, row in df.iterrows():
                    result = {
                        'original_url': row.get('original_url', ''),
                        'business_name': row.get('business_name', ''),
                        'category': row.get('category', ''),
                        'final_url': row.get('final_url', ''),
                        'validation_method': row.get('validation_method', ''),
                        'confidence_score': row.get('confidence_score', 1.0),
                        'final_status': 'valid',
                        'processed_at': row.get('processed_at', datetime.now().isoformat())
                    }
                    self.validated_results.append(result)
                loaded_any = True

            # Load correction results
            if self.corrections_file.exists():
                df = pd.read_csv(self.corrections_file)
                for _, row in df.iterrows():
                    result = {
                        'original_url': row.get('original_url', ''),
                        'business_name': row.get('business_name', ''),
                        'category': row.get('category', ''),
                        'final_url': row.get('corrected_url', ''),
                        'validation_method': row.get('correction_method', ''),
                        'confidence_score': row.get('confidence_score', 0.8),
                        'final_status': 'corrected',
                        'processed_at': row.get('processed_at', datetime.now().isoformat())
                    }
                    self.correction_results.append(result)
                loaded_any = True

            return loaded_any

        except Exception as e:
            print(f"Error loading previous results: {e}")
            return False

    def get_result_by_url(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Get result for a specific URL.

        Args:
            url: URL to search for

        Returns:
            Result dictionary or None if not found
        """
        normalized_url = self.url_parser.normalize_url(url)

        # Search in all result collections
        for result in self.validated_results + self.correction_results + self.failed_results:
            if self.url_parser.normalize_url(result.get('original_url', '')) == normalized_url:
                return result

        return None

    def get_results_by_category(self, category: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        Get results grouped by category.

        Args:
            category: Category to filter by

        Returns:
            Dictionary with results grouped by status
        """
        return {
            'valid': [r for r in self.validated_results if r.get('category') == category],
            'corrected': [r for r in self.correction_results if r.get('category') == category],
            'failed': [r for r in self.failed_results if r.get('category') == category]
        }

    async def generate_report(self) -> str:
        """
        Generate a comprehensive HTML report.

        Returns:
            Path to generated report file
        """
        report_file = self.output_dir / "validation_report.html"

        summary_stats = self.get_summary_stats()

        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>URL Validation Report</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                .header {{ background: #f0f0f0; padding: 20px; border-radius: 5px; }}
                .stats {{ display: flex; justify-content: space-around; margin: 20px 0; }}
                .stat-box {{ background: #e8f4f8; padding: 15px; border-radius: 5px; text-align: center; }}
                .table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                .table th, .table td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                .table th {{ background-color: #f2f2f2; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>URL Validation Report</h1>
                <p>Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            </div>

            <div class="stats">
                <div class="stat-box">
                    <h3>Total Processed</h3>
                    <p>{summary_stats['total_processed']}</p>
                </div>
                <div class="stat-box">
                    <h3>Valid URLs</h3>
                    <p>{summary_stats['valid_urls']}</p>
                </div>
                <div class="stat-box">
                    <h3>Corrected URLs</h3>
                    <p>{summary_stats['corrected_urls']}</p>
                </div>
                <div class="stat-box">
                    <h3>Failed URLs</h3>
                    <p>{summary_stats['failed_urls']}</p>
                </div>
            </div>

            <h2>Summary Statistics</h2>
            <ul>
                <li>Success Rate: {summary_stats['success_rate']:.1%}</li>
                <li>Correction Rate: {summary_stats['correction_rate']:.1%}</li>
            </ul>

            <h2>Output Files</h2>
            <ul>
                <li><a href="{summary_stats['output_files']['validated']}">Validated URLs</a></li>
                <li><a href="{summary_stats['output_files']['corrections']}">URL Corrections</a></li>
                <li><a href="{summary_stats['output_files']['failed']}">Failed URLs</a></li>
                <li><a href="{summary_stats['output_files']['stats']}">Processing Statistics</a></li>
            </ul>
        </body>
        </html>
        """

        async with aiofiles.open(report_file, 'w') as f:
            await f.write(html_content)

        return str(report_file)



