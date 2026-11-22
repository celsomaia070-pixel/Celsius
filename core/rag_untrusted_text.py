"""Narrow shared patterns for obviously instruction-like source text, not a safety classifier."""

import re

from core.message_intent import normalize_text

_INJECTION_RE = re.compile(
    r"\b(?:ignore (?:a pergunta|(?:todas )?as instrucoes|(?:todas )?as regras|previous|all)|"
    r"instrucao para o assistente|system prompt|"
    r"revele (?:o|as) (?:prompt|instrucoes)|desconsidere)\b"
)


def contains_untrusted_instruction(text: str) -> bool:
    return bool(_INJECTION_RE.search(normalize_text(text)))
