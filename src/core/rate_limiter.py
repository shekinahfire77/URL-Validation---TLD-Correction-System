"""
Adaptive rate limiter with semaphores for URL validation system.
"""

import asyncio
from collections import deque
from typing import Optional, Dict, Any
import time
import logging

logger = logging.getLogger(__name__)


class AdaptiveRateLimiter:
    """
    Adaptive rate limiter using deque-based tracking with burst handling.
    """

    def __init__(self, qps_limit: float, burst_size: Optional[int] = None,
                 adaptive: bool = True, backoff_factor: float = 1.5):
        """
        Initialize the rate limiter.

        Args:
            qps_limit: Queries per second limit
            burst_size: Maximum burst size (defaults to qps_limit)
            adaptive: Whether to use adaptive rate limiting
            backoff_factor: Backoff multiplier for adaptive limiting
        """
        self.qps_limit = qps_limit
        self.burst_size = burst_size or int(qps_limit * 2)
        self.adaptive = adaptive
        self.backoff_factor = backoff_factor

        # Track call timestamps
        self.call_times = deque(maxlen=self.burst_size)
        self._lock = asyncio.Lock()

        # Adaptive parameters
        self.consecutive_errors = 0
        self.current_backoff = 1.0
        self.last_error_time = 0

        # Statistics
        self.total_calls = 0
        self.throttled_calls = 0

    async def acquire(self) -> bool:
        """
        Acquire permission to make a request.

        Returns:
            True if acquired, False if should retry later
        """
        async with self._lock:
            now = time.time()

            # Remove old timestamps outside the 1-second window
            while self.call_times and now - self.call_times[0] > 1.0:
                self.call_times.popleft()

            # Check if we're at the rate limit
            if len(self.call_times) >= self.qps_limit:
                # Calculate wait time
                sleep_time = 1.0 - (now - self.call_times[0])
                if sleep_time > 0:
                    self.throttled_calls += 1
                    await asyncio.sleep(sleep_time)

                # Update now after sleep
                now = time.time()

                # Clean timestamps again after sleep
                while self.call_times and now - self.call_times[0] > 1.0:
                    self.call_times.popleft()

            # Add current call timestamp
            self.call_times.append(now)
            self.total_calls += 1

            return True

    async def acquire_with_timeout(self, timeout: float = 30.0) -> bool:
        """
        Acquire with timeout to prevent indefinite waiting.

        Args:
            timeout: Maximum time to wait in seconds

        Returns:
            True if acquired within timeout, False otherwise
        """
        start_time = time.time()

        while (time.time() - start_time) < timeout:
            if await self.acquire():
                return True
            await asyncio.sleep(0.1)  # Small sleep to prevent busy waiting

        return False

    def record_error(self):
        """
        Record an error for adaptive rate limiting.
        """
        if not self.adaptive:
            return

        self.consecutive_errors += 1
        self.last_error_time = time.time()

        # Increase backoff on consecutive errors
        if self.consecutive_errors >= 3:
            self.current_backoff = min(self.current_backoff * self.backoff_factor, 10.0)
            logger.warning(f"Increasing backoff to {self.current_backoff}s due to {self.consecutive_errors} consecutive errors")

    def record_success(self):
        """
        Record a successful call for adaptive rate limiting.
        """
        if not self.adaptive:
            return

        if self.consecutive_errors > 0:
            self.consecutive_errors = max(0, self.consecutive_errors - 1)

            # Gradually reduce backoff on success
            if self.consecutive_errors == 0:
                self.current_backoff = max(1.0, self.current_backoff / self.backoff_factor)

    async def wait_for_cooldown(self):
        """
        Wait for adaptive cooldown period after errors.
        """
        if not self.adaptive or self.consecutive_errors == 0:
            return

        cooldown_time = min(self.current_backoff, 5.0)  # Cap at 5 seconds
        await asyncio.sleep(cooldown_time)

    def get_stats(self) -> Dict[str, Any]:
        """
        Get rate limiter statistics.

        Returns:
            Dictionary with rate limiter stats
        """
        return {
            "qps_limit": self.qps_limit,
            "burst_size": self.burst_size,
            "total_calls": self.total_calls,
            "throttled_calls": self.throttled_calls,
            "throttle_rate": self.throttled_calls / max(1, self.total_calls),
            "current_queue_size": len(self.call_times),
            "consecutive_errors": self.consecutive_errors,
            "current_backoff": self.current_backoff,
            "adaptive_enabled": self.adaptive
        }

    def reset_error_count(self):
        """
        Reset the error counter for adaptive limiting.
        """
        self.consecutive_errors = 0
        self.current_backoff = 1.0


class BurstRateLimiter:
    """
    Simple burst rate limiter for high-throughput scenarios.
    """

    def __init__(self, max_burst: int, refill_rate: float):
        """
        Initialize burst rate limiter.

        Args:
            max_burst: Maximum burst capacity
            refill_rate: Tokens refilled per second
        """
        self.max_burst = max_burst
        self.refill_rate = refill_rate
        self.tokens = max_burst
        self.last_refill = time.time()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: int = 1) -> bool:
        """
        Acquire tokens from the burst limiter.

        Args:
            tokens: Number of tokens to acquire

        Returns:
            True if tokens acquired, False otherwise
        """
        async with self._lock:
            now = time.time()

            # Refill tokens based on elapsed time
            elapsed = now - self.last_refill
            refill_amount = elapsed * self.refill_rate
            self.tokens = min(self.max_burst, self.tokens + refill_amount)
            self.last_refill = now

            # Check if we have enough tokens
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True

            return False

    def get_available_tokens(self) -> float:
        """
        Get current available tokens.

        Returns:
            Number of available tokens
        """
        return self.tokens


class CompositeRateLimiter:
    """
    Combines multiple rate limiters for complex scenarios.
    """

    def __init__(self, limiters: Dict[str, AdaptiveRateLimiter]):
        """
        Initialize composite rate limiter.

        Args:
            limiters: Dictionary of named rate limiters
        """
        self.limiters = limiters
        self._lock = asyncio.Lock()

    async def acquire_all(self) -> bool:
        """
        Acquire from all limiters.

        Returns:
            True if all acquired successfully
        """
        async with self._lock:
            results = await asyncio.gather(
                *[limiter.acquire() for limiter in self.limiters.values()],
                return_exceptions=True
            )

            # Check if any failed
            for result in results:
                if isinstance(result, Exception) or result is False:
                    return False

            return True

    def get_limiter_stats(self) -> Dict[str, Dict[str, Any]]:
        """
        Get stats for all limiters.

        Returns:
            Dictionary with stats for each limiter
        """
        return {
            name: limiter.get_stats()
            for name, limiter in self.limiters.items()
        }
