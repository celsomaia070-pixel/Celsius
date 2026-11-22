"""Conversation versioning and full-text search system."""

import builtins
import json
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json, locked_path, read_json
from core.resource_access import current_principal, owns
from core.telemetry import (
    MetricNames,
    record_metric,
    trace_function,
    trace_span,
)

_MAX_VERSIONS = 5


def _message_workspace(message: dict[str, Any]) -> str:
    metadata = message.get("metadata") or {}
    modes = metadata.get("work_agents") or []
    mode = str(metadata.get("agent_mode") or "")
    content = str(message.get("content") or "").casefold()
    school_terms = re.search(
        r"\b(?:alun[oa]s?|estudantes?|pei|paee|aee|pedagog\w*|escol\w*|turmas?|bimestres?)\b",
        content,
    )
    return (
        "education"
        if mode == "escolar" or "escolar" in modes or (message.get("role") == "user" and school_terms)
        else "business"
    )


def conversation_workspaces(conversation: dict[str, Any]) -> list[str]:
    workspaces = {
        _message_workspace(message)
        for message in conversation.get("messages", [])
        if message.get("role") == "user"
    }
    if not workspaces:
        metadata = conversation.get("metadata") or {}
        workspaces.add("education" if metadata.get("workspace") == "education" else "business")
    return sorted(workspaces)


def conversation_workspace(conversation: dict[str, Any]) -> str:
    """Return the workspace of the latest user turn; legacy chats stay business-side."""
    for message in reversed(conversation.get("messages", [])):
        if message.get("role") == "user":
            return _message_workspace(message)
    metadata = conversation.get("metadata") or {}
    return "education" if metadata.get("workspace") == "education" else "business"


def filter_conversation_messages(
    conversation: dict[str, Any], workspace: str
) -> list[dict[str, Any]]:
    """Keep each user turn with its reply only in the matching workspace history."""
    result = []
    turn_workspace = "business"
    for message in conversation.get("messages", []):
        if message.get("role") == "user":
            turn_workspace = _message_workspace(message)
        elif message.get("role") == "assistant":
            metadata = message.get("metadata") or {}
            if metadata.get("agent_mode"):
                turn_workspace = _message_workspace(message)
            else:
                turn_workspace = "business"
        if turn_workspace == workspace:
            result.append(message)
    return result


def _default_conversations_dir() -> Path:
    from core.settings import get_settings

    return get_settings().data_dir / "conversations"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _generate_id() -> str:
    return uuid.uuid4().hex[:12]


def _tokenize(text: str) -> list[str]:
    """Tokenize text for search indexing.

    Supports English, Portuguese, and Chinese.
    - Splits on whitespace and punctuation
    - Lowercases latin characters
    - Keeps CJK characters as individual tokens
    """
    tokens: list[str] = []
    for chunk in re.findall(r"[\w\u4e00-\u9fff\u3400-\u4dbf]+|[^\s]", text.lower()):
        if len(chunk) == 1 and ord(chunk) >= 0x4E00 or chunk.strip():
            tokens.append(chunk)
    return tokens


