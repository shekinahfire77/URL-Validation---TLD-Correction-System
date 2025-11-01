"""
DNS validator for URL validation system using async DNS lookups.
"""

import asyncio
import aiodns
import time
from typing import List, Dict, Optional, Any
import logging
from ..utils.url_parser import URLParser

logger = logging.getLogger(__name__)


class DNSValidator:
    """
    Fast initial filter using async DNS lookups.
    """

    def __init__(self, concurrent_limit: int = 100, timeout: int = 5,
                 record_types: Optional[List[str]] = None,
                 dns_servers: Optional[List[str]] = None,
                 proxies: Optional[List[str]] = None,
                 enable_proxy_rotation: bool = False):
        """
        Initialize DNS validator.

        Args:
            concurrent_limit: Maximum concurrent DNS queries
            timeout: Timeout per DNS query in seconds
            record_types: DNS record types to check (default: A, AAAA)
            dns_servers: List of DNS servers to try
        """
        self.semaphore = asyncio.Semaphore(concurrent_limit)
        self.timeout = timeout
        self.record_types = record_types or ['A', 'AAAA']
        self.dns_servers = dns_servers or [
            '8.8.8.8',        # Google DNS
            '1.1.1.1',        # Cloudflare DNS
            '208.67.222.222', # OpenDNS
            '9.9.9.9',        # Quad9
            '8.8.4.4',        # Google DNS (secondary)
            '1.0.0.1'         # Cloudflare DNS (secondary)
        ]
        self.proxies = proxies or []
        self.enable_proxy_rotation = enable_proxy_rotation
        self.current_proxy_index = 0

        # Create resolver instances for each DNS server
        self.resolvers = []
        for server in self.dns_servers:
            resolver = aiodns.DNSResolver()
            resolver.nameservers = [server]
            self.resolvers.append(resolver)

        self.cache: Dict[str, Dict[str, Any]] = {}
        self.url_parser = URLParser()

        # Statistics
        self.total_queries = 0
        self.successful_queries = 0
        self.failed_queries = 0
        self.cached_queries = 0

    async def validate_domain(self, domain: str, check_mx: bool = False) -> Dict[str, Any]:
        """
        Validate a single domain using DNS lookup.

        Args:
            domain: Domain name to validate
            check_mx: Whether to also check MX records

        Returns:
            Dictionary with validation results
        """
        domain = self.url_parser.sanitize_domain(domain)

        if not domain:
            return self._create_result(domain, False, error="Invalid domain format")

        # Check cache first
        if domain in self.cache:
            self.cached_queries += 1
            return self.cache[domain].copy()

        self.total_queries += 1

        async with self.semaphore:
            result = await self._perform_dns_lookup(domain, check_mx)

            # Cache result
            self.cache[domain] = result.copy()

            if result.get('valid', False):
                self.successful_queries += 1
            else:
                self.failed_queries += 1

            return result

    async def _perform_dns_lookup(self, domain: str, check_mx: bool = False) -> Dict[str, Any]:
        """
        Perform actual DNS lookup using multiple DNS servers.

        Args:
            domain: Domain to lookup
            check_mx: Whether to check MX records

        Returns:
            DNS lookup result
        """
        results = {}

        # Try each DNS server until one succeeds
        successful_server = None

        for i, resolver in enumerate(self.resolvers):
            server_ip = self.dns_servers[i]
            server_results = {}

            try:
                # Check A record (IPv4)
                if 'A' in self.record_types:
                    try:
                        a_result = await asyncio.wait_for(
                            resolver.query(domain, 'A'),
                            timeout=self.timeout
                        )
                        if a_result:
                            server_results['A'] = [str(record.host) for record in a_result]
                    except (aiodns.error.DNSError, asyncio.TimeoutError):
                        pass

                # Check AAAA record (IPv6)
                if 'AAAA' in self.record_types:
                    try:
                        aaaa_result = await asyncio.wait_for(
                            resolver.query(domain, 'AAAA'),
                            timeout=self.timeout
                        )
                        if aaaa_result:
                            server_results['AAAA'] = [str(record.host) for record in aaaa_result]
                    except (aiodns.error.DNSError, asyncio.TimeoutError):
                        pass

                # Check MX records if requested
                if check_mx:
                    try:
                        mx_result = await asyncio.wait_for(
                            resolver.query(domain, 'MX'),
                            timeout=self.timeout
                        )
                        if mx_result:
                            server_results['MX'] = [{'priority': record.priority, 'host': str(record.host)}
                                                   for record in mx_result]
                    except (aiodns.error.DNSError, asyncio.TimeoutError):
                        pass

                # If we got any results from this server, use them
                if server_results:
                    results = server_results
                    successful_server = server_ip
                    logger.debug(f"DNS lookup succeeded for {domain} using server {server_ip}")
                    break

            except Exception as e:
                logger.debug(f"DNS server {server_ip} failed for {domain}: {e}")
                continue

        # If no server worked, log the failure
        if not results:
            logger.debug(f"All DNS servers failed for {domain}")

        # Determine validity
        has_valid_records = any(records is not None and len(records) > 0
                              for records in results.values())

        result = self._create_result(domain, has_valid_records, dns_results=results)
        if successful_server:
            result['dns_server'] = successful_server

        return result

    def _create_result(self, domain: str, valid: bool,
                      dns_results: Optional[Dict] = None,
                      error: Optional[str] = None) -> Dict[str, Any]:
        """
        Create standardized result dictionary.

        Args:
            domain: Domain name
            valid: Whether domain is valid
            dns_results: Raw DNS results
            error: Error message if any

        Returns:
            Standardized result dictionary
        """
        result = {
            'domain': domain,
            'valid': valid,
            'dns_records': dns_results or {},
            'error': error,
            'checked_at': time.time()
        }

        # Add IP addresses if available
        if dns_results:
            ips = []
            if dns_results.get('A'):
                ips.extend(dns_results['A'])
            if dns_results.get('AAAA'):
                ips.extend(dns_results['AAAA'])
            result['ip_addresses'] = ips

        return result

    async def validate_batch(self, domains: List[str], check_mx: bool = False) -> List[Dict[str, Any]]:
        """
        Validate multiple domains concurrently.

        Args:
            domains: List of domain names
            check_mx: Whether to check MX records

        Returns:
            List of validation results
        """
        if not domains:
            return []

        logger.info(f"Starting DNS validation for {len(domains)} domains")

        tasks = [self.validate_domain(domain, check_mx) for domain in domains]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle exceptions in results
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"DNS validation failed for {domains[i]}: {result}")
                processed_results.append(self._create_result(domains[i], False,
                                                          error=str(result)))
            else:
                processed_results.append(result)

        logger.info(f"DNS validation completed: {len([r for r in processed_results if r['valid']])} valid domains")

        return processed_results

    async def validate_domain_variations(self, base_domain: str,
                                       variations: List[str]) -> Dict[str, Any]:
        """
        Validate multiple TLD variations of a domain.

        Args:
            base_domain: Base domain name without TLD
            variations: List of TLD variations to test

        Returns:
            Dictionary with results for each variation
        """
        if not base_domain or not variations:
            return {}

        # Create full domain names
        domains_to_check = []
        for variation in variations:
            if variation.startswith('.'):
                domain = f"{base_domain}{variation}"
            else:
                domain = variation
            domains_to_check.append(domain)

        # Validate all variations
        results = await self.validate_batch(domains_to_check)

        # Organize results by TLD
        variation_results = {}
        for result in results:
            domain = result['domain']
            # Extract TLD from domain
            domain_parts = self.url_parser.get_domain_parts(domain)
            tld = domain_parts[1] if domain_parts[1] else ""
            variation_results[tld] = result

        return variation_results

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
            'cache_stats': self.get_cache_stats()
        }

    def clear_cache(self):
        """
        Clear the DNS cache.
        """
        self.cache.clear()
        logger.info("DNS cache cleared")

    async def preload_cache(self, domains: List[str]):
        """
        Preload DNS cache with results for common domains.

        Args:
            domains: List of domains to preload
        """
        if not domains:
            return

        logger.info(f"Preloading DNS cache with {len(domains)} domains")
        await self.validate_batch(domains[:50])  # Limit preload to first 50
