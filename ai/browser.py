import asyncio
import contextlib
import logging
from typing import Any

from core.circuit_breaker import CircuitBreakerOpenError, get_circuit_breaker
from core.network_security import UnsafeNetworkTargetError, validate_public_http_url
from core.operation_control import OperationTimeoutError, check_control

logger = logging.getLogger(__name__)

# Circuit breakers das operações do navegador
_browser_navigate_cb = get_circuit_breaker(
    "browser:navigate", failure_threshold=3, recovery_timeout=120
)
_browser_content_cb = get_circuit_breaker(
    "browser:content", failure_threshold=5, recovery_timeout=60
)


class BrowserAgent:
    def __init__(self) -> None:
        self._playwright: Any = None
        self._browser: Any = None
        self._page: Any = None

    async def start(self, headless: bool = True) -> None:
        from playwright.async_api import Error, async_playwright

        self._playwright = await async_playwright().start()
        try:
            self._browser = await self._playwright.chromium.launch(headless=headless)
        except Error as error:
            if "Executable doesn't exist" not in str(error):
                raise
            # Os navegadores instalados no Windows funcionam sem baixar o
            # Playwright e sem mexer no perfil atual do usuário.
            for channel in ("msedge", "chrome"):
                try:
                    self._browser = await self._playwright.chromium.launch(
                        channel=channel, headless=headless
                    )
                    break
                except Error:
                    continue
            if self._browser is None:
                raise RuntimeError(
                    "Nenhum navegador local disponível para pesquisa dinâmica."
                ) from error
        context = await self._browser.new_context(
            viewport={"width": 1280, "height": 720},
        )
        await context.route("**/*", self._guard_outbound_request)
        self._page = await context.new_page()

    @staticmethod
    async def _guard_outbound_request(route: Any) -> None:
        url = route.request.url
        if url.startswith(("data:", "blob:", "about:")):
            await route.continue_()
            return
        try:
            validate_public_http_url(url)
        except UnsafeNetworkTargetError:
            await route.abort("blockedbyclient")
            return
        await route.continue_()

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def get_accessibility_tree(self) -> str:
        if self._page is None:
            return "Erro: navegador nao iniciado."
        try:
            return str(await self._page.locator("body").aria_snapshot())
        except Exception as e:
            return f"Erro ao obter arvore: {e}"

    def _format_tree(self, node: Any, depth: int = 0) -> str:
        if not node:
            return ""
        lines = []
        role = node.get("role", "")
        name = node.get("name", "")
        value = node.get("value", "")
        indent = "  " * depth
        label = f"{role}: {name}" if name else role
        if value:
            label += f" = {value}"
        lines.append(f"{indent}{label}")
        for child in node.get("children", []):
            lines.append(self._format_tree(child, depth + 1))
        return "\n".join(lines)

    async def execute_action(self, action: dict) -> Any:
        act = action
        try:
            if self._page is None:
                return "Erro: navegador nao iniciado."
            if act["action"] == "navigate":
                await self._page.goto(act["url"], wait_until="domcontentloaded")
            elif act["action"] == "click":
                await self._page.get_by_role(act["role"], name=act.get("name")).click(timeout=5000)
            elif act["action"] == "type":
                locator = self._page.get_by_role(act["role"], name=act.get("name"))
                await locator.fill(act["text"])
            elif act["action"] == "press":
                await self._page.keyboard.press(act["key"])
            elif act["action"] == "screenshot":
                return await self._page.screenshot(full_page=False)
            elif act["action"] == "evaluate":
                return await self._page.evaluate(act["expression"])
            return None
        except Exception as e:
            return f"Erro: {e}"
        finally:
            with contextlib.suppress(Exception):
                await self._page.wait_for_load_state("domcontentloaded")

    async def get_page_content(self) -> str:
        if self._page is None:
            return ""
        return str(await self._page.content())

    async def get_current_url(self) -> str:
        if self._page is None:
            return ""
        return str(self._page.url)


def navegar_web(url: str, timeout: int = 30) -> str:
    from core.research_network_policy import OFFLINE_RESEARCH_MESSAGE, public_research_allowed

    check_control()
    if not public_research_allowed():
        return OFFLINE_RESEARCH_MESSAGE
    # Checa o circuit breaker antes de tentar
    if not _browser_navigate_cb.allow_request():
        raise CircuitBreakerOpenError(
            "Navegacao web indisponivel (circuit breaker aberto). Tente novamente em 120s."
        )

    agent = BrowserAgent()
    loop = asyncio.new_event_loop()

    async def _run() -> str:
        check_control()
        validated_url = validate_public_http_url(url)
        try:
            await agent.start(headless=True)
            check_control()
            await agent._page.goto(validated_url, wait_until="domcontentloaded", timeout=15000)
            content = await agent._page.locator("body").inner_text(timeout=5000)
            check_control()
            url_actual = validate_public_http_url(await agent.get_current_url())
            if len(content.strip()) < 80:
                return f"Erro: a página {url_actual} não retornou conteúdo suficiente."
            return f"[FONTE_WEB]\nURL: {url_actual}\n\nConteúdo da página:\n{content[:9000]}"
        finally:
            await agent.stop()

    try:
        # Páginas estáticas não precisam abrir o navegador. A ferramenta web
        # segue sendo a única chamadora; o resto continua local.
        from core.web_research import clean_html, fetch_public

        try:
            actual_url, payload = fetch_public(url, timeout=min(timeout, 8))
            content = clean_html(payload.decode("utf-8", errors="replace"))
        except (OSError, ValueError):
            content = ""
        blocked = any(
            marker in content.lower()
            for marker in (
                "verify you are human",
                "enable javascript and cookies",
                "just a moment",
            )
        )
        if len(content) >= 120 and not blocked:
            resultado = f"[FONTE_WEB]\nURL: {actual_url}\n\nConteúdo da página:\n{content[:9000]}"
        else:
            resultado = loop.run_until_complete(asyncio.wait_for(_run(), timeout=timeout))
        check_control()
        if resultado.startswith("Erro:"):
            _browser_navigate_cb.record_failure()
        else:
            _browser_navigate_cb.record_success()
    except TimeoutError:
        _browser_navigate_cb.record_failure()
        resultado = "Timeout ao consultar a página pública; nenhum conteúdo foi verificado."
    except (CircuitBreakerOpenError, UnsafeNetworkTargetError, OperationTimeoutError):
        raise
    except Exception:
        _browser_navigate_cb.record_failure()
        resultado = (
            "Erro ao navegar: não foi possível obter conteúdo verificável da página pública."
        )
    finally:
        loop.close()

    return resultado
