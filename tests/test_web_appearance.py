"""Preferências visuais e renderização real, com API sintética e sem dados do usuário."""

import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "core/web_api/static"


def test_appearance_node_regressions():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node indisponível")
    result = subprocess.run(
        [node, "--test", str(ROOT / "tests/js/appearance.test.cjs")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def appearance_page(monkeypatch):
    # O conftest simula Playwright no núcleo; aqui precisamos do navegador real.
    if isinstance(sys.modules.get("playwright"), Mock):
        monkeypatch.delitem(sys.modules, "playwright")
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not chrome.is_file():
        pytest.skip("Chrome indisponível para aceite visual")
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=str(chrome),
            headless=True,
            args=["--no-sandbox", "--disable-extensions", "--disable-background-networking"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        errors = []
        requests = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def serve(route):
            parsed = urlparse(route.request.url)
            if parsed.netloc != "celsius.test":
                route.abort()
                return
            if parsed.path == "/app":
                route.fulfill(path=str(STATIC / "index.html"), content_type="text/html")
            elif parsed.path.startswith("/app/assets/"):
                name = parsed.path.rsplit("/", 1)[-1]
                path = STATIC / name
                if path.is_file():
                    route.fulfill(path=str(path))
                else:
                    route.fulfill(status=404)
            else:
                requests.append(parsed.path)
                route.fulfill(status=401, json={"detail": "Sessão sintética"})

        context.route("**/*", serve)
        page.goto("http://celsius.test/app", wait_until="networkidle")
        page.wait_for_function("typeof createMessage === 'function' && !!window.CelsiusAppearance")
        page.evaluate("""() => {
          showAppScreen();
          createMessage('user', 'Como podemos organizar o dia?');
          createMessage('assistant', 'Vamos definir as prioridades.\\n\\n| Etapa | Situação |\\n| --- | --- |\\n| Planejamento | Pronto |\\n\\n```python\\nprint("Celsius")\\n```',
            [{id: 'synthetic-file', filename: 'relatorio.pdf', size: 100}]);
        }""")
        page.wait_for_selector("body.celsius-design:not(.celsius-home)")
        yield page, errors, requests
        context.close()
        browser.close()
        assert not errors, errors


@pytest.mark.integration
def test_web_appearance_real_browser(appearance_page, tmp_path):
    page, _, requests = appearance_page
    api_before = list(requests)
    styles = page.locator(".message-column").evaluate_all(
        "nodes => nodes.map(n => [getComputedStyle(n).borderWidth, getComputedStyle(n).backgroundColor])"
    )
    assert all(border == "0px" and bg == "rgba(0, 0, 0, 0)" for border, bg in styles)
    assert (
        page.locator(".message.user .message-content").evaluate("n => getComputedStyle(n).padding")
        == "0px"
    )
    assert page.locator(".message-file").get_attribute("title") == "Baixar arquivo"
    assert page.locator(".chat-table-scroll").count() == 1
    assert page.locator(".message-content pre code").count() == 1
    page.locator("[data-open-appearance]").first.click()
    assert page.locator("#appearance-dialog").evaluate("n => n.open")
    assert page.locator(".appearance-palette").count() == 16
    page.locator('[data-palette="ocean"]').click()
    page.locator('[data-appearance="mode"]').select_option("dark")
    assert page.locator("body").get_attribute("data-theme") == "dark"
    page.locator('[data-appearance="layout"]').select_option("bubbles")
    page.locator('[data-appearance="density"]').select_option("compact")
    page.locator('[data-appearance="fontSize"]').select_option("20")
    page.locator('[data-appearance="width"]').select_option("wide")
    page.locator('[data-appearance="reducedMotion"]').check()
    page.locator('[data-appearance-color="accent"]').evaluate(
        "n => { n.value = '#40c4ff'; n.dispatchEvent(new Event('input', {bubbles:true})); }"
    )
    assert (
        page.locator(".message-content").first.evaluate("n => getComputedStyle(n).fontSize")
        == "20px"
    )
    page.screenshot(path=str(tmp_path / "appearance-dark.png"), full_page=True)
    page.keyboard.press("Escape")
    assert not page.locator("#appearance-dialog").evaluate("n => n.open")
    # HTMLDialogElement.close() dispatches the close event asynchronously.
    # The focus must return to the opener, but checking in the same JS tick
    # can race the event listener on slower CI browser runners.
    page.wait_for_function(
        "() => document.querySelector('[data-open-appearance]') === document.activeElement",
        timeout=5000,
    )
    assert requests == api_before, "Aparência não deve chamar módulos ou modelo"
    page.reload(wait_until="networkidle")
    assert page.locator("body").get_attribute("data-theme") == "dark"
    page.evaluate("showAppScreen()")
    page.locator("[data-open-appearance]").first.click()
    assert page.locator('[data-appearance="fontSize"]').input_value() == "20"
    assert page.locator('[data-appearance-color="accent"]').input_value() == "#40c4ff"
    page.locator("#appearance-reset").click()
    assert page.locator('[data-appearance="layout"]').input_value() == "clean"
    assert page.locator('[data-appearance="mode"]').input_value() == "light"
    page.locator("#appearance-close").click()


@pytest.mark.integration
@pytest.mark.parametrize("width", [360, 390, 768, 821, 900, 1024, 1920])
def test_web_appearance_viewports(appearance_page, width, tmp_path):
    page, _, _ = appearance_page
    page.set_viewport_size({"width": width, "height": 900})
    # O menu do perfil mantém a aparência acessível mesmo com a lateral recolhida.
    page.locator("#user-avatar-btn").click()
    page.locator("#user-dropdown [data-open-appearance]").click()
    assert page.locator("#appearance-dialog").evaluate("n => n.open")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#appearance-dialog").evaluate("n => n.scrollWidth <= n.clientWidth")
    page.locator('[data-appearance="mode"]').select_option("system")
    page.emulate_media(color_scheme="dark")
    page.wait_for_function("document.body.dataset.theme === 'dark'")
    page.emulate_media(color_scheme="light")
    page.wait_for_function("document.body.dataset.theme === 'light'")
    page.screenshot(path=str(tmp_path / f"appearance-{width}.png"))
    page.locator("#appearance-close").click()
    page.wait_for_function(
        "() => document.getElementById('user-avatar-btn') === document.activeElement",
        timeout=5000,
    )
    page.screenshot(path=str(tmp_path / f"conversation-{width}.png"))
    assert page.locator("#work-mode-toggle").is_visible()
    assert page.locator("#attach-button").is_visible()
    assert page.locator("#send-button").is_visible()
    for button in [
        "attach-button",
        "work-mode-toggle",
        "home-options-button",
        "voice-input-button",
        "send-button",
    ]:
        assert page.locator(f"#{button}").evaluate("""node => {
          const r = node.getBoundingClientRect();
          return node.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
        }"""), f"Controle encoberto: {button}, largura {width}"


@pytest.mark.integration
def test_web_composer_preserved_and_other_refinements_removed(appearance_page, tmp_path):
    page, _, requests = appearance_page
    before = list(requests)
    assert page.locator("#composer").bounding_box()["height"] < 110
    text = page.locator("#message-input")
    original_height = text.bounding_box()["height"]
    text.fill("\n".join(["Um pedido com várias linhas"] * 8))
    assert text.bounding_box()["height"] > original_height
    text.fill("")
    assert text.bounding_box()["height"] == original_height
    assert page.locator("#work-mode-toggle").is_visible()
    page.locator("#home-options-button").click()
    assert page.locator("#home-search-chip").is_visible()
    page.keyboard.press("Escape")
    for selector in [
        "#conversation-search",
        "#sidebar-resizer",
        "#chat-progress",
    ]:
        assert page.locator(selector).count() == 0
    # A nova barra de ações é intencional, restrita às respostas do Celsius.
    assert page.locator(".message.assistant .message-actions").count() == 1
    assert page.locator(".message.user .message-actions").count() == 0
    assert page.evaluate("typeof window.CelsiusWebUI") == "undefined"
    assert requests == before
    page.evaluate("resetConversation()")
    page.wait_for_selector("body.celsius-home")
    assert page.locator("#home-jarvis-orb").bounding_box()["height"] > 72
    assert page.locator(".home-shortcut:visible").count() == 8
    page.screenshot(path=str(tmp_path / "restored-home.png"), animations="disabled")
