"""One error format for every failure: {"errors": [{"field": ..., "message": ...}]}."""


class ApiError(Exception):
    def __init__(self, status: int, message: str, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.errors = [{"field": field, "message": message}]


class FieldErrors(ApiError):
    def __init__(self, errors: list[dict]):
        super().__init__(422, "Validation failed")
        self.errors = errors
