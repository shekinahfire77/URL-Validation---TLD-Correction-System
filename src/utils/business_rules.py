"""
Business-specific validation rules and patterns for URL validation.
Provides specialized logic for different business types and industries.
"""

import re
from typing import Dict, List, Optional, Set, Tuple
from pathlib import Path


class BusinessRulesEngine:
    """
    Engine for applying business-specific validation rules and patterns.
    """

    def __init__(self):
        """
        Initialize the business rules engine.
        """
        self.business_patterns = self._load_business_patterns()
        self.industry_keywords = self._load_industry_keywords()
        self.domain_patterns = self._load_domain_patterns()

    def _load_business_patterns(self) -> Dict[str, Dict]:
        """
        Load business-specific patterns and rules.

        Returns:
            Dictionary of business patterns
        """
        return {
            'restaurant': {
                'keywords': ['restaurant', 'dining', 'cafe', 'bar', 'grill', 'bistro', 'eatery', 'food'],
                'common_domains': ['restaurant.com', 'cafe.com', 'dining.com'],
                'tld_preferences': ['.com', '.restaurant', '.cafe', '.dining', '.food'],
                'validation_hints': ['menu', 'reservation', 'location', 'hours']
            },
            'lawyer': {
                'keywords': ['law', 'attorney', 'legal', 'lawyer', 'firm', 'counsel'],
                'common_domains': ['law.com', 'legal.com', 'attorney.com'],
                'tld_preferences': ['.com', '.law', '.legal', '.attorney', '.firm'],
                'validation_hints': ['practice areas', 'attorney profiles', 'contact']
            },
            'real_estate': {
                'keywords': ['real estate', 'property', 'homes', 'realtor', 'brokerage'],
                'common_domains': ['realty.com', 'homes.com', 'property.com'],
                'tld_preferences': ['.com', '.realty', '.properties', '.homes', '.estate'],
                'validation_hints': ['listings', 'agents', 'neighborhoods', 'market']
            },
            'healthcare': {
                'keywords': ['medical', 'health', 'clinic', 'hospital', 'doctor', 'care'],
                'common_domains': ['health.com', 'medical.com', 'clinic.com'],
                'tld_preferences': ['.com', '.health', '.medical', '.clinic', '.care'],
                'validation_hints': ['services', 'physicians', 'patient portal', 'appointments']
            },
            'education': {
                'keywords': ['school', 'university', 'college', 'education', 'academy', 'institute'],
                'common_domains': ['edu', 'school.com', 'education.com'],
                'tld_preferences': ['.edu', '.org', '.com', '.school', '.university'],
                'validation_hints': ['admissions', 'academics', 'student life', 'campus']
            },
            'finance': {
                'keywords': ['bank', 'financial', 'investment', 'wealth', 'capital', 'credit'],
                'common_domains': ['finance.com', 'bank.com', 'capital.com'],
                'tld_preferences': ['.com', '.finance', '.bank', '.capital', '.money'],
                'validation_hints': ['accounts', 'loans', 'investments', 'rates']
            },
            'technology': {
                'keywords': ['tech', 'software', 'digital', 'it', 'solutions', 'systems'],
                'common_domains': ['tech.com', 'digital.com', 'solutions.com'],
                'tld_preferences': ['.com', '.io', '.tech', '.digital', '.app'],
                'validation_hints': ['products', 'services', 'blog', 'support']
            },
            'retail': {
                'keywords': ['shop', 'store', 'retail', 'market', 'boutique', 'mall'],
                'common_domains': ['shop.com', 'store.com', 'market.com'],
                'tld_preferences': ['.com', '.shop', '.store', '.online', '.shopping'],
                'validation_hints': ['products', 'shopping cart', 'categories', 'deals']
            },
            'consulting': {
                'keywords': ['consulting', 'advisory', 'partners', 'group', 'associates'],
                'common_domains': ['consulting.com', 'advisory.com', 'partners.com'],
                'tld_preferences': ['.com', '.consulting', '.advisory', '.group', '.partners'],
                'validation_hints': ['services', 'expertise', 'case studies', 'team']
            },
            'nonprofit': {
                'keywords': ['foundation', 'charity', 'nonprofit', 'ngo', 'association'],
                'common_domains': ['org', 'foundation.com', 'charity.com'],
                'tld_preferences': ['.org', '.com', '.foundation', '.ngo', '.charity'],
                'validation_hints': ['mission', 'programs', 'donate', 'impact']
            }
        }

    def _load_industry_keywords(self) -> Dict[str, List[str]]:
        """
        Load industry-specific keyword patterns.

        Returns:
            Dictionary of industry keywords
        """
        return {
            'food_service': ['restaurant', 'cafe', 'bar', 'grill', 'dining', 'catering'],
            'professional_services': ['law', 'accounting', 'consulting', 'engineering'],
            'health_medical': ['clinic', 'hospital', 'medical', 'healthcare', 'dental'],
            'education_training': ['school', 'university', 'college', 'academy', 'training'],
            'financial_services': ['bank', 'credit union', 'investment', 'insurance'],
            'technology_it': ['software', 'it', 'tech', 'digital', 'cybersecurity'],
            'retail_ecommerce': ['shop', 'store', 'retail', 'marketplace', 'ecommerce'],
            'real_estate': ['realty', 'property', 'homes', 'realtor', 'brokerage'],
            'manufacturing': ['industrial', 'manufacturing', 'factory', 'equipment'],
            'construction': ['construction', 'building', 'contractor', 'development']
        }

    def _load_domain_patterns(self) -> Dict[str, Dict]:
        """
        Load domain patterns for different business types.

        Returns:
            Dictionary of domain patterns
        """
        return {
            'corporate': {
                'patterns': [r'^www\..*\.com$', r'^.*\.corp\.com$'],
                'confidence': 0.8
            },
            'educational': {
                'patterns': [r'^.*\.edu$', r'^.*\.ac\.uk$', r'^.*\.edu\.au$'],
                'confidence': 0.9
            },
            'government': {
                'patterns': [r'^.*\.gov$', r'^.*\.gov\.uk$', r'^.*\.gov\.au$'],
                'confidence': 0.9
            },
            'nonprofit': {
                'patterns': [r'^.*\.org$', r'^.*\.foundation$', r'^.*\.ngo$'],
                'confidence': 0.7
            },
            'tech_startup': {
                'patterns': [r'^.*\.io$', r'^.*\.co$', r'^.*\.app$', r'^.*\.tech$'],
                'confidence': 0.6
            }
        }

    def classify_business_type(self, business_name: str, category: Optional[str] = None) -> Optional[str]:
        """
        Classify business type based on name and category.

        Args:
            business_name: Business name
            category: Provided business category

        Returns:
            Classified business type or None
        """
        if not business_name:
            return category

        business_name_lower = business_name.lower()

        # First check provided category
        if category:
            category_lower = category.lower().replace(' ', '_').replace('-', '_')
            if category_lower in self.business_patterns:
                return category_lower

        # Classify based on keywords
        for business_type, patterns in self.business_patterns.items():
            keywords = patterns['keywords']
            if any(keyword in business_name_lower for keyword in keywords):
                return business_type

        # Check industry keywords
        for industry, keywords in self.industry_keywords.items():
            if any(keyword in business_name_lower for keyword in keywords):
                # Map industry to business type
                industry_mapping = {
                    'food_service': 'restaurant',
                    'professional_services': 'consulting',
                    'health_medical': 'healthcare',
                    'education_training': 'education',
                    'financial_services': 'finance',
                    'technology_it': 'technology',
                    'retail_ecommerce': 'retail',
                    'real_estate': 'real_estate',
                    'manufacturing': 'consulting',  # Generic fallback
                    'construction': 'consulting'    # Generic fallback
                }
                return industry_mapping.get(industry)

        return None

    def get_business_validation_hints(self, business_type: str) -> List[str]:
        """
        Get validation hints for a business type.

        Args:
            business_type: Business type

        Returns:
            List of validation hints
        """
        if business_type in self.business_patterns:
            return self.business_patterns[business_type]['validation_hints']
        return ['contact', 'about', 'services', 'products']

    def get_tld_preferences(self, business_type: str) -> List[str]:
        """
        Get TLD preferences for a business type.

        Args:
            business_type: Business type

        Returns:
            List of preferred TLDs
        """
        if business_type in self.business_patterns:
            return self.business_patterns[business_type]['tld_preferences']
        return ['.com', '.net', '.org', '.io', '.co']

    def validate_domain_pattern(self, domain: str, business_type: Optional[str] = None) -> Tuple[bool, float]:
        """
        Validate domain against business-specific patterns.

        Args:
            domain: Domain to validate
            business_type: Business type context

        Returns:
            Tuple of (is_valid, confidence_score)
        """
        domain_lower = domain.lower()

        # Check domain patterns
        for pattern_type, pattern_data in self.domain_patterns.items():
            for pattern in pattern_data['patterns']:
                if re.match(pattern, domain_lower):
                    confidence = pattern_data['confidence']

                    # Boost confidence if it matches business type
                    if business_type:
                        if pattern_type == 'educational' and business_type == 'education':
                            confidence = min(1.0, confidence + 0.1)
                        elif pattern_type == 'corporate' and business_type in ['technology', 'finance', 'consulting']:
                            confidence = min(1.0, confidence + 0.1)

                    return True, confidence

        # No pattern match
        return False, 0.0

    def suggest_business_corrections(self, business_name: str, current_domain: str) -> List[str]:
        """
        Suggest domain corrections based on business type.

        Args:
            business_name: Business name
            current_domain: Current domain

        Returns:
            List of suggested corrections
        """
        business_type = self.classify_business_type(business_name)
        if not business_type:
            return []

        suggestions = []
        preferred_tlds = self.get_tld_preferences(business_type)

        # Extract domain name without TLD
        domain_parts = current_domain.split('.')
        if len(domain_parts) >= 2:
            domain_name = domain_parts[0]
            current_tld = '.' + domain_parts[-1]

            # Suggest preferred TLDs for this business type
            for tld in preferred_tlds[:3]:  # Top 3 preferences
                if tld != current_tld:
                    suggestion = f"{domain_name}{tld}"
                    suggestions.append(suggestion)

        return suggestions

    def get_business_search_keywords(self, business_type: str) -> List[str]:
        """
        Get search keywords for a business type.

        Args:
            business_type: Business type

        Returns:
            List of search keywords
        """
        if business_type in self.business_patterns:
            return self.business_patterns[business_type]['keywords']
        return ['official website', 'company website', 'homepage']

    def enhance_search_query(self, business_name: str, business_type: Optional[str] = None) -> List[str]:
        """
        Enhance search queries with business-specific keywords.

        Args:
            business_name: Business name
            business_type: Business type

        Returns:
            List of enhanced search queries
        """
        base_queries = [
            f'"{business_name}" official website',
            f'"{business_name}" company website',
            f'{business_name} official site'
        ]

        if business_type and business_type in self.business_patterns:
            keywords = self.business_patterns[business_type]['keywords'][:3]  # Top 3 keywords

            # Add business-specific queries
            for keyword in keywords:
                base_queries.extend([
                    f'"{business_name}" {keyword} website',
                    f'{business_name} {keyword} official'
                ])

        return list(set(base_queries))  # Remove duplicates


