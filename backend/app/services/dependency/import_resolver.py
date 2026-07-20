# backend/app/services/dependency/import_resolver.py
"""Import Resolver module.

Analyzes a source file, extracts import statements, and resolves them to
absolute file paths within the same project. The concrete logic will be added
later.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple


class ImportResolver:
    """Resolve imports for a given source file.

    The resolver will return a list of tuples ``(import_name, resolved_path)``
    where ``resolved_path`` may be ``None`` if the import cannot be resolved.
    """

    def __init__(self, project_root: str | Path) -> None:
        """Initialize with the root of the project to resolve relative imports.

        Args:
            project_root: Absolute path to the project's root directory.
        """
        self.project_root = Path(project_root)

    def resolve(self, file_path: str | Path) -> List[Tuple[str, Path | None]]:
        """Extract and resolve imports from *file_path*.

        Returns a list of ``(import_name, resolved_path)`` tuples.
        """
        raise NotImplementedError
