import logging
import re
from typing import List, Tuple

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
        seen_behaviors: set[tuple[str, str, str]] = set()
        unique_cases: List[TestCase] = []
        for case in test_cases:
            dup_id = case.id in seen_ids
            normalized_title = " ".join(case.title.casefold().split())
            normalized_steps = tuple(" ".join(step.casefold().split()) for step in case.steps)
            dup_title = normalized_title in seen_titles
            dup_steps = normalized_steps in seen_steps
            behavior_key = self._behavior_key(case)
            dup_behavior = bool(behavior_key[0]) and behavior_key in seen_behaviors
            if dup_id or dup_title or dup_steps or dup_behavior:
                logger.debug("Deduplicator removed duplicate test case %s", case.id)
                continue
            seen_ids.add(case.id)
            seen_titles.add(normalized_title)
            seen_steps.add(normalized_steps)
            seen_behaviors.add(behavior_key)
            unique_cases.append(case)
        return unique_cases

    @staticmethod
    def _behavior_key(case: TestCase) -> tuple[str, str, str]:
        trace = case.traceability or {}
        symbols = trace.get("symbols", [])
        symbol = trace.get("symbol") or (
            symbols[0] if isinstance(symbols, list) and symbols else ""
        )
        requirements = trace.get("coverage_requirements", [])
        text = " ".join([case.title, case.description, *case.steps])
        branch = Deduplicator._canonical_branch(text)
        if not branch and requirements:
            branch = "|".join(
                sorted(str(item).split("|", 2)[-1] for item in requirements)
            )
        if not branch:
            branch = re.sub(r"[\w.+-]+@[\w.-]+", "<email>", text.casefold())
            branch = re.sub(r"['\"][^'\"]*['\"]|\b[+-]?\d+(?:\.\d+)?\b", "<value>", branch)
            branch = " ".join(branch.split())
        expected = Deduplicator._canonical_expected(
            " ".join(case.expected_results)
        )
        return str(symbol), branch, expected

    @staticmethod
    def _canonical_branch(text: str) -> str:
        value = text.casefold().replace("recipient", "receiver")
        patterns = (
            ("negative_balance", ("negative balance", "balance below zero", "balance < 0")),
            ("missing_receiver", ("missing receiver", "receiver does not exist", "unknown receiver", "nonexistent receiver")),
            ("missing_sender", ("missing sender", "sender does not exist", "unknown sender", "nonexistent sender")),
            ("insufficient_funds", ("insufficient funds", "not enough funds", "balance too low")),
            ("duplicate_account", ("duplicate account", "account already exists", "existing account")),
        )
        return next(
            (name for name, aliases in patterns if any(alias in value for alias in aliases)),
            "",
        )

    @staticmethod
    def _canonical_expected(text: str) -> str:
        value = text.casefold()
        exception = re.search(r"\b([a-z_]*(?:error|exception))\b", value)
        if exception:
            return exception.group(1)
        if re.search(r"\b(?:returns?|is)\s+false\b|\bfails?\b|\breject", value):
            return "failure"
        if re.search(r"\b(?:returns?|is)\s+true\b|\bsucceeds?\b|\bcreated\b", value):
            return "success"
        value = re.sub(r"['\"][^'\"]*['\"]|\b[+-]?\d+(?:\.\d+)?\b", "<value>", value)
        return " ".join(value.split())
