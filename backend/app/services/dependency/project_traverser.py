# backend/app/services/dependency/project_traverser.py
"""Project Traverser module.

Provides a class that recursively scans a given directory, respecting ignore
patterns, and yields file paths for further analysis.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List


class ProjectTraverser:
    """Utility that walks a project directory and returns file paths.

    The actual traversal logic will be implemented later.
    """

    def __init__(self, ignore_patterns: List[str] | None = None) -> None:
        """Initialize the traverser.

        Args:
            ignore_patterns: List of glob patterns to exclude from traversal.
        """
        self.ignore_patterns = ignore_patterns or []

    def scan(self, root_path: str | Path) -> Iterable[Path]:
        """Yield file paths under *root_path* respecting ignore patterns.

        Returns an iterator of :class:`pathlib.Path` objects.
        """
        raise NotImplementedError
