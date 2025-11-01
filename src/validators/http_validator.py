"""
HTTP validator for URL validation system using aiohttp.
"""

import aiohttp
import asyncio
import time
from typing import Dict, List, Optional, Any
import logging
from ..utils.url_parser import URLParser
from ..utils.retry_utils import retry_http_operation

logger = logging.getLogger(__name__)


class HTTPValidator:
    """
    Verifies websites are live and accessible using HTTP requests.
    """

    def __init__(self, concurrent_limit: int = 50, timeout: int = 10,
                 max_redirects: int = 3, user_agents: Optional[List[str]] = None):
        """
        Initialize HTTP validator.

        Args:
            concurrent_limit: Maximum concurrent HTTP requests
            timeout: Request timeout in seconds
            max_redirects: Maximum number of redirects to follow
            user_agents: List of user agents to rotate
        """
        self.semaphore = asyncio.Semaphore(concurrent_limit)
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.max_redirects = max_redirects
        self.url_parser = URLParser()

        # Default user agents for rotation
        self.user_agents = user_agents or [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.1 Safari/605.1.15'
        ]

        # Statistics
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.redirects_followed = 0

        # Cache for successful validations
        self.cache: Dict[str, Dict[str, Any]] = {}

    async def validate_url_with_retry(self, url: str, session: aiohttp.ClientSession = None,
                                       follow_redirects: bool = True) -> Dict[str, Any]:
        """
        Validate a URL with retry logic.

        Args:
            url: URL to validate
            session: aiohttp ClientSession (creates one if None)
            follow_redirects: Whether to follow redirects

        Returns:
            Validation result
        """
        async def _validate_single():
            if session is None:
                async with aiohttp.ClientSession(timeout=self.timeout) as temp_session:
                    return await self.validate_url(url, temp_session, follow_redirects)
            else:
                return await self.validate_url(url, session, follow_redirects)

        return await retry_http_operation(_validate_single)

    async def validate_url(self, url: str, session: aiohttp.ClientSession,
                          follow_redirects: bool = True) -> Dict[str, Any]:
        """
        Validate a single URL using HTTP request.

        Args:
            url: URL to validate
            session: aiohttp ClientSession
            follow_redirects: Whether to follow redirects

        Returns:
            Dictionary with validation results
        """
        url = self.url_parser.normalize_url(url)

        if not url:
            return self._create_result(url, False, error="Invalid URL format")

        # Check cache first
        if url in self.cache:
            return self.cache[url].copy()

        self.total_requests += 1

        async with self.semaphore:
            result = await self._perform_http_request(url, session, follow_redirects)

            # Cache successful results
            if result.get('valid', False):
                self.cache[url] = result.copy()
                self.successful_requests += 1
            else:
                self.failed_requests += 1

            return result

    async def _perform_http_request(self, url: str, session: aiohttp.ClientSession,
                                   follow_redirects: bool = True) -> Dict[str, Any]:
        """
        Perform actual HTTP request.

        Args:
            url: URL to request
            session: aiohttp ClientSession
            follow_redirects: Whether to follow redirects

        Returns:
            HTTP request result
        """
        # Try both HTTP and HTTPS
        protocols = ['https://', 'http://']
        final_result = None

        for protocol in protocols:
            test_url = f"{protocol}{url}" if not url.startswith(('http://', 'https://')) else url

            # Rotate user agent
            user_agent = self.user_agents[self.total_requests % len(self.user_agents)]
            headers = {'User-Agent': user_agent}

            try:
                async with session.get(
                    test_url,
                    headers=headers,
                    timeout=self.timeout,
                    allow_redirects=follow_redirects,
                    max_redirects=self.max_redirects if follow_redirects else 0
                ) as response:
                    result = await self._process_response(url, test_url, response)

                    # If we got a successful response, return it
                    if result['valid']:
                        if follow_redirects and str(response.url) != test_url:
                            self.redirects_followed += 1
                        return result

                    # Store the result but continue trying other protocols
                    if final_result is None:
                        final_result = result

            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logger.debug(f"HTTP request failed for {test_url}: {e}")
                error_result = self._create_result(url, False, error=str(e),
                                                 requested_url=test_url)
                if final_result is None:
                    final_result = error_result
                continue

        # Return the best result we got
        return final_result or self._create_result(url, False, error="All protocols failed")

    async def _process_response(self, original_url: str, requested_url: str,
                               response: aiohttp.ClientResponse) -> Dict[str, Any]:
        """
        Process HTTP response and determine validity.

        Args:
            original_url: Original URL requested
            requested_url: Actual URL that was requested
            response: aiohttp response object

        Returns:
            Processed result dictionary
        """
        # Acceptable status codes for valid websites
        # Include success codes and client errors that indicate the server is responding
        # (403, 429, etc. often mean rate limiting/bot detection, but domain exists)
        valid_statuses = {200, 301, 302, 303, 307, 308}

        # Any response under 500 indicates the server is responding (domain exists)
        # Even 403 Forbidden or 429 Too Many Requests mean the domain is valid
        is_valid = response.status in valid_statuses or response.status < 500

        result = {
            'url': original_url,
            'requested_url': requested_url,
            'final_url': str(response.url),
            'status_code': response.status,
            'status_text': response.reason,
            'valid': is_valid,
            'protocol': 'https' if requested_url.startswith('https://') else 'http',
            'response_headers': dict(response.headers),
            'content_type': response.headers.get('Content-Type', ''),
            'server': response.headers.get('Server', ''),
            'content_length': response.headers.get('Content-Length', ''),
        }

        # Add redirect information
        if str(response.url) != requested_url:
            result['redirected'] = True
            result['redirect_chain'] = [requested_url, str(response.url)]
        else:
            result['redirected'] = False

        return result

    def _create_result(self, url: str, valid: bool,
                      error: Optional[str] = None,
                      requested_url: Optional[str] = None,
                      **kwargs) -> Dict[str, Any]:
        """
        Create standardized result dictionary.

        Args:
            url: Original URL
            valid: Whether URL is valid
            error: Error message if any
            requested_url: URL that was actually requested
            **kwargs: Additional result data

        Returns:
            Standardized result dictionary
        """
        result = {
            'url': url,
            'requested_url': requested_url or url,
            'valid': valid,
            'error': error,
            'checked_at': time.time(),
            **kwargs
        }
        return result

    async def validate_batch(self, urls: List[str],
                           follow_redirects: bool = True) -> List[Dict[str, Any]]:
        """
        Validate multiple URLs concurrently.

        Args:
            urls: List of URLs to validate
            follow_redirects: Whether to follow redirects

        Returns:
            List of validation results
        """
        if not urls:
            return []

        logger.info(f"Starting HTTP validation for {len(urls)} URLs")

        connector = aiohttp.TCPConnector(limit=self.semaphore._value * 2, ttl_dns_cache=300)
        timeout = aiohttp.ClientTimeout(total=self.timeout.total)

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            tasks = [self.validate_url(url, session, follow_redirects) for url in urls]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Handle exceptions in results
            processed_results = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"HTTP validation failed for {urls[i]}: {result}")
                    processed_results.append(self._create_result(urls[i], False,
                                                               error=str(result)))
                else:
                    processed_results.append(result)

        valid_count = len([r for r in processed_results if r.get('valid', False)])
        logger.info(f"HTTP validation completed: {valid_count}/{len(urls)} URLs valid")

        return processed_results

    async def validate_with_retry(self, url: str, max_retries: int = 3,
                                backoff_factor: float = 2.0) -> Dict[str, Any]:
        """
        Validate URL with retry logic and exponential backoff.

        Args:
            url: URL to validate
            max_retries: Maximum number of retry attempts
            backoff_factor: Backoff multiplier

        Returns:
            Validation result
        """
        last_result = None

        for attempt in range(max_retries + 1):
            try:
                async with aiohttp.ClientSession(timeout=self.timeout) as session:
                    result = await self.validate_url(url, session)

                    if result.get('valid', False):
                        return result

                    last_result = result

                    # If not the last attempt, wait before retry
                    if attempt < max_retries:
                        wait_time = backoff_factor ** attempt
                        logger.debug(f"Retrying {url} in {wait_time}s (attempt {attempt + 1})")
                        await asyncio.sleep(wait_time)

            except Exception as e:
                logger.debug(f"Retry attempt {attempt + 1} failed for {url}: {e}")
                if attempt == max_retries:
                    return self._create_result(url, False, error=str(e))

        return last_result or self._create_result(url, False, error="All retry attempts failed")

    def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Dictionary with cache stats
        """
        return {
            'cache_size': len(self.cache),
            'total_requests': self.total_requests,
            'cache_hit_rate': len(self.cache) / max(1, self.total_requests)
        }

    def get_validation_stats(self) -> Dict[str, Any]:
        """
        Get validation statistics.

        Returns:
            Dictionary with validation stats
        """
        total_processed = self.successful_requests + self.failed_requests
        return {
            'total_requests': self.total_requests,
            'successful_requests': self.successful_requests,
            'failed_requests': self.failed_requests,
            'success_rate': self.successful_requests / max(1, total_processed),
            'redirects_followed': self.redirects_followed,
            'cache_stats': self.get_cache_stats()
        }

    def clear_cache(self):
        """
        Clear the HTTP cache.
        """
        self.cache.clear()
        logger.info("HTTP cache cleared")
