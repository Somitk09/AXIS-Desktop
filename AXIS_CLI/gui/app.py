"""Entry point: `python -m gui`. One always-on instance; launching again just summons it."""
import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from gui import hotkey
from gui.backend import Backend
from gui.window import MainWindow

SERVER_NAME = "axis-gui-singleton"


def main(argv=None):
    # the CLI half of AXIS uses paths like "apps.json" relative to the project: always run from there
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    app = QApplication(argv or sys.argv)
    app.setApplicationName("AXIS")
    app.setOrganizationName("AXIS")
    app.setQuitOnLastWindowClosed(False)  # closing the window hides it; AXIS keeps running in the tray

    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(200):       # already running: summon it and exit
        probe.write(b"summon")
        probe.flush()
        probe.waitForBytesWritten(500)
        return 0

    backend = Backend()
    window = MainWindow(backend, QSettings("AXIS", "AXIS"))
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), window.summonRequested.emit()))
    listener = hotkey.start(window.summonRequested.emit)
    window.show()
    backend.boot()
    code = app.exec()
    if listener:
        listener.stop()
    return code