# Global business rules engine instance
_business_rules_engine: Optional[BusinessRulesEngine] = None


def get_business_rules_engine() -> BusinessRulesEngine:
    """
    Get the global business rules engine instance.

    Returns:
        Business rules engine instance
    """
    global _business_rules_engine

    if _business_rules_engine is None:
        _business_rules_engine = BusinessRulesEngine()

    return _business_rules_engine


def classify_business_type(business_name: str, category: Optional[str] = None) -> Optional[str]:
    """
    Classify business type from name and category.

    Args:
        business_name: Business name
        category: Business category

    Returns:
        Classified business type
    """
    engine = get_business_rules_engine()
    return engine.classify_business_type(business_name, category)


def get_business_validation_hints(business_type: str) -> List[str]:
    """
    Get validation hints for business type.

    Args:
        business_type: Business type

    Returns:
        Validation hints
    """
    engine = get_business_rules_engine()
    return engine.get_business_validation_hints(business_type)


def enhance_search_queries(business_name: str, business_type: Optional[str] = None) -> List[str]:
    """
    Enhance search queries for business type.

    Args:
        business_name: Business name
        business_type: Business type

    Returns:
        Enhanced search queries
    """
    engine = get_business_rules_engine()
    return engine.enhance_search_query(business_name, business_type)



