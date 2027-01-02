from typing import Any, Protocol

type Data = dict[str, Any]
TERMINAL = {"completed", "insufficient_evidence", "partial", "failed", "cancelled"}


class Conflict(Exception):
    pass


class Missing(Exception):
    pass


class Capacity(Exception):
    pass


class JobAccess(Protocol):
    def create(
        self,
        client: str,
        key: str,
        body: str,
        url: str,
        mode: str,
        flags: dict[str, bool] | None = None,
    ) -> Data: ...
    def status(self, job: str, token: str) -> Data: ...
    def select(
        self, job: str, token: str, group_id: str | list[str], revision: int
    ) -> Data: ...
    def cancel(self, job: str, token: str) -> Data: ...
    def cancel_job(self, job: str, token: str) -> tuple[Data, bool]: ...
    def delete(self, job: str, token: str) -> None: ...
    def report(self, job: str, token: str) -> Data: ...
    def asset(self, job: str, token: str, asset_id: str) -> bytes: ...
    def events(
        self, job: str, token: str, cursor: int
    ) -> list[tuple[int, str, str]]: ...
