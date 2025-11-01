"""
TLD variation generator for URL validation system.
"""

import json
import os
from typing import List, Dict, Set, Optional
from .url_parser import URLParser
from .tld_loader import get_tld_loader


class TLDGenerator:
    """
    Generates TLD variations for domain testing and validation.
    """

    def __init__(self, tld_file: Optional[str] = None, enable_expanded: bool = False):
        self.url_parser = URLParser()
        self.tld_file = tld_file or os.path.join(os.path.dirname(__file__), '..', 'config', 'tlds.json')
        self.enable_expanded = enable_expanded
        self._tlds = self._load_tlds()

    def _load_tlds(self) -> Dict[str, List[str]]:
        """
        Load TLD data from JSON file or expanded database.

        Returns:
            Dictionary with TLD categories
        """
        try:
            if self.enable_expanded:
                # Load expanded TLD database
                loader = get_tld_loader()
                return loader.load_all_tlds()
            elif os.path.exists(self.tld_file):
                with open(self.tld_file, 'r') as f:
                    return json.load(f)
            else:
                return self._get_default_tlds()
        except Exception:
            return self._get_default_tlds()

    def _get_default_tlds(self) -> Dict[str, List[str]]:
        """
        Return default TLD lists if file doesn't exist.

        Returns:
            Dictionary with default TLD categories
        """
        return {
            "common": [".com", ".net", ".org", ".io", ".co"],
            "extended": [".us", ".uk", ".ai", ".dev", ".app", ".tech", ".online", ".store"],
            "country": [".ca", ".au", ".de", ".fr", ".it", ".es", ".nl", ".se", ".no"],
            "business": [".biz", ".info", ".pro", ".name", ".jobs"],
            "education": [".edu", ".ac.uk", ".edu.au", ".uni.edu"],
            "government": [".gov", ".gov.uk", ".gov.au"]
        }

    def generate_tld_variations(self, domain: str, include_country: bool = True,
                               include_business: bool = False) -> List[str]:
        """
        Generate domain variations with different TLDs.

        Args:
            domain: Base domain name (without TLD)
            include_country: Whether to include country TLDs
            include_business: Whether to include business TLDs

        Returns:
            List of domain variations
        """
        if not domain:
            return []

        # Clean the domain name (remove any existing TLD if present)
        domain_name = self.url_parser.get_domain_parts(domain)[0]
        if not domain_name:
            # If no TLD found, assume the whole string is the domain name
            domain_name = domain.strip()

        if not domain_name:
            return []

        variations = []

        # Add common TLDs
        for tld in self._tlds.get("common", []):
            variations.append(f"{domain_name}{tld}")

        # Add extended TLDs
        for tld in self._tlds.get("extended", []):
            variations.append(f"{domain_name}{tld}")

        # Add country TLDs if requested
        if include_country:
            for tld in self._tlds.get("country", []):
                variations.append(f"{domain_name}{tld}")

        # Add business TLDs if requested
        if include_business:
            for tld in self._tlds.get("business", []):
                variations.append(f"{domain_name}{tld}")

        return variations

    def get_tlds_by_category(self, category: str) -> List[str]:
        """
        Get TLDs for a specific category.

        Args:
            category: TLD category name

        Returns:
            List of TLDs in category
        """
        return self._tlds.get(category, [])

    def get_all_tlds(self) -> List[str]:
        """
        Get all available TLDs.

        Returns:
            List of all TLDs
        """
        all_tlds = []
        for category_tlds in self._tlds.values():
            all_tlds.extend(category_tlds)
        return list(set(all_tlds))  # Remove duplicates

    def prioritize_tlds(self, domain: str, business_type: Optional[str] = None,
                        config: Optional['Settings'] = None) -> List[str]:
        """
        Generate TLD variations with priority ordering based on business type.
        Uses smart prioritization from configuration if available.

        Args:
            domain: Base domain name
            business_type: Type of business (affects TLD priority)
            config: Settings configuration object

        Returns:
            Prioritized list of domain variations
        """
        # Clean the domain name (remove any existing TLD if present)
        domain_name = self.url_parser.get_domain_parts(domain)[0]
        if not domain_name:
            # If no TLD found, assume the whole string is the domain name
            domain_name = domain.strip()

        if not domain_name:
            return []

        prioritized = []
        used_tlds = set()

        # Smart business-type prioritization
        if business_type and config and hasattr(config, 'BUSINESS_TLD_MAPPING'):
            business_type = business_type.lower().replace(' ', '_').replace('-', '_')

            # Try exact match first
            if business_type in config.BUSINESS_TLD_MAPPING:
                business_tlds = config.BUSINESS_TLD_MAPPING[business_type]
                prioritized.extend([f"{domain_name}{tld}" for tld in business_tlds if tld not in used_tlds])
                used_tlds.update(business_tlds)

            # Try fuzzy matching for similar business types
            else:
                for mapped_type, tlds in config.BUSINESS_TLD_MAPPING.items():
                    if any(keyword in business_type or keyword in mapped_type
                           for keyword in ['tech', 'software', 'digital', 'consulting', 'service']):
                        if mapped_type in ['technology', 'consulting']:
                            prioritized.extend([f"{domain_name}{tld}" for tld in tlds if tld not in used_tlds])
                            used_tlds.update(tlds)
                            break

        # Fallback to legacy prioritization if config not available or business type not found
        if not prioritized:
            # Always prioritize .com first if available
            if '.com' in self._tlds.get("common", []):
                prioritized.append(f"{domain_name}.com")
                used_tlds.add('.com')

            # Business type specific prioritization (legacy)
            if business_type:
                business_type = business_type.lower()

                if business_type in ['education', 'school', 'university']:
                    education_tlds = self._tlds.get("education", [])
                    prioritized.extend([f"{domain_name}{tld}" for tld in education_tlds if tld not in used_tlds])

                elif business_type in ['government', 'gov', 'official']:
                    government_tlds = self._tlds.get("government", [])
                    prioritized.extend([f"{domain_name}{tld}" for tld in government_tlds if tld not in used_tlds])

                elif business_type in ['business', 'company', 'enterprise']:
                    business_tlds = self._tlds.get("business", [])
                    prioritized.extend([f"{domain_name}{tld}" for tld in business_tlds if tld not in used_tlds])

        # Add remaining common TLDs
        common_tlds = self._tlds.get("common", [])
        common_remaining = [tld for tld in common_tlds if f"{domain_name}{tld}" not in prioritized]
        prioritized.extend([f"{domain_name}{tld}" for tld in common_remaining])

        # Add extended TLDs
        extended_tlds = self._tlds.get("extended", [])
        extended_remaining = [tld for tld in extended_tlds if f"{domain_name}{tld}" not in prioritized]
        prioritized.extend([f"{domain_name}{tld}" for tld in extended_remaining])

        # Limit to top 10 to avoid excessive queries
        return prioritized[:10]

    def suggest_alternative_tlds(self, current_tld: str, max_suggestions: int = 5) -> List[str]:
        """
        Suggest alternative TLDs based on current TLD.

        Args:
            current_tld: Current TLD (with or without dot)
            max_suggestions: Maximum number of suggestions

        Returns:
            List of suggested alternative TLDs
        """
        current_tld = current_tld if current_tld.startswith('.') else f'.{current_tld}'

        suggestions = []

        # Find category of current TLD
        current_category = None
        for category, tlds in self._tlds.items():
            if current_tld in tlds:
                current_category = category
                break

        if current_category:
            # Suggest other TLDs from same category
            category_tlds = [tld for tld in self._tlds[current_category] if tld != current_tld]
            suggestions.extend(category_tlds[:max_suggestions])

        # Fill with common TLDs if needed
        if len(suggestions) < max_suggestions:
            common_tlds = [tld for tld in self._tlds.get("common", []) if tld != current_tld]
            suggestions.extend(common_tlds[:max_suggestions - len(suggestions)])

        return suggestions[:max_suggestions]

    def validate_tld_exists(self, tld: str) -> bool:
        """
        Check if TLD exists in our configuration.

        Args:
            tld: TLD string (with or without dot)

        Returns:
            True if TLD exists, False otherwise
        """
        tld = tld if tld.startswith('.') else f'.{tld}'
        all_tlds = self.get_all_tlds()
        return tld in all_tlds

    def get_tld_info(self) -> Dict[str, int]:
        """
        Get statistics about available TLDs.

        Returns:
            Dictionary with TLD statistics
        """
        return {
            "total_tlds": len(self.get_all_tlds()),
            "categories": len(self._tlds),
            "category_breakdown": {cat: len(tlds) for cat, tlds in self._tlds.items()}
        }

    def add_custom_tlds(self, category: str, tlds: List[str]):
        """
        Add custom TLDs to a category.

        Args:
            category: Category name
            tlds: List of TLDs to add
        """
        if category not in self._tlds:
            self._tlds[category] = []

        # Ensure TLDs start with dot
        formatted_tlds = [tld if tld.startswith('.') else f'.{tld}' for tld in tlds]

        # Add new TLDs without duplicates
        existing = set(self._tlds[category])
        new_tlds = [tld for tld in formatted_tlds if tld not in existing]
        self._tlds[category].extend(new_tlds)

    def save_tlds_to_file(self, filepath: Optional[str] = None):
        """
        Save current TLD configuration to JSON file.

        Args:
            filepath: Optional custom filepath
        """
        save_path = filepath or self.tld_file

        # Ensure directory exists
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        try:
            with open(save_path, 'w') as f:
                json.dump(self._tlds, f, indent=2)
        except Exception as e:
            raise IOError(f"Failed to save TLDs to {save_path}: {e}")
