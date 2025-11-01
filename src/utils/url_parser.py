"""
URL normalization and parsing utilities for the URL validation system.
"""

import re
import tldextract
from typing import Optional, Dict, List, Tuple
from urllib.parse import urlparse, urljoin
import validators


class URLParser:
    """
    Handles URL normalization, parsing, and validation.
    """

    def __init__(self):
        self._domain_pattern = re.compile(
            r'^(?:https?://)?(?:www\.)?([a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*)$',
            re.IGNORECASE
        )

    def normalize_url(self, url: str) -> str:
        """
        Normalize a URL by removing protocol, www prefix, and trailing slashes.

        Args:
            url: Raw URL string

        Returns:
            Normalized URL string
        """
        if not url:
            return ""

        # Remove protocol
        url = re.sub(r'^https?://', '', url.lower())

        # Remove www prefix
        url = re.sub(r'^www\.', '', url)

        # Remove query parameters and fragments
        url = re.sub(r'[\?#].*$', '', url)

        # Remove trailing slash
        url = url.rstrip('/')

        return url

    def extract_domain(self, url: str) -> Optional[str]:
        """
        Extract the domain from a URL using tldextract.

        Args:
            url: URL string

        Returns:
            Domain string or None if invalid
        """
        try:
            extracted = tldextract.extract(url)
            if extracted.domain and extracted.suffix:
                # Strip 'www' subdomain but keep other subdomains
                if extracted.subdomain and extracted.subdomain.lower() == 'www':
                    return f"{extracted.domain}.{extracted.suffix}"
                elif extracted.subdomain:
                    return f"{extracted.subdomain}.{extracted.domain}.{extracted.suffix}"
                else:
                    return f"{extracted.domain}.{extracted.suffix}"
            return None
        except Exception:
            return None

    def parse_url_components(self, url: str) -> Dict[str, str]:
        """
        Parse URL into its components.

        Args:
            url: URL string

        Returns:
            Dictionary with URL components
        """
        if not url or not url.strip():
            return {}

        try:
            parsed = urlparse(url if url.startswith(('http://', 'https://')) else f'https://{url}')

            return {
                'scheme': parsed.scheme,
                'netloc': parsed.netloc,
                'path': parsed.path,
                'params': parsed.params,
                'query': parsed.query,
                'fragment': parsed.fragment,
                'hostname': parsed.hostname,
                'port': parsed.port
            }
        except Exception:
            return {}

    def is_valid_url_format(self, url: str) -> bool:
        """
        Check if URL has valid format using validators library.

        Args:
            url: URL string

        Returns:
            True if valid format, False otherwise
        """
        try:
            # Add protocol if missing
            test_url = url if url.startswith(('http://', 'https://')) else f'https://{url}'
            return validators.url(test_url) is True
        except Exception:
            return False

    def extract_business_name_from_url(self, url: str) -> str:
        """
        Extract potential business name from URL.

        Args:
            url: URL string

        Returns:
            Extracted business name
        """
        domain = self.extract_domain(url)
        if not domain:
            return ""

        # Remove TLD
        name_part = domain.split('.')[0]

        # Convert common separators to spaces
        name = re.sub(r'[-_]', ' ', name_part)

        # Title case
        return name.title()

    def sanitize_domain(self, domain: str) -> str:
        """
        Sanitize domain name by removing invalid characters.

        Args:
            domain: Domain string

        Returns:
            Sanitized domain string
        """
        if not domain:
            return ""

        # Remove protocol and www
        domain = self.normalize_url(domain)

        # Keep only valid domain characters
        domain = re.sub(r'[^a-zA-Z0-9.-]', '', domain)

        return domain.lower()

    def get_domain_parts(self, domain: str) -> Tuple[str, str]:
        """
        Split domain into name and TLD parts.

        Args:
            domain: Domain string

        Returns:
            Tuple of (domain_name, tld)
        """
        try:
            extracted = tldextract.extract(domain)
            # Only return valid domain parts if both domain and suffix exist
            if extracted.domain and extracted.suffix:
                tld = f".{extracted.suffix}"
                return extracted.domain, tld
            else:
                return "", ""
        except Exception:
            return "", ""

    def reconstruct_url(self, domain: str, use_https: bool = True) -> str:
        """
        Reconstruct full URL from domain.

        Args:
            domain: Domain string
            use_https: Whether to use HTTPS protocol

        Returns:
            Full URL string
        """
        protocol = 'https://' if use_https else 'http://'

        # Add www if it's a common TLD
        if any(domain.endswith(tld) for tld in ['.com', '.net', '.org', '.edu']):
            return f"{protocol}www.{domain}"

        return f"{protocol}{domain}"

    def batch_normalize_urls(self, urls: List[str]) -> List[str]:
        """
        Normalize a batch of URLs.

        Args:
            urls: List of URL strings

        Returns:
            List of normalized URLs
        """
        return [self.normalize_url(url) for url in urls]

    def validate_domain_format(self, domain: str) -> bool:
        """
        Validate domain name format.

        Args:
            domain: Domain string

        Returns:
            True if valid domain format, False otherwise
        """
        if not domain or len(domain) > 253:
            return False

        # Must contain at least one dot (for TLD)
        if '.' not in domain:
            return False

        # Check basic format
        if not self._domain_pattern.match(domain):
            return False

        # Check each label length and format
        labels = domain.split('.')
        for label in labels:
            if len(label) > 63 or len(label) == 0:
                return False
            if label.startswith('-') or label.endswith('-'):
                return False
            # Check for valid characters (letters, numbers, hyphens)
            if not re.match(r'^[a-zA-Z0-9-]+$', label):
                return False

        # Must have at least 2 labels (name + TLD)
        if len(labels) < 2:
            return False

        # TLD should be at least 2 characters
        if len(labels[-1]) < 2:
            return False

        return True
