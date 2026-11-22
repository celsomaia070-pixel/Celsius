"""Reproduce P0 scope observations using only synthetic, temporary stores."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


def probe() -> dict[str, bool]:
    from ai import tools
    from core.memory import ORIGEM_CONVERSA, MemoryService
    from core.module_access_context import bind_agent_mode
    from core.proactive_notifications import (
        NotificationPriority,
        NotificationType,
        ProactiveNotificationService,
    )
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings
    from core.tool_approval import ToolApprovalStore

    observations = {}
    with tempfile.TemporaryDirectory(prefix="celsius-p0-synthetic-") as folder:
        base = Path(folder)
        settings = Settings(
            base_dir=base, data_dir=base / "data", memorias_file=base / "memorias.json"
        )
        settings.agent.explicit_module_access = False
        grants = tuple(
            (module, ("read", "write")) for module in ("memory", "inventory", "notifications")
        )
        alice = Principal("synthetic-a", "user", grants)
        bob = Principal("synthetic-b", "user", grants)
        store = MemoryService(settings)
        store._model = SimpleNamespace(
            encode=Mock(side_effect=RuntimeError("synthetic encoder disabled"))
        )
        with bind_principal(alice):
            store.add(
                "SYNTHETIC PRIVATE CONVERSATION FACT",
                origem=ORIGEM_CONVERSA,
                conversation_id="synthetic-a:private",
            )
        with bind_principal(bob):
            observations["conversation_memory_visible_to_second_allowed_account"] = any(
                "SYNTHETIC PRIVATE" in item["texto"] for item in store.get_all()
            )
        with bind_principal(Principal("synthetic-b", "user", (("memory", ()),))):
            try:
                store.get_all()
            except PermissionError:
                observations["memory_revocation_blocks_held_service"] = True
            else:
                observations["memory_revocation_blocks_held_service"] = False
        notifications = ProactiveNotificationService(base / "data")
        notification = notifications.notify(
            NotificationType.INVENTORY,
            NotificationPriority.LOW,
            "SYNTHETIC",
            "SYNTHETIC",
            source_module="inventory",
            scope="company",
        )
        with bind_principal(bob):
            notifications.mark_read(notification.id)
        with bind_principal(alice):
            observations["notification_read_state_shared"] = notifications.list_notifications()[
                0
            ].read
        with bind_principal(
            Principal(
                "synthetic-b", "user", (("inventory", ()), ("notifications", ("read", "write")))
            )
        ):
            observations["notification_source_acl_hides_denied_module"] = (
                notifications.list_notifications() == []
            )
            observations[
                "notification_source_acl_blocks_mutation"
            ] = not notifications.delete_notification(notification.id)
        observations["unspecified_module_allowed"] = bob.allows("not_registered_module")
        target = Mock(return_value="synthetic effect")
        with (
            patch.object(tools, "get_settings", return_value=settings),
            patch.object(tools, "get_tool_approval_store", return_value=ToolApprovalStore()),
            patch.object(tools, "obter_ferramenta", return_value=SimpleNamespace(funcao=target)),
            patch.object(tools, "_validate_tool_args", return_value=(True, "")),
            bind_agent_mode("executor"),
        ):
            result = tools.executar_ferramenta(
                "saida_estoque", {"item_id": "synthetic", "quantidade": 1}
            )
        observations["sensitive_default_blocks_effect_pending_approval"] = (
            not result.ok and result.error.code.value == "approval_required" and not target.called
        )
    return observations


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(probe(), indent=2, ensure_ascii=True)
    if args.output:
        from core.json_persistence import atomic_write_json

        atomic_write_json(args.output, json.loads(rendered))
    print(rendered)


if __name__ == "__main__":
    main()
