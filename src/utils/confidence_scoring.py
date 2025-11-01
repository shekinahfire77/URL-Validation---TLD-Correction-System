"""
Confidence scoring system for URL validation results.
Calculates reliability scores based on multiple validation factors.
"""

import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta


class ConfidenceScorer:
    """
    Calculates confidence scores for validation results.
    """

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        """
        Initialize confidence scorer.

        Args:
            weights: Custom weights for scoring factors
        """
        self.weights = weights or {
            'dns_valid': 0.3,
            'http_valid': 0.4,
            'whois_valid': 0.2,
            'search_match': 0.1,
            'redirect_bonus': 0.1,
            'fast_response_bonus': 0.1,
            'domain_age_bonus': 0.1,
            'multiple_servers_bonus': 0.05,
            'regional_dns_bonus': 0.05
        }

    def calculate_confidence(self, validation_result: Dict[str, Any]) -> float:
        """
        Calculate confidence score for a validation result.

        Args:
            validation_result: Complete validation result dictionary

        Returns:
            Confidence score between 0.0 and 1.0
        """
        score = 0.0
        factors_used = []

        # DNS validation success
        if validation_result.get('dns_valid', False):
            score += self.weights['dns_valid']
            factors_used.append('dns_valid')

        # HTTP validation success
        if validation_result.get('http_valid', False):
            score += self.weights['http_valid']
            factors_used.append('http_valid')

            # Bonus for fast HTTP response
            response_time = validation_result.get('http_response_time', 10)
            if response_time < 2:
                score += self.weights['fast_response_bonus']
                factors_used.append('fast_response_bonus')

            # Bonus for reasonable redirects (not too many)
            redirect_count = validation_result.get('redirect_count', 0)
            if redirect_count <= 2:
                score += self.weights['redirect_bonus']
                factors_used.append('redirect_bonus')

        # WHOIS validation success
        if validation_result.get('whois_valid', False):
            score += self.weights['whois_valid']
            factors_used.append('whois_valid')

            # Bonus for established domains
            domain_age_days = validation_result.get('domain_age_days', 0)
            if domain_age_days > 365:  # More than 1 year old
                score += self.weights['domain_age_bonus']
                factors_used.append('domain_age_bonus')

        # Search validation match
        if validation_result.get('search_match', False):
            score += self.weights['search_match']
            factors_used.append('search_match')

        # Bonus for using multiple DNS servers
        if validation_result.get('dns_server'):
            score += self.weights['regional_dns_bonus']
            factors_used.append('regional_dns_bonus')

        # Bonus for multiple validation methods agreeing
        validation_methods = sum([
            validation_result.get('dns_valid', False),
            validation_result.get('http_valid', False),
            validation_result.get('whois_valid', False),
            validation_result.get('search_match', False)
        ])
        if validation_methods >= 2:
            score += self.weights['multiple_servers_bonus']
            factors_used.append('multiple_servers_bonus')

        # Ensure score is between 0 and 1
        final_score = min(1.0, max(0.0, score))

        return {
            'score': round(final_score, 3),
            'factors_used': factors_used,
            'validation_methods': validation_methods,
            'max_possible_score': 1.0
        }

    def get_confidence_category(self, score: float) -> str:
        """
        Get confidence category based on score.

        Args:
            score: Confidence score

        Returns:
            Category string
        """
        if score >= 0.9:
            return "very_high"
        elif score >= 0.8:
            return "high"
        elif score >= 0.7:
            return "medium"
        elif score >= 0.5:
            return "low"
        else:
            return "very_low"

    def get_reliability_rating(self, score: float) -> Dict[str, Any]:
        """
        Get detailed reliability rating.

        Args:
            score: Confidence score

        Returns:
            Rating dictionary
        """
        category = self.get_confidence_category(score)

        ratings = {
            "very_high": {
                "description": "Multiple validation methods confirm validity",
                "recommendation": "High confidence - proceed with validation",
                "risk_level": "very_low"
            },
            "high": {
                "description": "Strong validation evidence with minor gaps",
                "recommendation": "Good confidence - suitable for most use cases",
                "risk_level": "low"
            },
            "medium": {
                "description": "Moderate validation evidence",
                "recommendation": "Acceptable for bulk processing with manual review",
                "risk_level": "medium"
            },
            "low": {
                "description": "Limited validation evidence",
                "recommendation": "Requires manual verification",
                "risk_level": "high"
            },
            "very_low": {
                "description": "Insufficient validation evidence",
                "recommendation": "High risk - manual investigation required",
                "risk_level": "very_high"
            }
        }

        return {
            "category": category,
            "score": score,
            **ratings[category]
        }


