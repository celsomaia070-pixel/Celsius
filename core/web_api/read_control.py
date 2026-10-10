"""Interrompe leituras cooperativas quando o cliente sai, sem bloquear o loop HTTP."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from threading import Event
from time import monotonic
from typing import TypeVar, cast

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from core.operation_control import (
    OperationCancelled,
    OperationTimeoutError,
    bind_control,
    check_control,
)

logger = logging.getLogger(__name__)
T = TypeVar("T")
_CANCELLED = object()


def _read(operation, cancel, deadline):
    try:
        with bind_control(cancel.is_set, deadline):
            check_control()
            result = operation()
            check_control()
            return result
    except OperationCancelled:
        return _CANCELLED


async def _watch_disconnect(request, deadline):
    while not await request.is_disconnected():
        if monotonic() >= deadline:
            raise OperationTimeoutError()
        await asyncio.sleep(0.05)


def _consume(task):
    # O cliente pode sair antes do worker liberar uma espera nativa do SQLite.
    # Recuperar a exceção evita tarefas abandonadas com erro sem destinatário.
    if not task.cancelled():
        task.exception()


async def controlled_read(
    request: Request, operation: Callable[[], T], *, timeout_seconds: float = 30
) -> T:
    if await request.is_disconnected():
        raise HTTPException(status_code=499, detail="Consulta cancelada.")
    cancel = Event()
    deadline = monotonic() + timeout_seconds
    work = asyncio.create_task(run_in_threadpool(_read, operation, cancel, deadline))
    watcher = asyncio.create_task(_watch_disconnect(request, deadline))
    try:
        done, _ = await asyncio.wait((work, watcher), return_when=asyncio.FIRST_COMPLETED)
        if watcher in done:
            await watcher
            raise HTTPException(status_code=499, detail="Consulta cancelada.")
        result = await work
        if result is _CANCELLED or await request.is_disconnected():
            raise HTTPException(status_code=499, detail="Consulta cancelada.")
        return cast(T, result)
    except asyncio.CancelledError:
        raise
    except HTTPException:
        raise
    except PermissionError:
        raise HTTPException(
            status_code=403, detail="Acesso a este módulo não autorizado."
        ) from None
    except OperationTimeoutError:
        raise HTTPException(
            status_code=408, detail="A consulta excedeu o limite de tempo. Tente novamente."
        ) from None
    except Exception as exc:
        logger.warning("Consulta HTTP local falhou: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500, detail="Não foi possível concluir a consulta."
        ) from None
    finally:
        cancel.set()
        # Retirar também a espera na fila do threadpool, antes de o worker iniciar.
        if not work.done():
            work.cancel()
        work.add_done_callback(_consume)
        watcher.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await watcher
