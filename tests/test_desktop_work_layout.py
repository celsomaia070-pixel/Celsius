"""Desktop Work remains collapsed until a user explicitly opens its activity."""

from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow


@pytest.fixture
def desktop(qtbot, tmp_path, monkeypatch):
    import core.inventory as inventory
    import core.settings as config
    import ui.inventory_panel as inventory_panel
    import ui.sidebar as sidebar
    import ui.task_panel as tasks
    from core.inventory import InventoryService
    from core.settings import Settings
    from ui.controllers.theme_controller import ThemeController
    from ui.theme import ThemeMode
    from ui.window import ModernChatWindow

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    for module in (config, sidebar, tasks):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    service = InventoryService(settings=settings, data_file=tmp_path / "inventory.json")
    for module in (inventory, inventory_panel):
        monkeypatch.setattr(module, "get_inventory_service", lambda: service)
    monkeypatch.setattr(tasks.TaskPanel, "_refresh_jev_status", lambda self: None)
    window = ModernChatWindow.__new__(ModernChatWindow)
    QMainWindow.__init__(window)
    window.settings = settings
    window._theme_mode = ThemeMode.LIGHT
    window.theme_controller = ThemeController(window)
    window._work_mode_enabled = False
    window._jarvis = None
    window._agenda_timer = None
    window._agenda_alert_flash_timer = None
    window._agenda_beep_timer = None
    window._agenda_alert_flash_on = False
    window._mobile_server = None
    window.worker_controller = MagicMock()
    window._setup_ui()
    window._apply_theme()
    window._register_shortcuts()
    window.resize(1100, 700)
    window.show()
    qtbot.addWidget(window)
    return window


def test_work_and_voice_are_in_composer_below_chat(desktop):
    area = desktop.input_area
    assert area.isAncestorOf(desktop.work_btn)
    assert not desktop._top_bar.isAncestorOf(desktop.work_btn)
    assert area.options.isAncestorOf(area.btn_voice)
    assert desktop.work_btn.mapTo(desktop, desktop.work_btn.rect().topLeft()).y() > 500
    assert area.composer_wrap.width() <= 900


def test_enabling_work_opens_no_panels_or_chat_messages(desktop, qtbot):
    area = desktop.input_area
    before = list(desktop.chat_view.messages)
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    assert desktop._work_mode_enabled
    assert area.work_activity.isVisible()
    assert area.work_activity.details.isHidden()
    assert area.work_activity.record.isHidden()
    assert not desktop.task_panel.isVisible()
    assert desktop.chat_view.messages == before


def test_status_busy_and_theme_do_not_expand_activity(desktop, qtbot):
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    desktop.input_area.set_busy(True)
    desktop._on_ai_status_update("Executando ferramenta de estoque")
    desktop._toggle_theme()
    activity = desktop.input_area.work_activity
    assert not activity.toggle.isChecked()
    assert activity.details.isHidden()
    assert activity.record.isHidden()
    assert (
        "Consultando ferramentas" in activity.timeline.text()
        or "Consultando dados" in activity.timeline.text()
    )
    assert not getattr(desktop.chat_view, "_thinking_widget", None)
    assert activity.stop_button.isVisible()


def test_details_open_only_by_click_and_updates_keep_choice(desktop, qtbot):
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    activity = desktop.input_area.work_activity
    qtbot.mouseClick(activity.toggle, Qt.LeftButton)
    assert activity.details.isVisible() and activity.record.isHidden()
    desktop._on_ai_status_update("Escrevendo resposta")
    assert activity.details.isVisible()
    qtbot.mouseClick(activity.record_button, Qt.LeftButton)
    assert activity.record.isVisible() and desktop.task_panel.isVisible()
    qtbot.mouseClick(activity.toggle, Qt.LeftButton)
    assert activity.details.isHidden() and activity.record.isHidden()
    qtbot.mouseClick(activity.toggle, Qt.LeftButton)
    assert activity.details.isVisible() and activity.record.isHidden()


def test_reenable_and_navigation_never_open_task_panel(desktop, qtbot):
    activity = desktop.input_area.work_activity
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    qtbot.mouseClick(activity.toggle, Qt.LeftButton)
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    desktop.input_area.set_mode("executor")
    desktop._on_tab_changed("inventory")
    desktop._on_tab_changed("chat")
    assert activity.details.isHidden() and not desktop.task_panel.isVisible()
    assert desktop.chat_view.isVisible()


def test_work_shortcut_toggles_and_stop_remains_available(desktop, qtbot):
    desktop.activateWindow()
    desktop.input_area.input.setFocus()
    qtbot.keyClick(desktop.input_area.input, Qt.Key_W, Qt.ControlModifier)
    assert desktop._work_mode_enabled and desktop.work_btn.isChecked()
    qtbot.keyClick(desktop.input_area.input, Qt.Key_W, Qt.ControlModifier)
    assert not desktop._work_mode_enabled and not desktop.work_btn.isChecked()
    desktop._toggle_work_mode()
    desktop.input_area.set_busy(True)
    assert desktop.input_area.btn_stop.isVisible()
    qtbot.mouseClick(desktop.input_area.work_activity.stop_button, Qt.LeftButton)
    desktop.worker_controller.stop_response.assert_called_once()


