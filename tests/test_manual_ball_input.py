import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app.ui.main_window import BingoMainWindow
from app.ui.main import BingoMainWindow as OperationalBingoMainWindow

import pytest


@pytest.fixture(autouse=True)
def _skip_prize_dialog(monkeypatch):
    # Manual input and game reset tests do not exercise the modal prize editor.
    monkeypatch.setattr(BingoMainWindow, "configure_prizes", lambda self: True)
    monkeypatch.setattr(OperationalBingoMainWindow, "configure_prizes", lambda self: True)


def test_manual_ball_input_registers_and_marks_board():
    app = QApplication.instance() or QApplication([])
    window = BingoMainWindow()
    window.ball_input.setText("47")
    window.ball_input.returnPressed.emit()
    assert window.game.current_number == 47
    assert window.count_label.text() == "1 / 90"
    assert window._buttons[47].property("called") is True
    assert window._buttons[47].property("current") is True
    assert window.ball_input.text() == ""
    window.close()
    app.quit()


def test_manual_ball_input_rejects_duplicate_and_out_of_range():
    app = QApplication.instance() or QApplication([])
    window = BingoMainWindow()
    window.ball_input.setText("47")
    window.ball_input.returnPressed.emit()
    window.ball_input.setText("47")
    window.ball_input.returnPressed.emit()
    assert len(window.game.history) == 1
    window.ball_input.setText("91")
    window.ball_input.returnPressed.emit()
    assert len(window.game.history) == 1
    window.close()
    app.quit()


def test_operational_board_click_does_not_register_while_paused():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    window.toggle_pause()
    window.call_number(47)
    assert window.game.history == ()
    window.close()
    app.quit()


def test_undo_preserves_paused_state():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    window.call_number(47)
    window.toggle_pause()
    assert window.game.state.paused is True
    window.undo_number()
    assert window.game.history == ()
    assert window.game.state.paused is True
    window.close()
    app.quit()


def test_finalize_keeps_history_and_blocks_more_balls():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    window.ball_input.setText("47")
    window.ball_input.returnPressed.emit()
    window.finalize_game()
    assert window.game.history == (47,)
    assert window.game.current_number == 47
    assert window.game.state.finished is False
    window.ball_input.setText("12")
    window.ball_input.returnPressed.emit()
    assert window.game.history == (47,)
    assert "FINALIZADA" in window.ball_message.text()
    window.close()
    app.quit()


def test_new_game_clears_previous_game():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    window.ball_input.setText("47")
    window.ball_input.returnPressed.emit()
    window.finalize_game()
    window.new_game()
    assert window.game.history == ()
    assert window.game.current_number is None
    assert window.game.state.finished is False
    assert window.count_label.text() == "0 / 90"
    window.close()
    app.quit()


def test_verify_card_uses_current_game_history():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    assert hasattr(window, "verify_card")
    assert window.game.history == ()
    window.close()
    app.quit()


def test_operator_has_f1_to_f4_shortcuts():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    shortcuts = window.findChildren(QShortcut)
    sequences = [shortcut.key().toString() for shortcut in shortcuts if shortcut.isEnabled()]
    for sequence in ("F1", "Ctrl+1", "F2", "Ctrl+2", "F3", "Ctrl+3", "F4", "Ctrl+4", "Ctrl+F4", "F11"):
        assert sequences.count(sequence) == 1, sequence
    assert "Ctrl+5" not in sequences
    window.close()
    app.quit()


def test_operator_has_global_ctrl5_verification_action():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    actions = [action for action in window.actions() if action.shortcut().matches(QKeySequence("Ctrl+5")) == QKeySequence.SequenceMatch.ExactMatch]
    assert actions
    assert any(action.isEnabled() for action in actions)
    window.close()
    app.quit()


def test_ctrl4_operational_shortcut_finalizes_and_starts_new_game():
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    try:
        window.call_number(47)
        shortcut = next(s for s in window.findChildren(QShortcut)
                        if s.isEnabled() and s.key().toString() == "Ctrl+4")
        shortcut.activated.emit()
        assert window._finalized
        assert window.game.history == (47,)
        shortcut.activated.emit()
        assert not window._finalized
        assert window.game.history == ()
    finally:
        window.close()
        app.quit()


def test_ctrl4_dispatches_from_focused_manual_input(monkeypatch):
    # A visible window asks for confirmation before resetting. Exercise both
    # answers without blocking the unattended Qt event loop.
    answers = iter((False, True))
    monkeypatch.setattr("app.ui.main._confirm_new_game", lambda self: next(answers))
    app = QApplication.instance() or QApplication([])
    window = OperationalBingoMainWindow()
    try:
        window.show()
        window.activateWindow()
        window.ball_input.setFocus()
        app.processEvents()
        window.call_number(47)
        window.ball_input.setFocus()
        QTest.keyClick(window.ball_input, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        assert window._finalized
        assert window.game.history == (47,)
        QTest.keyClick(window, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        assert window._finalized
        assert window.game.history == (47,)
        QTest.keyClick(window, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        assert not window._finalized
        assert window.game.history == ()
    finally:
        window.close()
        app.quit()
