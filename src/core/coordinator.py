"""
Main orchestration coordinator for URL validation system.
"""

import asyncio
import pandas as pd
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from tqdm.asyncio import tqdm
from pathlib import Path

from .result_manager import ResultManager
from .rate_limiter import AdaptiveRateLimiter
from ..validators.dns_validator import DNSValidator
from ..validators.http_validator import HTTPValidator
from ..validators.whois_validator import WHOISValidator
from ..validators.search_validator import SearchValidator
from ..utils.url_parser import URLParser
from ..utils.tld_generator import TLDGenerator
from ..utils.tld_learning import get_tld_knowledge_base
from ..utils.confidence_scoring import calculate_result_confidence
from ..utils.adaptive_timeout import get_timeout_manager
from ..utils.ai_corrector import get_ai_corrector
from ..config.settings import Settings

logger = logging.getLogger(__name__)


class URLValidationCoordinator:
    """
    Main coordinator that orchestrates the four-layer validation process.
    """

    def __init__(self, config: Settings):
        """
        Initialize the validation coordinator.

        Args:
            config: Application configuration settings
        """
        self.config = config
        self.url_parser = URLParser()
        self.tld_generator = TLDGenerator(enable_expanded=config.ENABLE_EXTENDED_TLDS)

        # Initialize learning and optimization systems
        self.tld_knowledge = get_tld_knowledge_base() if config.ENABLE_DYNAMIC_LEARNING else None
        self.timeout_manager = get_timeout_manager()
        self.ai_corrector = get_ai_corrector(
            api_key=config.AI_API_KEY,
            model=config.AI_MODEL_NAME,
            base_url=config.AI_BASE_URL,
            timeout=config.AI_TIMEOUT
        ) if config.ENABLE_AI_CORRECTION else None

        # Get optimized concurrency limits
        concurrency_limits = self._calculate_optimal_concurrency(config)

        # Initialize validators with optimizations
        dns_servers = config.DNS_SERVERS if config.ENABLE_REGIONAL_DNS else None
        self.dns_validator = DNSValidator(
            concurrent_limit=concurrency_limits['dns'],
            timeout=config.DNS_TIMEOUT,
            dns_servers=dns_servers
        ) if config.ENABLE_DNS_VALIDATION else None

        self.http_validator = HTTPValidator(
            concurrent_limit=concurrency_limits['http'],
            timeout=config.HTTP_TIMEOUT
        ) if config.ENABLE_HTTP_VALIDATION else None

        whois_servers = config.WHOIS_SERVERS if config.ENABLE_WHOIS_ROTATION else None
        self.whois_validator = WHOISValidator(
            qps_limit=config.WHOIS_QPS,
            timeout=config.WHOIS_TIMEOUT,
            cache_ttl=config.WHOIS_CACHE_TTL,
            whois_servers=whois_servers
        ) if config.ENABLE_WHOIS_VALIDATION else None

        # Cloudflare Worker proxy settings for search validation
        cloudflare_workers = config.CLOUDFLARE_WORKERS if config.ENABLE_CLOUDFLARE_PROXY else None
        enable_cloudflare_proxy = config.ENABLE_CLOUDFLARE_PROXY

        self.search_validator = SearchValidator(
            qpm_limit=config.SEARCH_QPM,
            timeout=config.SEARCH_TIMEOUT,
            max_results=config.SEARCH_MAX_RESULTS,
            cloudflare_workers=cloudflare_workers,
            enable_cloudflare_proxy=enable_cloudflare_proxy,
            searxng_base_url=config.SEARXNG_BASE_URL
        ) if config.ENABLE_SEARCH_VALIDATION else None

        # Initialize result manager
        self.result_manager = ResultManager(config.OUTPUT_DIR)

        # Processing statistics
        self.stats = {
            'start_time': None,
            'end_time': None,
            'total_urls': 0,
            'layer_stats': {},
            'errors': [],
            'confidence_scores': [],
            'learning_enabled': config.ENABLE_DYNAMIC_LEARNING
        }

    def _calculate_optimal_concurrency(self, config: Settings) -> Dict[str, int]:
        """
        Calculate optimal concurrency limits based on system resources and network conditions.

        Args:
            config: Configuration settings

        Returns:
            Dictionary with optimal concurrency limits
        """
        import multiprocessing
        cpu_count = multiprocessing.cpu_count()

        # Base concurrency on CPU cores, but cap for network-bound operations
        base_limits = {
            'dns': min(config.DNS_CONCURRENT, cpu_count * 20),      # DNS is very fast
            'http': min(config.HTTP_CONCURRENT, cpu_count * 10),     # HTTP needs more resources
            'whois': min(config.WHOIS_QPS * 2, cpu_count * 2),       # WHOIS is rate-limited
            'search': min(config.SEARCH_QPM // 10, cpu_count * 1)    # Search has strict limits
        }

        # If search validation is enabled, slow down all validators to match search pace
        # This prevents overwhelming the system while search validation catches up
        if config.ENABLE_SEARCH_VALIDATION:
            # Search rate: ~0.5 QPS (30 per minute)
            # Use very conservative limits to prevent rate limiting
            search_based_limit = max(1, config.SEARCH_QPM // 120)  # Convert to very slow rate, min 1

            # Apply very conservative limits when search is enabled
            conservative_limits = {
                'dns': min(base_limits['dns'], search_based_limit * 2),       # Very limited parallelism
                'http': min(base_limits['http'], search_based_limit * 2),      # Very limited parallelism
                'whois': min(base_limits['whois'], search_based_limit * 1),    # Minimal parallelism
                'search': base_limits['search']  # Keep search limit as-is
            }

            logger.info(f"Search validation enabled - using very conservative concurrency limits: {conservative_limits}")
            base_limits = conservative_limits

        # Adjust based on network quality if available
        try:
            network_quality = self.timeout_manager.latency_tracker.get_network_quality_score()

            # Reduce concurrency on poor networks
            if network_quality < 0.5:
                adjustment_factor = 0.7
                for key in base_limits:
                    base_limits[key] = max(1, int(base_limits[key] * adjustment_factor))
                logger.info(f"Reduced concurrency due to poor network quality: {base_limits}")

            # Increase concurrency on excellent networks (but not for search validation)
            elif network_quality > 0.8 and not config.ENABLE_SEARCH_VALIDATION:
                adjustment_factor = 1.2
                for key in ['dns', 'http']:  # Only for non-rate-limited operations
                    base_limits[key] = int(base_limits[key] * adjustment_factor)
                logger.info(f"Increased concurrency due to excellent network quality: {base_limits}")

        except Exception:
            pass  # Use defaults if network quality check fails

        logger.info(f"Calculated optimal concurrency limits: {base_limits}")
        return base_limits

    async def validate_urls_with_retry(self, input_file: str, batch_size: Optional[int] = None) -> Dict[str, Any]:
        """
        Validate URLs with batch retry for failed URLs.

        Args:
            input_file: Path to input CSV file
            batch_size: Processing batch size

        Returns:
            Validation results dictionary
        """
        # First pass
        results = await self.validate_urls(input_file, batch_size)

        # If batch retry is enabled, retry failed URLs
        if False and self.config.ENABLE_BATCH_RETRY and results['summary']['failed_urls'] > 0:  # Temporarily disabled
            logger.info(f"Batch retry enabled. Retrying {results['summary']['failed_urls']} failed URLs...")

            # Extract failed URLs for retry
            failed_urls = []
            for result in results['results']:
                if result.get('final_status') == 'failed':
                    failed_urls.append({
                        'original_url': result['original_url'],
                        'business_name': result.get('business_name', ''),
                        'category': result.get('category', ''),
                        'processed_at': result.get('processed_at', '')
                    })

            if failed_urls:
                # Modify config for retry (higher timeouts, different settings)
                original_timeout = self.config.HTTP_TIMEOUT
                original_dns_timeout = self.config.DNS_TIMEOUT
                original_concurrent = self.config.HTTP_CONCURRENT

                try:
                    # Increase timeouts for retry
                    self.config.HTTP_TIMEOUT *= self.config.BATCH_RETRY_TIMEOUT_MULTIPLIER
                    self.config.DNS_TIMEOUT *= self.config.BATCH_RETRY_TIMEOUT_MULTIPLIER
                    self.config.HTTP_CONCURRENT = min(self.config.BATCH_RETRY_CONCURRENT_LIMIT,
                                                     self.config.HTTP_CONCURRENT)

                    # Reinitialize validators with new settings
                    self._reinitialize_validators_for_retry()

                    # Process failed URLs
                    retry_results = await self._process_failed_urls_batch(failed_urls)

                    # Merge results
                    results = self._merge_retry_results(results, retry_results)

                    logger.info(f"Batch retry completed. Final results: {results['summary']['valid_urls']} valid, "
                              f"{results['summary']['corrected_urls']} corrected, {results['summary']['failed_urls']} failed")

                finally:
                    # Restore original settings
                    self.config.HTTP_TIMEOUT = original_timeout
                    self.config.DNS_TIMEOUT = original_dns_timeout
                    self.config.HTTP_CONCURRENT = original_concurrent

        return results

    def _reinitialize_validators_for_retry(self):
        """Reinitialize validators with modified settings for retry."""
        # This would need to be implemented to update existing validators
        # For now, we'll rely on the modified config values
        pass

    def _merge_retry_results(self, original_results: Dict[str, Any], retry_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Merge original results with retry results."""
        merged_results = original_results.copy()

        # Update results by replacing failed ones with successful retries
        retry_map = {r['original_url']: r for r in retry_results if r.get('final_status') in ['valid', 'corrected']}

        updated_results = []
        for result in original_results['results']:
            url = result['original_url']
            if url in retry_map and result.get('final_status') == 'failed':
                # Replace failed result with successful retry
                updated_results.append(retry_map[url])
                logger.debug(f"Replaced failed result for {url} with successful retry")
            else:
                updated_results.append(result)

        merged_results['results'] = updated_results

        # Recalculate summary
        valid_count = sum(1 for r in updated_results if r.get('final_status') == 'valid')
        corrected_count = sum(1 for r in updated_results if r.get('final_status') == 'corrected')
        failed_count = sum(1 for r in updated_results if r.get('final_status') == 'failed')

        merged_results['summary'] = {
            'total_processed': len(updated_results),
            'valid_urls': valid_count,
            'corrected_urls': corrected_count,
            'failed_urls': failed_count,
            'success_rate': (valid_count + corrected_count) / len(updated_results) if updated_results else 0.0
        }

        return merged_results

    async def _process_failed_urls_batch(self, failed_urls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Process a batch of previously failed URLs."""
        if not failed_urls:
            return []

        logger.info(f"Processing {len(failed_urls)} failed URLs in retry batch")

        # Process in smaller batches to avoid overwhelming
        batch_size = min(25, len(failed_urls))
        results = []

        for i in range(0, len(failed_urls), batch_size):
            batch = failed_urls[i:i + batch_size]
            batch_results = await self._process_batch(batch)
            results.extend(batch_results)

            # Small delay between batches
            await asyncio.sleep(0.1)

        return results

    async def validate_urls(self, input_file: str, batch_size: Optional[int] = None) -> Dict[str, Any]:
        """
        Main validation orchestration method.

        Args:
            input_file: Path to input CSV file
            batch_size: Batch size for processing (uses config default if None)

        Returns:
            Processing results and statistics
        """
        self.stats['start_time'] = datetime.now()

        try:
            # Load input data
            urls_data = await self._load_input_data(input_file)
            self.stats['total_urls'] = len(urls_data)

            if not urls_data:
                logger.warning("No URLs to process")
                return self._finalize_results()

            batch_size = batch_size or self.config.BATCH_SIZE
            logger.info(f"Starting validation of {len(urls_data)} URLs in batches of {batch_size}")

            # Process URLs in batches
            processed_results = []
            for i in range(0, len(urls_data), batch_size):
                batch = urls_data[i:i + batch_size]
                logger.info(f"Processing batch {i//batch_size + 1}/{(len(urls_data) + batch_size - 1)//batch_size}")

                batch_results = await self._process_batch(batch)
                processed_results.extend(batch_results)

                # Progress update
                if self.config.ENABLE_PROGRESS_BAR:
                    print(f"Completed batch {i//batch_size + 1}: {len(batch_results)} results")

            # Store results
            await self.result_manager.add_batch_results(processed_results)

            # Export results
            export_results = await self.result_manager.export_all_results()

            logger.info("Validation completed successfully")
            return self._finalize_results(export_results)

        except Exception as e:
            error_msg = f"Validation failed: {str(e)}"
            logger.error(error_msg)
            self.stats['errors'].append(error_msg)
            return self._finalize_results()

    async def _load_input_data(self, input_file: str) -> List[Dict[str, Any]]:
        """
        Load and validate input data from CSV file.

        Args:
            input_file: Path to input CSV file

        Returns:
            List of URL data dictionaries
        """
        try:
            if not Path(input_file).exists():
                raise FileNotFoundError(f"Input file not found: {input_file}")

            df = pd.read_csv(input_file)

            # Validate required columns
            required_columns = ['url', 'business_name']
            missing_columns = [col for col in required_columns if col not in df.columns]

            if missing_columns:
                raise ValueError(f"Missing required columns: {missing_columns}")

            # Convert to list of dictionaries
            urls_data = []
            for _, row in df.iterrows():
                url_data = {
                    'original_url': str(row['url']).strip(),
                    'business_name': str(row['business_name']).strip(),
                    'category': str(row.get('category', '')).strip(),
                    'processed_at': datetime.now().isoformat()
                }
                urls_data.append(url_data)

            logger.info(f"Loaded {len(urls_data)} URLs from {input_file}")
            return urls_data

        except Exception as e:
            logger.error(f"Failed to load input data: {e}")
            raise

    async def _process_batch(self, batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Process a batch of URLs through all validation layers.

        Args:
            batch: Batch of URL data

        Returns:
            List of processed results
        """
        # Layer 1: DNS Validation
        dns_results = await self._layer_dns_validation(batch)

        # Filter URLs that passed DNS validation
        dns_passed = [result for result in dns_results if result.get('valid', False)]

        # Layer 2: HTTP Validation
        http_results = await self._layer_http_validation(dns_passed)

        # Combine results so far
        combined_results = []

        # Process results from both layers
        for original_item in batch:
            url = original_item['original_url']

            # Find DNS result
            dns_result = next((r for r in dns_results if r.get('domain') == self.url_parser.extract_domain(url)), None)

            if not dns_result or not dns_result.get('valid', False):
                # Failed DNS validation
                result = self._create_failed_result(original_item, "dns", "DNS resolution failed")
                combined_results.append(result)
                continue

            # Find HTTP result
            http_result = next((r for r in http_results if r.get('url') == url), None)

            if not http_result or not http_result.get('valid', False):
                # Multi-stage fallback validation
                fallback_result = await self._multi_stage_fallback_validation(original_item, dns_result, http_result)
                combined_results.append(fallback_result)
            else:
                # Passed HTTP validation
                result = self._create_success_result(original_item, http_result['final_url'], "http", http_result)
                combined_results.append(result)

        return combined_results

    async def _multi_stage_fallback_validation(self, url_data: Dict[str, Any],
                                             dns_result: Optional[Dict] = None,
                                             http_result: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Multi-stage fallback validation strategy for URLs that failed HTTP validation.

        Args:
            url_data: Original URL data
            dns_result: DNS validation result (if available)
            http_result: HTTP validation result (if available)

        Returns:
            Validation result from best available fallback
        """
        url = url_data['original_url']
        business_type = url_data.get('category', '')
        domain = self.url_parser.extract_domain(url)

        # Stage 1: Try WHOIS validation (checks if domain is registered)
        if self.whois_validator and domain:
            try:
                whois_result = await self.whois_validator.validate_domain(domain)
                if whois_result.get('registered', False):
                    # Domain is registered, create corrected result
                    corrected_url = f"https://{domain}"
                    return self._create_corrected_result(url_data, corrected_url, "whois", whois_result)
            except Exception as e:
                logger.debug(f"WHOIS fallback failed for {domain}: {e}")

        # Stage 2: Try intelligent search-based correction
        if self.search_validator:
            try:
                business_name = url_data.get('business_name', '')
                if business_name:
                    corrected_domain = await self.search_validator.find_correct_domain(
                        business_name, domain or url, business_type
                    )
                    if corrected_domain and corrected_domain != domain:
                        corrected_url = f"https://{corrected_domain}"
                        return self._create_corrected_result(url_data, corrected_url, "search")
            except Exception as e:
                logger.debug(f"Search fallback failed for {url}: {e}")

        # Stage 3: Try additional TLD variations with learning
        if self.tld_knowledge and domain:
            try:
                # Get learned TLD recommendations
                learned_tlds = self.tld_knowledge.get_recommended_tlds(business_type, max_recommendations=3)
                domain_name = self.url_parser.get_domain_parts(domain)[0]

                if domain_name:
                    for tld in learned_tlds:
                        if tld != domain.split('.')[-1] if '.' in domain else '':
                            candidate_domain = f"{domain_name}.{tld}"
                            if candidate_domain != domain:
                                # Quick DNS check for candidate
                                if self.dns_validator:
                                    dns_check = await self.dns_validator.validate_domain(candidate_domain)
                                    if dns_check.get('valid', False):
                                        corrected_url = f"https://{candidate_domain}"
                                        return self._create_corrected_result(url_data, corrected_url, "tld_learning")
            except Exception as e:
                logger.debug(f"TLD learning fallback failed for {domain}: {e}")

        # Stage 4: Try common TLD corrections
        if domain:
            try:
                domain_name = self.url_parser.get_domain_parts(domain)[0]
                if domain_name:
                    # Common corrections for frequently mistyped TLDs
                    common_corrections = {
                        '.con': '.com',
                        '.org': '.com',  # Sometimes people use wrong TLD
                        '.net': '.com',
                        '.co': '.com'
                    }

                    current_tld = '.' + domain.split('.')[-1] if '.' in domain else ''
                    if current_tld in common_corrections:
                        corrected_tld = common_corrections[current_tld]
                        candidate_domain = f"{domain_name}{corrected_tld}"

                        # Quick DNS check
                        if self.dns_validator:
                            dns_check = await self.dns_validator.validate_domain(candidate_domain)
                            if dns_check.get('valid', False):
                                corrected_url = f"https://{candidate_domain}"
                                return self._create_corrected_result(url_data, corrected_url, "common_correction")
            except Exception as e:
                logger.debug(f"Common correction fallback failed for {domain}: {e}")

        # Stage 5: Try AI-powered domain correction
        if self.ai_corrector and self.ai_corrector.is_available():
            try:
                business_name = url_data.get('business_name', '')
                if business_name:
                    ai_suggestions = await self.ai_corrector.suggest_domains(
                        business_name, business_type, domain
                    )

                    for suggested_domain in ai_suggestions[:2]:  # Try top 2 AI suggestions
                        if suggested_domain != domain:
                            # Quick DNS check for AI suggestion
                            if self.dns_validator:
                                dns_check = await self.dns_validator.validate_domain(suggested_domain)
                                if dns_check.get('valid', False):
                                    corrected_url = f"https://{suggested_domain}"
                                    return self._create_corrected_result(
                                        url_data, corrected_url, "ai_correction"
                                    )
            except Exception as e:
                logger.debug(f"AI correction fallback failed for {url}: {e}")

        # All fallbacks failed - create failed result
        error_reason = "All validation methods failed"
        if http_result and http_result.get('error'):
            error_reason = f"HTTP validation failed: {http_result['error']}"

        return self._create_failed_result(url_data, "fallback", error_reason)

    async def _layer_dns_validation(self, urls_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Layer 1: DNS validation with TLD variations.

        Args:
            urls_data: List of URL data

        Returns:
            DNS validation results
        """
        if not self.dns_validator:
            return []

        start_time = datetime.now()

        # Generate domains to test (original + TLD variations)
        domains_to_test = []
        for item in urls_data:
            url = item['original_url']
            domain = self.url_parser.extract_domain(url)

            if domain:
                # Add original domain
                domains_to_test.append(domain)

                # Generate TLD variations with smart prioritization
                business_type = item.get('category', '')
                variations = self.tld_generator.prioritize_tlds(
                    domain,
                    business_type,
                    self.config
                )
                domains_to_test.extend(variations[:5])  # Limit variations

        # Remove duplicates while preserving order
        seen = set()
        unique_domains = []
        for domain in domains_to_test:
            if domain not in seen:
                seen.add(domain)
                unique_domains.append(domain)

        logger.debug(f"DNS validation: testing {len(unique_domains)} domains")

        # Perform DNS validation
        dns_results = await self.dns_validator.validate_batch(unique_domains)

        # Update stats
        self._update_layer_stats('dns', start_time, len(unique_domains), dns_results)

        return dns_results

    async def _layer_http_validation(self, dns_passed: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Layer 2: HTTP validation for DNS-resolved domains.

        Args:
            dns_passed: Domains that passed DNS validation

        Returns:
            HTTP validation results
        """
        if not self.http_validator:
            return []

        start_time = datetime.now()

        # Extract URLs from DNS results
        urls_to_test = []
        for dns_result in dns_passed:
            domain = dns_result.get('domain', '')
            if domain:
                # Try both http and https
                urls_to_test.append(f"https://{domain}")
                urls_to_test.append(f"http://{domain}")

        if not urls_to_test:
            return []

        logger.debug(f"HTTP validation: testing {len(urls_to_test)} URLs")

        # Perform HTTP validation
        http_results = await self.http_validator.validate_batch(urls_to_test)

        # Update stats
        self._update_layer_stats('http', start_time, len(urls_to_test), http_results)

        return http_results

    async def _layer_whois_search_validation(self, url_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Layer 3 & 4: WHOIS and Search validation for failed HTTP URLs.

        Args:
            url_data: Original URL data

        Returns:
            Validation result if successful, None otherwise
        """
        business_name = url_data.get('business_name', '')
        original_url = url_data.get('original_url', '')

        # Try WHOIS validation first
        if self.whois_validator:
            start_time = datetime.now()
            domain = self.url_parser.extract_domain(original_url)

            if domain:
                whois_result = await self.whois_validator.validate_domain(domain)
                self._update_layer_stats('whois', start_time, 1, [whois_result])

                if whois_result.get('registered', False):
                    # Domain is registered, might be valid
                    result = self._create_success_result(url_data, f"https://{domain}", "whois")
                    return result

        # Try search validation
        if self.search_validator:
            start_time = datetime.now()
            corrected_domain = await self.search_validator.find_correct_domain(
                business_name, original_url
            )
            self._update_layer_stats('search', start_time, 1, [{'found': corrected_domain is not None}])

            if corrected_domain:
                corrected_url = self.url_parser.reconstruct_url(corrected_domain)
                result = self._create_corrected_result(url_data, corrected_url, "search")
                return result

        return None

    def _create_success_result(self, url_data: Dict[str, Any], final_url: str,
                              validation_method: str, validation_details: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Create a successful validation result with confidence scoring.

        Args:
            url_data: Original URL data
            final_url: Final validated URL
            validation_method: Method that validated the URL
            validation_details: Additional validation details for confidence scoring

        Returns:
            Success result dictionary
        """
        # Create comprehensive validation result for confidence scoring
        full_validation_result = {
            'dns_valid': validation_method in ['dns', 'http', 'whois', 'search'],
            'http_valid': validation_method == 'http',
            'whois_valid': validation_method == 'whois',
            'search_match': validation_method == 'search',
            **(validation_details or {})
        }

        # Calculate confidence score
        confidence_info = calculate_result_confidence(
            full_validation_result,
            url_data.get('category'),
            adaptive=self.config.ENABLE_CONFIDENCE_SCORING
        )

        # Record for learning if enabled
        if self.config.ENABLE_DYNAMIC_LEARNING and self.tld_knowledge:
            domain = self.url_parser.extract_domain(final_url)
            if domain:
                tld = domain.split('.')[-1] if '.' in domain else ''
                self.tld_knowledge.record_validation_result(
                    domain, tld, True, url_data.get('category')
                )

        result = {
            **url_data,
            'final_url': final_url,
            'final_status': 'valid',
            'validation_method': validation_method,
            'confidence_score': confidence_info['score'],
            'confidence_category': confidence_info.get('category', 'unknown'),
            'correction_needed': False,
            'validation_details': validation_details
        }

        # Add confidence score to stats for analysis
        self.stats['confidence_scores'].append(confidence_info['score'])

        return result

    def _create_corrected_result(self, url_data: Dict[str, Any], corrected_url: str,
                                correction_method: str, validation_details: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Create a corrected URL result with confidence scoring.

        Args:
            url_data: Original URL data
            corrected_url: Corrected URL
            correction_method: Method that found the correction
            validation_details: Additional validation details

        Returns:
            Correction result dictionary
        """
        # Create validation result for confidence scoring
        full_validation_result = {
            'dns_valid': correction_method in ['dns', 'whois', 'search'],
            'http_valid': False,  # Corrections typically don't have HTTP validation
            'whois_valid': correction_method == 'whois',
            'search_match': correction_method == 'search',
            **(validation_details or {})
        }

        # Calculate confidence score (corrections typically have lower confidence)
        confidence_info = calculate_result_confidence(
            full_validation_result,
            url_data.get('category'),
            adaptive=self.config.ENABLE_CONFIDENCE_SCORING
        )

        # Adjust confidence down for corrections (they're less certain)
        adjusted_score = confidence_info['score'] * 0.8

        # Record for learning if enabled
        if self.config.ENABLE_DYNAMIC_LEARNING and self.tld_knowledge:
            corrected_domain = self.url_parser.extract_domain(corrected_url)
            if corrected_domain:
                tld = corrected_domain.split('.')[-1] if '.' in corrected_domain else ''
                self.tld_knowledge.record_validation_result(
                    corrected_domain, tld, True, url_data.get('category')
                )

        result = {
            **url_data,
            'final_url': corrected_url,
            'final_status': 'corrected',
            'validation_method': correction_method,
            'confidence_score': round(adjusted_score, 3),
            'confidence_category': confidence_info.get('category', 'unknown'),
            'correction_needed': True,
            'original_domain': self.url_parser.extract_domain(url_data['original_url']),
            'corrected_domain': self.url_parser.extract_domain(corrected_url),
            'validation_details': validation_details
        }

        # Add confidence score to stats for analysis
        self.stats['confidence_scores'].append(adjusted_score)

        return result

    def _create_failed_result(self, url_data: Dict[str, Any], stage: str,
                             reason: str) -> Dict[str, Any]:
        """
        Create a failed validation result.

        Args:
            url_data: Original URL data
            stage: Validation stage where it failed
            reason: Failure reason

        Returns:
            Failure result dictionary
        """
        return {
            **url_data,
            'final_status': 'failed',
            'validation_stage': stage,
            'failure_reason': reason,
            'confidence_score': 0.0
        }

    def _update_layer_stats(self, layer: str, start_time: datetime,
                           total_processed: int, results: List[Dict[str, Any]]):
        """
        Update statistics for a validation layer.

        Args:
            layer: Layer name
            start_time: Layer start time
            total_processed: Total items processed
            results: Layer results
        """
        duration = (datetime.now() - start_time).total_seconds()

        if layer not in self.stats['layer_stats']:
            self.stats['layer_stats'][layer] = {
                'total_processed': 0,
                'successful': 0,
                'failed': 0,
                'total_time': 0.0,
                'avg_time_per_item': 0.0
            }

        layer_stats = self.stats['layer_stats'][layer]
        layer_stats['total_processed'] += total_processed
        layer_stats['total_time'] += duration

        # Count successful results
        if layer in ['dns', 'http']:
            successful = len([r for r in results if r.get('valid', False)])
        elif layer == 'whois':
            successful = len([r for r in results if r.get('registered', False)])
        elif layer == 'search':
            successful = len([r for r in results if r.get('found', False)])
        else:
            successful = 0

        layer_stats['successful'] += successful
        layer_stats['failed'] += (total_processed - successful)

        # Calculate average time
        if layer_stats['total_processed'] > 0:
            layer_stats['avg_time_per_item'] = layer_stats['total_time'] / layer_stats['total_processed']

    def _finalize_results(self, export_results: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Finalize processing results and statistics.

        Args:
            export_results: Export file paths

        Returns:
            Final results dictionary
        """
        self.stats['end_time'] = datetime.now()

        if self.stats['start_time']:
            self.stats['total_duration_seconds'] = (
                self.stats['end_time'] - self.stats['start_time']
            ).total_seconds()

        # Update result manager stats
        self.result_manager.update_processing_stats(self.stats)

        final_results = {
            'stats': self.stats,
            'summary': self.result_manager.get_summary_stats(),
            'export_files': export_results or {},
            'errors': self.stats['errors']
        }

        return final_results

    async def validate_single_url(self, url: str, business_name: str = "",
                                 category: str = "") -> Dict[str, Any]:
        """
        Validate a single URL for testing purposes.

        Args:
            url: URL to validate
            business_name: Business name (optional)
            category: Business category (optional)

        Returns:
            Validation result
        """
        url_data = {
            'original_url': url,
            'business_name': business_name,
            'category': category,
            'processed_at': datetime.now().isoformat()
        }

        batch_results = await self._process_batch([url_data])
        return batch_results[0] if batch_results else {}

    def get_processing_stats(self) -> Dict[str, Any]:
        """
        Get current processing statistics.

        Returns:
            Processing statistics
        """
        return {
            **self.stats,
            'layer_stats': self.stats.get('layer_stats', {}),
            'current_results': self.result_manager.get_summary_stats()
        }

    async def cleanup(self):
        """
        Cleanup resources and caches.
        """
        # Close AI corrector session
        if self.ai_corrector:
            try:
                await self.ai_corrector.close()
            except Exception as e:
                logger.warning(f"Error closing AI corrector: {e}")

        # Close search validator sessions
        if self.search_validator:
            try:
                await self.search_validator.close()
            except Exception as e:
                logger.warning(f"Error closing search validator: {e}")

        # Clear validator caches
        if self.dns_validator:
            self.dns_validator.clear_cache()
        if self.http_validator:
            self.http_validator.clear_cache()
        if self.whois_validator:
            self.whois_validator.clear_cache()

        # Clear results
        self.result_manager.clear_results()

        logger.info("Coordinator cleanup completed")
