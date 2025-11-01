"""
AI-powered domain correction using OpenRouter API.
Provides intelligent domain suggestions for business names.
"""

import re
import logging
import json
from typing import List, Optional, Dict, Any
import aiohttp
import asyncio
from urllib.parse import urljoin

from ..core.rate_limiter import AdaptiveRateLimiter

logger = logging.getLogger(__name__)


class AICorrector:
    """
    AI-powered domain name corrector using OpenRouter API.
    Generates domain suggestions based on business names and context.
    """

    def __init__(self, api_key: Optional[str] = None, model: str = "meta-llama/llama-3.1-8b-instruct",
                 base_url: str = "https://openrouter.ai/api/v1", timeout: int = 30):
        """
        Initialize AI corrector with OpenRouter.

        Args:
            api_key: OpenRouter API key (optional for free models)
            model: Model to use (default: microsoft/wizardlm-2-8x22b - good for free tier)
            base_url: OpenRouter API base URL
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.session = None
        self.initialized = False

        # Rate limiter for AI requests (very conservative for free tier)
        self.rate_limiter = AdaptiveRateLimiter(qps_limit=0.1)  # 1 request per 10 seconds

        # Initialize session
        self._initialize_session()

    def _initialize_session(self):
        """Initialize aiohttp session."""
        try:
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "URL-Validator/1.0"
            }

            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            else:
                logger.warning("No OpenRouter API key provided. AI correction will be disabled.")
                logger.info("To enable AI correction, get a free API key from https://openrouter.ai/keys")
                self.initialized = False
                return

            # Create connector with proper SSL handling
            connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)

            self.session = aiohttp.ClientSession(
                headers=headers,
                connector=connector,
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )

            self.initialized = True
            logger.info(f"OpenRouter AI corrector initialized with model: {self.model}")

        except Exception as e:
            logger.warning(f"Failed to initialize OpenRouter session: {e}")
            logger.warning("AI correction will be disabled")
            self.initialized = False

    async def suggest_domains(self, business_name: str, category: Optional[str] = None,
                             existing_domain: Optional[str] = None) -> List[str]:
        """
        Suggest domain names for a business using OpenRouter API.

        Args:
            business_name: Name of the business
            category: Business category (optional)
            existing_domain: Existing domain to improve upon (optional)

        Returns:
            List of suggested domain names
        """
        if not self.initialized or not self.session:
            return []

        try:
            # Apply rate limiting before making AI request
            await self.rate_limiter.acquire()

            # Create prompt for domain generation
            prompt = self._create_domain_prompt(business_name, category, existing_domain)

            # Make API call to OpenRouter
            response_data = await self._call_openrouter_api(prompt)

            if not response_data:
                return []

            # Extract domain names from response
            generated_text = response_data.get('choices', [{}])[0].get('message', {}).get('content', '')
            logger.debug(f"AI raw response: {generated_text}")
            domains = self._extract_domains_from_text(generated_text)
            logger.debug(f"Extracted domains: {domains}")

            # Filter and rank domains (TLD-only changes)
            valid_domains = self._filter_and_rank_domains(domains, business_name, existing_domain)

            # Record successful AI request
            self.rate_limiter.record_success()

            logger.debug(f"AI suggested {len(valid_domains)} TLD-only domains for '{existing_domain}'")
            return valid_domains[:3]  # Return top 3 TLD alternatives

        except Exception as e:
            logger.error(f"AI domain suggestion failed for '{business_name}': {e}")
            # Record failed AI request for rate limiter
            self.rate_limiter.record_error()
            return []

    async def _call_openrouter_api(self, prompt: str) -> Optional[Dict[str, Any]]:
        """Make API call to OpenRouter."""
        try:
            # OpenRouter uses /api/v1/chat/completions
            url = f"{self.base_url}/chat/completions"

            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "max_tokens": 200,
                "temperature": 0.7,
                "top_p": 0.9
            }

            logger.debug(f"Making OpenRouter API call to: {url}")
            async with self.session.post(url, json=payload) as response:
                logger.debug(f"OpenRouter response status: {response.status}")
                if response.status == 200:
                    return await response.json()
                else:
                    error_text = await response.text()
                    logger.warning(f"OpenRouter API error: {response.status} - {error_text}")

                    # Handle different error types
                    if response.status == 401:
                        logger.error("OpenRouter authentication failed - check API key")
                        self.initialized = False  # Disable for auth issues
                        return None
                    elif response.status == 403:
                        logger.warning("OpenRouter access forbidden - may be banned or quota exceeded")
                        self.initialized = False  # Disable for access issues
                        return None
                    elif response.status == 429:
                        logger.info("OpenRouter rate limited - will retry later due to rate limiter")
                        # Don't disable entirely, let rate limiter handle it
                        return None
                    else:
                        # For other errors, just return None
                        return None

        except Exception as e:
            logger.error(f"OpenRouter API call failed: {e}")
            return None

    def _create_domain_prompt(self, business_name: str, category: Optional[str],
                            existing_domain: Optional[str]) -> str:
        """Create a prompt for TLD-only domain correction."""
        if not existing_domain:
            return ""

        # Extract the domain name without TLD
        domain_parts = existing_domain.split('.')
        if len(domain_parts) < 2:
            return ""

        base_domain = domain_parts[0]  # e.g., "autonation" from "autonation.com"

        prompt = f"The domain '{existing_domain}' is not working. Suggest alternative TLDs (top-level domains) for the same domain name '{base_domain}'."

        if category:
            prompt += f" This is for a {category} business."

        prompt += f" Only change the TLD, keep '{base_domain}' exactly the same. Suggest TLDs like .net, .org, .io, .co, .info, etc."
        prompt += f" Return only the suggested domains, one per line, in format: {base_domain}.tld"

        return prompt

    def _extract_domains_from_text(self, text: str) -> List[str]:
        """Extract domain names from generated text."""
        logger.debug(f"Original text: {text}")

        # Remove markdown formatting first
        text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)  # Remove **bold** formatting
        logger.debug(f"After markdown removal: {text}")

        # Look for domain patterns - simple approach
        # Match word.tld or word.co.tld patterns
        domain_pattern = r'\b([a-zA-Z0-9][a-zA-Z0-9-]*\.[a-zA-Z]{2,}(?:\.[a-zA-Z]{2,})?)\b'
        matches = re.findall(domain_pattern, text)
        logger.debug(f"Regex matches: {matches}")

        domains = []
        for match in matches:
            # Clean up the domain
            domain = match.strip('.').strip()
            if len(domain) > 3 and '.' in domain:  # Basic validation
                domains.append(domain)

        logger.debug(f"Final domains: {domains}")
        return list(set(domains))  # Remove duplicates

    def _filter_and_rank_domains(self, domains: List[str], business_name: str,
                               original_domain: Optional[str] = None) -> List[str]:
        """Filter and rank TLD-only domain suggestions."""
        if not domains or not original_domain:
            return []

        # Extract the base domain name from the original domain
        original_parts = original_domain.split('.')
        if len(original_parts) < 2:
            return []

        base_domain = original_parts[0].lower()  # e.g., "autonation"

        filtered_domains = []

        for domain in domains:
            domain = domain.lower().strip()

            # Split domain into parts
            domain_parts = domain.split('.')
            if len(domain_parts) < 2:
                continue

            candidate_base = domain_parts[0]
            candidate_tld = domain_parts[-1]

            # MUST have the exact same base domain name
            if candidate_base != base_domain:
                logger.debug(f"Rejected {domain}: base domain '{candidate_base}' != '{base_domain}'")
                continue

            # Must have a valid TLD
            valid_tlds = {'com', 'net', 'org', 'io', 'co', 'info', 'biz', 'us', 'uk', 'de', 'fr', 'it', 'es', 'ca', 'au', 'jp', 'cn', 'in', 'br', 'mx'}
            if candidate_tld not in valid_tlds:
                logger.debug(f"Rejected {domain}: invalid TLD '{candidate_tld}'")
                continue

            # Cannot be the same as original domain
            if domain == original_domain.lower():
                logger.debug(f"Rejected {domain}: same as original domain")
                continue

            # Score based on TLD preference
            score = 0
            if candidate_tld in ['com', 'net', 'org']:
                score = 10  # Most common/popular TLDs
            elif candidate_tld in ['io', 'co']:
                score = 8   # Tech/business popular
            elif candidate_tld in ['info', 'biz']:
                score = 5   # Generic but less common
            else:
                score = 3   # Country TLDs

            filtered_domains.append((domain, score))

        # Sort by score (highest first)
        filtered_domains.sort(key=lambda x: x[1], reverse=True)

        result_domains = [domain for domain, score in filtered_domains]
        logger.debug(f"TLD-only filtering: {len(result_domains)} domains kept from {len(domains)} suggestions")
        return result_domains

    def is_available(self) -> bool:
        """Check if AI correction is available."""
        return self.initialized and self.session is not None

    async def cleanup(self):
        """Cleanup resources."""
        if self.session:
            await self.session.close()
            self.session = None
            self.initialized = False

    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the loaded model."""
        return {
            'model': self.model,
            'api_key_set': bool(self.api_key),
            'base_url': self.base_url,
            'timeout': self.timeout,
            'initialized': self.initialized,
            'rate_limiter_stats': self.rate_limiter.get_stats() if hasattr(self, 'rate_limiter') else None
        }

    async def close(self):
        """
        Close the aiohttp session and cleanup resources.
        Alias for cleanup() for consistency with other validators.
        """
        await self.cleanup()


# Global AI corrector instance
_ai_corrector: Optional[AICorrector] = None


def get_ai_corrector(api_key: Optional[str] = None, model: Optional[str] = None,
                    base_url: Optional[str] = None, timeout: Optional[int] = None) -> AICorrector:
    """
    Get the global AI corrector instance.

    Args:
        api_key: OpenRouter API key
        model: Model name
        base_url: API base URL
        timeout: Request timeout

    Returns:
        AI corrector instance
    """
    global _ai_corrector

    if _ai_corrector is None:
        _ai_corrector = AICorrector(
            api_key=api_key,
            model=model or "meta-llama/llama-3.2-3b-instruct:free",
            base_url=base_url or "https://openrouter.ai/api/v1",
            timeout=timeout or 30
        )

    return _ai_corrector


async def suggest_domains_ai(business_name: str, category: Optional[str] = None,
                            existing_domain: Optional[str] = None) -> List[str]:
    """
    Global function to suggest domains using AI.

    Args:
        business_name: Business name
        category: Business category
        existing_domain: Existing domain

    Returns:
        List of suggested domains
    """
    corrector = get_ai_corrector()
    return await corrector.suggest_domains(business_name, category, existing_domain)

