"""Identidade confiável e permissões, independentes do menu e do comando acesse."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    id: str = "local"
    role: str = "admin"
    permissions: tuple[tuple[str, tuple[str, ...]], ...] = ()
    system: bool = False

    def allows(self, module: str, action: str = "read") -> bool:
        if self.role == "viewer" and action != "read":
            return False
        return action in dict(self.permissions).get(module, ("read", "write", "execute"))


LOCAL = Principal()
SYSTEM = Principal(id="system", system=True)
_PRINCIPAL = ContextVar("celsius_principal", default=LOCAL)
_RESOLVER = ContextVar("celsius_principal_resolver", default=None)


def principal_for_user(user) -> Principal:
    if user is None or not user.is_active:
        raise PermissionError("Conta não disponível ou desativada.")
    return Principal(
        id=user.id,
        role=user.role.value,
        permissions=tuple((key, tuple(values)) for key, values in user.module_permissions.items()),
    )


def current_principal() -> Principal:
    principal = _PRINCIPAL.get()
    resolver = _RESOLVER.get()
    # Revalidar trabalhos em andamento quando a conta/permissão mudar, sem consultar módulos.
    return (
        principal_for_user(resolver(principal.id))
        if resolver and not principal.system
        else principal
    )


def current_resolver():
    return _RESOLVER.get()


def bound_principal() -> Principal:
    return _PRINCIPAL.get()


@contextmanager
def bind_principal(principal: Principal, resolver=None):
    token = _PRINCIPAL.set(principal)
    resolver_token = _RESOLVER.set(resolver)
    try:
        yield
    finally:
        _RESOLVER.reset(resolver_token)
        _PRINCIPAL.reset(token)


def owns(owner_id: str | None) -> bool:
    principal = bound_principal()
    return principal.system or (owner_id or "local") == principal.id


def require_module(module: str, action: str = "read") -> None:
    if not current_principal().allows(module, action):
        raise PermissionError(f"Sua conta não tem permissão de {action} no módulo {module}.")


def personal_scope(scope: str) -> str:
    principal = current_principal()
    return scope if principal.id == "local" else f"{principal.id}:{scope}"


def require_scope(scope: str) -> None:
    principal = current_principal()
    if (
        principal.id != "local"
        and not principal.system
        and not scope.startswith(principal.id + ":")
    ):
        raise PermissionError("Recurso não encontrado nas conversas desta conta.")


def validate_permissions(values: dict[str, list[str]]) -> dict[str, list[str]]:
    from core.module_access import MODULE_ACCESS_NAMES

    if any(
        key not in MODULE_ACCESS_NAMES
        or not isinstance(actions, list)
        or any(action not in {"read", "write", "execute"} for action in actions)
        for key, actions in values.items()
    ):
        raise ValueError("Permissões de módulo inválidas.")
    return {key: list(dict.fromkeys(actions)) for key, actions in values.items()}
