import logging
from typing import List, Dict
from enum import Enum

from ..schemas.enums import Category
from ..schemas.test_case import TestCase

logger = logging.getLogger(__name__)


class CategoryEngine:
    """Engine that classifies generated test cases into predefined categories.

    The classification is deterministic and based on simple keyword heuristics.
    It can be extended to use more sophisticated methods without breaking the
    public interface.
    """

    _keyword_map: Dict[Category, List[str]] = {
        Category.FUNCTIONAL: ["create", "read", "update", "delete", "get", "list"],
        Category.NEGATIVE: ["error", "exception", "fail", "invalid"],
        Category.BOUNDARY: ["limit", "boundary", "max", "min"],
        Category.EDGE_CASE: ["edge", "rare", "unusual"],
        Category.SECURITY: ["auth", "permission", "unauthorized", "secure"],
        Category.PERFORMANCE: ["slow", "benchmark", "performance", "load"],
        Category.VALIDATION: ["validate", "schema", "format"],
        Category.INTEGRATION: ["integration", "external", "service"],
        Category.REGRESSION: ["regression", "previous", "old"],
    }

    def classify(self, test_cases: List[TestCase]) -> List[Category]:
        """Return a list of :class:`Category` values for the supplied test cases.

        The algorithm looks for the first matching keyword in the test case title
        (case‑insensitive). If no keyword matches, the test case is classified as
        ``Category.FUNCTIONAL`` by default.
        """
        categories: List[Category] = []
        for case in test_cases:
            title_lower = case.title.lower()
            matched = False
            for cat, keywords in self._keyword_map.items():
                if any(keyword in title_lower for keyword in keywords):
                    categories.append(cat)
                    matched = True
                    logger.debug("Classified test case %s as %s", case.id, cat.name)
                    break
            if not matched:
                categories.append(Category.FUNCTIONAL)
                logger.debug("Defaulted test case %s to FUNCTIONAL", case.id)
        return categories
