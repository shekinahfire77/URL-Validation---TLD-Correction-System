"""
WHOIS validator for URL validation system using asyncwhois.
"""

import asyncwhois
import asyncio
import time
from typing import Dict, List, Optional, Any
import logging
from datetime import datetime, timedelta
from ..core.rate_limiter import AdaptiveRateLimiter
from ..utils.url_parser import URLParser
from ..utils.retry_utils import retry_whois_operation

logger = logging.getLogger(__name__)


class WHOISValidator:
    """
    Verifies domain registration using WHOIS queries.
    """

    def __init__(self, qps_limit: float = 10, timeout: int = 15,
                 cache_ttl: int = 3600, whois_servers: Optional[Dict[str, str]] = None):
        """
        Initialize WHOIS validator.

        Args:
            qps_limit: Queries per second limit for WHOIS servers
            timeout: Timeout per WHOIS query in seconds
            cache_ttl: Cache time-to-live in seconds
            whois_servers: Dictionary mapping TLDs to WHOIS servers
        """
        self.rate_limiter = AdaptiveRateLimiter(qps_limit)
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self.url_parser = URLParser()

        # WHOIS servers for different TLDs
        self.whois_servers = whois_servers or {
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
        }

        # Cache with timestamps
        self.cache: Dict[str, Dict[str, Any]] = {}

        # Statistics
        self.total_queries = 0
        self.successful_queries = 0
        self.failed_queries = 0
        self.cached_queries = 0

    async def validate_domain(self, domain: str) -> Dict[str, Any]:
        """
        Validate a domain using WHOIS lookup with server rotation.

        Args:
            domain: Domain name to validate

        Returns:
            Dictionary with WHOIS validation results
        """
        domain = self.url_parser.sanitize_domain(domain)

        if not domain:
            return self._create_result(domain, False, error="Invalid domain format")

        # Check cache first
        cached_result = self._get_cached_result(domain)
        if cached_result:
            self.cached_queries += 1
            return cached_result

        self.total_queries += 1

        # Try WHOIS lookup with retry logic
        async def _whois_lookup():
            return await self._query_whois_with_rotation(domain)

        try:
            result = await retry_whois_operation(_whois_lookup)

            parsed_result = self._parse_whois_result(domain, result)
            self.successful_queries += 1

            # Cache the result
            self._cache_result(domain, parsed_result)

            return parsed_result

        except asyncio.TimeoutError:
            error_msg = f"WHOIS query timeout for {domain}"
            logger.debug(error_msg)
            self.rate_limiter.record_error()
        except Exception as e:
            error_msg = f"WHOIS query failed for {domain}: {str(e)}"
            logger.debug(error_msg)
            self.rate_limiter.record_error()

        failed_result = self._create_result(domain, False, error=error_msg)
        self.failed_queries += 1

        # Cache failed results for shorter time
        self._cache_result(domain, failed_result, ttl=300)  # 5 minutes

        return failed_result

    async def _query_whois_with_rotation(self, domain: str):
        """
        Query WHOIS with server rotation for better coverage.

        Args:
            domain: Domain to query

        Returns:
            WHOIS result

        Raises:
            Exception if all servers fail
        """
        # Extract TLD
        _, tld = self.url_parser.get_domain_parts(domain)
        tld_key = tld.lstrip('.') if tld else 'com'  # Default to .com

        # Get appropriate WHOIS server
        whois_server = self.whois_servers.get(tld_key, 'whois.verisign-grs.com')

        # Apply rate limiting
        await self.rate_limiter.acquire()

        try:
            # Try the specific server first
            logger.debug(f"Querying WHOIS server {whois_server} for {domain}")
            result = await asyncio.wait_for(
                asyncwhois.aio_lookup(domain, server=whois_server),
                timeout=self.timeout
            )
            return result

        except Exception as e:
            logger.debug(f"WHOIS server {whois_server} failed for {domain}: {e}")

            # Try fallback servers
            fallback_servers = [
                'whois.verisign-grs.com',
                'whois.ripe.net',
                'whois.arin.net'
            ]

            for fallback_server in fallback_servers:
                if fallback_server != whois_server:
                    try:
                        logger.debug(f"Trying fallback WHOIS server {fallback_server} for {domain}")
                        result = await asyncio.wait_for(
                            asyncwhois.aio_lookup(domain, server=fallback_server),
                            timeout=self.timeout
                        )
                        logger.debug(f"Fallback WHOIS server {fallback_server} succeeded for {domain}")
                        return result
                    except Exception as fallback_e:
                        logger.debug(f"Fallback WHOIS server {fallback_server} also failed for {domain}: {fallback_e}")
                        continue

            # All servers failed
            raise Exception(f"All WHOIS servers failed for {domain}")

    def _parse_whois_result(self, domain: str, whois_result) -> Dict[str, Any]:
        """
        Parse WHOIS result into standardized format.

        Args:
            domain: Domain name
            whois_result: Raw asyncwhois result

        Returns:
            Parsed WHOIS result
        """
        try:
            parser_output = whois_result.parser_output

            # Extract key information
            registrar = parser_output.get('registrar', '')
            creation_date = self._parse_date(parser_output.get('creation_date'))
            expiration_date = self._parse_date(parser_output.get('expiration_date'))
            updated_date = self._parse_date(parser_output.get('updated_date'))

            # Determine if domain is registered
            is_registered = bool(registrar or creation_date)

            # Calculate domain age if creation date is available
            domain_age_days = None
            if creation_date:
                domain_age_days = (datetime.now() - creation_date).days

            result = {
                'domain': domain,
                'registered': is_registered,
                'registrar': registrar,
                'creation_date': creation_date.isoformat() if creation_date else None,
                'expiration_date': expiration_date.isoformat() if expiration_date else None,
                'updated_date': updated_date.isoformat() if updated_date else None,
                'domain_age_days': domain_age_days,
                'name_servers': parser_output.get('name_servers', []),
                'status': parser_output.get('status', []),
                'raw_whois': str(whois_result) if logger.isEnabledFor(logging.DEBUG) else None
            }

            return self._create_result(domain, is_registered, whois_data=result)

        except Exception as e:
            logger.error(f"Failed to parse WHOIS result for {domain}: {e}")
            return self._create_result(domain, False, error=f"Parse error: {str(e)}")

    def _parse_date(self, date_value) -> Optional[datetime]:
        """
        Parse date from various WHOIS date formats.

        Args:
            date_value: Date value from WHOIS

        Returns:
            Parsed datetime or None
        """
        if not date_value:
            return None

        # Handle different date formats
        if isinstance(date_value, datetime):
            return date_value

        if isinstance(date_value, str):
            # Try common WHOIS date formats
            formats = [
                '%Y-%m-%d %H:%M:%S',
                '%Y-%m-%d',
                '%d-%b-%Y',  # 01-Jan-2020
                '%Y%m%d',    # 20200101
                '%Y/%m/%d',  # 2020/01/01
            ]

            for fmt in formats:
                try:
                    return datetime.strptime(date_value.strip(), fmt)
                except ValueError:
                    continue

        return None

    def _create_result(self, domain: str, valid: bool,
                      whois_data: Optional[Dict] = None,
                      error: Optional[str] = None) -> Dict[str, Any]:
        """
        Create standardized result dictionary.

        Args:
            domain: Domain name
            valid: Whether domain is registered/valid
            whois_data: Parsed WHOIS data
            error: Error message if any

        Returns:
            Standardized result dictionary
        """
        result = {
            'domain': domain,
            'valid': valid,
            'error': error,
            'checked_at': time.time(),
        }

        if whois_data:
            result.update(whois_data)

        return result

    def _get_cached_result(self, domain: str) -> Optional[Dict[str, Any]]:
        """
        Get cached result if still valid.

        Args:
            domain: Domain to check

        Returns:
            Cached result or None
        """
        if domain not in self.cache:
            return None

        cached_item = self.cache[domain]
        cached_time = cached_item.get('cached_at', 0)
        ttl = cached_item.get('ttl', self.cache_ttl)

        if time.time() - cached_time > ttl:
            # Cache expired
            del self.cache[domain]
            return None

        return cached_item['result'].copy()

    def _cache_result(self, domain: str, result: Dict[str, Any], ttl: Optional[int] = None):
        """
        Cache validation result.

        Args:
            domain: Domain name
            result: Result to cache
            ttl: Time-to-live in seconds
        """
        self.cache[domain] = {
            'result': result.copy(),
            'cached_at': time.time(),
            'ttl': ttl or self.cache_ttl
        }

    async def validate_batch(self, domains: List[str]) -> List[Dict[str, Any]]:
        """
        Validate multiple domains concurrently with rate limiting.

        Args:
            domains: List of domain names

        Returns:
            List of validation results
        """
        if not domains:
            return []

        logger.info(f"Starting WHOIS validation for {len(domains)} domains")

        # Process in smaller batches to avoid overwhelming WHOIS servers
        batch_size = min(10, len(domains))
        results = []

        for i in range(0, len(domains), batch_size):
            batch = domains[i:i + batch_size]
            logger.debug(f"Processing WHOIS batch {i//batch_size + 1}: {len(batch)} domains")

            tasks = [self.validate_domain(domain) for domain in batch]
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Handle exceptions
            for j, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    logger.error(f"WHOIS validation failed for {batch[j]}: {result}")
                    results.append(self._create_result(batch[j], False, error=str(result)))
                else:
                    results.append(result)

            # Small delay between batches to be respectful to WHOIS servers
            if i + batch_size < len(domains):
                await asyncio.sleep(1.0)

        valid_count = len([r for r in results if r.get('registered', False)])
        logger.info(f"WHOIS validation completed: {valid_count}/{len(domains)} domains registered")

        return results

    def is_domain_suspicious(self, whois_data: Dict[str, Any]) -> Dict[str, bool]:
        """
        Check for suspicious domain characteristics.

        Args:
            whois_data: WHOIS validation result

        Returns:
            Dictionary with suspicious flags
        """
        flags = {
            'recent_registration': False,
            'short_lifespan': False,
            'privacy_protection': False,
            'foreign_registrar': False,
        }

        if not whois_data.get('registered', False):
            return flags

        # Check for recent registration (< 30 days)
        creation_date = whois_data.get('creation_date')
        if creation_date:
            try:
                created = datetime.fromisoformat(creation_date)
                days_old = (datetime.now() - created).days
                flags['recent_registration'] = days_old < 30
            except (ValueError, TypeError):
                pass

        # Check for short lifespan (< 1 year until expiration)
        expiration_date = whois_data.get('expiration_date')
        if expiration_date:
            try:
                expires = datetime.fromisoformat(expiration_date)
                days_until_expiry = (expires - datetime.now()).days
                flags['short_lifespan'] = days_until_expiry < 365
            except (ValueError, TypeError):
                pass

        # Check for privacy protection (common privacy services)
        registrar = whois_data.get('registrar', '').lower()
        privacy_keywords = ['privacy', 'proxy', 'whoisguard', 'domains by proxy']
        flags['privacy_protection'] = any(keyword in registrar for keyword in privacy_keywords)

        return flags

    def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Dictionary with cache stats
        """
        return {
            'cache_size': len(self.cache),
            'total_queries': self.total_queries,
            'cached_queries': self.cached_queries,
            'cache_hit_rate': self.cached_queries / max(1, self.total_queries)
        }

    def get_validation_stats(self) -> Dict[str, Any]:
        """
        Get validation statistics.

        Returns:
            Dictionary with validation stats
        """
        total_processed = self.successful_queries + self.failed_queries
        return {
            'total_queries': self.total_queries,
            'successful_queries': self.successful_queries,
            'failed_queries': self.failed_queries,
            'success_rate': self.successful_queries / max(1, total_processed),
            'rate_limiter_stats': self.rate_limiter.get_stats(),
            'cache_stats': self.get_cache_stats()
        }

    def clear_cache(self):
        """
        Clear the WHOIS cache.
        """
        self.cache.clear()
        logger.info("WHOIS cache cleared")

    def cleanup_expired_cache(self):
        """
        Remove expired entries from cache.
        """
        current_time = time.time()
        expired_domains = []

        for domain, cached_item in self.cache.items():
            cached_time = cached_item.get('cached_at', 0)
            ttl = cached_item.get('ttl', self.cache_ttl)

            if current_time - cached_time > ttl:
                expired_domains.append(domain)

        for domain in expired_domains:
            del self.cache[domain]

        if expired_domains:
            logger.debug(f"Cleaned up {len(expired_domains)} expired WHOIS cache entries")
