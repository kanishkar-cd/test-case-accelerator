# backend/app/services/dependency/dependency_service.py
"""Dependency Service module.

Provides the orchestrating service that ties together all the discovery
sub‑components for Stage 2. The concrete implementation will be added later.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

# Import sub‑components – they will be implemented in sibling modules.
from .project_traverser import ProjectTraverser
from .language_detector import LanguageDetector
from .entrypoint_detector import EntrypointDetector
from .import_resolver import ImportResolver
from .dependency_graph import DependencyGraph
from .backend_filter import BackendFilter
from .metadata_service import MetadataService


class DependencyService:
    """High‑level service coordinating the discovery pipeline.

    The service receives the various helper objects via dependency injection.
    ``run`` will be the entry point for the pipeline.
    """

    def __init__(
        self,
        traverser: ProjectTraverser,
        language_detector: LanguageDetector,
        entrypoint_detector: EntrypointDetector,
        import_resolver: ImportResolver,
        graph_builder: DependencyGraph,
        backend_filter: BackendFilter,
        metadata_service: MetadataService,
    ) -> None:
        """Store injected collaborators.

        Args:
            traverser: Component that walks the filesystem.
            language_detector: Detects the programming language of a file.
            entrypoint_detector: Finds entry‑point files.
            import_resolver: Resolves import statements to absolute paths.
            graph_builder: Builds the dependency graph.
            backend_filter: Filters out non‑backend files.
            metadata_service: Generates per‑file metadata.
        """
        self.traverser = traverser
        self.language_detector = language_detector
        self.entrypoint_detector = entrypoint_detector
        self.import_resolver = import_resolver
        self.graph_builder = graph_builder
        self.backend_filter = backend_filter
        self.metadata_service = metadata_service

    def run(self, project_path: str) -> None:
        """Execute the full discovery pipeline for *project_path*.

        The concrete steps will be implemented in later commits.
        """
        raise NotImplementedError

