"""Anexos fornecidos na tarefa nao exigem acesso a biblioteca DOCUMENTOS."""

from pathlib import Path

import pytest
from docx import Document

from ai.react import _required_template_arguments
from ai.task_runtime import TaskSession
from core.module_access import (
    ModuleAccessDecision,
    ModuleAccessGrant,
    parse_module_access,
)
from core.module_access_context import bind_module_access
from core.module_tool_access import enforce_tool_access
from core.settings import Settings


def _file(path: Path) -> Path:
    document = Document()
    document.add_paragraph("Documento de teste")
    document.save(path)
    return path.resolve()


def _decision(*paths: Path) -> ModuleAccessDecision:
    return ModuleAccessDecision(
        parse_module_access("TAREFA: preencha o documento anexado"),
        ModuleAccessGrant("usuario:conversa", frozenset(), frozenset(str(p) for p in paths)),
        frozenset(),
        frozenset(),
    )


def test_extensionless_paee_request_selects_real_uploaded_template(tmp_path):
    paee = _file(tmp_path / "PAEE - JOÃO.docx")
    pei = _file(tmp_path / "PEI - João Lucas Santos da Silva - 3º BIM.docx")
    prompt = {
        "pergunta": (
            "Preencha o documento PAEE - JOÃO utilizando somente as informações "
            "do PEI - João. Preserve o modelo original."
        ),
        "documentos_anexados": [
            {"nome": paee.name, "caminho": str(paee)},
            {"nome": pei.name, "caminho": str(pei)},
        ],
    }
    arguments = _required_template_arguments(prompt)
    assert arguments is not None
    assert arguments["caminho_modelo"] == str(paee)
    assert arguments["caminhos_fontes"] == [str(pei)]


def test_user_attached_paths_resolve_without_knowledge_module(tmp_path):
    paee = _file(tmp_path / "PAEE - JOÃO.docx")
    pei = _file(tmp_path / "PEI - JOÃO.docx")
    decision = _decision(paee, pei)
    task = {
        "prompt": {
            "documentos_anexados": [
                {"nome": paee.name, "caminho": str(paee)},
                {"nome": pei.name, "caminho": str(pei)},
            ]
        }
    }
    session = object.__new__(TaskSession)
    session.task = task
    session.save = lambda: None
    step = {
        "status": "planned",
        "tool": "preencher_documento_com_fontes",
        "arguments": {
            "caminho_modelo": paee.name,
            "caminhos_fontes": [pei.name],
            "somente_analisar": True,
        },
    }
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "private_data")
    with bind_module_access(decision):
        session._resolve_attached_document_names(step)
        assert step["arguments"]["caminho_modelo"] == str(paee)
        assert step["arguments"]["caminhos_fontes"] == [str(pei)]
        enforce_tool_access(step["tool"], step["arguments"], settings=settings)
        assert decision.grant.modules == set()


def test_file_name_fallback_cannot_grant_unattached_files(tmp_path):
    paee = _file(tmp_path / "PAEE.docx")
    secret = _file(tmp_path / "not-shared.docx")
    decision = _decision(paee)
    session = object.__new__(TaskSession)
    session.task = {"prompt": {"documentos_anexados": [{"nome": paee.name, "caminho": str(paee)}]}}
    session.save = lambda: None
    step = {
        "status": "planned",
        "tool": "preencher_documento_com_fontes",
        "arguments": {
            "caminho_modelo": paee.name,
            "caminhos_fontes": [secret.name],
        },
    }
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "private_data")
    with bind_module_access(decision):
        session._resolve_attached_document_names(step)
        assert step["arguments"]["caminhos_fontes"] == [secret.name]
        with pytest.raises(PermissionError, match="DOCUMENTOS"):
            enforce_tool_access(step["tool"], step["arguments"], settings=settings)


def test_ambiguous_duplicate_upload_names_are_never_resolved(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    paee1 = _file(first / "PAEE.docx")
    paee2 = _file(second / "PAEE.docx")
    session = object.__new__(TaskSession)
    session.task = {
        "prompt": {
            "documentos_anexados": [
                {"nome": "PAEE.docx", "caminho": str(paee1)},
                {"nome": "PAEE.docx", "caminho": str(paee2)},
            ]
        }
    }
    session.save = lambda: None
    step = {
        "status": "planned",
        "tool": "preencher_documento",
        "arguments": {"caminho_modelo": "PAEE.docx", "campos": {"Nome": "João"}},
    }
    with bind_module_access(_decision(paee1, paee2)):
        session._resolve_attached_document_names(step)
    assert step["arguments"]["caminho_modelo"] == "PAEE.docx"
