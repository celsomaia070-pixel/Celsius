import json
import logging
import re
import sqlite3
import threading
import unicodedata
from contextvars import copy_context
from datetime import datetime
from typing import Any, overload

import numpy as np

from core.embeddings import create_sentence_transformer
from core.file_security import validate_managed_path
from core.json_persistence import locked_path
from core.module_tool_access import protect_service, protect_source
from core.resource_access import current_principal, require_module
from core.settings import get_settings
from core.sqlite_store import (
    connect,
    db_path_for,
    init_schema,
    migrate_memories_json,
)

logger = logging.getLogger(__name__)

ORIGEM_USUARIO = "usuario"
ORIGEM_CONVERSA = "conversa"

_MEMORY_RECALL_TERMS = (
    "lembra",
    "lembrar",
    "memoria",
    "o que eu disse",
    "o que eu falei",
    "quem sou eu",
    "me conhece",
    "minha preferencia",
    "meu perfil",
)
_SEARCH_STOP_WORDS = {
    "a",
    "ao",
    "aos",
    "as",
    "com",
    "como",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "e",
    "em",
    "eu",
    "me",
    "meu",
    "minha",
    "na",
    "nas",
    "no",
    "nos",
    "o",
    "os",
    "para",
    "por",
    "que",
    "se",
    "um",
    "uma",
    "usuario",
}


