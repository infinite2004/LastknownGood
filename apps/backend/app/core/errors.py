"""Transport-independent application failures, mapped to HTTP at the API boundary."""

from __future__ import annotations


class ApplicationError(Exception):
    def __init__(self, *, status_code: int, detail: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.headers = headers
