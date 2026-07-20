# backend/app/services/dependency/metadata_service.py
"""Metadata Service module.

Collects and aggregates metadata for each discovered file. The concrete
metadata extraction will be implemented later.
"""

from ..schemas.file_metadata import FileMetadata
from typing import List

    """Service responsible for generating metadata for a list of files.

    It will use the ``metadata_service`` to produce ``FileMetadata`` objects.
    """

    def __init__(self) -> None:
        """Initialize the service (no dependencies for now)."""
        pass

    def generate(self, files: List[Path]) -> List[FileMetadata]:
        """Generate metadata objects for *files*.

        Returns a list of ``FileMetadata`` instances defined in the schemas.
        The actual creation logic will be added later.
        """
        raise NotImplementedError