def _search_terms(text: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", str(text).casefold())
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return {
        token
        for token in re.findall(r"[a-z0-9]{2,}", ascii_text)
        if token not in _SEARCH_STOP_WORDS
    }


def _explicit_memory_recall(query: str) -> bool:
    normalized = unicodedata.normalize("NFKD", query.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return any(term in normalized for term in _MEMORY_RECALL_TERMS)


def _is_near_duplicate(text: str, existing: list[str]) -> bool:
    """Verdadeiro quando a maioria dos termos do texto já está numa memória."""
    terms = _search_terms(text)
    if not terms:
        return False
    for prior in existing:
        if not prior:
            continue
        prior_terms = _search_terms(prior)
        overlap = terms & prior_terms
        union = terms | prior_terms
        if union and len(overlap) / len(union) >= 0.45:
            return True
    return False


@protect_service("memory")
class MemoryService:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._db_path = db_path_for(self.settings.memorias_file)
        self._model: Any | None = None
        self._embeddings_cache: dict = {}
        self._memories: list[dict] = []
        self._texts: list[str] = []
        self._term_index: dict[str, set[int]] = {}
        self._lock = threading.RLock()
        # Metadados do arquivo podem coincidir entre commits; a revisão é transacional.
        self._file_signature: tuple[int, int] | None = None
        self._load_error: Exception | None = None
        self._load()

    @property
    def _model_instance(self) -> Any:
        if self._model is None:
            self._model = create_sentence_transformer(self.settings.embedding_model)
        return self._model

    @property
    def _cache_path(self):
        return self.settings.memorias_file.with_suffix(".embeddings_cache.npy")

    def _load(self) -> None:
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()

    def _load_unlocked(self) -> None:
        self._embeddings_cache.clear()
        self._load_error = None
        try:
            self._memories = []
            with connect(self._db_path) as conn:
                init_schema(conn)
                conn.execute("BEGIN IMMEDIATE")
                migrate_memories_json(self.settings.memorias_file, conn)
                for row in conn.execute(
                    "SELECT id, texto, data, origem, conversation_id, scope_version, scope, "
                    "owner_id FROM memories ORDER BY id"
                ):
                    self._memories.append(
                        {
                            "id": row["id"],
                            "texto": row["texto"],
                            "data": row["data"] or "",
                            "origem": row["origem"] or ORIGEM_USUARIO,
                            "conversation_id": row["conversation_id"] or "",
                            "scope_version": row["scope_version"],
                            "scope": row["scope"],
                            "owner_id": row["owner_id"],
                        }
                    )
                self._file_signature = self._db_path.stat().st_ino, self._revision(conn)
            self._rebuild_search_index()
        except Exception as error:
            logger.warning("Erro ao ler memorias em %s: %s", self.settings.memorias_file, error)
            self._memories = []
            self._rebuild_search_index()
            self._load_error = error

        # O cache legado não identifica conta, IDs ou revisão; nunca reaproveitá-lo.

    def _rebuild_search_index(self) -> None:
        self._texts = []
        self._term_index = {}
        for memory in self._memories:
            text = memory.get("texto", "") if isinstance(memory, dict) else str(memory)
            if not text:
                continue
            index = len(self._texts)
            self._texts.append(text)
            for term in _search_terms(text):
                self._term_index.setdefault(term, set()).add(index)

    @staticmethod
    def _revision(conn: sqlite3.Connection) -> int:
        return int(
            conn.execute("SELECT value FROM memory_meta WHERE key = 'revision'").fetchone()[0]
        )

    def _signature(self) -> tuple[int, int] | None:
        if not self._db_path.exists():
            return None
        with connect(self._db_path) as conn:
            try:
                return self._db_path.stat().st_ino, self._revision(conn)
            except sqlite3.OperationalError:
                # Uma cópia restaurada de esquema antigo será migrada na próxima leitura.
                return None

    def _refresh_if_changed(self) -> None:
        if self._load_error is None and self._signature() == self._file_signature:
            return
        with locked_path(self._db_path):
            if self._load_error is not None or self._signature() != self._file_signature:
                self._load_unlocked()

    def _persist_embeddings(self) -> None:
        # Até existir um recibo por escopo/revisão, embeddings ficam apenas em RAM.
        validate_managed_path(
            self._cache_path, data_root=self.settings.memorias_file.parent
        ).unlink(missing_ok=True)

    @staticmethod
    def _visible(memory: dict) -> bool:
        require_module("memory")
        principal = current_principal()
        return (
            type(memory.get("scope_version")) is int
            and memory["scope_version"] == 1
            and (
                (memory.get("scope") == "personal" and memory.get("owner_id") == principal.id)
                or (
                    memory.get("scope") == "company"
                    and not memory.get("owner_id")
                    and memory.get("origem") == ORIGEM_USUARIO
                    and not memory.get("conversation_id")
                )
            )
        )

    @classmethod
    def _writable(cls, memory: dict) -> bool:
        require_module("memory", "write")
        if not cls._visible(memory):
            return False
        principal = current_principal()
        return memory.get("scope") == "personal" or principal.system or principal.role == "admin"

    @staticmethod
    def _new_memory(texto, origem, conversation_id, scope="personal") -> dict:
        require_module("memory", "write")
        principal = current_principal()
        if scope not in {"personal", "company"}:
            raise ValueError("Escopo de memória inválido.")
        if scope == "company" and (
            origem != ORIGEM_USUARIO
            or conversation_id
            or not (principal.system or principal.role == "admin")
        ):
            raise PermissionError("Somente administrador pode criar memória empresarial manual.")
        return {
            "texto": texto,
            "data": datetime.now().strftime("%d/%m/%Y"),
            "origem": origem,
            "conversation_id": conversation_id,
            "scope_version": 1,
            "scope": scope,
            "owner_id": principal.id if scope == "personal" else "",
        }

    def get_all(self) -> list[dict]:
        with self._lock:
            self._refresh_if_changed()
            return [memory.copy() for memory in self._memories if self._visible(memory)]

    def add(
        self,
        texto: str,
        origem: str = ORIGEM_USUARIO,
        conversation_id: str = "",
        *,
        scope: str = "personal",
    ) -> dict:
        # Encode e' custoso (CPU/network) e nao depende do estado: roda fora do
        # lock para nao bloquear a GUI durante a extracao de memorias.
        try:
            nova_embedding = self._model_instance.encode([texto])[0]
        except Exception as error:
            logger.warning("Erro ao gerar embedding para nova memoria: %s", error)
            nova_embedding = None
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            memoria = self._new_memory(texto, origem, conversation_id, scope)
            self._memories.append(memoria)
            self._rebuild_search_index()
            if nova_embedding is not None:
                self._embeddings_cache[texto] = nova_embedding
            self._save_unlocked()
            return memoria.copy()

    def get_all_texts(self) -> list[str]:
        with self._lock:
            self._refresh_if_changed()
            return [
                str(memory.get("texto", "")) for memory in self._memories if self._visible(memory)
            ]

    def search(self, query: str) -> list[str]:
        all_texts = self.get_all_texts()
        query = str(query or "").strip()
        if not all_texts or not query:
            return []

        query_terms = _search_terms(query)
        lexical_matches: list[tuple[float, int, str]] = []
        for index in range(len(all_texts)):
            text = all_texts[index]
            memory_terms = _search_terms(text)
            overlap = query_terms & memory_terms
            if not overlap:
                continue
            score = len(overlap) / max(1, len(query_terms))
            lexical_matches.append((score, -index, text))
        if lexical_matches:
            lexical_matches.sort(reverse=True)
            allowed = set(self.get_all_texts())
            return [item[2] for item in lexical_matches if item[2] in allowed][
                : self.settings.top_memories
            ]

        # A busca por significado é reservada para lembrança explícita. Isso
        # evita codificar toda mensagem sem relação na CPU.
        if not _explicit_memory_recall(query):
            return []

        # Encode e' custoso (CPU/network): computa-lo fora do lock mantem a GUI
        # responsiva mesmo quando a extracao de memorias roda em paralelo.
        try:
            with self._lock:
                cache_pronto = all(text in self._embeddings_cache for text in all_texts)
                cache_snapshot = dict(self._embeddings_cache)

            if cache_pronto:
                query_embedding = self._model_instance.encode([query])[0]
                with self._lock:
                    vetores = np.array([cache_snapshot[text] for text in all_texts])
            else:
                embeddings = self._model_instance.encode(all_texts)
                query_embedding = self._model_instance.encode([query])[0]
                vetores = np.array(embeddings)
                with self._lock:
                    self._embeddings_cache = dict(zip(all_texts, embeddings, strict=True))
                    self._persist_embeddings()

            norm_vetores = np.linalg.norm(vetores, axis=1)
            norm_query = np.linalg.norm(query_embedding)

            if norm_query == 0 or np.any(norm_vetores == 0):
                return []

            similarities = np.dot(vetores, query_embedding) / (norm_vetores * norm_query)
            top_indices = np.argsort(similarities)[::-1][: self.settings.top_memories]

            allowed = set(self.get_all_texts())
            return [
                all_texts[i]
                for i in top_indices
                if similarities[i] > self.settings.memory_threshold and all_texts[i] in allowed
            ]
        except PermissionError:
            raise
        except Exception as e:
            logger.warning("Memory search failed: %s", e)
            return []

    def add_unique(
        self,
        texto: str,
        *,
        origem: str = ORIGEM_USUARIO,
        conversation_id: str = "",
    ) -> dict | None:
        """Salva a memória só quando não for quase igual a uma já guardada."""
        texto = str(texto or "").strip()
        if not texto:
            return None
        try:
            nova_embedding = self._model_instance.encode([texto])[0]
        except Exception as error:
            logger.warning("Erro ao gerar embedding para nova memoria: %s", error)
            nova_embedding = None
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            if _is_near_duplicate(texto, [m["texto"] for m in self._memories if self._visible(m)]):
                return None
            memoria = self._new_memory(texto, origem, conversation_id)
            self._memories.append(memoria)
            self._rebuild_search_index()
            if nova_embedding is not None:
                self._embeddings_cache[texto] = nova_embedding
            self._save_unlocked()
            return memoria.copy()

    def search_multi(self, queries: list[str]) -> list[str]:
        """Busca em vários turnos, juntando e tirando resultados repetidos."""
        results: list[str] = []
        seen: set[str] = set()
        for query in queries:
            for match in self.search(query):
                if match not in seen:
                    seen.add(match)
                    results.append(match)
        allowed = set(self.get_all_texts())
        return [text for text in results if text in allowed][: self.settings.top_memories]

    def _save_unlocked(self) -> None:
        require_module("memory", "write")
        if self._load_error is not None:
            raise RuntimeError(
                "As memorias nao foram salvas porque o arquivo existente esta invalido."
            ) from self._load_error
        try:
            with connect(self._db_path) as conn:
                init_schema(conn)
                conn.execute("DELETE FROM memories")
                saved_ids = []
                for memory in self._memories:
                    memory_id = memory.get("id") if isinstance(memory, dict) else None
                    if type(memory_id) is not int or memory_id <= 0:
                        memory_id = None
                    cursor = conn.execute(
                        "INSERT INTO memories (id, texto, data, origem, conversation_id, "
                        "scope_version, scope, owner_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            memory_id,
                            memory.get("texto", "") if isinstance(memory, dict) else str(memory),
                            memory.get("data", "") if isinstance(memory, dict) else "",
                            memory.get("origem", ORIGEM_USUARIO)
                            if isinstance(memory, dict)
                            else ORIGEM_USUARIO,
                            memory.get("conversation_id", "") if isinstance(memory, dict) else "",
                            memory.get("scope_version", 0),
                            memory.get("scope", "legacy"),
                            memory.get("owner_id", ""),
                        ),
                    )
                    saved_ids.append(cursor.lastrowid)
                saved_signature = self._db_path.stat().st_ino, self._revision(conn)
        except BaseException:
            # Um rollback do banco também invalida a alteração antecipada em memória.
            self._file_signature = None
            self._load_unlocked()
            raise
        self._file_signature = saved_signature
        for memory, memory_id in zip(self._memories, saved_ids, strict=True):
            if isinstance(memory, dict):
                memory["id"] = memory_id
        self._persist_embeddings()

    def clear(self) -> None:
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            self._memories = [m for m in self._memories if not self._writable(m)]
            self._rebuild_search_index()
            self._embeddings_cache.clear()
            self._save_unlocked()

    def delete_for_conversation(self, conversation_id: str) -> int:
        """Remove memórias automáticas ligadas a uma conversa apagada.

        Só remove memórias com ``origem=conversa`` e o mesmo
        ``conversation_id``. Memórias do usuário nunca são tocadas.
        Retorna quantas memórias foram removidas.
        """
        if not conversation_id:
            return 0
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            survivors = [
                memory
                for memory in self._memories
                if not (
                    memory.get("origem") == ORIGEM_CONVERSA
                    and memory.get("conversation_id") == conversation_id
                    and self._writable(memory)
                )
            ]
            removed = len(self._memories) - len(survivors)
            if removed <= 0:
                return 0
            self._memories = survivors
            self._rebuild_search_index()
            self._embeddings_cache.clear()
            self._save_unlocked()
            return removed

    @overload
    def _change_user_memory(self, memory_id: int, expected_text: str, replacement: str) -> dict: ...

    @overload
    def _change_user_memory(
        self, memory_id: int, expected_text: str, replacement: None
    ) -> bool: ...

    def _change_user_memory(
        self, memory_id: int, expected_text: str, replacement: str | None
    ) -> dict | bool:
        """Revisao otimista por ID e texto esperado, sem regravar o banco inteiro."""
        if type(memory_id) is not int or memory_id <= 0:
            raise ValueError("Identificador de memoria invalido.")
        if not isinstance(expected_text, str) or not expected_text.strip():
            raise ValueError("Informe o texto original da memoria.")
        if replacement is not None:
            if not isinstance(replacement, str):
                raise ValueError("Texto de memoria invalido.")
            replacement = replacement.strip()
            if not replacement or len(replacement) > 2000:
                raise ValueError("A memoria deve ter entre 1 e 2000 caracteres.")
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            if not any(m.get("id") == memory_id and self._writable(m) for m in self._memories):
                raise ValueError("Memoria alterada ou removida por outra sessao. Atualize a lista.")
            with connect(self._db_path) as conn:
                conn.execute("BEGIN IMMEDIATE")
                record = conn.execute(
                    "SELECT texto, origem FROM memories WHERE id = ?", (memory_id,)
                ).fetchone()
                if record is None or record["texto"] != expected_text:
                    raise ValueError(
                        "Memoria alterada ou removida por outra sessao. Atualize a lista."
                    )
                if record["origem"] == ORIGEM_CONVERSA:
                    raise PermissionError(
                        "Memorias automaticas nao podem ser editadas por este controle."
                    )
                if replacement is not None:
                    if any(
                        m.get("id") != memory_id
                        and m.get("origem") != ORIGEM_CONVERSA
                        and self._visible(m)
                        and m["texto"].strip().casefold() == replacement.casefold()
                        for m in self._memories
                    ):
                        raise ValueError("Esta memoria ja existe.")
                    if replacement != expected_text:
                        changed = conn.execute(
                            "UPDATE memories SET texto = ?, data = ? WHERE id = ? AND texto = ? "
                            "AND origem != ?",
                            (
                                replacement,
                                datetime.now().strftime("%d/%m/%Y"),
                                memory_id,
                                expected_text,
                                ORIGEM_CONVERSA,
                            ),
                        ).rowcount
                    else:
                        changed = 1
                else:
                    changed = conn.execute(
                        "DELETE FROM memories WHERE id = ? AND texto = ? AND origem != ?",
                        (memory_id, expected_text, ORIGEM_CONVERSA),
                    ).rowcount
                if changed != 1:
                    raise ValueError("Memoria alterada por outra sessao. Atualize a lista.")
            # Embeddings correspondem ao conteudo antigo: jamais reutilizar o cache.
            self._cache_path.unlink(missing_ok=True)
            self._file_signature = None
            self._load_unlocked()
            if replacement is None:
                return True
            return next(memory.copy() for memory in self._memories if memory.get("id") == memory_id)

    def correct_memory(self, memory_id: int, expected_text: str, new_text: str) -> dict:
        """Corrige uma memoria manual, exigindo versao esperada para evitar perda de dados."""
        return self._change_user_memory(memory_id, expected_text, new_text)

    def delete_memory(self, memory_id: int, expected_text: str) -> bool:
        """Remove somente a memoria manual especificada, nao memorias automaticas."""
        return self._change_user_memory(memory_id, expected_text, None)

    def get_user_memories(self) -> list[dict]:
        """Só as memórias que o usuário adicionou à mão (nunca as automáticas)."""
        with self._lock:
            self._refresh_if_changed()
            return [
                memory.copy()
                for memory in self._memories
                if memory.get("origem") != ORIGEM_CONVERSA and self._visible(memory)
            ]

    def get_conversation_memories(self, conversation_id: str) -> list[str]:
        """Textos extraídos de forma automática de uma conversa específica."""
        if not conversation_id:
            return []
        with self._lock:
            self._refresh_if_changed()
            return [
                str(memory.get("texto", ""))
                for memory in self._memories
                if memory.get("origem") == ORIGEM_CONVERSA
                and memory.get("conversation_id") == conversation_id
                and self._visible(memory)
            ]

    def replace_all(self, memories: list[dict]) -> None:
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            normalized = []
            for memoria in memories:
                if not isinstance(memoria, dict):
                    normalized.append(self._new_memory(str(memoria), ORIGEM_USUARIO, ""))
                    continue
                normalized.append(
                    {
                        **self._new_memory(
                            memoria.get("texto", ""),
                            memoria.get("origem", ORIGEM_USUARIO),
                            memoria.get("conversation_id", ""),
                        ),
                        "data": memoria.get("data", ""),
                    }
                )
            self._memories = [m for m in self._memories if not self._writable(m)] + normalized
            self._embeddings_cache.clear()
            self._rebuild_search_index()
            for memoria in normalized:
                texto = memoria.get("texto", "") if isinstance(memoria, dict) else memoria
                if texto:
                    try:
                        self._embeddings_cache[texto] = self._model_instance.encode([texto])[0]
                    except Exception as error:
                        logger.warning(
                            "Erro ao gerar embedding para memoria importada: %s",
                            error,
                        )
            self._save_unlocked()

    def get_legacy_memories(self) -> list[dict]:
        principal = current_principal()
        if not (principal.system or principal.role == "admin"):
            raise PermissionError("Somente administrador pode revisar memórias sem proprietário.")
        with self._lock:
            self._refresh_if_changed()
            principal = current_principal()
            if not (principal.system or principal.role == "admin"):
                raise PermissionError("Revisão administrativa revogada.")
            return [m.copy() for m in self._memories if m.get("scope_version") == 0]

    def classify_legacy_memory(
        self, memory_id: int, expected_text: str, *, scope: str, owner_id: str = ""
    ) -> dict:
        principal = current_principal()
        if not (principal.system or principal.role == "admin"):
            raise PermissionError("Somente administrador pode classificar memórias antigas.")
        if scope not in {"personal", "company"} or (scope == "company" and owner_id):
            raise ValueError("Escopo inválido.")
        if scope == "personal":
            from core.users import UserService

            if (
                owner_id != "local"
                and UserService(data_dir=self.settings.data_dir).get_user(owner_id) is None
            ):
                raise ValueError("Conta proprietária inválida.")
        with self._lock, locked_path(self._db_path):
            self._load_unlocked()
            memory = next((m for m in self._memories if m.get("id") == memory_id), None)
            if (
                memory is None
                or memory.get("scope_version") != 0
                or memory["texto"] != expected_text
            ):
                raise ValueError(
                    "Memória alterada, removida ou já classificada. Atualize a revisão."
                )
            if scope == "company" and (
                memory.get("origem") != ORIGEM_USUARIO or memory.get("conversation_id")
            ):
                raise PermissionError("Fatos de conversa exigem um proprietário pessoal explícito.")
            require_module("memory", "write")
            principal = current_principal()
            if not (principal.system or principal.role == "admin"):
                raise PermissionError("Classificação administrativa revogada.")
            with connect(self._db_path) as conn:
                conn.execute(
                    "UPDATE memories SET scope_version=1, scope=?, owner_id=? WHERE id=? AND scope_version=0",
                    (scope, owner_id, memory_id),
                )
            self._persist_embeddings()
            self._load_unlocked()
            return next(m.copy() for m in self._memories if m.get("id") == memory_id)


# Instância global para compatibilidade com código antigo
_memory_service: MemoryService | None = None


@protect_source("memory")
def get_memory_service() -> MemoryService:
    global _memory_service
    if _memory_service is None:
        _memory_service = MemoryService()
    return _memory_service


# Funções para compatibilidade com código antigo
def carregar_memorias() -> list[dict]:
    return get_memory_service().get_all()


def salvar_memorias(memorias: list[dict]) -> None:
    get_memory_service().replace_all(memorias)


def buscar_memorias(texto: str) -> list[str]:
    return get_memory_service().search(texto)


# ---------------------------------------------------------------------------
# Memoria de longo prazo automatica (extracao de fatos das conversas)
# ---------------------------------------------------------------------------

_MEMORY_EXTRACTION_PROMPT = (
    "Voce e a memoria de longo prazo do Celsius. Dado o dialogo abaixo, extraia "
    "apenas fatos duraveis sobre o usuario: preferencias, hobbies, dados pessoais "
    "relevantes (nome, idade, cidade, trabalho), projetos, metas, decisoes e "
    "informacoes recorrentes que devam ser lembradas em conversas futuras.\n\n"
    "Regras:\n"
    "- Responda SOMENTE em JSON: uma lista de strings. Nada alem disso.\n"
    "- Nao invente fatos: baseie-se exclusivamente no que o usuario disse.\n"
    "- Nao memorize trocas triviais ('oi', 'obrigado') nem conteudo do assistente.\n"
    "- Prefira frases curtas e completas em portugues do Brasil.\n"
    "- Retorne no maximo {max_facts} fatos.\n\n"
    "Dialogo:\n{dialogo}"
)

_EXTRACTION_LOCK = threading.Lock()


def _llm_response_text(result: Any) -> str:
    try:
        content = result["choices"][0]["message"]["content"]
        return str(content or "")
    except (KeyError, IndexError, TypeError, AttributeError):
        return str(result or "")


def _parse_facts(text: str, max_facts: int) -> list[str]:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return []
    payload = text[start : end + 1]
    try:
        data = json.loads(payload)
    except ValueError:
        data = re.findall(r'"((?:[^"\\]|\\.)*)"', payload)
    if not isinstance(data, list):
        return []
    facts: list[str] = []
    for item in data:
        fact = str(item).strip()
        if fact and len(fact) <= 500:
            facts.append(fact)
    return facts[:max_facts]


def _extract_facts_from_llm(dialogo: str, max_facts: int) -> list[str]:
    from core.llama_cpp import get_llama_manager

    manager = get_llama_manager()
    if not manager.is_healthy():
        return []
    system = _MEMORY_EXTRACTION_PROMPT.format(
        max_facts=max_facts,
        dialogo=dialogo[:4000],
    )
    try:
        result = manager.create_chat_completion(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": "Extraia os fatos agora."},
            ],
            temperature=0.2,
            max_tokens=512,
            stream=False,
        )
    except Exception as error:
        logger.warning("Extracao de memorias falhou: %s", error)
        return []
    return _parse_facts(_llm_response_text(result), max_facts)


