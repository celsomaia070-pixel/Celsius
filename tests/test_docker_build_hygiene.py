"""Security regression checks for the portable container packaging."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_docker_build_never_copies_entire_working_tree():
    recipe = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY . ." not in recipe
    assert "COPY core/ ./core/" in recipe
    assert '["python", "-m", "core.web_api"' in recipe
    assert "--allow-lan" in recipe
    assert "USER celsius:celsius" in recipe
    assert "chown -R celsius:celsius /app/data /app/resources /app/models /app/logs" in recipe
    assert "https://localhost:8790/api/v1/health" in recipe


def test_docker_context_uses_source_allowlist_and_recursive_secret_exclusions():
    patterns = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert patterns[2] == "*"
    for required in ("!core/**", "!ai/**", "!ui/**", "!workers/**", "!integrations/**"):
        assert required in patterns
    for forbidden in (
        "**/.env",
        "**/.env.*",
        "**/.git/",
        "**/data/",
        "**/backups/",
        "**/keys/",
        "**/*.db",
        "**/*.pem",
        "**/*.gguf",
    ):
        assert forbidden in patterns


def test_compose_is_localhost_only_by_default_and_healthcheck_uses_tls():
    content = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${CELSIUS_PUBLISH_HOST:-127.0.0.1}" in content
    assert "https://localhost:8790/api/v1/health" in content
    assert "CELSIUS_HOST=" not in content
