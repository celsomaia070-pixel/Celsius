"""Teste no Chrome: o menu exibe apenas modelos locais executáveis."""

import pytest

pytest_plugins = ("tests.test_web_appearance",)


@pytest.mark.integration
def test_model_combo_only_ready_files_and_refresh(appearance_page):
    page, _, _ = appearance_page
    page.evaluate(
        """async () => {
          localStorage.setItem("celsius-model-id", "qwen3-8b-q4km");
          window.__modelInventory = [
            {id: "qwen3-8b-q4km", display_name: "Qwen3 8B", ready: true, installed: true},
            {id: "not-downloaded", display_name: "Modelo ausente", ready: false, installed: false},
            {id: "vision-without-projector", display_name: "Visão incompleta", ready: false, installed: true},
            {id: "custom-one", display_name: "Modelo personalizado", ready: true, installed: true}
          ];
          api = async (path) => {
            if (path === "/models") return {items: window.__modelInventory};
            throw new Error("Rota inesperada: " + path);
          };
          await loadModels();
        }"""
    )
    combo = page.locator("#model-select")
    assert combo.locator("option").count() == 3
    assert combo.locator("option").all_text_contents() == [
        "Automático (modelos locais)",
        "Qwen3 8B",
        "Modelo personalizado",
    ]
    assert combo.input_value() == "qwen3-8b-q4km"
    assert combo.is_enabled()

    # Quando outro GGUF termina de baixar, ele passa a aparecer sem reiniciar.
    page.evaluate(
        """async () => {
           window.__modelInventory.push({
             id:"new-local", display_name:"Novo LLM instalado", ready:true, installed:true
           });
           await loadModels();
        }"""
    )
    assert combo.locator("option").count() == 4
    assert combo.input_value() == "qwen3-8b-q4km"

    # Um modelo desinstalado sai da lista, sem opção fantasma ou duplicação.
    page.evaluate(
        """async () => {
          window.__modelInventory = window.__modelInventory.filter(m => m.id !== "qwen3-8b-q4km");
          await loadModels();
        }"""
    )
    assert combo.input_value() == ""
    assert "Qwen3 8B" not in combo.locator("option").all_text_contents()

    page.evaluate(
        """async () => {
          window.__modelInventory = [];
          await loadModels();
        }"""
    )
    assert combo.locator("option").all_text_contents() == ["Nenhum modelo local disponível"]
    assert combo.is_enabled()  # Permite recarregar após instalar o primeiro modelo
