"""
Intelligent retry utilities with exponential backoff and jitter.
"""

import asyncio
import random
import logging
from typing import Callable, Any, Optional, TypeVar, Union
from functools import wraps

logger = logging.getLogger(__name__)

T = TypeVar('T')


class RetryConfig:
    """Configuration for retry behavior."""

    def __init__(self,
                 max_attempts: int = 3,
                 base_delay: float = 1.0,
                 max_delay: float = 60.0,
                 backoff_factor: float = 2.0,
                 jitter: bool = True,
                 jitter_factor: float = 0.1,
                 retry_exceptions: tuple = (Exception,)):
        """
        Initialize retry configuration.

        Args:
            max_attempts: Maximum number of retry attempts
            base_delay: Base delay between retries in seconds
            max_delay: Maximum delay between retries in seconds
            backoff_factor: Exponential backoff multiplier
            jitter: Whether to add random jitter to delays
            jitter_factor: Factor for jitter randomization (0.0-1.0)
            retry_exceptions: Tuple of exceptions that trigger retries
        """
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.jitter = jitter
        self.jitter_factor = jitter_factor
        self.retry_exceptions = retry_exceptions


async def smart_retry(func: Callable[..., T],
                      config: RetryConfig,
                      *args, **kwargs) -> T:
    """
    Retry a function with exponential backoff and jitter.

    Args:
        func: Function to retry
        config: Retry configuration
        *args: Positional arguments for function
        **kwargs: Keyword arguments for function

    Returns:
        Function result

    Raises:
        Last exception encountered if all retries fail
    """
    last_exception = None

    for attempt in range(config.max_attempts):
        try:
            result = await func(*args, **kwargs)
            return result

        except config.retry_exceptions as e:
            last_exception = e

            if attempt < config.max_attempts - 1:  # Don't delay on last attempt
                delay = _calculate_delay(attempt, config)
                logger.debug(f"Retry attempt {attempt + 1} failed for {func.__name__}: {e}. "
                           f"Retrying in {delay:.2f}s...")
                await asyncio.sleep(delay)
            else:
                logger.debug(f"All retry attempts failed for {func.__name__}: {e}")

    # All retries failed
    raise last_exception


def _calculate_delay(attempt: int, config: RetryConfig) -> float:
    """
    Calculate delay for retry attempt.

    Args:
        attempt: Current attempt number (0-based)
        config: Retry configuration

    Returns:
        Delay in seconds
    """
    # Exponential backoff
    delay = config.base_delay * (config.backoff_factor ** attempt)

    # Cap at maximum delay
    delay = min(delay, config.max_delay)

    # Add jitter if enabled
    if config.jitter:
        jitter_range = delay * config.jitter_factor
        jitter = random.uniform(-jitter_range, jitter_range)
        delay += jitter
        delay = max(0.1, delay)  # Minimum 100ms delay

    return delay


def retry_async(config: Optional[RetryConfig] = None):
    """
    Decorator for async functions with retry logic.

    Args:
        config: Retry configuration (uses defaults if None)

    Returns:
        Decorated function
    """
    if config is None:
        config = RetryConfig()

    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await smart_retry(func, config, *args, **kwargs)
        return wrapper
    return decorator


class AdaptiveRetryConfig(RetryConfig):
    """Adaptive retry configuration that learns from success/failure patterns."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.success_count = 0
        self.failure_count = 0
        self.consecutive_failures = 0
        self.adaptation_enabled = True

    def record_success(self):
        """Record a successful operation."""
        self.success_count += 1
        self.consecutive_failures = 0

        # Gradually reduce base delay on consistent success
        if self.success_count > 10 and self.base_delay > 0.5:
            self.base_delay *= 0.9
            logger.debug(f"Reduced base delay to {self.base_delay}s due to success streak")

    def record_failure(self):
        """Record a failed operation."""
        self.failure_count += 1
        self.consecutive_failures += 1

        # Increase base delay on consecutive failures
        if self.consecutive_failures >= 3 and self.base_delay < 10.0:
            self.base_delay *= 1.2
            logger.debug(f"Increased base delay to {self.base_delay}s due to failures")

    async def adaptive_retry(self, func: Callable[..., T], *args, **kwargs) -> T:
        """
        Perform adaptive retry with learning.

        Args:
            func: Function to retry
            *args: Function arguments
            **kwargs: Function keyword arguments

        Returns:
            Function result
        """
        try:
            result = await smart_retry(func, self, *args, **kwargs)
            if self.adaptation_enabled:
                self.record_success()
            return result
        except Exception as e:
            if self.adaptation_enabled:
                self.record_failure()
            raise e


# Pre-configured retry configurations for common use cases
DNS_RETRY_CONFIG = RetryConfig(
    max_attempts=3,
    base_delay=0.5,
    max_delay=5.0,
    backoff_factor=2.0,
    retry_exceptions=(Exception,)
)

HTTP_RETRY_CONFIG = RetryConfig(
    max_attempts=2,
    base_delay=1.0,
    max_delay=10.0,
    backoff_factor=1.5,
    retry_exceptions=(Exception,)
)

WHOIS_RETRY_CONFIG = RetryConfig(
    max_attempts=2,
    base_delay=2.0,
    max_delay=15.0,
    backoff_factor=2.0,
    retry_exceptions=(Exception,)
)

SEARCH_RETRY_CONFIG = RetryConfig(
    max_attempts=1,  # Search is often rate-limited, so fewer retries
    base_delay=5.0,
    max_delay=30.0,
    backoff_factor=2.0,
    retry_exceptions=(Exception,)
)


async def retry_dns_operation(func: Callable[..., T], *args, **kwargs) -> T:
    """Retry DNS operation with appropriate configuration."""
    return await smart_retry(func, DNS_RETRY_CONFIG, *args, **kwargs)


async def retry_http_operation(func: Callable[..., T], *args, **kwargs) -> T:
    """Retry HTTP operation with appropriate configuration."""
    return await smart_retry(func, HTTP_RETRY_CONFIG, *args, **kwargs)


async def retry_whois_operation(func: Callable[..., T], *args, **kwargs) -> T:
    """Retry WHOIS operation with appropriate configuration."""
    return await smart_retry(func, WHOIS_RETRY_CONFIG, *args, **kwargs)


async def retry_search_operation(func: Callable[..., T], *args, **kwargs) -> T:
    """Retry search operation with appropriate configuration."""
    return await smart_retry(func, SEARCH_RETRY_CONFIG, *args, **kwargs)



