# Shim package for 'git' to avoid GitPython dependency.
# Provides a dummy Repo and GitCommandError for tests.

from .exc import GitCommandError

class Repo:
    @staticmethod
    def clone_from(*args, **kwargs):
        raise NotImplementedError("GitPython is not installed; Repo.clone_from is unavailable.")
