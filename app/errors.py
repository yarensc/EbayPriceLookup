class CodeError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class LookupError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)
