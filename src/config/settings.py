"""
Application configuration using Pydantic BaseSettings.
"""

import os
from typing import List, Dict, Optional
from pathlib import Path
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Application settings with validation and environment variable support.
    """

    # Rate Limits
    DNS_CONCURRENT: int = Field(default=100, description="Maximum concurrent DNS queries")
    WHOIS_QPS: float = Field(default=10.0, description="WHOIS queries per second limit")
    HTTP_CONCURRENT: int = Field(default=50, description="Maximum concurrent HTTP requests")
    SEARCH_QPM: float = Field(default=30.0, description="Search queries per minute limit")
    SEARCH_MAX_RESULTS: int = Field(default=5, description="Maximum search results to analyze")
    SEARXNG_BASE_URL: str = Field(default="https://searx.org", description="Base URL for SearXNG instance")

    # Timeouts (in seconds)
    DNS_TIMEOUT: int = Field(default=5, description="DNS query timeout")
    WHOIS_TIMEOUT: int = Field(default=15, description="WHOIS query timeout")
    HTTP_TIMEOUT: int = Field(default=10, description="HTTP request timeout")
    SEARCH_TIMEOUT: int = Field(default=10, description="Search query timeout")

    # TLD Configuration
    COMMON_TLDS: List[str] = Field(
        default=['.com', '.net', '.org', '.io', '.co'],
        description="Common TLDs to test"
    )
    EXTENDED_TLDS: List[str] = Field(
        default=['.us', '.uk', '.ai', '.dev', '.app', '.tech', '.online', '.store'],
        description="Extended TLDs to test"
    )
    COUNTRY_TLDS: List[str] = Field(
        default=['.ca', '.au', '.de', '.fr', '.it', '.es', '.nl', '.se', '.no'],
        description="Country-specific TLDs"
    )
    BUSINESS_TLDS: List[str] = Field(
        default=['.biz', '.info', '.pro', '.name', '.jobs'],
        description="Business-specific TLDs"
    )

    # Business-specific TLD mappings for smart prioritization
    BUSINESS_TLD_MAPPING: Dict[str, List[str]] = Field(
        default={
            'technology': ['.com', '.io', '.ai', '.tech', '.co', '.dev', '.app'],
            'retail': ['.com', '.shop', '.store', '.co', '.online', '.shopping'],
            'finance': ['.com', '.finance', '.money', '.co', '.bank', '.capital'],
            'healthcare': ['.com', '.health', '.medical', '.co', '.clinic', '.care'],
            'education': ['.edu', '.ac.uk', '.org', '.com', '.school', '.university'],
            'government': ['.gov', '.gov.uk', '.org', '.com', '.public', '.official'],
            'restaurant': ['.com', '.restaurant', '.cafe', '.dining', '.food', '.menu'],
            'lawyer': ['.com', '.law', '.legal', '.attorney', '.firm', '.lawyer'],
            'real_estate': ['.com', '.realty', '.properties', '.homes', '.estate'],
            'consulting': ['.com', '.consulting', '.advisory', '.co', '.group'],
            'nonprofit': ['.org', '.com', '.foundation', '.ngo', '.charity']
        },
        description="Business type to preferred TLD mappings"
    )

    # Success Rate Optimization Settings
    ENABLE_SMART_TLD_PRIORITIZATION: bool = Field(default=True, description="Enable business-type-aware TLD prioritization")
    ENABLE_REGIONAL_DNS: bool = Field(default=True, description="Enable regional DNS server rotation")
    ENABLE_ADAPTIVE_TIMEOUTS: bool = Field(default=True, description="Enable adaptive timeouts based on network conditions")
    ENABLE_DYNAMIC_LEARNING: bool = Field(default=True, description="Enable dynamic TLD learning from successful validations")
    ENABLE_CONFIDENCE_SCORING: bool = Field(default=True, description="Enable confidence scoring for results")
    ENABLE_WHOIS_ROTATION: bool = Field(default=True, description="Enable WHOIS server rotation")
    ENABLE_PROXY_SUPPORT: bool = Field(default=False, description="Enable proxy support for search validation only")
    ENABLE_AI_CORRECTION: bool = Field(default=True, description="Enable AI-powered domain correction")
    ENABLE_BATCH_RETRY: bool = Field(default=True, description="Enable batch retry for failed URLs")
    ENABLE_EXTENDED_TLDS: bool = Field(default=True, description="Enable extended TLD database")

    # Output Configuration
    OUTPUT_DIR: str = Field(default="data/output", description="Output directory path")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    LOG_FILE: str = Field(default="logs/validation.log", description="Log file path")

    # Validation Layers
    ENABLE_DNS_VALIDATION: bool = Field(default=True, description="Enable DNS validation")
    ENABLE_HTTP_VALIDATION: bool = Field(default=True, description="Enable HTTP validation")
    ENABLE_WHOIS_VALIDATION: bool = Field(default=True, description="Enable WHOIS validation")
    ENABLE_SEARCH_VALIDATION: bool = Field(default=False, description="Enable search validation (disabled due to SearXNG blocking)")

    # Processing Options
    ENABLE_CACHE: bool = Field(default=True, description="Enable result caching")
    CACHE_TTL: int = Field(default=3600, description="Cache time-to-live in seconds")
    BATCH_SIZE: int = Field(default=100, description="Processing batch size")
    ENABLE_PROGRESS_BAR: bool = Field(default=True, description="Show progress bars")

    # WHOIS Configuration
    WHOIS_CACHE_TTL: int = Field(default=3600, description="WHOIS cache TTL in seconds")

    # Batch Retry Configuration
    BATCH_RETRY_MAX_ATTEMPTS: int = Field(default=1, description="Maximum batch retry attempts")
    BATCH_RETRY_TIMEOUT_MULTIPLIER: float = Field(default=2.0, description="Timeout multiplier for retries")
    BATCH_RETRY_CONCURRENT_LIMIT: int = Field(default=25, description="Concurrent limit for batch retries")

    # Regional DNS Servers
    DNS_SERVERS: List[str] = Field(
        default=[
            '8.8.8.8',        # Google DNS
            '1.1.1.1',        # Cloudflare DNS
            '208.67.222.222', # OpenDNS
            '9.9.9.9',        # Quad9
            '8.8.4.4',        # Google DNS (secondary)
            '1.0.0.1'         # Cloudflare DNS (secondary)
        ],
        description="DNS servers to try for resolution"
    )

    # WHOIS Servers for rotation
    WHOIS_SERVERS: Dict[str, str] = Field(
        default={
            'com': 'whois.verisign-grs.com',
            'net': 'whois.verisign-grs.com',
            'org': 'whois.pir.org',
            'io': 'whois.nic.io',
            'co': 'whois.nic.co',
            'uk': 'whois.nic.uk',
            'de': 'whois.denic.de',
            'fr': 'whois.nic.fr',
            'it': 'whois.nic.it',
            'es': 'whois.nic.es',
            'ca': 'whois.cira.ca',
            'au': 'whois.auda.org.au'
        },
        description="WHOIS servers for different TLDs"
    )

    # Confidence scoring weights
    CONFIDENCE_WEIGHTS: Dict[str, float] = Field(
        default={
            'dns_valid': 0.3,
            'http_valid': 0.4,
            'whois_valid': 0.2,
            'search_match': 0.1,
            'ai_correction': 0.15,
            'redirect_bonus': 0.1,
            'fast_response_bonus': 0.1,
            'domain_age_bonus': 0.1
        },
        description="Weights for confidence score calculation"
    )

    # Cloudflare Workers Configuration for Proxy Rotation
    CLOUDFLARE_WORKERS: List[str] = Field(
        default=[
            "https://proxy-worker-1.shekinahfire77.workers.dev",
            "https://proxy-worker-2.shekinahfire77.workers.dev",
            "https://proxy-worker-3.shekinahfire77.workers.dev"
        ],
        description="List of Cloudflare Worker URLs for proxy rotation"
    )
    ENABLE_CLOUDFLARE_PROXY: bool = Field(default=True, description="Enable Cloudflare Worker proxy rotation")
    CLOUDFLARE_TIMEOUT: int = Field(default=30, description="Timeout for Cloudflare Worker requests")

    # AI Correction Configuration (OpenRouter)
    AI_MODEL_NAME: str = Field(default="meta-llama/llama-3.2-3b-instruct:free", description="OpenRouter free model for AI correction")
    AI_API_KEY: Optional[str] = Field(default=None, env="AI_API_KEY", description="OpenRouter API key (optional for free models)")
    AI_BASE_URL: str = Field(default="https://openrouter.ai/api/v1", description="OpenRouter API base URL")
    AI_TIMEOUT: int = Field(default=30, description="AI API request timeout")


# Global settings instance
_settings_instance: Optional[Settings] = None


def get_settings() -> Settings:
    """
    Get the global settings instance.

    Returns:
        Settings instance
    """
    global _settings_instance

    if _settings_instance is None:
        _settings_instance = Settings()

    return _settings_instance
