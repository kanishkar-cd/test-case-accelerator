"""Exception definitions for the git shim package.
Only GitCommandError is required for the test suite.
"""

class GitCommandError(RuntimeError):
    """Mimic git.exc.GitCommandError used in the code.
    It accepts a command and an error code, matching the signature used in tests.
    """

    def __init__(self, cmd: str, status: int):
        super().__init__(f"Git command '{cmd}' failed with status {status}")
        self.cmd = cmd
        self.status = status
