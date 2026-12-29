"""
One T9 per user on a machine.

The lock is a QLockFile: atomic, and a lock left behind by a crashed T9 is taken over (its
process is gone). The first T9 also listens on a local socket; a second start knocks on it,
which brings the running window to the front, and then quits.
"""
import getpass
import sys
from pathlib import Path

from PySide6.QtCore import QDir, QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from central.config import APP


class SingleInstance(QObject):
    activated = Signal()          # another start was attempted: show yourself

    def __init__(self, key: str, folder: str | Path):
        super().__init__()
        self.key = key
        self._lock = QLockFile(str(Path(folder) / f"{key}.lock"))
        self._lock.setStaleLockTime(0)      # never stale by age; only when its process is gone
        self._server: QLocalServer | None = None

    @classmethod
    def for_app(cls) -> "SingleInstance":
        user = "".join(c for c in getpass.getuser() if c.isalnum()) or "user"
        return cls(f"{APP['id']}-{user}", QDir.tempPath())

    def acquire(self) -> bool:
        """True: this is the only T9. False: one is running and has been asked to show itself."""
        if not self._lock.tryLock(200):
            self._knock()
            return False
        QLocalServer.removeServer(self.key)        # a socket file left by a crash (Linux)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._knocked)
        self._server.listen(self.key)
        return True

    def release(self) -> None:
        if self._server:
            self._server.close()
            self._server = None
        self._lock.unlock()

    def _knocked(self) -> None:
        while self._server and self._server.hasPendingConnections():
            self._server.nextPendingConnection().deleteLater()
        self.activated.emit()

    def _knock(self) -> None:
        if sys.platform == "win32":     # let the running T9 take the foreground
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        s = QLocalSocket()
        s.connectToServer(self.key)
        if s.waitForConnected(1000):
            s.disconnectFromServer()
