"""
Load and manage expanded TLD database from IANA and other sources.
"""

import json
import os
import requests
import logging
from typing import List, Dict, Set
from pathlib import Path

logger = logging.getLogger(__name__)

class TLDLoader:
    """
    Load and manage expanded TLD database from multiple sources.
    """

    def __init__(self, cache_file: str = "data/tlds_cache.json"):
        """
        Initialize TLD loader.

        Args:
            cache_file: Path to cache file for TLD data
        """
        self.cache_file = Path(cache_file)
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)

        # IANA TLD list URLs
        self.iana_urls = [
            "https://data.iana.org/TLD/tlds-alpha-by-domain.txt",
            "https://www.iana.org/domains/root/db"
        ]

        # Additional TLD sources
        self.additional_sources = [
            "https://publicsuffix.org/list/public_suffix_list.dat"
        ]

        self.tlds: Dict[str, List[str]] = {
            "common": [],
            "extended": [],
            "country": [],
            "business": [],
            "education": [],
            "government": [],
            "new_gtlds": []  # New gTLDs like .app, .dev, etc.
        }

    def load_all_tlds(self, force_refresh: bool = False) -> Dict[str, List[str]]:
        """
        Load TLDs from all sources.

        Args:
            force_refresh: Force refresh from remote sources

        Returns:
            Dictionary of TLD categories with lists of TLDs
        """
        if not force_refresh and self._load_from_cache():
            logger.info("Loaded TLDs from cache")
            return self.tlds.copy()

        logger.info("Loading TLDs from remote sources...")

        try:
            # Load from IANA
            self._load_from_iana()

            # Load from additional sources
            self._load_from_additional_sources()

            # Categorize TLDs
            self._categorize_tlds()

            # Save to cache
            self._save_to_cache()

            logger.info(f"Loaded {sum(len(tlds) for tlds in self.tlds.values())} TLDs from remote sources")

        except Exception as e:
            logger.warning(f"Failed to load TLDs from remote sources: {e}")
            logger.info("Falling back to local TLD data")

            # Load from local file as fallback
            self._load_from_local()

        return self.tlds.copy()

    def _load_from_iana(self):
        """Load TLDs from IANA."""
        all_tlds = set()

        for url in self.iana_urls:
            try:
                response = requests.get(url, timeout=10)
                response.raise_for_status()

                if url.endswith('.txt'):
                    # Parse text format
                    lines = response.text.split('\n')
                    for line in lines:
                        line = line.strip()
                        if line and not line.startswith('#'):
                            tld = line.lower()
                            if len(tld) >= 2:
                                all_tlds.add(tld)

                elif 'domains/root/db' in url:
                    # Parse HTML table (this would require BeautifulSoup)
                    # For now, we'll skip this and rely on the text file
                    pass

            except Exception as e:
                logger.debug(f"Failed to load from {url}: {e}")

        # Store raw TLDs for categorization
        self.raw_tlds = list(all_tlds)

    def _load_from_additional_sources(self):
        """Load TLDs from additional sources."""
        for url in self.additional_sources:
            try:
                response = requests.get(url, timeout=10)
                response.raise_for_status()

                lines = response.text.split('\n')
                for line in lines:
                    line = line.strip()
                    if line and not line.startswith('//') and '.' in line:
                        tld = line.lower()
                        if tld not in self.raw_tlds:
                            self.raw_tlds.append(tld)

            except Exception as e:
                logger.debug(f"Failed to load from {url}: {e}")

    def _categorize_tlds(self):
        """Categorize TLDs into different groups."""
        if not hasattr(self, 'raw_tlds'):
            return

        # Country TLDs (2 letters)
        country_tlds = [tld for tld in self.raw_tlds if len(tld) == 2 and tld.isalpha()]

        # Common TLDs (most popular)
        common_tlds = ['.com', '.net', '.org', '.io', '.co', '.info', '.biz']

        # New gTLDs (longer, newer extensions)
        new_gtlds = [tld for tld in self.raw_tlds if len(tld) > 3 and tld not in common_tlds and tld not in country_tlds]

        # Business TLDs
        business_tlds = ['.biz', '.pro', '.name', '.jobs', '.mobi', '.tel', '.travel', '.cat', '.coop']

        # Education TLDs
        education_tlds = ['.edu', '.ac.uk', '.edu.au', '.uni.edu', '.schule', '.education']

        # Government TLDs
        government_tlds = ['.gov', '.gov.uk', '.gov.au', '.gov.ca', '.gob.mx', '.admin']

        # Extended TLDs (everything else)
        extended_tlds = []
        for tld in self.raw_tlds:
            if (tld not in common_tlds and tld not in country_tlds and
                tld not in business_tlds and tld not in education_tlds and
                tld not in government_tlds and tld not in new_gtlds):
                extended_tlds.append(tld)

        # Update categories (ensure all start with dot)
        self.tlds = {
            "common": [tld if tld.startswith('.') else '.' + tld for tld in common_tlds],
            "extended": [tld if tld.startswith('.') else '.' + tld for tld in extended_tlds[:50]],  # Limit to 50
            "country": [tld if tld.startswith('.') else '.' + tld for tld in country_tlds[:30]],   # Limit to 30
            "business": [tld if tld.startswith('.') else '.' + tld for tld in business_tlds],
            "education": [tld if tld.startswith('.') else '.' + tld for tld in education_tlds],
            "government": [tld if tld.startswith('.') else '.' + tld for tld in government_tlds],
            "new_gtlds": [tld if tld.startswith('.') else '.' + tld for tld in new_gtlds[:50]]      # Limit to 50
        }

    def _load_from_local(self):
        """Load TLDs from local file as fallback."""
        local_file = Path("src/config/tlds.json")
        if local_file.exists():
            try:
                with open(local_file, 'r') as f:
                    self.tlds = json.load(f)
                logger.info("Loaded TLDs from local file")
            except Exception as e:
                logger.error(f"Failed to load local TLDs: {e}")
        else:
            logger.warning("No local TLD file found")

    def _save_to_cache(self):
        """Save TLDs to cache file."""
        try:
            cache_data = {
                'tlds': self.tlds,
                'raw_tlds': getattr(self, 'raw_tlds', []),
                'last_updated': str(self.cache_file.stat().st_mtime) if self.cache_file.exists() else None
            }

            with open(self.cache_file, 'w') as f:
                json.dump(cache_data, f, indent=2)

            logger.debug(f"Saved TLD cache to {self.cache_file}")

        except Exception as e:
            logger.error(f"Failed to save TLD cache: {e}")

    def _load_from_cache(self) -> bool:
        """Load TLDs from cache file."""
        if not self.cache_file.exists():
            return False

        try:
            with open(self.cache_file, 'r') as f:
                cache_data = json.load(f)

            self.tlds = cache_data.get('tlds', self.tlds)
            self.raw_tlds = cache_data.get('raw_tlds', [])

            logger.debug("Loaded TLDs from cache")
            return True

        except Exception as e:
            logger.debug(f"Failed to load TLD cache: {e}")
            return False

    def get_all_tlds(self) -> List[str]:
        """Get all TLDs as a flat list."""
        all_tlds = []
        for category_tlds in self.tlds.values():
            all_tlds.extend(category_tlds)
        return list(set(all_tlds))  # Remove duplicates

    def get_tlds_by_category(self, category: str) -> List[str]:
        """Get TLDs for a specific category."""
        return self.tlds.get(category.lower(), [])

    def update_tld_database(self) -> Dict[str, List[str]]:
        """Update TLD database from remote sources."""
        return self.load_all_tlds(force_refresh=True)


# Global TLD loader instance
_tld_loader: TLDLoader = None


def get_tld_loader() -> TLDLoader:
    """Get the global TLD loader instance."""
    global _tld_loader
    if _tld_loader is None:
        _tld_loader = TLDLoader()
    return _tld_loader


def load_expanded_tlds() -> Dict[str, List[str]]:
    """Load expanded TLD database."""
    loader = get_tld_loader()
    return loader.load_all_tlds()



