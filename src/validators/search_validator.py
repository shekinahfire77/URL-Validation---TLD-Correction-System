"""
Search validator for URL validation system using SearXNG meta-search engine.
"""

import asyncio
import re
import logging
from typing import Optional, List, Dict, Any, Tuple
from urllib.parse import urlparse, urljoin, quote
import aiohttp
import json

logger = logging.getLogger(__name__)

# Fallback to DuckDuckGo if SearXNG fails
try:
    from duckduckgo_search import DDGS
    DDGS_AVAILABLE = True
except ImportError:
    DDGS_AVAILABLE = False
    logger.warning("duckduckgo-search not available, SearXNG-only mode")

from ..core.rate_limiter import AdaptiveRateLimiter
from ..utils.url_parser import URLParser
from ..utils.business_rules import enhance_search_queries


class SearXNGClient:
    """
    Client for SearXNG search engine API.
    SearXNG is a privacy-respecting, open-source metasearch engine.
    """

    def __init__(self, base_url: str = "https://searx.org", timeout: int = 30):
        """
        Initialize SearXNG client.

        Args:
            base_url: Base URL of SearXNG instance (default: public instance)
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.session = None

    async def __aenter__(self):
        """Async context manager entry."""
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    async def initialize(self):
        """Initialize aiohttp session."""
        if self.session is None:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )

    async def close(self):
        """Close aiohttp session."""
        if self.session:
            await self.session.close()
            self.session = None

    async def search(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Perform search using SearXNG API.

        Args:
            query: Search query
            max_results: Maximum number of results to return

        Returns:
            List of search results
        """
        if not self.session:
            await self.initialize()

        try:
            # SearXNG API parameters
            params = {
                'q': query,
                'format': 'json',
                'categories': 'general',
                'engines': 'google,bing,duckduckgo',  # Use multiple engines for better results
                'language': 'en',
                'safesearch': '0',
                'time_range': '',
            }

            search_url = f"{self.base_url}/search"
            logger.debug(f"SearXNG search URL: {search_url} with query: {query}")

            headers = {
                'User-Agent': 'Mozilla/5.0 (compatible; URL-Validator/1.0)',
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'en-US,en;q=0.9',
                'Referer': self.base_url + '/',
                'Origin': self.base_url,
            }

            async with self.session.get(search_url, params=params, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    results = data.get('results', [])[:max_results]

                    # Format results similar to DDGS
                    formatted_results = []
                    for result in results:
                        formatted_results.append({
                            'title': result.get('title', ''),
                            'url': result.get('url', ''),
                            'body': result.get('content', ''),
                            'hostname': urlparse(result.get('url', '')).netloc
                        })

                    logger.debug(f"SearXNG returned {len(formatted_results)} results for query: {query}")
                    return formatted_results
                else:
                    logger.warning(f"SearXNG API returned status {response.status}")
                    return []

        except Exception as e:
            logger.error(f"SearXNG search failed: {e}")
            return []


class DuckDuckGoClient:
    """
    Fallback client for DuckDuckGo search API.
    """

    def __init__(self, timeout: int = 30, proxies: Optional[List[str]] = None, enable_rotation: bool = False):
        """
        Initialize DuckDuckGo client.

        Args:
            timeout: Request timeout in seconds
            proxies: List of proxy servers for rotation
            enable_rotation: Whether to rotate proxies
        """
        self.timeout = timeout
        self.proxies = proxies or []
        self.enable_rotation = enable_rotation
        self.proxy_index = 0
        self.ddgs = None
        self._initialize()

    def _initialize(self):
        """Initialize DDGS client."""
        try:
            if DDGS_AVAILABLE:
                self.ddgs = DDGS(timeout=self.timeout)  # Initialize without proxies
                logger.info("DuckDuckGo client initialized")
            else:
                raise ImportError("duckduckgo-search not available")
        except Exception as e:
            logger.error(f"Failed to initialize DuckDuckGo client: {e}")
            self.ddgs = None

    def _get_rotating_proxy(self) -> Optional[Dict[str, str]]:
        """Get the next proxy in rotation."""
        if not self.enable_rotation or not self.proxies:
            return None

        proxy_url = self.proxies[self.proxy_index % len(self.proxies)]
        self.proxy_index = (self.proxy_index + 1) % len(self.proxies)

        if proxy_url.startswith('http://') or proxy_url.startswith('https://'):
            return {'http': proxy_url, 'https': proxy_url}
        elif proxy_url.startswith('socks'):
            return {'http': proxy_url, 'https': proxy_url}
        return None

    def search(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Perform search using DuckDuckGo with proxy rotation.

        Args:
            query: Search query
            max_results: Maximum number of results to return

        Returns:
            List of search results
        """
        if not DDGS_AVAILABLE:
            return []

        try:
            # Get rotating proxy
            proxy = self._get_rotating_proxy()

            # Create DDGS instance with proxy (if available)
            if proxy:
                ddgs_instance = DDGS(timeout=self.timeout, proxies=proxy)
                logger.debug(f"Using rotating proxy for DuckDuckGo search: {proxy}")
            else:
                ddgs_instance = DDGS(timeout=self.timeout)

            results = list(ddgs_instance.text(query, max_results=max_results))

            # Format results to match SearXNG format
            formatted_results = []
            for result in results:
                formatted_results.append({
                    'title': result.get('title', ''),
                    'url': result.get('href', ''),
                    'body': result.get('body', ''),
                    'hostname': urlparse(result.get('href', '')).netloc
                })

            return formatted_results

        except Exception as e:
            logger.error(f"DuckDuckGo search failed: {e}")
            return []


class CloudflareWorkerClient:
    """
    Client for making requests through Cloudflare Workers as reverse proxies.
    """

    def __init__(self, worker_urls: List[str], timeout: int = 30, enable_rotation: bool = True):
        """
        Initialize Cloudflare Worker client.

        Args:
            worker_urls: List of Cloudflare Worker URLs to rotate through
            timeout: Request timeout in seconds
            enable_rotation: Whether to rotate through workers
        """
        self.worker_urls = worker_urls or []
        self.timeout = timeout
        self.enable_rotation = enable_rotation
        self.current_worker_index = 0

        # Initialize aiohttp session
        self.session = None
        self._initialize_session()

        logger.info(f"Cloudflare Worker client initialized with {len(self.worker_urls)} workers")

    def _initialize_session(self):
        """Initialize aiohttp session for making requests."""
        try:
            import aiohttp
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )
        except ImportError:
            logger.warning("aiohttp not available for Cloudflare Worker client")
            self.session = None

    def _get_next_worker_url(self) -> Optional[str]:
        """Get the next worker URL in rotation."""
        if not self.enable_rotation or not self.worker_urls:
            return None

        worker_url = self.worker_urls[self.current_worker_index % len(self.worker_urls)]
        self.current_worker_index = (self.current_worker_index + 1) % len(self.worker_urls)
        return worker_url

    async def search(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Perform search through Cloudflare Worker proxy.

        Args:
            query: Search query
            max_results: Maximum number of results to return

        Returns:
            List of search results
        """
        if not self.session or not self.worker_urls:
            logger.debug("Cloudflare Worker client not available")
            return []

        worker_url = self._get_next_worker_url()
        if not worker_url:
            logger.debug("No worker URL available")
            return []

        try:
            # Construct the request URL for search through the worker
            # The worker expects a 'q' parameter with the search query
            request_url = f"{worker_url}?q={quote(query)}&format=json"

            logger.debug(f"Making search request through Cloudflare Worker: {request_url}")

            async with self.session.get(request_url) as response:
                if response.status == 200:
                    # Get the JSON response from DuckDuckGo API
                    json_data = await response.json()

                    # Parse DuckDuckGo JSON API response
                    results = self._parse_duckduckgo_json(json_data, max_results)

                    # Add worker info to results
                    for result in results:
                        result['_worker_used'] = worker_url

                    return results
                else:
                    logger.error(f"Cloudflare Worker request failed with status: {response.status}")
                    return []

        except Exception as e:
            logger.error(f"Cloudflare Worker search failed: {e}")
            return []

    def _parse_duckduckgo_json(self, json_data: Dict[str, Any], max_results: int) -> List[Dict[str, Any]]:
        """
        Parse DuckDuckGo JSON API response into structured format.
        """
        results = []

        try:
            logger.debug(f"DuckDuckGo JSON keys: {list(json_data.keys())}")

            # DuckDuckGo JSON API structure
            # Look for RelatedTopics and Results
            related_topics = json_data.get('RelatedTopics', [])
            results_list = json_data.get('Results', [])

            logger.debug(f"Found {len(results_list)} main results, {len(related_topics)} related topics")

            # Process main results first
            for result in results_list[:max_results]:
                if 'Text' in result and 'FirstURL' in result:
                    results.append({
                        'title': result.get('Text', ''),
                        'url': result.get('FirstURL', ''),
                        'body': '',  # DDG API doesn't provide snippets for main results
                        'hostname': urlparse(result.get('FirstURL', '')).netloc
                    })
                    logger.debug(f"Added main result: {result.get('Text', '')}")

            # If we don't have enough results, add from related topics
            if len(results) < max_results:
                for topic in related_topics[:max_results - len(results)]:
                    if 'Text' in topic and 'FirstURL' in topic:
                        results.append({
                            'title': topic.get('Text', ''),
                            'url': topic.get('FirstURL', ''),
                            'body': '',  # DDG API doesn't provide snippets for related topics
                            'hostname': urlparse(topic.get('FirstURL', '')).netloc
                        })
                        logger.debug(f"Added related topic: {topic.get('Text', '')}")

                    # Handle nested topics (topics can contain sub-topics)
                    elif 'Topics' in topic:
                        for sub_topic in topic['Topics'][:max_results - len(results)]:
                            if 'Text' in sub_topic and 'FirstURL' in sub_topic:
                                results.append({
                                    'title': sub_topic.get('Text', ''),
                                    'url': sub_topic.get('FirstURL', ''),
                                    'body': '',
                                    'hostname': urlparse(sub_topic.get('FirstURL', '')).netloc
                                })
                                logger.debug(f"Added sub-topic: {sub_topic.get('Text', '')}")

        except Exception as e:
            logger.error(f"Failed to parse DuckDuckGo JSON: {e}")
            logger.error(f"JSON data: {json_data}")

        logger.debug(f"Returning {len(results)} parsed results")
        return results[:max_results]

    async def close(self):
        """Close the aiohttp session."""
        if self.session:
            await self.session.close()
            self.session = None


class SearchValidator:
    """
    Intelligent verification using SearXNG meta-search engine API.
    """

    def __init__(self, qpm_limit: float = 30, timeout: int = 10,
                 max_results: int = 5, cloudflare_workers: Optional[List[str]] = None,
                 enable_cloudflare_proxy: bool = True, searxng_base_url: str = "https://search.bus-hit.me"):
        """
        Initialize search validator.

        Args:
            qpm_limit: Queries per minute limit
            timeout: Search timeout in seconds
            max_results: Maximum search results to analyze
            cloudflare_workers: List of Cloudflare Worker URLs for proxy rotation
            enable_cloudflare_proxy: Whether to use Cloudflare Workers for proxy rotation
            searxng_base_url: Base URL for SearXNG instance
        """
        self.rate_limiter = AdaptiveRateLimiter(qps_limit=qpm_limit/60)
        self.timeout = timeout
        self.max_results = max_results
        self.cloudflare_workers = cloudflare_workers or []
        self.enable_cloudflare_proxy = enable_cloudflare_proxy
        self.searxng_base_url = searxng_base_url

        # Initialize search clients
        self.searxng = None
        self.duckduckgo = None
        self.search_enabled = False
        self.preferred_engine = "searxng"  # Try SearXNG first, fallback to DuckDuckGo
        self.consecutive_searxng_failures = 0
        self.max_searxng_failures = 5  # Switch to DDG after this many failures

        self._initialize_clients()

        self.url_parser = URLParser()

        # Domain extraction regex
        self.domain_pattern = re.compile(r'https?://(?:www\.)?([^/]+)')

        # Statistics
        self.total_searches = 0
        self.successful_searches = 0
        self.failed_searches = 0
        self.corrections_found = 0

    def _initialize_clients(self):
        """Initialize search clients with fallback support."""
        # Try SearXNG first
        try:
            self.searxng = SearXNGClient(
                base_url=self.searxng_base_url,
                timeout=self.timeout
            )
            logger.info(f"SearXNG client initialized with base URL: {self.searxng_base_url}")
        except Exception as e:
            logger.warning(f"SearXNG client initialization failed: {e}")
            self.searxng = None

        # Initialize Cloudflare Worker client for proxy rotation
        self.cloudflare_client = None
        if self.enable_cloudflare_proxy and self.cloudflare_workers:
            try:
                self.cloudflare_client = CloudflareWorkerClient(
                    worker_urls=self.cloudflare_workers,
                    timeout=self.timeout,
                    enable_rotation=True
                )
                logger.info(f"Cloudflare Worker client initialized with {len(self.cloudflare_workers)} workers")
            except Exception as e:
                logger.warning(f"Cloudflare Worker client initialization failed: {e}")
                self.cloudflare_client = None

        # Initialize DuckDuckGo as fallback (without proxy rotation)
        self.duckduckgo = None
        if DDGS_AVAILABLE:
            try:
                self.duckduckgo = DuckDuckGoClient(
                    timeout=self.timeout,
                    proxies=None,  # No direct proxy rotation
                    enable_rotation=False
                )
                if self.duckduckgo.ddgs:
                    logger.info("DuckDuckGo client initialized as fallback")
                else:
                    logger.warning("DuckDuckGo client initialization failed")
                    self.duckduckgo = None
            except Exception as e:
                logger.warning(f"DuckDuckGo client initialization failed: {e}")
                self.duckduckgo = None
        else:
            logger.warning("DuckDuckGo not available (missing duckduckgo-search package)")

        # Enable search if at least one client is available
        self.search_enabled = (self.searxng is not None) or (self.duckduckgo is not None)

        if not self.search_enabled:
            logger.error("No search clients available. Install duckduckgo-search package or configure working SearXNG instance.")
        elif self.searxng and self.duckduckgo:
            logger.info("Both SearXNG and DuckDuckGo clients available - will use SearXNG with DDG fallback")
        elif self.searxng:
            logger.info("Only SearXNG client available")
        elif self.duckduckgo:
            logger.info("Only DuckDuckGo client available")
            self.preferred_engine = "duckduckgo"


    async def find_correct_domain(self, business_name: str,
                                  suspected_domain: str,
                                  business_type: Optional[str] = None,
                                  search_variations: bool = True) -> Optional[str]:
        """
        Find the correct domain for a business using search.

        Args:
            business_name: Name of the business
            suspected_domain: Current suspected domain
            search_variations: Whether to search for domain variations

        Returns:
            Correct domain if found, None otherwise
        """
        if not business_name or not self.search_enabled or not self.searxng:
            return None

        self.total_searches += 1

        # Apply rate limiting
        await self.rate_limiter.acquire()

        try:
            # Generate search queries
            queries = self._generate_search_queries(business_name, suspected_domain, business_type)

            all_domains = []
            search_results = []

            # Execute searches
            for query in queries:
                results = await self._perform_search(query)
                if results:
                    search_results.extend(results)

                    # Extract domains from results
                    for result in results:
                        domains = self._extract_domains_from_result(result)
                        all_domains.extend(domains)

            if not all_domains:
                self.failed_searches += 1
                return None

            # Score and rank domains
            scored_domains = self._score_domains(all_domains, suspected_domain, business_name)

            if scored_domains:
                self.successful_searches += 1
                top_domain = scored_domains[0][0]

                # Check if it's different from suspected domain
                if self._domains_different(suspected_domain, top_domain):
                    self.corrections_found += 1

                return top_domain

        except Exception as e:
            logger.error(f"Search validation failed for {business_name}: {e}")
            self.failed_searches += 1

        return None

    def _generate_search_queries(self, business_name: str, suspected_domain: str,
                                business_type: Optional[str] = None) -> List[str]:
        """
        Generate enhanced search queries using business rules.

        Args:
            business_name: Business name
            suspected_domain: Suspected domain
            business_type: Business type for enhanced queries

        Returns:
            List of search queries
        """
        # Use business rules to enhance queries
        enhanced_queries = enhance_search_queries(business_name, business_type)

        # Add domain-specific queries if available
        if suspected_domain:
            domain_name = self.url_parser.extract_domain(suspected_domain)
            if domain_name:
                # Add some domain-specific searches
                enhanced_queries.extend([
                    f'"{business_name}" {domain_name}',
                    f'{business_name} official {domain_name}'
                ])

        # Remove duplicates and limit
        unique_queries = list(set(enhanced_queries))
        return unique_queries[:4]  # Allow up to 4 queries

    async def _perform_search(self, query: str) -> List[Dict[str, Any]]:
        """
        Perform search with fallback support (SearXNG -> DuckDuckGo).

        Args:
            query: Search query

        Returns:
            List of search results
        """
        if not self.search_enabled:
            logger.debug("Search not available")
            return []

        # Try preferred engine first (SearXNG)
        if self.preferred_engine == "searxng" and self.searxng:
            try:
                logger.debug(f"Trying SearXNG search for: {query}")
                results = await asyncio.wait_for(
                    self.searxng.search(query, max_results=self.max_results),
                    timeout=self.timeout
                )

                if results:
                    self.consecutive_searxng_failures = 0  # Reset failure counter
                    return results
                else:
                    self.consecutive_searxng_failures += 1
                    logger.debug(f"SearXNG returned no results for: {query}")

            except Exception as e:
                self.consecutive_searxng_failures += 1
                logger.debug(f"SearXNG search failed for '{query}': {e}")

        # Try Cloudflare Worker proxy as secondary option
        if self.cloudflare_client and self.enable_cloudflare_proxy:
            try:
                logger.debug(f"Trying Cloudflare Worker search for: {query}")
                results = await asyncio.wait_for(
                    self.cloudflare_client.search(query, max_results=self.max_results),
                    timeout=self.timeout
                )
                if results:
                    logger.debug(f"Cloudflare Worker search succeeded for: {query}")
                    return results
            except Exception as e:
                logger.debug(f"Cloudflare Worker search failed for '{query}': {e}")

        # Check if we should switch to DuckDuckGo permanently
        if (self.consecutive_searxng_failures >= self.max_searxng_failures and
            self.duckduckgo and self.duckduckgo.ddgs):
            logger.info(f"SearXNG failed {self.consecutive_searxng_failures} times, switching to DuckDuckGo permanently")
            self.preferred_engine = "duckduckgo"

        # Try DuckDuckGo as final fallback
        if self.duckduckgo and self.duckduckgo.ddgs:
            try:
                logger.debug(f"Trying DuckDuckGo fallback search for: {query}")
                # DuckDuckGo is synchronous, run in thread pool
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    # Fallback if no running loop (shouldn't happen in async context)
                    loop = asyncio.get_event_loop()
                results = await asyncio.wait_for(
                    loop.run_in_executor(None, lambda: self.duckduckgo.search(query, max_results=self.max_results)),
                    timeout=self.timeout
                )
                return results or []
            except Exception as e:
                logger.debug(f"DuckDuckGo search failed for '{query}': {e}")

        logger.debug(f"All search engines failed for query: {query}")
        return []


    def _extract_domains_from_result(self, result: Dict[str, Any]) -> List[str]:
        """
        Extract domains from search result.

        Args:
            result: Search result dictionary

        Returns:
            List of domains found
        """
        domains = []

        # Extract from URL
        href = result.get('href', '')
        if href:
            domain = self._extract_domain_from_url(href)
            if domain:
                domains.append(domain)

        # Extract from body text (look for URLs)
        body = result.get('body', '')
        if body:
            found_domains = self.domain_pattern.findall(body)
            domains.extend(found_domains)

        return list(set(domains))  # Remove duplicates

    def _extract_domain_from_url(self, url: str) -> Optional[str]:
        """
        Extract domain from URL.

        Args:
            url: URL string

        Returns:
            Domain string or None
        """
        try:
            parsed = urlparse(url)
            if parsed.netloc:
                domain = parsed.netloc.lower()
                # Remove www prefix
                domain = re.sub(r'^www\.', '', domain)
                return domain
        except Exception:
            pass

        # Fallback regex extraction
        match = self.domain_pattern.search(url)
        if match:
            return match.group(1).lower()

        return None

    def _score_domains(self, domains: List[str], suspected_domain: str,
                      business_name: str) -> List[Tuple[str, int]]:
        """
        Score domains based on relevance and trustworthiness.

        Args:
            domains: List of domains to score
            suspected_domain: Original suspected domain
            business_name: Business name

        Returns:
            List of (domain, score) tuples, sorted by score descending
        """
        scored = []

        for domain in domains:
            score = 0

            # Skip invalid domains
            if not domain or len(domain) < 4:
                continue

            # Prefer domains that match business name keywords
            business_keywords = set(re.findall(r'\w+', business_name.lower()))
            domain_words = set(re.findall(r'\w+', domain.lower()))

            keyword_matches = len(business_keywords.intersection(domain_words))
            score += keyword_matches * 10

            # Prefer common TLDs
            if domain.endswith(('.com', '.org', '.net')):
                score += 5

            # Prefer .com over others
            if domain.endswith('.com'):
                score += 3

            # Penalize suspected domain if it's clearly wrong
            if suspected_domain and domain == self.url_parser.extract_domain(suspected_domain):
                score -= 2

            # Penalize very long domains
            if len(domain) > 50:
                score -= 5

            # Penalize domains with numbers (often spam/scams)
            if re.search(r'\d', domain):
                score -= 3

            scored.append((domain, score))

        # Sort by score descending
        scored.sort(key=lambda x: x[1], reverse=True)

        return scored

    def _domains_different(self, domain1: str, domain2: str) -> bool:
        """
        Check if two domains are different.

        Args:
            domain1: First domain
            domain2: Second domain

        Returns:
            True if domains are different
        """
        d1 = self.url_parser.extract_domain(domain1) if domain1 else ""
        d2 = self.url_parser.extract_domain(domain2) if domain2 else ""

        return d1 != d2

    async def validate_business_domains(self, businesses: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """
        Validate domains for multiple businesses.

        Args:
            businesses: List of dicts with 'name' and 'domain' keys

        Returns:
            List of validation results
        """
        if not businesses:
            return []

        logger.info(f"Starting search validation for {len(businesses)} businesses")

        results = []

        for business in businesses:
            name = business.get('name', '')
            domain = business.get('domain', '')

            result = {
                'business_name': name,
                'original_domain': domain,
                'corrected_domain': None,
                'validation_method': 'search'
            }

            try:
                corrected = await self.find_correct_domain(name, domain)

                if corrected and self._domains_different(domain, corrected):
                    result['corrected_domain'] = corrected
                    result['correction_found'] = True
                else:
                    result['correction_found'] = False

            except Exception as e:
                logger.error(f"Search validation failed for {name}: {e}")
                result['error'] = str(e)
                result['correction_found'] = False

            results.append(result)

        corrections_count = len([r for r in results if r.get('correction_found', False)])
        logger.info(f"Search validation completed: {corrections_count}/{len(businesses)} corrections found")

        return results

    def get_search_stats(self) -> Dict[str, Any]:
        """
        Get search statistics.

        Returns:
            Dictionary with search stats
        """
        total_processed = self.successful_searches + self.failed_searches
        return {
            'total_searches': self.total_searches,
            'successful_searches': self.successful_searches,
            'failed_searches': self.failed_searches,
            'success_rate': self.successful_searches / max(1, total_processed),
            'corrections_found': self.corrections_found,
            'correction_rate': self.corrections_found / max(1, self.successful_searches),
            'rate_limiter_stats': self.rate_limiter.get_stats()
        }

    def reset_stats(self):
        """
        Reset search statistics.
        """
        self.total_searches = 0
        self.successful_searches = 0
        self.failed_searches = 0
        self.corrections_found = 0

    async def close(self):
        """
        Close all client sessions and cleanup resources.
        """
        try:
            if self.searxng:
                await self.searxng.close()
            if self.cloudflare_client:
                await self.cloudflare_client.close()
            # DuckDuckGo doesn't have a session to close
            logger.debug("SearchValidator sessions closed")
        except Exception as e:
            logger.warning(f"Error closing SearchValidator sessions: {e}")
