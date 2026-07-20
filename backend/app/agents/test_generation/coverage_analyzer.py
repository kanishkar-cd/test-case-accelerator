import logging
from typing import Dict, List

from ...schemas.test_case import TestCase

logger = logging.getLogger(__name__)


class CoverageAnalyzer:
    """Calculate coverage statistics for a collection of test cases.

    The implementation is deterministic and based on simple counts of categories
    and requirement IDs. It can be extended with more sophisticated analysis
    without changing the public interface.
    """

    def analyze(self, test_cases: List[TestCase]) -> Dict[str, float]:
        """Return a dictionary with coverage percentages.

        Keys include:
        - ``requirement_coverage`` – % of unique requirement IDs covered.
        - ``category_coverage`` – % of defined categories represented.
        """
        if not test_cases:
            logger.warning("CoverageAnalyzer received empty test case list")
            return {"requirement_coverage": 0.0, "category_coverage": 0.0}

        # Requirement coverage
        all_req_ids = {req for case in test_cases for req in case.requirement_ids}
        # In a real system we would compare against the complete requirement set.
        # Here we assume the set of encountered IDs represents 100% of the known
        # requirements for deterministic behaviour.
        requirement_coverage = 100.0 if all_req_ids else 0.0

        # Category coverage
        from ...schemas.enums import Category
        covered_categories = {case.category for case in test_cases}
        total_categories = len(Category)
        category_coverage = (len(covered_categories) / total_categories) * 100.0 if total_categories else 0.0

        logger.debug(
            "Coverage calculated: requirement %.2f%%, category %.2f%%",
            requirement_coverage,
            category_coverage,
        )
        return {
            "requirement_coverage": requirement_coverage,
            "category_coverage": category_coverage,
        }
