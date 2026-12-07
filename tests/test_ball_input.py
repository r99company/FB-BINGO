import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.ui.main_window import BingoMainWindow


def _stub_startup_prize_dialog(monkeypatch) -> None:
    # BingoMainWindow queues prize setup at construction. These tests only
    # exercise ball entry; a later processEvents must not open that modal.
    monkeypatch.setattr(BingoMainWindow, "configure_prizes", lambda self: True)


def test_manual_ball_input_registers_and_marks_board(monkeypatch):
    _stub_startup_prize_dialog(monkeypatch)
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


def test_manual_ball_input_rejects_duplicate_and_out_of_range(monkeypatch):
    _stub_startup_prize_dialog(monkeypatch)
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
