"""
Dynamic TLD learning system for URL validation.
Learns successful TLD patterns and adapts recommendations over time.
"""

import json
import os
import logging
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from pathlib import Path

logger = logging.getLogger(__name__)


class TLDPattern:
    """Represents a TLD usage pattern."""

    def __init__(self, tld: str):
        self.tld = tld
        self.success_count = 0
        self.failure_count = 0
        self.business_patterns: Dict[str, int] = defaultdict(int)
        self.last_updated = 0

    @property
    def success_rate(self) -> float:
        """Calculate success rate for this TLD."""
        total = self.success_count + self.failure_count
        return self.success_count / max(1, total)

    @property
    def confidence_score(self) -> float:
        """Calculate confidence score based on usage and success."""
        total_usage = self.success_count + self.failure_count
        if total_usage < 5:  # Not enough data
            return 0.5

        # Weight recent success more heavily
        base_score = self.success_rate
        usage_bonus = min(0.2, total_usage / 100)  # Cap at 0.2 bonus

        return min(1.0, base_score + usage_bonus)

    def record_success(self, business_type: Optional[str] = None):
        """Record a successful usage."""
        self.success_count += 1
        self.last_updated = os.times()[4] if hasattr(os, 'times') else 0

        if business_type:
            self.business_patterns[business_type] += 1

    def record_failure(self, business_type: Optional[str] = None):
        """Record a failed usage."""
        self.failure_count += 1
        self.last_updated = os.times()[4] if hasattr(os, 'times') else 0

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            'tld': self.tld,
            'success_count': self.success_count,
            'failure_count': self.failure_count,
            'business_patterns': dict(self.business_patterns),
            'last_updated': self.last_updated
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'TLDPattern':
        """Create from dictionary."""
        pattern = cls(data['tld'])
        pattern.success_count = data.get('success_count', 0)
        pattern.failure_count = data.get('failure_count', 0)
        pattern.business_patterns = defaultdict(int, data.get('business_patterns', {}))
        pattern.last_updated = data.get('last_updated', 0)
        return pattern