def remember_from_turn(
    messages: list[dict],
    *,
    max_facts: int = 5,
    conversation_id: str = "",
) -> int:
    """Extrai e guarda fatos duráveis do usuário após um turno de chat.

    Roda o modelo uma vez (bloqueando) e guarda só memórias novas, sem repetidas.
    As memórias recebem a marca ``conversa`` e o *conversation_id* para serem
    removidas quando essa conversa for apagada.
    Retorna quantas memórias foram adicionadas de fato.
    """
    settings = get_settings()

    if not getattr(getattr(settings, "features", None), "memory", True):
        return 0
    memory_settings = getattr(settings, "memory", None)
    if memory_settings is not None and not getattr(memory_settings, "auto_extract_facts", False):
        return 0
    max_facts = max_facts or 5
    dialog_lines: list[str] = []
    for message in messages:
        role = str(message.get("role", "")).strip()
        content = str(message.get("content", "")).strip()
        if role in {"user", "assistant"} and content:
            dialog_lines.append(f"{role}: {content}")
    if not dialog_lines:
        return 0
    dialogo = "\n".join(dialog_lines[-16:])

    from core.llama_cpp import get_llama_manager

    llama = get_llama_manager()
    if llama.is_inference_busy() is True:
        logger.info("Extracao de memoria adiada: inferencia do chat em andamento")
        return 0
    try:
        from core.model_router import get_multi_model_manager

        if get_multi_model_manager().fast_manager.is_inference_busy() is True:
            logger.info("Extracao de memoria adiada: modelo rapido em uso")
            return 0
    except Exception:
        pass

    with _EXTRACTION_LOCK:
        facts = _extract_facts_from_llm(dialogo, max_facts=max_facts)
        if not facts:
            return 0
        service = get_memory_service()
        added = 0
        for fact in facts:
            if (
                service.add_unique(
                    fact,
                    origem=ORIGEM_CONVERSA,
                    conversation_id=conversation_id,
                )
                is not None
            ):
                added += 1
    if added:
        logger.info("Memoria de longo prazo: %d fato(s) aprendido(s) na conversa", added)
    return added


