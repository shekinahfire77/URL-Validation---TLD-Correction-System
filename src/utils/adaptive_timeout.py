"""
Adaptive timeout management for network operations.
Adjusts timeouts based on network conditions and operation type.
"""

import time
import statistics
from typing import Dict, List, Optional, Tuple
from collections import deque
import logging

logger = logging.getLogger(__name__)


class NetworkLatencyTracker:
    """
    Tracks network latency patterns for adaptive timeout calculation.
    """

    def __init__(self, window_size: int = 100):
        """
        Initialize latency tracker.

        Args:
            window_size: Number of recent measurements to keep
        """
        self.latency_measurements: Dict[str, deque] = {}
        self.window_size = window_size
        self.operation_types = ['dns', 'http', 'whois', 'search']

        # Initialize deques for each operation type
        for op_type in self.operation_types:
            self.latency_measurements[op_type] = deque(maxlen=window_size)

    def record_latency(self, operation_type: str, latency: float):
        """
        Record a latency measurement.

        Args:
            operation_type: Type of operation ('dns', 'http', etc.)
            latency: Latency in seconds
        """
        if operation_type in self.latency_measurements:
            self.latency_measurements[operation_type].append(latency)

    def get_average_latency(self, operation_type: str) -> float:
        """
        Get average latency for an operation type.

        Args:
            operation_type: Type of operation

        Returns:
            Average latency in seconds, or default if no data
        """
        measurements = self.latency_measurements.get(operation_type, deque())
        if not measurements:
            # Return defaults based on operation type
            defaults = {
                'dns': 0.1,
                'http': 1.0,
                'whois': 2.0,
                'search': 3.0
            }
            return defaults.get(operation_type, 1.0)

        return statistics.mean(measurements)

    def get_percentile_latency(self, operation_type: str, percentile: float = 95) -> float:
        """
        Get percentile latency for an operation type.

        Args:
            operation_type: Type of operation
            percentile: Percentile to calculate (0-100)

        Returns:
            Percentile latency in seconds
        """
        measurements = list(self.latency_measurements.get(operation_type, deque()))
        if len(measurements) < 5:  # Need minimum samples
            return self.get_average_latency(operation_type)

        return statistics.quantiles(measurements, n=100)[int(percentile) - 1]

    def get_network_quality_score(self) -> float:
        """
        Get overall network quality score (0.0-1.0).

        Returns:
            Network quality score (higher is better)
        """
        if not any(self.latency_measurements.values()):
            return 0.5  # Neutral score with no data

        scores = []
        for op_type in self.operation_types:
            avg_latency = self.get_average_latency(op_type)

            # Expected latencies (lower is better)
            expected_latencies = {
                'dns': 0.2,    # 200ms expected
                'http': 2.0,   # 2s expected
                'whois': 3.0,  # 3s expected
                'search': 5.0  # 5s expected
            }

            expected = expected_latencies.get(op_type, 2.0)

            # Calculate score (1.0 = perfect, 0.0 = very slow)
            if avg_latency <= expected:
                score = 1.0
            elif avg_latency <= expected * 3:
                score = 0.7
            elif avg_latency <= expected * 5:
                score = 0.4
            else:
                score = 0.1

            scores.append(score)

        return statistics.mean(scores) if scores else 0.5


