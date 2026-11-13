"""Gate P5 somente leitura: nenhuma saída deste script autoriza implantação.

No installs, no git mutations, no backup of real customer data and no merges.
All external evidence is checked for the current isolated branch and recorded
without printing file names from the dirty primary worktree.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tomllib

BRANCH = "codex/integracao-comercial-20261106"
REPOSITORY = "celsomaia070-pixel/Celsius"
COMPUTER_TREE = "E:/PythonProjectCELSIUS"
PILOT_TREE = "Celsius-comercial-20261106"


def _numbered_version(text: str) -> tuple[int, int, int] | None:
    value = re.fullmatch(r"\s*(\d+)\.(\d+)(?:\.(\d+))?\s*", text or "")
    return tuple(int(part or 0) for part in value.groups()) if value else None


def _pillow_spec(text: str) -> tuple[tuple[int, int, int], tuple[int, int, int]] | None:
    matching = re.fullmatch(
        r"(?i)Pillow\s*>=\s*(\d+(?:\.\d+){1,2})\s*,\s*<\s*(\d+(?:\.\d+){1,2})",
        text.strip(),
    )
    if not matching:
        return None
    lower = _numbered_version(matching.group(1))
    upper = _numbered_version(matching.group(2))
    if not lower or not upper or lower >= upper:
        return None
    return lower, upper


def _project_pillow_spec(project: dict[str, Any]) -> str:
    """Check every Pillow extra contributing to the generated full installation."""
    optional = project.get("project", {}).get("optional-dependencies", {})
    found = [
        next(
            (entry for entry in optional.get(group, []) if re.match(r"(?i)^Pillow\b", entry)),
            "",
        )
        for group in ("documents", "all")
    ]
    return found[0] if all(found) and len(set(found)) == 1 else ""


def _shell(args: list[str], *, cwd: Path, timeout: int = 20) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        errors="replace",
        check=False,
    )
    if result.returncode:
        # Do not propagate stderr because it might contain local private paths.
        raise RuntimeError(f"{args[0]} returned {result.returncode}")
    return result.stdout.strip()


def _check(name: str, passed: bool | None, detail: str) -> dict[str, str]:
    status = "pass" if passed is True else "blocked" if passed is False else "unknown"
    return {"check": name, "status": status, "detail": detail}


def evaluate(
    *,
    branch: str,
    isolated_dirty: bool,
    primary_dirty: bool,
    manifest_spec: str,
    pyproject_spec: str,
    installed_pillow: str | None,
    source_lock_valid: bool,
    ci_head_matches: bool | None,
    ci_succeeded: bool | None,
    open_alert_count: int | None,
    draft_pr: bool | None,
) -> dict[str, Any]:
    """Pure, deterministic assessment. Never marks production ready on its own."""
    checks: list[dict[str, str]] = []
    checks.append(_check("isolated_branch", branch == BRANCH, "Branch comercial exigido"))
    checks.append(_check("isolated_clean", not isolated_dirty, "Alterações não commitadas"))
    checks.append(_check("primary_clean", not primary_dirty, "Árvore principal com mudanças"))
    manifest = _pillow_spec(manifest_spec)
    pyproject = _pillow_spec(pyproject_spec)
    coherent = bool(manifest and pyproject and manifest == pyproject)
    checks.append(
        _check(
            "pillow_manifest",
            coherent and bool(manifest and manifest[0] >= (13, 0, 0)),
            "Manifestos exigem a mesma faixa segura de Pillow >= 13.0",
        )
    )
    installed = _numbered_version(installed_pillow or "")
    aligned = bool(coherent and installed and manifest[0] <= installed < manifest[1])
    checks.append(
        _check(
            "pillow_installed",
            aligned,
            f"Pillow ativo: {installed_pillow or 'não disponível'}; "
            f"faixa do projeto: {manifest_spec or 'não identificada'}",
        )
    )
    checks.append(_check("requirements_lock", source_lock_valid, "Manifestos e lock sincronizados"))
    checks.append(
        _check(
            "github_ci_head",
            ci_head_matches,
            "Workflow precisa corresponder ao último commit remoto",
        )
    )
    checks.append(
        _check(
            "github_ci_pass",
            ci_succeeded if ci_head_matches else False if ci_head_matches is False else None,
            "GitHub Actions não substitui testes locais; requer conclusão success",
        )
    )
    checks.append(
        _check(
            "github_dependabot",
            open_alert_count == 0 if open_alert_count is not None else None,
            f"Alertas abertos na branch padrão: "
            f"{open_alert_count if open_alert_count is not None else 'desconhecido'}",
        )
    )
    checks.append(
        _check(
            "pr_review",
            False if draft_pr is True else None if draft_pr is None else True,
            "PR em rascunho não é promoção revisada",
        )
    )
    # A true QA-only snapshot cannot prove backup/rollback of user data. These
    # two gates intentionally have no 'override' on this read-only command.
    checks.append(
        _check("primary_backup_rollback", False, "Sem ensaio aprovado da instalação principal")
    )
    checks.append(_check("physical_microphone", False, "P4 acústica real não homologada"))
    return {
        "schema": "celsius_p5_readonly_1",
        "ready_for_production": False,
        "release_decision": "BLOCKED",
        "checks": checks,
        "blocked": sum(item["status"] == "blocked" for item in checks),
        "unknown": sum(item["status"] == "unknown" for item in checks),
    }


def _repo_state(repo: Path, primary: Path) -> tuple[str, bool, bool, str]:
    branch = _shell(["git", "branch", "--show-current"], cwd=repo)
    git_head = _shell(["git", "rev-parse", "HEAD"], cwd=repo)
    isolated_dirty = bool(_shell(["git", "status", "--porcelain"], cwd=repo))
    primary_dirty = bool(_shell(["git", "status", "--porcelain"], cwd=primary))
    return branch, isolated_dirty, primary_dirty, git_head


def _github(repo: Path, head: str) -> tuple[bool | None, bool | None, int | None, bool | None]:
    """Fail closed if not authorized, unreachable or rate limited."""
    ci_match = ci_ok = open_alerts = draft = None
    try:
        raw = _shell(
            [
                "gh",
                "run",
                "list",
                "--branch",
                BRANCH,
                "--limit",
                "1",
                "--json",
                "headSha,status,conclusion",
            ],
            cwd=repo,
        )
        runs = json.loads(raw)
        if runs:
            ci_match = runs[0].get("headSha") == head
            ci_ok = runs[0].get("status") == "completed" and runs[0].get("conclusion") == "success"
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        pass
    try:
        alerts = json.loads(
            _shell(
                [
                    "gh",
                    "api",
                    f"repos/{REPOSITORY}/dependabot/alerts?per_page=100&state=open",
                ],
                cwd=repo,
            )
        )
        # Fail closed on pagination: a full page might hide more alerts.
        if isinstance(alerts, list) and len(alerts) < 100:
            open_alerts = len(alerts)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        pass
    try:
        pr = json.loads(
            _shell(["gh", "pr", "view", "18", "--json", "isDraft,state,headRefOid"], cwd=repo)
        )
        if pr.get("state") == "OPEN" and pr.get("headRefOid") == head:
            draft = pr.get("isDraft") if isinstance(pr.get("isDraft"), bool) else None
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        pass
    return ci_match, ci_ok, open_alerts, draft


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Não consultar GitHub; desconhecido bloqueia"
    )
    args = parser.parse_args(argv)
    repo = Path(__file__).resolve().parents[1]
    primary = repo.parent
    if (
        repo.name != PILOT_TREE
        or str(primary).replace("\\", "/").casefold() != COMPUTER_TREE.casefold()
    ):
        parser.error("Este gate só pode ler o worktree isolado do Celsius Piloto.")
    with (repo / "pyproject.toml").open("rb") as handle:
        project = tomllib.load(handle)
    # Pillow is an optional documents/all dependency, not a core dependency.
    pyproject_pillow = _project_pillow_spec(project)
    manifest_pillow = next(
        (
            row
            for row in (repo / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if re.match(r"(?i)^Pillow\b", row)
        ),
        "",
    )
    branch, isolated_dirty, primary_dirty, head = _repo_state(repo, primary)
    try:
        installed = importlib.metadata.version("Pillow")
    except importlib.metadata.PackageNotFoundError:
        installed = None
    python = sys.executable
    source_valid = True
    for script in ("sync_requirements.py", "lock_requirements.py"):
        try:
            _shell([python, str(repo / "tools" / script), "--check"], cwd=repo)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            source_valid = False
    ci_match, ci_ok, alerts, draft = (
        (None, None, None, None) if args.offline else _github(repo, head)
    )
    result = evaluate(
        branch=branch,
        isolated_dirty=isolated_dirty,
        primary_dirty=primary_dirty,
        manifest_spec=manifest_pillow,
        pyproject_spec=pyproject_pillow,
        installed_pillow=installed,
        source_lock_valid=source_valid,
        ci_head_matches=ci_match,
        ci_succeeded=ci_ok,
        open_alert_count=alerts,
        draft_pr=draft,
    )
    result["checked_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["branch"] = branch
    result["head"] = head
    result["github_checked"] = not args.offline
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # No command-line override: a human-reviewed release is a separate process.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