def extract_and_store_async(messages: list[dict], *, conversation_id: str = "") -> None:
    """Inicia uma thread de fundo que aprende fatos duráveis do turno de chat."""
    settings = get_settings()
    memory_settings = getattr(settings, "memory", None)
    max_facts = getattr(memory_settings, "extraction_max_facts", 5)
    thread = threading.Thread(
        target=copy_context().run,
        args=(remember_from_turn, messages),
        kwargs={
            "max_facts": max_facts,
            "conversation_id": conversation_id,
        },
        name="memory-extract",
        daemon=True,
    )
    thread.start()


def memory_query_context(
    user_messages: list[str],
    *,
    extra_queries: list[str] | None = None,
) -> list[str]:
    """Transforma mensagens recentes do usuário em buscas de memória ordenadas.

    No chat real quase não se repete o vocabulário guardado, então uma busca
    única pode perder os fatos importantes. Criar uma busca por turno recente
    (do mais antigo ao mais novo) ajuda o índice a achar cada assunto.
    """
    queries = [str(text).strip() for text in (extra_queries or []) if str(text).strip()]
    for text in user_messages[-8:]:
        cleaned = str(text).strip()
        if cleaned:
            queries.append(cleaned)
    seen: set[str] = set()
    unique: list[str] = []
    for query in queries:
        if query in seen:
            continue
        seen.add(query)
        unique.append(query)
    return unique
