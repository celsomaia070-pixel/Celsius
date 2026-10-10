"""Paginação local limitada, com busca Unicode e cancelamento durante o SQL."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar

from core.operation_control import check_control

T = TypeVar("T")


@dataclass
class QueryPage(Generic[T]):
    items: list[T]
    offset: int
    limit: int
    has_more: bool


def page_bounds(limit: int = 50, offset: int = 0) -> tuple[int, int]:
    limit = max(1, min(int(limit or 50), 200))
    offset = int(offset)
    if offset < 0:
        raise ValueError("O início da página não pode ser negativo.")
    return limit, offset


@contextmanager
def controlled_query(connection: sqlite3.Connection):
    check_control()
    interrupted = []

    def progress():
        try:
            check_control()
        except BaseException as exc:
            interrupted.append(exc)
            return 1
        return 0

    # lower() do SQLite não cobre acentos. Manter a semântica da busca Python anterior.
    connection.create_function(
        "celsius_lower",
        1,
        lambda value: value.lower() if isinstance(value, str) else "",
        deterministic=True,
    )
    connection.set_progress_handler(progress, 1000)
    try:
        yield
        check_control()
    except sqlite3.OperationalError:
        if interrupted:
            raise interrupted[0] from None
        raise
    finally:
        connection.set_progress_handler(None, 0)