class AdaptiveConfidenceScorer(ConfidenceScorer):
    """
    Adaptive confidence scorer that learns from validation outcomes.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.historical_performance: Dict[str, List[float]] = {}
        self.false_positive_rate = 0.0
        self.false_negative_rate = 0.0

    def record_outcome(self, validation_result: Dict[str, Any],
                      actual_validity: bool, business_type: Optional[str] = None):
        """
        Record actual validation outcome for learning.

        Args:
            validation_result: Validation result dictionary
            actual_validity: Whether the domain is actually valid
            business_type: Business type context
        """
        confidence_info = self.calculate_confidence(validation_result)
        score = confidence_info['score']

        # Record by business type
        key = business_type or 'general'
        if key not in self.historical_performance:
            self.historical_performance[key] = []

        self.historical_performance[key].append((score, actual_validity))

        # Update error rates (keep last 1000 records)
        if len(self.historical_performance[key]) > 1000:
            self.historical_performance[key] = self.historical_performance[key][-1000:]

        self._update_error_rates()

    def _update_error_rates(self):
        """Update false positive and negative rates."""
        all_predictions = []
        for predictions in self.historical_performance.values():
            all_predictions.extend(predictions)

        if len(all_predictions) < 10:
            return  # Not enough data

        false_positives = 0
        false_negatives = 0
        total_predictions = len(all_predictions)

        for score, actual in all_predictions:
            predicted = score >= 0.5  # Threshold
            if predicted and not actual:
                false_positives += 1
            elif not predicted and actual:
                false_negatives += 1

        self.false_positive_rate = false_positives / total_predictions
        self.false_negative_rate = false_negatives / total_predictions

    def get_adjusted_confidence(self, validation_result: Dict[str, Any],
                              business_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Get confidence score adjusted for learned error rates.

        Args:
            validation_result: Validation result
            business_type: Business type context

        Returns:
            Adjusted confidence information
        """
        base_confidence = self.calculate_confidence(validation_result)

        # Apply error rate adjustments
        score = base_confidence['score']

        # Adjust based on false positive/negative rates
        if self.false_positive_rate > 0.1:  # High false positive rate
            score *= 0.9  # Reduce confidence
        if self.false_negative_rate > 0.1:  # High false negative rate
            score *= 1.1  # Increase caution

        # Business-specific adjustments
        if business_type and business_type in self.historical_performance:
            business_predictions = self.historical_performance[business_type]
            if len(business_predictions) >= 10:
                business_scores = [s for s, _ in business_predictions]
                avg_business_score = sum(business_scores) / len(business_scores)

                # Adjust towards business-specific average
                score = (score + avg_business_score) / 2

        adjusted_confidence = base_confidence.copy()
        adjusted_confidence['score'] = min(1.0, max(0.0, score))
        adjusted_confidence['adjusted'] = True
        adjusted_confidence['error_rates'] = {
            'false_positive': self.false_positive_rate,
            'false_negative': self.false_negative_rate
        }

        return adjusted_confidence

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        return {
            'total_predictions': sum(len(pred) for pred in self.historical_performance.values()),
            'business_types': list(self.historical_performance.keys()),
            'false_positive_rate': self.false_positive_rate,
            'false_negative_rate': self.false_negative_rate,
            'error_rate_adjustment_active': len(self.historical_performance) > 0
        }


# Global scorer instance
_confidence_scorer: Optional[ConfidenceScorer] = None


def get_confidence_scorer(adaptive: bool = False) -> ConfidenceScorer:
    """
    Get the global confidence scorer instance.

    Args:
        adaptive: Whether to use adaptive scoring

    Returns:
        Confidence scorer instance
    """
    global _confidence_scorer

    if _confidence_scorer is None:
        if adaptive:
            _confidence_scorer = AdaptiveConfidenceScorer()
        else:
            _confidence_scorer = ConfidenceScorer()

    return _confidence_scorer


def calculate_result_confidence(validation_result: Dict[str, Any],
                              business_type: Optional[str] = None,
                              adaptive: bool = False) -> Dict[str, Any]:
    """
    Calculate confidence for a validation result.

    Args:
        validation_result: Complete validation result
        business_type: Business type context
        adaptive: Whether to use adaptive scoring

    Returns:
        Confidence information dictionary
    """
    scorer = get_confidence_scorer(adaptive)

    if adaptive and isinstance(scorer, AdaptiveConfidenceScorer):
        return scorer.get_adjusted_confidence(validation_result, business_type)
    else:
        confidence = scorer.calculate_confidence(validation_result)
        rating = scorer.get_reliability_rating(confidence['score'])

        return {
            **confidence,
            **rating,
            'adjusted': False
        }


def record_validation_outcome(validation_result: Dict[str, Any],
                            actual_validity: bool,
                            business_type: Optional[str] = None):
    """
    Record actual validation outcome for learning.

    Args:
        validation_result: Validation result dictionary
        actual_validity: Whether the domain is actually valid
        business_type: Business type context
    """
    scorer = get_confidence_scorer(adaptive=True)
    if isinstance(scorer, AdaptiveConfidenceScorer):
        scorer.record_outcome(validation_result, actual_validity, business_type)



