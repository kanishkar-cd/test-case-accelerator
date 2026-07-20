import logging
from typing import List, Dict

from ...schemas.enums import Priority, Severity
from ...schemas.test_case import TestCase

logger = logging.getLogger(__name__)


class PriorityEngine:
    """Assign priority and severity to test cases based on simple heuristics.

    This deterministic implementation uses keyword matching on the test case title
    and description. It can be replaced with a more sophisticated model without
    breaking the public interface.
    """

    _priority_map: Dict[Priority, List[str]] = {
        Priority.CRITICAL: ["critical", "must", "must not", "security", "authentication"],
        Priority.HIGH: ["high", "important", "mandatory"],
        Priority.MEDIUM: ["medium", "should", "recommended"],
        Priority.LOW: ["low", "optional", "nice to have"],
    }

    _severity_map: Dict[Severity, List[str]] = {
        Severity.BLOCKER: ["crash", "data loss", "security breach"],
        Severity.CRITICAL: ["error", "exception", "failure"],
        Severity.MAJOR: ["incorrect", "misbehave"],
        Severity.MINOR: ["typo", "ui misalignment"],
        Severity.TRIVIAL: ["cosmetic", "performance hint"],
    }

    def assign(self, test_cases: List[TestCase]) -> List[TestCase]:
        """Return a new list of TestCase objects with updated priority and severity.

        The original TestCase instances are immutable (Pydantic models are by default
        mutable, but we treat them as immutable here). We create shallow copies with
        the updated enum values.
        """
        updated_cases: List[TestCase] = []
        for case in test_cases:
            title_desc = f"{case.title} {case.description}".lower()
            priority = self._select_enum(title_desc, self._priority_map, Priority.MEDIUM)
            severity = self._select_enum(title_desc, self._severity_map, Severity.MINOR)
            updated_case = case.model_copy(update={"priority": priority, "severity": severity})
            logger.debug(
                "Assigned priority %s and severity %s to test case %s",
                priority.name,
                severity.name,
                case.id,
            )
            updated_cases.append(updated_case)
        return updated_cases

    @staticmethod
    def _select_enum(text: str, mapping: Dict[object, List[str]], default) -> object:
        for enum_val, keywords in mapping.items():
            if any(keyword in text for keyword in keywords):
                return enum_val
        return default