class ConversationVersion:
    """Tracks conversation version history with backup rotation."""

    def __init__(self, conversation_id: str, base_dir: Path) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", conversation_id):
            raise ValueError("Identificação de conversa inválida.")
        self.conversation_id = conversation_id
        self.version_dir = validate_managed_path(
            base_dir / conversation_id / "versions", data_root=base_dir
        )
        # O lock fica fora da pasta removida na exclusão; não apagar um lock em uso.
        self._lock_path = base_dir / f"{conversation_id}.versions"
        self.version_dir.mkdir(parents=True, exist_ok=True)

    def _version_path(self, version: int) -> Path:
        if type(version) is not int or version < 1:
            raise ValueError("Versão de conversa inválida.")
        return validate_managed_path(
            self.version_dir / f"v{version}.json", data_root=self.version_dir
        )

    def _versions(self) -> list[Path]:
        return sorted(
            (
                path
                for path in self.version_dir.glob("v*.json")
                if re.fullmatch(r"v[1-9][0-9]*\.json", path.name)
            ),
            key=lambda path: int(path.stem[1:]),
        )

    def save_backup(self, data: dict[str, Any], version: int, *, prune: bool = True) -> Path:
        """Save a versioned backup, pruning old versions beyond _MAX_VERSIONS."""
        path = self._version_path(version)
        with locked_path(self._lock_path):
            previous = read_json(path, None)
            if not owns(data.get("owner_id")) or (previous and not owns(previous.get("owner_id"))):
                raise PermissionError("Backup não pertence a esta conta.")
            atomic_write_json(path, data)
            if prune:
                self._prune(version)
        return path

    def load_version(self, version: int) -> dict[str, Any] | None:
        path = self._version_path(version)
        with locked_path(self._lock_path):
            data = read_json(path, None)
            if data is not None and not isinstance(data, dict):
                raise ValueError("Backup de conversa inválido; original preservado.")
            return data if data is not None and owns(data.get("owner_id")) else None

    def version_history(self) -> list[int]:
        with locked_path(self._lock_path):
            return [int(path.stem[1:]) for path in self._versions()]

    def latest_version(self) -> int:
        versions = self.version_history()
        return versions[-1] if versions else 0

    def prune(self) -> None:
        with locked_path(self._lock_path):
            self._prune(0)

    def _prune(self, current_version: int) -> None:
        versions = self._versions()
        while len(versions) > _MAX_VERSIONS:
            versions.pop(0).unlink(missing_ok=True)


class FullTextSearch:
    """In-memory full-text search index for conversation messages."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._index: dict[str, list[tuple[str, str, int]]] = {}
        self._owners: dict[str, str] = {}
        # conversation_id -> [(message_id, content, token_count)]

    @trace_function("conversation.search.reindex")
    def reindex(self, conversations: list[dict[str, Any]]) -> None:
        """Rebuild the full index from a list of conversations."""
        with self._lock:
            self._index.clear()
            self._owners.clear()
            for conv in conversations:
                cid = conv.get("id", "")
                self._owners[cid] = conv.get("owner_id") or "local"
                msgs = conv.get("messages", [])
                entries: list[tuple[str, str, int]] = []
                for msg in msgs:
                    content = msg.get("content", "")
                    mid = msg.get("id", "")
                    tokens = _tokenize(content)
                    entries.append((mid, content, len(tokens)))
                self._index[cid] = entries

    @trace_function("conversation.search.query")
    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search across all indexed messages, returning ranked results."""
        with self._lock:
            query_tokens = _tokenize(query)
            if not query_tokens:
                return []

            results: list[dict[str, Any]] = []
            for cid, entries in self._index.items():
                if not owns(self._owners.get(cid)):
                    continue
                for mid, content, _token_count in entries:
                    content_lower = content.lower()
                    score = sum(content_lower.count(t) for t in query_tokens)
                    if score > 0:
                        excerpt = self._make_excerpt(content, query_tokens)
                        results.append(
                            {
                                "conversation_id": cid,
                                "message_id": mid,
                                "score": score,
                                "excerpt": excerpt,
                            }
                        )

            results.sort(key=lambda r: r["score"], reverse=True)
            return results[:limit]

    @staticmethod
    def _make_excerpt(content: str, query_tokens: list[str], window: int = 80) -> str:
        content_lower = content.lower()
        best_pos = 0
        best_score = 0
        for token in query_tokens:
            pos = content_lower.find(token)
            if pos != -1:
                surrounding_score = content_lower.count(token)
                if surrounding_score > best_score:
                    best_score = surrounding_score
                    best_pos = pos

        start = max(0, best_pos - window)
        end = min(len(content), best_pos + window)
        excerpt = content[start:end].strip()
        if start > 0:
            excerpt = "..." + excerpt
        if end < len(content):
            excerpt = excerpt + "..."
        return excerpt

    def index_conversation(self, conv: dict[str, Any]) -> None:
        """Index or update a single conversation in the search index."""
        with self._lock:
            cid = conv.get("id", "")
            self._owners[cid] = conv.get("owner_id") or "local"
            msgs = conv.get("messages", [])
            entries: list[tuple[str, str, int]] = []
            for msg in msgs:
                content = msg.get("content", "")
                mid = msg.get("id", "")
                tokens = _tokenize(content)
                entries.append((mid, content, len(tokens)))
            self._index[cid] = entries

    def remove_conversation(self, conversation_id: str) -> None:
        with self._lock:
            self._index.pop(conversation_id, None)
            self._owners.pop(conversation_id, None)