def test_mode_selection_is_preserved_without_expanding(desktop):
    desktop.task_panel.set_mode("documentos")
    assert desktop._selected_agent_mode() == "documentos"
    assert desktop.input_area.work_activity.details.isHidden()


def test_reset_discards_previous_activity_without_opening(desktop, qtbot):
    qtbot.mouseClick(desktop.work_btn, Qt.LeftButton)
    activity = desktop.input_area.work_activity
    activity.add_status("Consultando fontes")
    qtbot.mouseClick(activity.toggle, Qt.LeftButton)
    activity.reset()
    assert activity.details.isHidden() and not activity.toggle.isChecked()
    assert "Consultando fontes" not in activity.timeline.text()


def test_resizing_and_long_status_keep_composer_inside_window(desktop, qtbot):
    desktop._enable_work_mode()
    desktop.input_area.work_activity.add_status("Consultando documentos " * 20)
    desktop.resize(900, 600)
    qtbot.waitUntil(lambda: desktop.width() == 900)
    assert desktop.input_area.composer_wrap.width() <= desktop.input_area.width() - 48
    desktop.resize(1500, 850)
    qtbot.waitUntil(lambda: desktop.width() == 1500)
    assert desktop.input_area.composer_wrap.width() == 900


@pytest.mark.parametrize("strict", [True, False])
def test_composer_has_no_access_button_or_menu(desktop, strict):
    from PySide6.QtWidgets import QPushButton

    desktop.settings.agent.explicit_module_access = strict
    assert not desktop.input_area.findChild(QPushButton, "moduleAccessToggle")
    assert all(
        "Acessar dados" not in b.text() for b in desktop.input_area.findChildren(QPushButton)
    )
    desktop.input_area.set_busy(True)
    desktop._toggle_theme()
    assert desktop.input_area.work_activity.details.isHidden()


@pytest.mark.parametrize("accepted", [True, False])
@pytest.mark.parametrize("text", ["acesse ESTOQUE e consulte meu estoque", "Consulte meu estoque"])
def test_native_send_preserves_access_command_without_sidebar_selection(
    desktop, qtbot, accepted, text
):
    desktop.settings.agent.explicit_module_access = True
    desktop.settings.modules.set_enabled(["chat", "settings"])
    area = desktop.input_area
    area.input.setText(text)
    desktop._current_conv_id = "command-conversation"
    desktop._ai_busy = False
    desktop._is_processing_message = False
    desktop._memories_enabled = True
    desktop.conversation_manager = MagicMock()
    desktop.conversation_manager.get_conversation.return_value = {"messages": []}
    desktop.worker_controller.send_message.return_value = accepted
    qtbot.keyClick(area.input, Qt.Key_Return)
    qtbot.waitUntil(lambda: desktop.worker_controller.send_message.called)
    args = desktop.worker_controller.send_message.call_args.kwargs
    assert args["message"] == text
    assert not args.get("access_modules")
    saved = desktop.conversation_manager.add_message.call_args.kwargs["metadata"]
    assert saved["access_modules"] == (["inventory"] if text.startswith("acesse") else [])
    if not accepted:
        assert area.input.text() == text
        assert not desktop._ai_busy
    assert area.work_activity.details.isHidden()


@pytest.mark.parametrize("state", ["preparing", "failed", "cancelled"])
def test_model_request_before_ready_keeps_draft_without_worker_or_history(desktop, state):
    desktop._startup_state = state
    desktop._ai_busy = desktop._is_processing_message = False
    desktop.conversation_manager = MagicMock()
    request = "Explique o teorema de Bayes"
    desktop._on_user_message(request)
    assert desktop.input_area.input.text() == request
    assert not desktop._ai_busy
    desktop.worker_controller.send_message.assert_not_called()
    desktop.conversation_manager.add_message.assert_not_called()


def test_known_reply_during_preparation_can_reach_worker(desktop, qtbot):
    desktop._startup_state = "preparing"
    desktop._ai_busy = desktop._is_processing_message = False
    desktop._current_conv_id = "startup-conversation"
    desktop._memories_enabled = True
    desktop.conversation_manager = MagicMock()
    desktop.conversation_manager.get_conversation.return_value = {"messages": []}
    desktop.worker_controller.send_message.return_value = True
    desktop._on_user_message("quem é voce?")
    qtbot.waitUntil(lambda: desktop.worker_controller.send_message.called)
    assert desktop.worker_controller.send_message.call_args.kwargs["message"] == "quem é voce?"