class TLDKnowledgeBase:
    """
    Knowledge base for TLD success patterns.
    Learns and adapts TLD recommendations over time.
    """

    def __init__(self, storage_path: Optional[str] = None):
        """
        Initialize TLD knowledge base.

        Args:
            storage_path: Path to store learning data
        """
        self.storage_path = Path(storage_path) if storage_path else None
        self.patterns: Dict[str, TLDPattern] = {}
        self.business_insights: Dict[str, Dict[str, float]] = defaultdict(dict)
        self.total_validations = 0
        self.learning_enabled = True

        # Load existing knowledge if available
        if self.storage_path and self.storage_path.exists():
            self._load_knowledge()

    def record_validation_result(self, domain: str, tld: str, success: bool,
                                business_type: Optional[str] = None):
        """
        Record the result of a domain validation.

        Args:
            domain: Domain name (without TLD)
            tld: TLD used (with or without dot)
            success: Whether validation succeeded
            business_type: Type of business (optional)
        """
        if not self.learning_enabled:
            return

        # Normalize TLD
        tld = tld.lstrip('.') if tld.startswith('.') else tld

        # Get or create pattern
        if tld not in self.patterns:
            self.patterns[tld] = TLDPattern(tld)

        pattern = self.patterns[tld]

        # Record result
        if success:
            pattern.record_success(business_type)
        else:
            pattern.record_failure(business_type)

        self.total_validations += 1

        # Update business insights periodically
        if self.total_validations % 10 == 0:
            self._update_business_insights()

        # Auto-save periodically
        if self.total_validations % 50 == 0 and self.storage_path:
            self._save_knowledge()

    def get_recommended_tlds(self, business_type: Optional[str] = None,
                           max_recommendations: int = 5) -> List[Tuple[str, float]]:
        """
        Get recommended TLDs based on learning data.

        Args:
            business_type: Business type filter
            max_recommendations: Maximum number of recommendations

        Returns:
            List of (tld, confidence_score) tuples
        """
        candidates = []

        for tld, pattern in self.patterns.items():
            # Skip TLDs with very low success rates
            if pattern.success_rate < 0.1 and pattern.success_count + pattern.failure_count > 10:
                continue

            # Calculate business-specific score
            if business_type and business_type in self.business_insights:
                business_score = self.business_insights[business_type].get(tld, 0.0)
                score = (pattern.confidence_score + business_score) / 2
            else:
                score = pattern.confidence_score

            candidates.append((tld, score))

        # Sort by score descending
        candidates.sort(key=lambda x: x[1], reverse=True)

        return candidates[:max_recommendations]

    def get_business_tld_insights(self, business_type: str) -> Dict[str, float]:
        """
        Get TLD success rates for a specific business type.

        Args:
            business_type: Business type to analyze

        Returns:
            Dictionary mapping TLDs to success rates
        """
        insights = {}

        for tld, pattern in self.patterns.items():
            business_usage = pattern.business_patterns.get(business_type, 0)
            if business_usage > 0:
                # Calculate success rate for this business type
                total_business = sum(pattern.business_patterns.values())
                business_success_rate = business_usage / max(1, total_business)
                insights[tld] = business_success_rate

        return insights

    def get_learning_stats(self) -> Dict:
        """Get learning statistics."""
        return {
            'total_validations': self.total_validations,
            'unique_tlds_learned': len(self.patterns),
            'business_types_analyzed': len(self.business_insights),
            'learning_enabled': self.learning_enabled,
            'storage_path': str(self.storage_path) if self.storage_path else None
        }

    def _update_business_insights(self):
        """Update business-specific TLD insights."""
        for business_type in set():
            # Collect all business types from patterns
            all_business_types = set()
            for pattern in self.patterns.values():
                all_business_types.update(pattern.business_patterns.keys())

            for business_type in all_business_types:
                insights = self.get_business_tld_insights(business_type)
                if insights:
                    self.business_insights[business_type] = insights

    def _save_knowledge(self):
        """Save learning data to disk."""
        if not self.storage_path:
            return

        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)

            data = {
                'patterns': {tld: pattern.to_dict() for tld, pattern in self.patterns.items()},
                'business_insights': dict(self.business_insights),
                'total_validations': self.total_validations,
                'version': '1.0'
            }

            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)

            logger.debug(f"Saved TLD knowledge to {self.storage_path}")

        except Exception as e:
            logger.error(f"Failed to save TLD knowledge: {e}")

    def _load_knowledge(self):
        """Load learning data from disk."""
        if not self.storage_path or not self.storage_path.exists():
            return

        try:
            with open(self.storage_path, 'r') as f:
                data = json.load(f)

            # Load patterns
            for tld, pattern_data in data.get('patterns', {}).items():
                self.patterns[tld] = TLDPattern.from_dict(pattern_data)

            # Load business insights
            self.business_insights = defaultdict(dict, data.get('business_insights', {}))

            # Load stats
            self.total_validations = data.get('total_validations', 0)

            logger.debug(f"Loaded TLD knowledge from {self.storage_path}")

        except Exception as e:
            logger.error(f"Failed to load TLD knowledge: {e}")

    def reset_learning(self):
        """Reset all learning data."""
        self.patterns.clear()
        self.business_insights.clear()
        self.total_validations = 0

        if self.storage_path and self.storage_path.exists():
            try:
                self.storage_path.unlink()
            except:
                pass

        logger.info("TLD learning data reset")

    def export_insights(self, filepath: str):
        """
        Export learning insights to a JSON file.

        Args:
            filepath: Path to export file
        """
        insights = {
            'learning_stats': self.get_learning_stats(),
            'top_tlds_overall': self.get_recommended_tlds(max_recommendations=10),
            'business_insights': dict(self.business_insights),
            'pattern_details': {
                tld: {
                    'success_rate': pattern.success_rate,
                    'total_usage': pattern.success_count + pattern.failure_count,
                    'confidence': pattern.confidence_score
                }
                for tld, pattern in self.patterns.items()
            }
        }

        try:
            with open(filepath, 'w') as f:
                json.dump(insights, f, indent=2)
            logger.info(f"Exported TLD insights to {filepath}")
        except Exception as e:
            logger.error(f"Failed to export insights: {e}")


# Global instance
_tld_knowledge_base: Optional[TLDKnowledgeBase] = None


def get_tld_knowledge_base(storage_path: Optional[str] = None) -> TLDKnowledgeBase:
    """
    Get the global TLD knowledge base instance.

    Args:
        storage_path: Path for storing learning data

    Returns:
        TLD knowledge base instance
    """
    global _tld_knowledge_base

    if _tld_knowledge_base is None:
        default_path = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'tld_learning.json')
        _tld_knowledge_base = TLDKnowledgeBase(storage_path or default_path)

    return _tld_knowledge_base


def record_tld_validation(domain: str, tld: str, success: bool,
                         business_type: Optional[str] = None):
    """
    Record a TLD validation result for learning.

    Args:
        domain: Domain name
        tld: TLD used
        success: Whether validation succeeded
        business_type: Business type context
    """
    kb = get_tld_knowledge_base()
    kb.record_validation_result(domain, tld, success, business_type)


def get_smart_tld_recommendations(business_type: Optional[str] = None,
                                max_recommendations: int = 5) -> List[str]:
    """
    Get smart TLD recommendations based on learning data.

    Args:
        business_type: Business type filter
        max_recommendations: Maximum recommendations

    Returns:
        List of recommended TLDs
    """
    kb = get_tld_knowledge_base()
    recommendations = kb.get_recommended_tlds(business_type, max_recommendations)

    # Return just the TLDs, not the scores
    return [tld for tld, score in recommendations]



