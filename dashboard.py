"""
Performance monitoring dashboard for URL validation system.
Run with: streamlit run dashboard.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import json
from datetime import datetime, timedelta
import asyncio
import logging
from typing import Dict, List, Any

# Import our modules
from src.config.settings import get_settings
from src.core.coordinator import URLValidationCoordinator
from src.core.result_manager import ResultManager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Dashboard:
    """Streamlit dashboard for URL validation performance monitoring."""

    def __init__(self):
        self.config = get_settings()
        self.result_manager = ResultManager(self.config.OUTPUT_DIR)
        self.coordinator = None

    def run(self):
        """Run the dashboard."""
        st.set_page_config(
            page_title="URL Validation Dashboard",
            page_icon="🔍",
            layout="wide",
            initial_sidebar_state="expanded"
        )

        st.title("🔍 URL Validation & TLD Correction System - Dashboard")

        # Sidebar
        self._render_sidebar()

        # Main content
        self._render_main_content()

    def _render_sidebar(self):
        """Render sidebar with controls."""
        st.sidebar.header("Controls")

        # Refresh button
        if st.sidebar.button("🔄 Refresh Data"):
            st.rerun()

        # Configuration display
        st.sidebar.subheader("System Configuration")

        config_items = {
            "DNS Validation": "✅" if self.config.ENABLE_DNS_VALIDATION else "❌",
            "HTTP Validation": "✅" if self.config.ENABLE_HTTP_VALIDATION else "❌",
            "WHOIS Validation": "✅" if self.config.ENABLE_WHOIS_VALIDATION else "❌",
            "Search Validation": "✅" if self.config.ENABLE_SEARCH_VALIDATION else "❌",
            "Smart TLD Prioritization": "✅" if self.config.ENABLE_SMART_TLD_PRIORITIZATION else "❌",
            "Regional DNS": "✅" if self.config.ENABLE_REGIONAL_DNS else "❌",
            "Adaptive Timeouts": "✅" if self.config.ENABLE_ADAPTIVE_TIMEOUTS else "❌",
            "Dynamic Learning": "✅" if self.config.ENABLE_DYNAMIC_LEARNING else "❌",
            "Confidence Scoring": "✅" if self.config.ENABLE_CONFIDENCE_SCORING else "❌",
            "AI Correction": "✅" if self.config.ENABLE_AI_CORRECTION else "❌",
            "Batch Retry": "✅" if self.config.ENABLE_BATCH_RETRY else "❌",
            "Extended TLDs": "✅" if self.config.ENABLE_EXTENDED_TLDS else "❌",
            "Proxy Support": "✅" if self.config.ENABLE_PROXY_SUPPORT else "❌"
        }

        for key, value in config_items.items():
            st.sidebar.text(f"{key}: {value}")

        # Performance metrics
        st.sidebar.subheader("Performance Limits")
        st.sidebar.metric("DNS Concurrent", self.config.DNS_CONCURRENT)
        st.sidebar.metric("HTTP Concurrent", self.config.HTTP_CONCURRENT)
        st.sidebar.metric("WHOIS QPS", self.config.WHOIS_QPS)
        st.sidebar.metric("Search QPM", self.config.SEARCH_QPM)

    def _render_main_content(self):
        """Render main dashboard content."""
        # Load latest results
        results_data = self._load_results_data()

        if not results_data:
            st.info("No validation results found. Run the URL validator first to see metrics.")
            return

        # Key metrics row
        self._render_key_metrics(results_data)

        # Charts row
        col1, col2 = st.columns(2)
        with col1:
            self._render_success_rate_chart(results_data)
        with col2:
            self._render_validation_method_chart(results_data)

        # Detailed analytics
        st.header("📊 Detailed Analytics")
        tab1, tab2, tab3 = st.tabs(["Results Summary", "Performance Trends", "Error Analysis"])

        with tab1:
            self._render_results_summary(results_data)

        with tab2:
            self._render_performance_trends(results_data)

        with tab3:
            self._render_error_analysis(results_data)

        # Recent validations
        st.header("🕒 Recent Validations")
        self._render_recent_validations(results_data)

    def _render_key_metrics(self, results_data: Dict[str, Any]):
        """Render key performance metrics."""
        st.header("📈 Key Metrics")

        # Calculate metrics
        latest_results = results_data.get('results', [])
        if not latest_results:
            return

        total_urls = len(latest_results)
        valid_urls = sum(1 for r in latest_results if r.get('final_status') == 'valid')
        corrected_urls = sum(1 for r in latest_results if r.get('final_status') == 'corrected')
        failed_urls = sum(1 for r in latest_results if r.get('final_status') == 'failed')
        success_rate = (valid_urls + corrected_urls) / total_urls * 100 if total_urls > 0 else 0

        # Metrics row
        col1, col2, col3, col4, col5 = st.columns(5)

        with col1:
            st.metric("Total URLs", f"{total_urls:,}")

        with col2:
            st.metric("Valid URLs", f"{valid_urls:,}", f"{valid_urls/total_urls*100:.1f}%")

        with col3:
            st.metric("Corrected URLs", f"{corrected_urls:,}", f"{corrected_urls/total_urls*100:.1f}%")

        with col4:
            st.metric("Failed URLs", f"{failed_urls:,}", f"{failed_urls/total_urls*100:.1f}%")

        with col5:
            st.metric("Success Rate", f"{success_rate:.1f}%")

    def _render_success_rate_chart(self, results_data: Dict[str, Any]):
        """Render success rate pie chart."""
        st.subheader("Success Rate Distribution")

        latest_results = results_data.get('results', [])
        if not latest_results:
            return

        status_counts = {}
        for result in latest_results:
            status = result.get('final_status', 'unknown')
            status_counts[status] = status_counts.get(status, 0) + 1

        # Create pie chart
        fig = px.pie(
            values=list(status_counts.values()),
            names=list(status_counts.keys()),
            title="URL Validation Results",
            color_discrete_sequence=px.colors.qualitative.Set3
        )
        st.plotly_chart(fig, use_container_width=True)

    def _render_validation_method_chart(self, results_data: Dict[str, Any]):
        """Render validation method effectiveness chart."""
        st.subheader("Validation Method Effectiveness")

        latest_results = results_data.get('results', [])
        if not latest_results:
            return

        method_counts = {}
        for result in latest_results:
            if result.get('final_status') in ['valid', 'corrected']:
                method = result.get('validation_method', 'unknown')
                method_counts[method] = method_counts.get(method, 0) + 1

        if method_counts:
            fig = px.bar(
                x=list(method_counts.keys()),
                y=list(method_counts.values()),
                title="Successful Validations by Method",
                labels={'x': 'Validation Method', 'y': 'Count'}
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No successful validations to display")

    def _render_results_summary(self, results_data: Dict[str, Any]):
        """Render detailed results summary."""
        latest_results = results_data.get('results', [])

        if not latest_results:
            st.info("No results to display")
            return

        # Convert to DataFrame for better display
        df = pd.DataFrame(latest_results)

        # Summary statistics
        st.subheader("Summary Statistics")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Average Confidence", f"{df.get('confidence_score', pd.Series([0])).mean():.2f}")

        with col2:
            avg_response_time = df.get('response_time', pd.Series([0])).mean()
            st.metric("Avg Response Time", f"{avg_response_time:.2f}s")

        with col3:
            unique_domains = df['original_url'].nunique()
            st.metric("Unique Domains", f"{unique_domains:,}")

        # Results table
        st.subheader("Recent Results")
        display_cols = ['original_url', 'final_url', 'final_status', 'validation_method', 'confidence_score']

        # Filter to existing columns
        available_cols = [col for col in display_cols if col in df.columns]

        if available_cols:
            st.dataframe(
                df[available_cols].head(50),
                use_container_width=True,
                height=400
            )
        else:
            st.dataframe(df.head(50), use_container_width=True, height=400)

    def _render_performance_trends(self, results_data: Dict[str, Any]):
        """Render performance trends over time."""
        st.subheader("Performance Trends")

        # This would show trends if we had historical data
        st.info("Performance trends will be available after multiple validation runs")

        # For now, show current batch performance
        latest_results = results_data.get('results', [])

        if latest_results:
            df = pd.DataFrame(latest_results)

            # Response time distribution
            if 'response_time' in df.columns:
                fig = px.histogram(
                    df,
                    x='response_time',
                    title="Response Time Distribution",
                    labels={'response_time': 'Response Time (seconds)'}
                )
                st.plotly_chart(fig, use_container_width=True)

    def _render_error_analysis(self, results_data: Dict[str, Any]):
        """Render error analysis."""
        st.subheader("Error Analysis")

        latest_results = results_data.get('results', [])
        failed_results = [r for r in latest_results if r.get('final_status') == 'failed']

        if not failed_results:
            st.success("No errors found in recent validations!")
            return

        # Error types
        error_types = {}
        for result in failed_results:
            error = result.get('error_reason', 'Unknown error')
            error_types[error] = error_types.get(error, 0) + 1

        # Error chart
        fig = px.bar(
            x=list(error_types.keys()),
            y=list(error_types.values()),
            title="Error Types",
            labels={'x': 'Error Type', 'y': 'Count'}
        )
        fig.update_xaxes(tickangle=45)
        st.plotly_chart(fig, use_container_width=True)

        # Sample errors
        st.subheader("Sample Errors")
        error_df = pd.DataFrame(failed_results)
        display_cols = ['original_url', 'error_reason']
        available_cols = [col for col in display_cols if col in error_df.columns]

        if available_cols:
            st.dataframe(
                error_df[available_cols].head(20),
                use_container_width=True,
                height=300
            )

    def _render_recent_validations(self, results_data: Dict[str, Any]):
        """Render recent validations table."""
        latest_results = results_data.get('results', [])

        if not latest_results:
            st.info("No recent validations to display")
            return

        # Show last 10 validations
        recent_df = pd.DataFrame(latest_results[-10:])

        display_cols = ['original_url', 'final_url', 'final_status', 'validation_method']
        available_cols = [col for col in display_cols if col in recent_df.columns]

        if available_cols:
            st.dataframe(
                recent_df[available_cols],
                use_container_width=True,
                height=300
            )
        else:
            st.dataframe(recent_df, use_container_width=True, height=300)

    def _load_results_data(self) -> Dict[str, Any]:
        """Load results data from output directory."""
        try:
            output_dir = Path(self.config.OUTPUT_DIR)
            if not output_dir.exists():
                return {}

            # Find latest results file
            result_files = list(output_dir.glob("validation_results_*.json"))
            if not result_files:
                return {}

            # Get most recent file
            latest_file = max(result_files, key=lambda x: x.stat().st_mtime)

            with open(latest_file, 'r') as f:
                return json.load(f)

        except Exception as e:
            logger.error(f"Failed to load results data: {e}")
            return {}


def main():
    """Main dashboard function."""
    dashboard = Dashboard()
    dashboard.run()


if __name__ == "__main__":
    main()



