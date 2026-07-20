import logging
from typing import List, Dict, Tuple

from ...schemas.test_case import TestCase

logger = logging.getLogger(__name__)


class Deduplicator:
    """Remove duplicate test cases.

    Duplicates are identified by matching any of the following fields:
    - ``id``
    - ``title``
    - ``steps`` (exact sequence)
    The first occurrence is kept.
    """

    def deduplicate(self, test_cases: List[TestCase]) -> List[TestCase]:
        seen_ids: set[str] = set()
        seen_titles: set[str] = set()
        seen_steps: set[Tuple[str, ...]] = set()
        unique_cases: List[TestCase] = []
        for case in test_cases:
            dup_id = case.id in seen_ids
            dup_title = case.title in seen_titles
            dup_steps = tuple(case.steps) in seen_steps
            if dup_id or dup_title or dup_steps:
                logger.debug("Deduplicator removed duplicate test case %s", case.id)
                continue
            seen_ids.add(case.id)
            seen_titles.add(case.title)
            seen_steps.add(tuple(case.steps))
            unique_cases.append(case)
        return unique_cases
