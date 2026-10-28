"""Identidade confiável e permissões, independentes do menu e do comando acesse."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from core.account_permissions import (
    PERMISSION_ACTIONS,
    PERMISSIONS_VERSION,
    full_local_permissions,
)
from core.account_permissions import (
    validate_permissions as validate_permissions,
)


@dataclass(frozen=True)
class Principal:
    id: str = "local"
    role: str = "admin"
    permissions: tuple[tuple[str, tuple[str, ...]], ...] = ()
    system: bool = False

    def allows(self, module: str, action: str = "read") -> bool:
        from core.module_access import MODULE_ACCESS_NAMES

        if module not in MODULE_ACCESS_NAMES or action not in PERMISSION_ACTIONS:
            return False
        if self.role == "viewer" and action != "read":
            return False
        return action in dict(self.permissions).get(module, ())


_LOCAL_GRANTS = tuple((key, tuple(values)) for key, values in full_local_permissions().items())
LOCAL = Principal(permissions=_LOCAL_GRANTS)
SYSTEM = Principal(id="system", permissions=_LOCAL_GRANTS, system=True)
_PRINCIPAL = ContextVar("celsius_principal", default=LOCAL)
_RESOLVER = ContextVar("celsius_principal_resolver", default=None)


def principal_for_user(user) -> Principal:
    if user is None or not user.is_active:
        raise PermissionError("Conta não disponível ou desativada.")
    version = getattr(user, "module_permissions_version", 0)
    grants = (
        validate_permissions(user.module_permissions)
        if type(version) is int and version == PERMISSIONS_VERSION
        else {}
    )
    return Principal(
        id=user.id,
        role=user.role.value,
        permissions=tuple((key, tuple(values)) for key, values in grants.items()),
    )


def current_principal() -> Principal:
    from core.device_access import check_device_authorization

    check_device_authorization()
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