class AdaptiveTimeoutManager:
    """
    Manages adaptive timeouts based on network conditions and operation history.
    """

    def __init__(self,
                 base_timeouts: Optional[Dict[str, float]] = None,
                 max_timeouts: Optional[Dict[str, float]] = None):
        """
        Initialize adaptive timeout manager.

        Args:
            base_timeouts: Base timeouts for each operation type
            max_timeouts: Maximum timeouts for each operation type
        """
        self.latency_tracker = NetworkLatencyTracker()

        # Default timeouts
        self.base_timeouts = base_timeouts or {
            'dns': 5.0,
            'http': 10.0,
            'whois': 15.0,
            'search': 10.0
        }

        self.max_timeouts = max_timeouts or {
            'dns': 15.0,
            'http': 30.0,
            'whois': 45.0,
            'search': 30.0
        }

        # Network quality thresholds
        self.network_thresholds = {
            'fast': 0.8,     # Good network
            'medium': 0.6,   # Average network
            'slow': 0.3      # Poor network
        }

        # Timeout multipliers based on network quality
        self.timeout_multipliers = {
            'fast': 0.8,     # Reduce timeout on fast networks
            'medium': 1.0,   # Standard timeout
            'slow': 1.5      # Increase timeout on slow networks
        }

    def get_adaptive_timeout(self, operation_type: str, domain: Optional[str] = None) -> float:
        """
        Get adaptive timeout for an operation.

        Args:
            operation_type: Type of operation ('dns', 'http', etc.)
            domain: Domain being processed (for regional adjustments)

        Returns:
            Adaptive timeout in seconds
        """
        base_timeout = self.base_timeouts.get(operation_type, 10.0)
        max_timeout = self.max_timeouts.get(operation_type, 30.0)

        # Get network quality
        network_quality = self.latency_tracker.get_network_quality_score()

        # Determine network quality category
        if network_quality >= self.network_thresholds['fast']:
            quality_category = 'fast'
        elif network_quality >= self.network_thresholds['medium']:
            quality_category = 'medium'
        else:
            quality_category = 'slow'

        # Apply multiplier
        multiplier = self.timeout_multipliers[quality_category]
        adaptive_timeout = base_timeout * multiplier

        # Apply regional adjustments
        if domain:
            regional_multiplier = self._get_regional_multiplier(domain)
            adaptive_timeout *= regional_multiplier

        # Cap at maximum
        final_timeout = min(adaptive_timeout, max_timeout)

        # Ensure minimum timeout
        final_timeout = max(final_timeout, 1.0)  # At least 1 second

        logger.debug(f"Adaptive timeout for {operation_type}: {final_timeout:.1f}s "
                    f"(network quality: {quality_category}, base: {base_timeout}s)")

        return final_timeout

    def _get_regional_multiplier(self, domain: str) -> float:
        """
        Get regional timeout multiplier based on domain TLD.

        Args:
            domain: Domain name

        Returns:
            Timeout multiplier
        """
        # Extract TLD
        if '.' in domain:
            tld = domain.split('.')[-1].lower()
        else:
            return 1.0

        # Regional multipliers (higher for potentially slower regions)
        regional_multipliers = {
            # European TLDs - might have slightly higher latency
            'de': 1.1, 'fr': 1.1, 'it': 1.1, 'es': 1.1, 'nl': 1.1,
            'se': 1.1, 'no': 1.1, 'dk': 1.1, 'fi': 1.1, 'pl': 1.1,

            # Asian TLDs - potentially higher latency
            'cn': 1.3, 'jp': 1.2, 'kr': 1.2, 'in': 1.2, 'sg': 1.2,

            # Other international TLDs
            'au': 1.2, 'br': 1.2, 'mx': 1.1, 'ar': 1.1, 'za': 1.1,

            # Local TLDs - no adjustment
            'com': 1.0, 'net': 1.0, 'org': 1.0, 'io': 1.0, 'co': 1.0,
            'us': 1.0, 'uk': 1.0, 'ca': 1.0
        }

        return regional_multipliers.get(tld, 1.0)

    def record_operation_result(self, operation_type: str, latency: float,
                              success: bool, domain: Optional[str] = None):
        """
        Record the result of an operation for learning.

        Args:
            operation_type: Type of operation
            latency: Operation latency in seconds
            success: Whether operation succeeded
            domain: Domain processed (optional)
        """
        # Record latency for network quality assessment
        self.latency_tracker.record_latency(operation_type, latency)

        # Adjust base timeouts based on performance
        if success and latency > 0:
            self._adjust_base_timeout(operation_type, latency)

    def _adjust_base_timeout(self, operation_type: str, latency: float):
        """
        Adjust base timeout based on recent performance.

        Args:
            operation_type: Type of operation
            latency: Recent latency measurement
        """
        current_base = self.base_timeouts[operation_type]
        avg_latency = self.latency_tracker.get_average_latency(operation_type)

        # Gradually adjust base timeout towards 3x average latency
        target_timeout = avg_latency * 3
        adjustment_rate = 0.01  # Very gradual adjustment

        if target_timeout > current_base:
            # Increase timeout if operations are frequently slow
            new_base = current_base + (target_timeout - current_base) * adjustment_rate
        else:
            # Decrease timeout if operations are consistently fast
            new_base = current_base - (current_base - target_timeout) * adjustment_rate

        # Keep within reasonable bounds
        min_timeout = {'dns': 1.0, 'http': 3.0, 'whois': 5.0, 'search': 5.0}
        max_timeout = {'dns': 10.0, 'http': 20.0, 'whois': 30.0, 'search': 20.0}

        new_base = max(min_timeout.get(operation_type, 1.0),
                      min(max_timeout.get(operation_type, 30.0), new_base))

        self.base_timeouts[operation_type] = new_base

    def get_timeout_stats(self) -> Dict[str, any]:
        """
        Get timeout management statistics.

        Returns:
            Dictionary with timeout statistics
        """
        network_quality = self.latency_tracker.get_network_quality_score()

        return {
            'network_quality_score': round(network_quality, 3),
            'current_base_timeouts': self.base_timeouts.copy(),
            'latency_averages': {
                op_type: round(self.latency_tracker.get_average_latency(op_type), 3)
                for op_type in self.latency_tracker.operation_types
            },
            'latency_percentiles': {
                op_type: round(self.latency_tracker.get_percentile_latency(op_type, 95), 3)
                for op_type in self.latency_tracker.operation_types
            }
        }

    def reset_adaptations(self):
        """Reset learned adaptations to defaults."""
        self.base_timeouts = {
            'dns': 5.0,
            'http': 10.0,
            'whois': 15.0,
            'search': 10.0
        }
        logger.info("Adaptive timeouts reset to defaults")


# Global timeout manager instance
_timeout_manager: Optional[AdaptiveTimeoutManager] = None


def get_timeout_manager() -> AdaptiveTimeoutManager:
    """
    Get the global timeout manager instance.

    Returns:
        Adaptive timeout manager instance
    """
    global _timeout_manager

    if _timeout_manager is None:
        _timeout_manager = AdaptiveTimeoutManager()

    return _timeout_manager


def get_adaptive_timeout(operation_type: str, domain: Optional[str] = None) -> float:
    """
    Get adaptive timeout for an operation.

    Args:
        operation_type: Type of operation
        domain: Domain being processed

    Returns:
        Adaptive timeout in seconds
    """
    manager = get_timeout_manager()
    return manager.get_adaptive_timeout(operation_type, domain)


def record_operation_latency(operation_type: str, latency: float, success: bool,
                           domain: Optional[str] = None):
    """
    Record operation latency for learning.

    Args:
        operation_type: Type of operation
        latency: Operation latency in seconds
        success: Whether operation succeeded
        domain: Domain processed
    """
    manager = get_timeout_manager()
    manager.record_operation_result(operation_type, latency, success, domain)



