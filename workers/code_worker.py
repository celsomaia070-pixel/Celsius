import contextlib
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from core.sandbox import (
    DockerSandboxExecutor,
    build_restricted_wrapper,
    build_sandbox_env,
    resolve_sandbox_backend,
    validate_code,
)


@dataclass
class CodeResult:
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False

    @property
    def success(self) -> bool:
        return self.returncode == 0 and not self.timed_out


class CodeWorker(QThread):
    resultado = Signal(object)
    status = Signal(str)

    def __init__(self, codigo: str, timeout: int = 30):
        super().__init__()
        self.codigo = codigo
        self.timeout = timeout

    def run(self):
        self.status.emit("Executando codigo...")
        resultado = executar_codigo(self.codigo, self.timeout)
        self.resultado.emit(resultado)


BLOCKED_IMPORTS = frozenset(
    {
        "os",
        "sys",
        "subprocess",
        "shutil",
        "pathlib",
        "glob",
        "socket",
        "http",
        "urllib",
        "requests",
        "ftplib",
        "telnetlib",
        "importlib",
        "pkgutil",
        "runpy",
        "compileall",
        "py_compile",
        "ctypes",
        "multiprocessing",
        "threading",
        "asyncio",
        "pickle",
        "shelve",
        "marshal",
        "dbm",
        "sqlite3",
        "webbrowser",
        "tkinter",
        "PySide6",
        "PyQt6",
        "code",
        "codeop",
        "compile",
    }
)

BLOCKED_FUNCTION_NAMES = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "open",
        "input",
        "breakpoint",
        "exit",
        "quit",
    }
)

BLOCKED_ATTRIBUTES = frozenset(
    {
        "__globals__",
        "__code__",
        "__class__",
        "__bases__",
        "__subclasses__",
        "__mro__",
        "__builtins__",
    }
)

BLOCKED_METHOD_NAMES = frozenset(
    {
        "system",
        "popen",
        "spawn",
        "fork",
        "exec",
        "system_calls",
        "load_module",
        "find_module",
        "find_loader",
        "import_module",
        "get_loader",
    }
)

BLOCKED_STRING_PATTERNS = (
    "__import__",
    "builtins",
    "breakpoint",
)


def _validate_code(code: str) -> str | None:
    """Análise estática por AST para detectar padrões perigosos.

    Verifica:
    - Importações bloqueadas (os, subprocess, ctypes etc.)
    - Chamadas perigosas (eval, exec, open etc.)
    - Acessos perigosos a atributos (__globals__, __subclasses__ etc.)
    - Chamadas perigosas de métodos (system, popen, spawn etc.)
    - Tentativas de import por texto (__import__('os'))
    - Evasão por importlib (importlib.import_module)
    """
    return validate_code(code)


def _build_wrapper_code(codigo: str, timeout: int) -> str:
    """Monta o código auxiliar com limites de recursos da plataforma."""
    if hasattr(os, "fork"):  # Unix
        wrapper = f"""
import sys
import resource

# Define limites de recursos
resource.setrlimit(resource.RLIMIT_CPU, ({timeout}, {timeout}))
resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))  # 256MB
resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))  # 10MB
resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))

{build_restricted_wrapper(codigo)}
"""
    else:  # Windows
        wrapper = build_restricted_wrapper(codigo)
    return wrapper


def _limit_resources() -> None:
    """Define limites de recursos no processo filho (só Unix, via preexec_fn)."""
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))  # type: ignore[attr-defined]
    resource.setrlimit(  # type: ignore[attr-defined]
        resource.RLIMIT_AS,  # type: ignore[attr-defined]
        (256 * 1024 * 1024, 256 * 1024 * 1024),  # type: ignore[attr-defined]
    )
    resource.setrlimit(  # type: ignore[attr-defined]
        resource.RLIMIT_FSIZE,  # type: ignore[attr-defined]
        (10 * 1024 * 1024, 10 * 1024 * 1024),  # type: ignore[attr-defined]
    )
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))  # type: ignore[attr-defined]
    try:
        os.setgid(65534)  # type: ignore[attr-defined]  # nogroup
        os.setuid(65534)  # type: ignore[attr-defined]  # nobody
    except (PermissionError, OSError):
        pass


def _sandbox_env() -> dict[str, str]:
    """Ambiente mínimo para o processo filho.

    Usa a lista permitida de :mod:`core.sandbox` para que os executores
    Windows e Unix não fiquem diferentes.
    """
    return build_sandbox_env()


def _default_sandbox_backend() -> str:
    """Retorna o sandbox configurado, ou ``auto`` se não houver."""
    try:
        from core.settings import get_settings

        return get_settings().security.sandbox_backend
    except Exception:
        return "auto"


def executar_codigo(
    codigo: str, timeout: int = 30, max_output: int = 50000, backend: str | None = None
) -> CodeResult:
    """Executa código Python em subprocesso isolado com limites de recursos.

    No Windows: usa Job Objects para limite de CPU e memória.
    No Unix: usa resource.setrlimit e reduz privilégios.
    Quando ``CELSIUS_SECURITY_SANDBOX_BACKEND=docker`` (e o Docker está
    rodando), executa em um contêiner temporário sem rede.
    """
    # Análise estática
    error = _validate_code(codigo)
    if error:
        return CodeResult("", f"Security error: {error}", -1)

    if backend is None:
        backend = _default_sandbox_backend()

    resolved_backend = resolve_sandbox_backend(backend)
    if resolved_backend == "docker":
        executor = DockerSandboxExecutor(cpu_time=timeout, max_output=max_output)
        docker_result = executor.execute(codigo)
        return CodeResult(
            stdout=docker_result.output,
            stderr=docker_result.error,
            returncode=0 if docker_result.success else 1,
        )

    # Caminho Windows: usa sandbox com Job Objects
    if sys.platform == "win32":
        from workers.windows_sandbox import (
            WindowsSandboxConfig,
            executar_codigo_windows,
        )

        config = WindowsSandboxConfig(cpu_time_limit_seconds=timeout)
        windows_result = executar_codigo_windows(
            codigo, timeout=timeout, max_output=max_output, config=config
        )
        return CodeResult(
            stdout=windows_result.stdout,
            stderr=windows_result.stderr,
            returncode=windows_result.returncode,
            timed_out=windows_result.timed_out,
        )

    # Caminho Unix: usa preexec_fn e limites de recursos
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        wrapper = _build_wrapper_code(codigo, timeout)
        f.write(wrapper)
        temp_path = f.name

    try:
        cmd = [sys.executable, "-I", "-B", temp_path]
        env = _sandbox_env()

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 5,
            env=env,
            cwd=tempfile.gettempdir(),
            preexec_fn=_limit_resources,
        )
        stdout = result.stdout[:max_output]
        stderr = result.stderr[:max_output]
        return CodeResult(stdout, stderr, result.returncode)
    except subprocess.TimeoutExpired:
        return CodeResult("", "Timeout: codigo excedeu tempo limite.", -1, timed_out=True)
    except Exception as e:
        return CodeResult("", str(e), -1)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp_path)
