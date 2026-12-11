class WorkflowError(Exception):
    """An error whose message is safe to record and display to authorized operators."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)
