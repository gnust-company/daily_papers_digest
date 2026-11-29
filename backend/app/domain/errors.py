"""Domain errors. The HTTP layer maps them to status codes."""


class DomainError(Exception):
    status = 400


class NotFound(DomainError):
    status = 404


class Conflict(DomainError):
    status = 409


class Forbidden(DomainError):
    status = 403


class ValidationFailed(DomainError):
    """Submission did not pass validation; `problems` is shown to the agent so it can fix them."""

    status = 422

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems
