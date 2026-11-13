"""Renderização das imagens produzidas no chat web, com dados fictícios."""

from io import BytesIO

import pytest
from PIL import Image

pytest_plugins = ("tests.test_web_appearance",)


@pytest.mark.integration
def test_generated_images_render_in_chat_and_other_files_remain_downloadable(appearance_page):
    page, errors, _ = appearance_page
    buffer = BytesIO()
    Image.new("RGB", (16, 10), "steelblue").save(buffer, format="PNG")
    requests = []

    def image_route(route):
        requests.append((route.request.url, route.request.headers.get("authorization")))
        route.fulfill(body=buffer.getvalue(), content_type="application/octet-stream")

    page.route("**/api/v1/chat/attachments/*", image_route)
    page.evaluate("""() => {
      state.authToken = 'synthetic-token';
      createMessage('assistant', 'Gráfico pronto.', [
        {id:'fake-image', name:'estoque.png', size:100},
        {id:'fake-pdf', name:'relatorio.pdf', size:100}
      ]);
      createMessage('user', 'Enviei uma imagem', [{id:'upload', name:'entrada.png'}]);
    }""")
    reply = page.locator(".message.assistant").last
    image = reply.locator(".message-image img")
    image.wait_for(state="visible")
    page.wait_for_function("""() => {
      const img = document.querySelector('.message.assistant .message-image img');
      return img && img.complete && img.naturalWidth === 16;
    }""")
    assert image.get_attribute("alt") == "estoque.png"
    assert reply.locator(".message-file").count() == 1
    assert reply.locator(".message-file").inner_text().startswith("relatorio.pdf")
    assert page.locator(".message.user").last.locator(".message-image").count() == 0
    assert requests == [
        ("http://celsius.test/api/v1/chat/attachments/fake-image", "Bearer synthetic-token")
    ]
    assert not errors


@pytest.mark.integration
def test_unavailable_generated_image_reports_error_in_conversation(appearance_page):
    page, errors, _ = appearance_page
    page.route("**/api/v1/chat/attachments/*", lambda route: route.fulfill(status=404))
    page.evaluate("createMessage('assistant', 'Imagem.', [{id:'missing',name:'grafico.png'}])")
    preview = page.locator(".message.assistant").last.locator(".message-image")
    assert (
        preview.locator("figcaption").inner_text(timeout=5000)
        == "Não foi possível carregar a imagem."
    )
    assert not errors
