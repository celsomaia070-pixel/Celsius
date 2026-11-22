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
    assert page.locator("[data-open-appearance]").first.evaluate(
        "n => n === document.activeElement"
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
    assert page.locator("#user-avatar-btn").evaluate("n => n === document.activeElement")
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
    assert page.locator("#home-search-chip").count() == 0
    assert page.locator("#model-select").is_visible()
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
    assert page.locator("#home-jarvis-orb").count() == 0
    assert page.locator(".empty-state h2").is_visible()
    assert page.locator(".home-shortcut:visible").count() == 0
    page.locator("#home-shortcuts-toggle").click()
    assert page.locator("#home-shortcuts-toggle").get_attribute("aria-expanded") == "true"
    assert page.locator(".home-shortcut:visible").count() == 8
    assert page.locator("#home-shortcut-grid").evaluate("""node => {
      const bounds = node.getBoundingClientRect();
      return bounds.top >= 0 && bounds.left >= 0 &&
        bounds.right <= innerWidth + 1 && bounds.bottom <= innerHeight + 1;
    }"""), "Atalhos abertos devem aparecer na área visível, não abaixo do rodapé"
    page.locator("#home-shortcuts-toggle").click()
    assert page.locator(".home-shortcut:visible").count() == 0
    page.screenshot(path=str(tmp_path / "restored-home.png"), animations="disabled")


@pytest.mark.integration
@pytest.mark.parametrize("width", [390, 1024])
def test_work_approval_settings_remain_compact_and_functional(appearance_page, width):
    page, _, _ = appearance_page
    page.set_viewport_size({"width": width, "height": 900})
    # Work asks for authorized modules when enabled; emulate an authenticated
    # response so the fake HTTP 401 fixture does not log out during this UI test.
    page.route(
        "**/chat/access-modules",
        lambda route: route.fulfill(
            status=200,
            json={
                "ok": True,
                "enabled": True,
                "items": [{"id": "knowledge", "label": "Documentos"}],
            },
        ),
    )
    # The appearance fixture deliberately returns HTTP 401 for its fake account.
    # Wait until that unauthenticated bootstrap settles, then expose the test shell.
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      showAppScreen();
      document.body.classList.add('celsius-design');
    }""")
    assert not page.locator("#work-autonomy").is_visible()
    page.locator("#work-mode-toggle").click()
    assert page.locator("#work-autonomy").is_visible()
    assert page.locator("#home-search-chip").count() == 0
    assert page.locator("#work-autonomy").evaluate(
        "node => node.parentElement.classList.contains('composer-wrap')"
        " && !node.closest('#celsius-composer-options')"
    )
    composer_box = page.locator("#composer").bounding_box()
    approval_box = page.locator("#work-autonomy > summary").bounding_box()
    assert approval_box["y"] >= composer_box["y"] + composer_box["height"]
    assert approval_box["x"] >= 0 and approval_box["x"] + approval_box["width"] <= width + 1
    assert page.locator("#work-autonomy-current").inner_text() == "Solicitar aprovação"
    assert not page.locator("#work-autonomy-mode").is_visible()
    page.locator("#work-autonomy > summary").click()
    assert page.locator("#work-autonomy-mode").is_visible()
    menu_box = page.locator("#work-autonomy > .work-autonomy-content").bounding_box()
    assert menu_box["y"] >= 0 and menu_box["y"] + menu_box["height"] <= 900
    assert menu_box["x"] >= 0 and menu_box["x"] + menu_box["width"] <= width + 1
    page.locator('input[name="work-approval-mode"][value="approve_for_me"]').check()
    assert page.locator("#work-autonomy-current").inner_text() == "Aprove por mim"
    assert page.evaluate("sessionStorage.getItem('celsius-work-approvals')") == "approve_for_me"
    box = page.locator("#work-autonomy").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1
    page.locator("#work-autonomy-revoke").click()
    assert page.locator("#work-autonomy-current").inner_text() == "Solicitar aprovação"
    assert page.evaluate("sessionStorage.getItem('celsius-work-approvals')") is None


@pytest.mark.integration
@pytest.mark.parametrize("width", [390, 768, 1440])
def test_home_shortcuts_popover_stays_visible_and_closes(appearance_page, width):
    page, _, _ = appearance_page
    page.set_viewport_size({"width": width, "height": 760})
    page.evaluate("resetConversation()")
    page.wait_for_selector("body.celsius-home")
    toggle = page.locator("#home-shortcuts-toggle")
    grid = page.locator("#home-shortcut-grid")
    assert grid.is_hidden()
    toggle.click()
    assert toggle.get_attribute("aria-expanded") == "true"
    assert page.locator(".home-shortcut:visible").count() == 8
    assert grid.evaluate("""node => {
      const bounds = node.getBoundingClientRect();
      return bounds.width > 0 && bounds.height > 0 && bounds.top >= 0 &&
        bounds.left >= 0 && bounds.right <= innerWidth + 1 &&
        bounds.bottom <= innerHeight + 1;
    }"""), f"Popover clipped at viewport {width}"
    page.keyboard.press("Escape")
    assert toggle.get_attribute("aria-expanded") == "false"
    assert grid.is_hidden()
    toggle.click()
    assert grid.is_visible()
    page.locator("#home-shortcuts-toggle").evaluate(
        "node => node.dispatchEvent(new Event('pointerdown', {bubbles:true}))"
    )
    # Pointer events on the trigger must not dismiss its own menu.
    assert grid.is_visible()
    page.locator("#home-shortcuts-toggle").click()
    assert grid.is_hidden()


@pytest.mark.integration
@pytest.mark.parametrize("width", [390, 1440])
def test_dynamic_welcome_rotates_and_is_centered(appearance_page, width):
    page, _, requests = appearance_page
    page.set_viewport_size({"width": width, "height": 850})
    before = list(requests)
    page.evaluate("resetConversation()")
    page.wait_for_selector("body.celsius-home")
    assert page.locator("#empty-state h2").is_visible()
    assert page.locator("#empty-subtitle").is_visible()
    assert page.locator("#home-jarvis-orb").count() == 0
    greetings = []
    for _ in range(6):
        heading = page.locator("#empty-state h2").inner_text()
        suggestion = page.locator("#empty-subtitle").inner_text()
        assert heading and suggestion and "Fale ou digite um comando" not in suggestion
        assert not greetings or (heading, suggestion) != greetings[-1]
        greetings.append((heading, suggestion))
        page.evaluate("resetConversation()")
    assert len(set(greetings)) >= 2
    bounds = page.evaluate("""() => {
      const stage = document.getElementById("chat-stage").getBoundingClientRect();
      const heading = document.querySelector("#empty-state h2").getBoundingClientRect();
      const subtitle = document.getElementById("empty-subtitle").getBoundingClientRect();
      return {
        middleX: stage.x + stage.width/2,
        middleY: stage.y + stage.height/2,
        textX: heading.x + heading.width/2,
        textY: (heading.top + subtitle.bottom)/2,
        within: heading.left>=stage.left && heading.right<=stage.right+1 &&
          subtitle.left>=stage.left && subtitle.right<=stage.right+1,
      };
    }""")
    assert bounds["within"]
    assert abs(bounds["middleX"] - bounds["textX"]) < 2
    assert abs(bounds["middleY"] - bounds["textY"]) < 35
    assert page.locator(".home-waves").is_visible()
    assert requests == before


@pytest.mark.integration
def test_welcome_changes_when_new_chat_button_is_pressed(appearance_page):
    page, _, _ = appearance_page
    page.evaluate("resetConversation()")
    first = page.locator("#empty-state h2").inner_text()
    page.locator("#new-chat").click()
    assert page.locator("#empty-state h2").inner_text() != first


@pytest.mark.integration
def test_unconfirmed_document_browser_warning(appearance_page):
    """Real Chrome: uncertain document state does not offer unsafe reindex."""
    page, _, requests = appearance_page
    baseline = list(requests)
    observed = page.evaluate("""() => {
      state.documentItems = [{
        id: 'synthetic-resume-doc',
        title: 'Fonte fictícia em revisão',
        filename: 'sintetico.txt',
        document_type: 'Outro',
        status: 'Processando',
        processing: null,
        processing_unconfirmed: true,
        managed: true,
        file_available: true,
        size: 38,
        chunk_count: 0,
        char_count: 0
      }];
      renderDocuments();
      const row = elements.documentsList.querySelector('tr');
      return {
        status: row?.querySelector('.document-status')?.textContent,
        details: row?.querySelector('.document-index span')?.textContent,
        reindexDisabled: row?.querySelector('button[title^="Reindexar"]')?.disabled,
        actionTitles: [...row.querySelectorAll('button')].map(b => b.title)
      };
    }""")
    assert observed["status"] == "Situação não confirmada"
    assert "não confirmada nesta instância" in observed["details"]
    assert observed["reindexDisabled"] is True
    assert not any(
        "Retirar" in title or "Interromper" in title for title in observed["actionTitles"]
    )
    assert requests == baseline, "Rendering a synthetic checkpoint must not query private APIs"
