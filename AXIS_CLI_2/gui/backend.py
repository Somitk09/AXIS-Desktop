"""Runs AXIS commands on a worker thread so the interface never freezes during search/research."""
from PySide6.QtCore import QObject, QThread, Signal, Slot

from gui import data


def collect_state():
    """Everything the dashboard needs after a command, gathered off the UI thread."""
    from nlu import handler as nlu_handler
    from nlu.engine import get_engine
    out = {"snapshot": None, "prompt": None, "last": None, "learned": 0}
    try:
        out["snapshot"] = data.snapshot()
    except Exception:
        pass
    try:
        out["prompt"] = nlu_handler.current_prompt()
        out["last"] = nlu_handler.last_interpretation()
        out["learned"] = get_engine().store.counts()[0]
    except Exception:
        pass
    return out


class _Worker(QObject):
    done = Signal(str, str, object)

    @Slot(str)
    def run(self, text):
        try:
            from core.parser import handle_input
            result = handle_input(text)
        except Exception as exc:  # a bug in one command must never take the app down
            result = f"Error: {type(exc).__name__}: {exc}"
        try:
            from core.logger import log_event
            log_event(text, result)
        except Exception:
            pass
        self.done.emit(text, result, collect_state())

    @Slot()
    def boot(self):
        try:
            import sys
            from core.logger import boot_log
            boot_log()
            if sys.platform == "darwin":  # scan_apps() only understands /Applications; elsewhere it would blank apps.json
                from core.executor import scan_apps
                scan_apps()
        except Exception:
            pass
        self.done.emit("", "", collect_state())


class Backend(QObject):
    request = Signal(str)
    boot_request = Signal()
    finished = Signal(str, str, object)
    busyChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending = 0
        self._thread = QThread(self)
        self._worker = _Worker()
        self._worker.moveToThread(self._thread)
        self.request.connect(self._worker.run)
        self.boot_request.connect(self._worker.boot)
        self._worker.done.connect(self._on_done)
        self._thread.start()

    def boot(self):
        self._pending += 1
        self.boot_request.emit()

    def submit(self, text):
        self._pending += 1
        if self._pending == 1:
            self.busyChanged.emit(True)
        self.request.emit(text)

    @property
    def busy(self):
        return self._pending > 0

    def _on_done(self, text, result, state):
        self._pending = max(0, self._pending - 1)
        self.finished.emit(text, result, state)
        if self._pending == 0:
            self.busyChanged.emit(False)

    def shutdown(self):
        self._thread.quit()
        self._thread.wait(3000)