class ConversationManager:
    """Manages versioned conversations with full-text search."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._dir = base_dir or _default_conversations_dir()
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._search = FullTextSearch()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @trace_function("conversation.create")
    def create(
        self, title: str | None = None, metadata: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Create a new conversation with version 1."""
        conv_id = _generate_id()
        now = _now_iso()
        conv: dict[str, Any] = {
            "id": conv_id,
            "owner_id": current_principal().id,
            "title": title or "Nova conversa",
            "created_at": now,
            "updated_at": now,
            "version": 1,
            "metadata": metadata or {},
            "messages": [],
        }
        self._write(conv)
        ver_tracker = ConversationVersion(conv_id, self._dir)
        ver_tracker.save_backup(conv, 1)
        record_metric(MetricNames.TOOL_CALLS_TOTAL, 1, {"operation": "conversation.create"})
        return deepcopy(conv)

    @trace_function("conversation.list")
    def list(self) -> list[dict[str, Any]]:
        """List all conversations (metadata only, no messages)."""
        with self._lock:
            result: list[dict[str, Any]] = []
            for path in sorted(self._dir.glob("*.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if not owns(data.get("owner_id")):
                        continue
                    summary = {
                        "id": data.get("id"),
                        "title": data.get("title"),
                        "created_at": data.get("created_at"),
                        "updated_at": data.get("updated_at"),
                        "version": data.get("version", 1),
                        "message_count": len(data.get("messages", [])),
                        "workspace": conversation_workspace(data),
                        "workspaces": conversation_workspaces(data),
                    }
                    result.append(summary)
                except (json.JSONDecodeError, KeyError):
                    continue
            return result

    @trace_function("conversation.load")
    def load(self, conversation_id: str) -> dict[str, Any] | None:
        """Load a full conversation including messages."""
        path = self._conversation_path(conversation_id)
        if not path.exists():
            return None
        with self._lock:
            data = json.loads(path.read_text(encoding="utf-8"))
            return deepcopy(data) if owns(data.get("owner_id")) else None

    @trace_function("conversation.save")
    def save(self, conversation: dict[str, Any]) -> dict[str, Any]:
        """Save a conversation, incrementing its version and creating a backup."""
        path = self._conversation_path(conversation["id"])
        with self._lock, locked_path(path):
            return self._save_unlocked(conversation)

    def _save_unlocked(self, conversation: dict[str, Any]) -> dict[str, Any]:
        # Chamado com o lock da conversa, inclusive no read-modify-write de add_message.
        with self._lock:
            conv_id = conversation["id"]
            existing = self._load_raw(conv_id)
            if existing is None and self._conversation_path(conv_id).exists():
                raise PermissionError("Conversa não encontrada nesta conta.")
            conversation["owner_id"] = (
                existing.get("owner_id", "local") if existing else current_principal().id
            )
            ver_tracker = ConversationVersion(conv_id, self._dir)
            # Uma gravação interrompida pode deixar um backup sem o arquivo principal atualizado.
            version = (
                max(existing.get("version", 0) if existing else 0, ver_tracker.latest_version()) + 1
            )
            conversation["version"] = version
            conversation["updated_at"] = _now_iso()

            if not conversation.get("created_at"):
                conversation["created_at"] = conversation["updated_at"]
            if not conversation.get("title") or self._is_default_title(
                conversation.get("title", "")
            ):
                auto = self._auto_title(conversation)
                if not self._is_default_title(auto):
                    conversation["title"] = auto

            ver_tracker.save_backup(conversation, version, prune=False)

            self._write(conversation)
            ver_tracker.prune()
            self._search.index_conversation(conversation)

            record_metric(MetricNames.TOOL_CALLS_TOTAL, 1, {"operation": "conversation.save"})
            record_metric(
                "celsius.conversation.versions.total",
                version,
                {"conversation_id": conv_id},
            )
            return deepcopy(conversation)

    def load_version(self, conversation_id: str, version: int) -> dict[str, Any] | None:
        """Load a specific backup version of a conversation."""
        if self._conversation_path(conversation_id).exists() and self.load(conversation_id) is None:
            return None
        vt = ConversationVersion(conversation_id, self._dir)
        data = vt.load_version(version)
        return deepcopy(data) if data and owns(data.get("owner_id")) else None

    def get_version_history(self, conversation_id: str) -> builtins.list[int]:
        """Return sorted list of available version numbers."""
        if self.load(conversation_id) is None:
            return []
        vt = ConversationVersion(conversation_id, self._dir)
        return vt.version_history()

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    @trace_function("conversation.add_message")
    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append a message to a conversation and save it."""
        with self._lock, locked_path(self._conversation_path(conversation_id)):
            conv = self._load_raw(conversation_id)
            if conv is None:
                raise ValueError(f"Conversation {conversation_id} not found")

            msg: dict[str, Any] = {
                "id": _generate_id(),
                "role": role,
                "content": content,
                "timestamp": _now_iso(),
                "metadata": metadata or {},
            }
            conv["messages"].append(msg)
            if len(conv.get("messages", [])) == 1 and self._is_default_title(conv.get("title", "")):
                conv["title"] = self._auto_title(conv)

            self._save_unlocked(conv)
            record_metric(
                "celsius.conversation.messages.total",
                len(conv["messages"]),
                {"conversation_id": conversation_id},
            )
            return deepcopy(msg)

    def rate_assistant_message(
        self, conversation_id: str, message_id: str, rating: str | None
    ) -> dict[str, Any] | None:
        """Persistir avaliação apenas de resposta da conta autorizada, sem mudar o texto."""
        if rating not in (None, "up", "down"):
            raise ValueError("Avaliação inválida.")
        with self._lock, locked_path(self._conversation_path(conversation_id)):
            conv = self._load_raw(conversation_id)
            if conv is None:
                return None
            msg = next((m for m in conv.get("messages", []) if m.get("id") == message_id), None)
            if msg is None or msg.get("role") != "assistant":
                return None
            metadata = msg.setdefault("metadata", {})
            if not isinstance(metadata, dict):
                metadata = {}
                msg["metadata"] = metadata
            if rating is None:
                metadata.pop("user_rating", None)
            else:
                metadata["user_rating"] = rating
            self._save_unlocked(conv)
            return deepcopy(msg)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def rebuild_search_index(self) -> None:
        """Rebuild the full-text search index from disk."""
        with self._lock:
            conversations = []
            for path in self._dir.glob("*.json"):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    # O índice compartilhado filtra o dono antes de pontuar e paginar.
                    conversations.append(data)
                except (json.JSONDecodeError, KeyError):
                    continue
            self._search.reindex(conversations)

    def search(self, query: str, limit: int = 20) -> builtins.list[dict[str, Any]]:
        """Full-text search across all conversations."""
        with trace_span("conversation.search", {"query_length": len(query)}):
            results = self._search.search(query, limit=limit)
            results = [item for item in results if self.load(item["conversation_id"]) is not None]
            record_metric(MetricNames.MEMORY_SEARCHES_TOTAL, 1, {"source": "conversation"})
            return results

    def search_by_date(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 50,
    ) -> builtins.list[dict[str, Any]]:
        """Search conversations by updated_at date range (ISO format strings)."""
        with self._lock:
            results: list[dict[str, Any]] = []
            for path in self._dir.glob("*.json"):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if not owns(data.get("owner_id")):
                        continue
                    updated = data.get("updated_at", "")
                    if start_date and updated < start_date:
                        continue
                    if end_date and updated > end_date:
                        continue
                    results.append(data)
                except (json.JSONDecodeError, KeyError):
                    continue

            results.sort(key=lambda d: d.get("updated_at", ""), reverse=True)
            return [deepcopy(r) for r in results[:limit]]

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    @trace_function("conversation.export_markdown")
    def export_markdown(self, conversation_id: str) -> str | None:
        """Export a conversation as a Markdown string."""
        conv = self.load(conversation_id)
        if conv is None:
            return None

        lines: list[str] = []
        title = conv.get("title", "Sem titulo")
        lines.append(f"# {title}\n")
        lines.append(f"*ID:* `{conv.get('id', '')}`  ")
        lines.append(f"*Criado:* {conv.get('created_at', '')}  ")
        lines.append(f"*Atualizado:* {conv.get('updated_at', '')}  ")
        lines.append(f"*Versao:* {conv.get('version', 1)}  ")
        lines.append("")
        lines.append("---\n")

        for msg in conv.get("messages", []):
            role = msg.get("role", "unknown")
            timestamp = msg.get("timestamp", "")
            content = msg.get("content", "")
            lines.append(f"### {role.capitalize()} ({timestamp})\n")
            lines.append(f"{content}\n")

        record_metric(
            MetricNames.TOOL_CALLS_TOTAL, 1, {"operation": "conversation.export_markdown"}
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    def delete(self, conversation_id: str) -> bool:
        """Delete a conversation and its version backups."""
        path = self._conversation_path(conversation_id)
        with self._lock, locked_path(path), locked_path(self._dir / f"{conversation_id}.versions"):
            if path.exists() and self._load_raw(conversation_id) is None:
                return False
            if path.exists():
                path.unlink()
            version_dir = validate_managed_path(
                self._dir / conversation_id / "versions", data_root=self._dir
            )
            if version_dir.exists():
                for f in version_dir.glob("v*.json"):
                    validate_managed_path(f, data_root=version_dir).unlink()
                version_dir.rmdir()
            parent = self._dir / conversation_id
            if parent.exists():
                parent.rmdir()
            self._search.remove_conversation(conversation_id)
            record_metric(MetricNames.TOOL_CALLS_TOTAL, 1, {"operation": "conversation.delete"})
            return True

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _load_raw(self, conversation_id: str) -> dict[str, Any] | None:
        path = self._conversation_path(conversation_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if owns(data.get("owner_id")) else None

    def _write(self, conversation: dict[str, Any]) -> None:
        atomic_write_json(self._conversation_path(conversation["id"]), conversation)

    def _conversation_path(self, conversation_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", conversation_id):
            raise ValueError("Identificação de conversa inválida.")
        return validate_managed_path(self._dir / f"{conversation_id}.json", data_root=self._dir)

    @staticmethod
    def _auto_title(conv: dict[str, Any]) -> str:
        messages = conv.get("messages", [])
        if not messages:
            return "Nova conversa"
        first_content = messages[0].get("content", "")
        title = first_content[:50].strip()
        if len(first_content) > 50:
            title += "..."
        return title or "Nova conversa"

    @staticmethod
    def _is_default_title(title: str) -> bool:
        return not title or title == "Nova conversa"

    @property
    def search_index(self) -> FullTextSearch:
        return self._search


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_manager: ConversationManager | None = None


def get_conversation_manager(base_dir: Path | None = None) -> ConversationManager:
    """Return a singleton ConversationManager."""
    global _manager
    if _manager is None:
        _manager = ConversationManager(base_dir)
    return _manager


def reset_conversation_manager() -> None:
    """Reset the singleton (useful for tests)."""
    global _manager
    _manager = None
